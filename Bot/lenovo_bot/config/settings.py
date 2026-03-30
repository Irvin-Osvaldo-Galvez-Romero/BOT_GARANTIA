import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    lenovo_warranty_url: str
    browser_timeout_ms: int
    playwright_headless: bool
    min_warranty_years: float
    storage_backend: str
    excel_file_path: str
    sheets_enabled: bool
    google_service_account_file: str
    google_sheet_name: str
    max_serials_per_message: int



def _get_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}



def _get_int(name: str, default: int) -> int:
    value = os.getenv(name)
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default



def _get_float(name: str, default: float) -> float:
    value = os.getenv(name)
    try:
        return float(value) if value is not None else default
    except ValueError:
        return default



def get_settings() -> Settings:
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        lenovo_warranty_url=os.getenv(
            "LENOVO_WARRANTY_URL", "https://pcsupport.lenovo.com/us/en/warrantylookup"
        ).strip(),
        browser_timeout_ms=_get_int("BROWSER_TIMEOUT_MS", 35000),
        playwright_headless=_get_bool("PLAYWRIGHT_HEADLESS", True),
        min_warranty_years=_get_float("MIN_WARRANTY_YEARS", 5.0),
        storage_backend=os.getenv("STORAGE_BACKEND", "excel").strip().lower(),
        excel_file_path=os.getenv("EXCEL_FILE_PATH", "warranty_results.xlsx").strip(),
        sheets_enabled=_get_bool("SHEETS_ENABLED", False),
        google_service_account_file=os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "").strip(),
        google_sheet_name=os.getenv("GOOGLE_SHEET_NAME", "Lenovo Warranty Logs").strip(),
        max_serials_per_message=_get_int("MAX_SERIALS_PER_MESSAGE", 20),
    )
