import logging
from pathlib import Path

import pandas as pd


LOGGER = logging.getLogger(__name__)


class ExcelHandler:
    COLUMNS = [
        "serial_number",
        "start_date",
        "end_date",
        "warranty_years",
        "meets_5_years",
        "checked_at",
    ]

    def __init__(self, file_path: str) -> None:
        self.file_path = Path(file_path)
        if not self.file_path.is_absolute():
            self.file_path = Path.cwd() / self.file_path

    def _ensure_file(self) -> None:
        if not self.file_path.exists():
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(columns=self.COLUMNS).to_excel(self.file_path, index=False)

    def _read(self) -> pd.DataFrame:
        self._ensure_file()
        return pd.read_excel(self.file_path)

    def is_duplicate(self, serial_number: str) -> bool:
        try:
            df = self._read()
            if df.empty:
                return False
            serials = df["serial_number"].astype(str).str.upper().str.strip()
            return serial_number.upper().strip() in set(serials)
        except Exception:
            LOGGER.exception("No se pudo validar duplicados en Excel")
            return False

    def save_record(self, record: dict) -> None:
        try:
            df = self._read()
            new_row = pd.DataFrame([record])
            ordered_columns = [c for c in self.COLUMNS if c in new_row.columns]
            missing = [c for c in self.COLUMNS if c not in ordered_columns]
            for col in missing:
                new_row[col] = None
            new_row = new_row[self.COLUMNS]
            df = pd.concat([df, new_row], ignore_index=True)
            df.to_excel(self.file_path, index=False)
            LOGGER.info("Registro guardado en Excel: %s", self.file_path)
        except Exception as exc:
            LOGGER.exception("Error guardando en Excel")
            raise RuntimeError(f"Error guardando en Excel: {exc}") from exc
