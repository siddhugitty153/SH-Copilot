import asyncio
import html
import json
import time
import xml.etree.ElementTree as ET
from typing import Optional

import httpx

from app.config import settings
from app.models import PolicyInfo

NS = "http://starrhealth.example/core/v1"
REDIS_SESSION_KEY = "sh_copilot:soap_session"


class SoapFaultError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(f"SOAP Fault [{code}]: {message}")


class StarrSoapClient:
    """Async SOAP 1.1 client for Starr Health Core with Redis/memory session cache & retry handling."""

    def __init__(self) -> None:
        self._token: Optional[str] = None
        self._token_created_at: float = 0.0
        self._call_count: int = 0
        self._lock = asyncio.Lock()
        self._redis = None
        self._policy_cache: dict[str, tuple[float, PolicyInfo]] = {}

    def _get_redis(self):
        if settings.task_mode != "celery":
            return None
        if self._redis is None:
            try:
                import redis  # type: ignore

                self._redis = redis.from_url(settings.redis_url, decode_responses=True)
            except Exception:
                self._redis = False
        return self._redis if self._redis is not False else None

    def _load_cached_session(self) -> Optional[str]:
        r = self._get_redis()
        if r is not None:
            try:
                raw = r.get(REDIS_SESSION_KEY)
                if raw:
                    data = json.loads(raw)
                    if (time.time() - data["created_at"]) < 240 and data["calls"] < 22:
                        data["calls"] += 1
                        r.setex(REDIS_SESSION_KEY, 270, json.dumps(data))
                        return data["token"]
            except Exception:
                pass
        if self._token and (time.monotonic() - self._token_created_at) < 240 and self._call_count < 22:
            self._call_count += 1
            return self._token
        return None

    def _save_cached_session(self, token: str) -> None:
        self._token = token
        self._token_created_at = time.monotonic()
        self._call_count = 1
        r = self._get_redis()
        if r is not None:
            try:
                r.setex(
                    REDIS_SESSION_KEY,
                    270,
                    json.dumps({"token": token, "created_at": time.time(), "calls": 1}),
                )
            except Exception:
                pass

    def _build_envelope(self, operation: str, body_xml: str) -> str:
        return (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
            f'xmlns:v1="{NS}">'
            "<soapenv:Header/>"
            f"<soapenv:Body><v1:{operation}>{body_xml}</v1:{operation}></soapenv:Body>"
            "</soapenv:Envelope>"
        )

    def _parse_response(self, xml_text: str) -> ET.Element:
        root = ET.fromstring(xml_text)
        for elem in root.iter():
            if elem.tag.endswith("Fault"):
                faultcode = ""
                faultstring = ""
                for child in elem:
                    if child.tag.endswith("faultcode") and child.text:
                        faultcode = child.text.strip()
                    elif child.tag.endswith("faultstring") and child.text:
                        faultstring = child.text.strip()
                raise SoapFaultError(faultcode or "FAULT", faultstring or xml_text)
        return root

    def _find_text(self, root: ET.Element, tag_name: str, default: str = "") -> str:
        for elem in root.iter():
            local = elem.tag.split("}")[-1]
            if local == tag_name and elem.text is not None:
                return elem.text.strip()
        return default

    async def _post_soap(self, operation: str, body_xml: str) -> ET.Element:
        headers = {
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f'"{NS}/{operation}"',
        }
        envelope = self._build_envelope(operation, body_xml)
        async with httpx.AsyncClient(timeout=settings.soap_timeout_seconds) as client:
            resp = await client.post(settings.soap_endpoint, content=envelope.encode("utf-8"), headers=headers)
        if resp.status_code >= 500 and "Fault" not in resp.text:
            resp.raise_for_status()
        return self._parse_response(resp.text)

    async def _ensure_session(self, force_refresh: bool = False) -> str:
        async with self._lock:
            if not force_refresh:
                cached = self._load_cached_session()
                if cached:
                    return cached

            body = (
                f"<v1:Username>{html.escape(settings.soap_username)}</v1:Username>"
                f"<v1:Password>{html.escape(settings.soap_password)}</v1:Password>"
            )
            root = await self._post_soap("Login", body)
            token = self._find_text(root, "SessionToken")
            if not token:
                raise RuntimeError("SOAP Login succeeded but SessionToken missing")
            self._save_cached_session(token)
            return token

    async def _call_with_retry(self, operation: str, build_body) -> ET.Element:
        force_refresh = False
        for attempt in range(6):
            token = await self._ensure_session(force_refresh=force_refresh)
            force_refresh = False
            try:
                return await self._post_soap(operation, build_body(token))
            except SoapFaultError as exc:
                upper = f"{exc.code} {exc.message}".upper()
                if "SESSION_EXPIRED" in upper or "EXPIRED" in upper:
                    force_refresh = True
                    continue
                if ("SYSTEM_BUSY" in upper or "BUSY" in upper) and attempt < 5:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise
        raise RuntimeError(f"SOAP operation {operation} failed after retries")

    async def get_policy(self, policy_number: str) -> PolicyInfo:
        now = time.monotonic()
        cached = self._policy_cache.get(policy_number)
        if cached and (now - cached[0]) < 600:
            return cached[1]

        r = self._get_redis()
        if r is not None:
            try:
                raw = r.get(f"sh_copilot:policy:{policy_number}")
                if raw:
                    info = PolicyInfo.model_validate_json(raw)
                    self._policy_cache[policy_number] = (now, info)
                    return info
            except Exception:
                pass

        root = await self._call_with_retry(
            "GetPolicy",
            lambda tok: (
                f"<v1:SessionToken>{html.escape(tok)}</v1:SessionToken>"
                f"<v1:PolicyNumber>{html.escape(policy_number)}</v1:PolicyNumber>"
            ),
        )
        info = PolicyInfo(
            policy_number=self._find_text(root, "PolicyNumber", policy_number),
            plan=self._find_text(root, "Plan"),
            member_name=self._find_text(root, "MemberName"),
            age=int(self._find_text(root, "Age", "0") or 0),
            gender=self._find_text(root, "Gender"),
            date_of_birth=self._find_text(root, "DateOfBirth"),
            sum_insured=float(self._find_text(root, "SumInsured", "0") or 0),
            first_policy_start_date=self._find_text(root, "FirstPolicyStartDate"),
        )
        self._policy_cache[policy_number] = (time.monotonic(), info)
        if r is not None:
            try:
                r.setex(f"sh_copilot:policy:{policy_number}", 600, info.model_dump_json())
            except Exception:
                pass
        return info

    async def submit_claim_decision(
        self,
        claim_id: str,
        decision: str,
        payable_amount: float,
        remarks: str,
        request_id: str,
    ) -> dict:
        root = await self._call_with_retry(
            "SubmitClaimDecision",
            lambda tok: (
                f"<v1:SessionToken>{html.escape(tok)}</v1:SessionToken>"
                f"<v1:ClaimId>{html.escape(claim_id)}</v1:ClaimId>"
                f"<v1:Decision>{html.escape(decision.upper())}</v1:Decision>"
                f"<v1:PayableAmount>{round(payable_amount, 2)}</v1:PayableAmount>"
                f"<v1:Remarks>{html.escape(remarks)}</v1:Remarks>"
                f"<v1:RequestId>{html.escape(request_id)}</v1:RequestId>"
            ),
        )
        return {
            "reference_number": self._find_text(root, "ReferenceNumber"),
            "status": self._find_text(root, "Status"),
        }

    async def get_claim_status(self, claim_id: str) -> dict:
        root = await self._call_with_retry(
            "GetClaimStatus",
            lambda tok: (
                f"<v1:SessionToken>{html.escape(tok)}</v1:SessionToken>"
                f"<v1:ClaimId>{html.escape(claim_id)}</v1:ClaimId>"
            ),
        )
        return {
            "status": self._find_text(root, "Status"),
            "reference_number": self._find_text(root, "ReferenceNumber"),
            "payable_amount": float(self._find_text(root, "PayableAmount", "0") or 0),
        }


soap_client = StarrSoapClient()
