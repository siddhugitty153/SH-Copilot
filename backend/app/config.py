from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    enable_eval_hook: bool = True

    database_url: str = "sqlite:///./sh_copilot.db"
    redis_url: str = "redis://localhost:6379/0"
    task_mode: str = "inline"  # "inline" (asyncio) or "celery"

    soap_endpoint: str = "https://d1zpa9eaxy19y4.cloudfront.net/core"
    soap_username: str = "sandbox"
    soap_password: str = "starr-sandbox"
    soap_timeout_seconds: float = 30.0

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    submit_to_core: bool = False
    pages_dir: str = "./stored_pages"


settings = Settings()
