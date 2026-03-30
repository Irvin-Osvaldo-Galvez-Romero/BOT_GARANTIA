import logging
from typing import Any

import gspread
from google.oauth2.service_account import Credentials


LOGGER = logging.getLogger(__name__)


class GoogleSheetsHandler:
    HEADER = [
        "serial_number",
        "start_date",
        "end_date",
        "warranty_years",
        "meets_5_years",
        "checked_at",
    ]

    def __init__(self, service_account_file: str, sheet_name: str) -> None:
        if not service_account_file:
            raise ValueError("Falta GOOGLE_SERVICE_ACCOUNT_FILE")
        if not sheet_name:
            raise ValueError("Falta GOOGLE_SHEET_NAME")

        self.service_account_file = service_account_file
        self.sheet_name = sheet_name
        self.worksheet = self._init_sheet()

    def _init_sheet(self):
        scopes = ["https://www.googleapis.com/auth/spreadsheets"]
        credentials = Credentials.from_service_account_file(self.service_account_file, scopes=scopes)
        client = gspread.authorize(credentials)

        try:
            spreadsheet = client.open(self.sheet_name)
        except gspread.SpreadsheetNotFound:
            spreadsheet = client.create(self.sheet_name)

        worksheet = spreadsheet.sheet1
        values = worksheet.row_values(1)
        if not values:
            worksheet.append_row(self.HEADER)
        return worksheet

    def is_duplicate(self, serial_number: str) -> bool:
        try:
            all_values = self.worksheet.get_all_records()
            serial_upper = serial_number.upper().strip()
            for row in all_values:
                if str(row.get("serial_number", "")).upper().strip() == serial_upper:
                    return True
            return False
        except Exception:
            LOGGER.exception("No se pudo validar duplicado en Google Sheets")
            return False

    def save_record(self, record: dict[str, Any]) -> None:
        try:
            row = [
                record.get("serial_number", ""),
                record.get("start_date", ""),
                record.get("end_date", ""),
                record.get("warranty_years", ""),
                record.get("meets_5_years", ""),
                record.get("checked_at", ""),
            ]
            self.worksheet.append_row(row)
            LOGGER.info("Registro guardado en Google Sheets")
        except Exception as exc:
            LOGGER.exception("Error guardando en Google Sheets")
            raise RuntimeError(f"Error guardando en Google Sheets: {exc}") from exc
