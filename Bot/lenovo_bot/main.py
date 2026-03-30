import atexit
import logging
import os
from pathlib import Path

from bot.handlers import BotHandlers
from bot.telegram_bot import TelegramWarrantyBot
from config.settings import get_settings
from services.scraper import LenovoWarrantyScraper
from services.warranty_checker import WarrantyChecker
from storage.excel_handler import ExcelHandler
from storage.sheets_handler import GoogleSheetsHandler


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
LOGGER = logging.getLogger(__name__)


class SingleInstanceLock:
    def __init__(self, lock_file: str = "bot_instance.lock") -> None:
        self.lock_path = Path(lock_file).resolve()
        self.acquired = False

    def acquire(self) -> None:
        if self.lock_path.exists():
            existing_pid = self._read_pid()
            if existing_pid and self._is_process_running(existing_pid):
                raise RuntimeError(
                    f"Ya hay una instancia en ejecución (PID {existing_pid})."
                )

        self.lock_path.write_text(str(os.getpid()), encoding="utf-8")
        self.acquired = True
        atexit.register(self.release)

    def release(self) -> None:
        if self.acquired and self.lock_path.exists():
            try:
                self.lock_path.unlink()
            except OSError:
                LOGGER.warning("No se pudo eliminar lock file %s", self.lock_path)

    def _read_pid(self) -> int | None:
        try:
            return int(self.lock_path.read_text(encoding="utf-8").strip())
        except Exception:
            return None

    @staticmethod
    def _is_process_running(pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except PermissionError:
            return True
        except OSError:
            return False



def build_storages(settings):
    storages = []

    if settings.storage_backend in {"excel", "both"}:
        storages.append(ExcelHandler(settings.excel_file_path))

    if settings.storage_backend in {"sheets", "both"}:
        if settings.sheets_enabled:
            storages.append(
                GoogleSheetsHandler(
                    service_account_file=settings.google_service_account_file,
                    sheet_name=settings.google_sheet_name,
                )
            )
        else:
            LOGGER.warning(
                "STORAGE_BACKEND incluye sheets pero SHEETS_ENABLED=false. Se omite Google Sheets."
            )

    if not storages:
        LOGGER.warning("Sin storage configurado. Se usará Excel por defecto.")
        storages.append(ExcelHandler(settings.excel_file_path))

    return storages



def main() -> None:
    lock = SingleInstanceLock()
    lock.acquire()

    settings = get_settings()

    scraper = LenovoWarrantyScraper(
        warranty_url=settings.lenovo_warranty_url,
        timeout_ms=settings.browser_timeout_ms,
        headless=settings.playwright_headless,
    )
    checker = WarrantyChecker(scraper=scraper, min_years=settings.min_warranty_years)
    storages = build_storages(settings)

    handlers = BotHandlers(checker=checker, storages=storages)
    bot = TelegramWarrantyBot(
        token=settings.telegram_bot_token,
        handlers=handlers,
        max_serials_per_message=settings.max_serials_per_message,
    )
    bot.run()


if __name__ == "__main__":
    main()
