import json

from app.config import settings
from app.db.models import Claim, DocumentPage, LineItemRecord


def _build_claim_context(claim: Claim, pages: list[DocumentPage], line_items: list[LineItemRecord]) -> str:
    summary = {
        "claim_id": claim.claim_id,
        "policy_number": claim.policy_number,
        "policy_type": claim.policy_type,
        "status": claim.status,
        "decision": claim.decision,
        "payable_amount": claim.payable_amount,
        "total_billed": claim.total_billed,
        "extracted_fields": claim.extracted_fields,
        "fraud_flags": claim.fraud_flags,
        "policy_citations": claim.policy_citations,
        "reason": claim.reason,
        "line_items": [
            {
                "description": li.description,
                "category": li.category,
                "billed": li.billed_amount,
                "payable": li.payable_amount,
                "deduction_reason": li.deduction_reason,
                "clause": li.policy_clause_ref,
                "source": f"{li.source_file}#p{li.source_page}",
            }
            for li in line_items
        ],
        "pages": [
            {
                "file": p.filename,
                "page": p.page_number,
                "doc_type": p.doc_type,
                "extracted": p.raw_ocr_json,
            }
            for p in pages
        ],
    }
    return json.dumps(summary, indent=2, default=str)


async def answer_claim_question(
    claim: Claim,
    pages: list[DocumentPage],
    line_items: list[LineItemRecord],
    question: str,
) -> str:
    context = _build_claim_context(claim, pages, line_items)
    prompt = (
        "You are SH-Copilot, a Starr Health claims adjudication assistant.\n"
        "Answer the officer's question strictly using the provided claim context. "
        "Cite exact policy clause numbers and source file/page when relevant. "
        "If the context does not contain the answer, say so clearly.\n\n"
        f"CLAIM CONTEXT:\n{context}\n\nOFFICER QUESTION:\n{question}"
    )

    if settings.llm_provider.lower() == "openai" and settings.openai_api_key:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.openai_api_key)
        resp = await client.chat.completions.create(
            model=settings.openai_model,
            temperature=0.0,
            messages=[{"role": "user", "content": prompt}],
        )
        return (resp.choices[0].message.content or "").strip()

    if settings.gemini_api_key:
        from google import genai

        client = genai.Client(api_key=settings.gemini_api_key)
        resp = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=[prompt],
        )
        return (resp.text or "").strip()

    # Deterministic fallback when no LLM key is configured (e.g. unit tests)
    return (
        f"Claim {claim.claim_id} ({claim.policy_number}, {claim.policy_type or 'UNKNOWN'}): "
        f"decision={claim.decision}, payable={claim.payable_amount}, billed={claim.total_billed}, "
        f"fraud_flags={claim.fraud_flags or []}, reason={claim.reason or 'N/A'}."
    )
