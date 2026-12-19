"""Configuration for the independent AI engine package."""
from dataclasses import dataclass
from pathlib import Path
import os

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
PAST_TICKETS_PATH = DATA_DIR / "tickets" / "past_tickets.json"
PRACTICE_TICKETS_PATH = DATA_DIR / "tickets" / "practice_tickets.json"
MODULE_NOTES_DIR = DATA_DIR / "modules"
PREDICTION_SCHEMA_PATH = DATA_DIR / "schema" / "prediction.schema.json"
TICKET_INPUT_SCHEMA_PATH = DATA_DIR / "schema" / "ticket_input.schema.json"
METRICS_SCHEMA_PATH = DATA_DIR / "schema" / "metrics.schema.json"
DEFAULT_INDEX_PATH = ROOT_DIR / "index" / "bm25_index.json"

ALLOWED_MODULES = (
    "finance",
    "inventory",
    "sales",
    "procurement",
    "hr_payroll",
    "other",
)

MODULE_NOTE_IDS = {
    "finance": "MOD-FINANCE",
    "inventory": "MOD-INVENTORY",
    "sales": "MOD-SALES",
    "procurement": "MOD-PROCUREMENT",
    "hr_payroll": "MOD-HR_PAYROLL",
}

# Built-in fallback pricing (USD per 1M tokens). Can be overridden via env vars.
DEFAULT_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
    "gemini-1.5-pro": (1.25, 5.00),
}


@dataclass(frozen=True)
class EngineConfig:
    gemini_api_key: str
    gemini_model: str
    candidate_name: str
    input_price_per_1m: float | None
    output_price_per_1m: float | None
    top_k: int = 5
    max_retries: int = 3
    timeout_seconds: float = 12.0


def _parse_optional_float(val: str | None) -> float | None:
    if val is None or not str(val).strip():
        return None
    try:
        return float(str(val).strip())
    except ValueError:
        return None


def get_config() -> EngineConfig:
    """Load engine settings fresh from environment variables (supports runtime .env changes)."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    in_price = _parse_optional_float(os.getenv("GEMINI_INPUT_PRICE_PER_1M"))
    out_price = _parse_optional_float(os.getenv("GEMINI_OUTPUT_PRICE_PER_1M"))

    if in_price is None or out_price is None:
        default_pair = DEFAULT_PRICING_PER_1M.get(model)
        if default_pair:
            if in_price is None:
                in_price = default_pair[0]
            if out_price is None:
                out_price = default_pair[1]

    return EngineConfig(
        gemini_api_key=(os.getenv("GEMINI_API_KEY") or "").strip(),
        gemini_model=model,
        candidate_name=(os.getenv("CANDIDATE_NAME") or "Your Name").strip() or "Your Name",
        input_price_per_1m=in_price,
        output_price_per_1m=out_price,
    )
