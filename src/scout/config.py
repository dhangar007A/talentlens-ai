"""Settings (from .env / environment) and the constants that bound the agent's loops."""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Graph loop bounds (see docs/ARCHITECTURE.md §5)
MAX_CLARIFY_ROUNDS = 2
MAX_FETCH_RETRIES = 2
MIN_POSTINGS = 25
MAX_TOOL_CALLS_PER_ATTEMPT = 6
BATCH_SIZE = 50

# Adzuna paging and budget
RESULTS_PER_PAGE = 50
MAX_PAGES_PER_CALL = 5
BASELINE_RESERVE = 1  # requests the fetch loop leaves for prepare_analysis's baseline call
MAX_RUNS_PER_IP_PER_DAY = 8  # public demo abuse cap (SPEC G2)

# Adzuna country code -> local currency (Adzuna returns salaries in local currency)
ADZUNA_COUNTRIES: dict[str, str] = {
    "gb": "GBP",
    "us": "USD",
    "at": "EUR",
    "au": "AUD",
    "be": "EUR",
    "br": "BRL",
    "ca": "CAD",
    "ch": "CHF",
    "de": "EUR",
    "es": "EUR",
    "fr": "EUR",
    "in": "INR",
    "it": "EUR",
    "mx": "MXN",
    "nl": "EUR",
    "nz": "NZD",
    "pl": "PLN",
    "sg": "SGD",
    "za": "ZAR",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    openai_api_key: SecretStr
    openai_model: str = "gpt-4.1-mini"
    openai_fallback_model: str = "gpt-4o-mini"

    adzuna_app_id: str
    adzuna_app_key: SecretStr
    adzuna_cache: bool = True
    adzuna_max_requests_per_run: int = 15
    adzuna_timeout_s: float = 20.0

    demo_access_code: str = ""  # if set, POST/PUT /api require header X-Demo-Code


@lru_cache
def get_settings() -> Settings:
    # LangSmith and other libraries read os.environ directly, so export .env there too.
    load_dotenv(PROJECT_ROOT / ".env")
    return Settings()
