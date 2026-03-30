from dataclasses import dataclass
from datetime import date, datetime

from services.scraper import LenovoWarrantyScraper, ScraperError


@dataclass
class WarrantyResult:
    serial_number: str
    start_date: date | None
    end_date: date | None
    warranty_years: float
    meets_minimum_years: bool
    checked_at: datetime


class WarrantyChecker:
    def __init__(self, scraper: LenovoWarrantyScraper, min_years: float = 5.0) -> None:
        self.scraper = scraper
        self.min_years = min_years

    async def check(self, serial_number: str) -> WarrantyResult:
        cleaned_serial = (serial_number or "").strip().upper()
        if not cleaned_serial:
            raise ValueError("El número de serie no puede estar vacío.")

        dates = await self.scraper.lookup_warranty(cleaned_serial)

        warranty_years = self._calculate_years(dates.start_date, dates.end_date)
        meets = warranty_years >= self.min_years

        return WarrantyResult(
            serial_number=cleaned_serial,
            start_date=dates.start_date,
            end_date=dates.end_date,
            warranty_years=warranty_years,
            meets_minimum_years=meets,
            checked_at=datetime.now(),
        )

    @staticmethod
    def _calculate_years(start_date: date | None, end_date: date | None) -> float:
        if not start_date or not end_date:
            return 0.0
        delta_days = (end_date - start_date).days
        if delta_days < 0:
            return 0.0
        return round(delta_days / 365.25, 2)
