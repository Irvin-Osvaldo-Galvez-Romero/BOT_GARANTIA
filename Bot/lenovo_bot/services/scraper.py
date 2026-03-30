import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import date
from typing import Optional

import pandas as pd
from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright


LOGGER = logging.getLogger(__name__)


class ScraperError(Exception):
    pass


@dataclass
class WarrantyDates:
    start_date: Optional[date]
    end_date: Optional[date]


class LenovoWarrantyScraper:
    def __init__(self, warranty_url: str, timeout_ms: int = 35000, headless: bool = True) -> None:
        self.warranty_url = warranty_url
        self.timeout_ms = timeout_ms
        self.headless = headless

    async def lookup_warranty(self, serial_number: str) -> WarrantyDates:
        serial_number = (serial_number or "").strip()
        if not serial_number:
            raise ScraperError("Número de serie vacío.")

        try:
            last_error: Exception | None = None
            candidate_urls = [self.warranty_url]
            if not self.warranty_url.endswith("/"):
                candidate_urls.append(f"{self.warranty_url}/")

            async with async_playwright() as p:
                browsers = [
                    ("chromium", p.chromium, ["--disable-http2", "--disable-quic"]),
                    ("firefox", p.firefox, []),
                ]
                allow_firefox_fallback = False

                for browser_name, browser_type, launch_args in browsers:
                    if browser_name == "firefox" and not allow_firefox_fallback:
                        continue

                    browser = None
                    context = None
                    try:
                        browser = await browser_type.launch(headless=self.headless, args=launch_args)
                        context = await browser.new_context(ignore_https_errors=True)
                        page = await context.new_page()
                        quick_mode = browser_name == "chromium"
                        quick_timeout_ms = min(self.timeout_ms, 18000)
                        page.set_default_timeout(quick_timeout_ms if quick_mode else self.timeout_ms)

                        for url in candidate_urls:
                            LOGGER.info(
                                "Abriendo Lenovo Warranty Lookup (%s) para serial %s en %s",
                                url,
                                serial_number,
                                browser_name,
                            )
                            await self._goto_with_retry(
                                page,
                                url,
                                timeout_ms=quick_timeout_ms if quick_mode else self.timeout_ms,
                                max_attempts=2 if quick_mode else 3,
                            )

                            # Varias estrategias porque Lenovo cambia selectores por región.
                            await self._submit_serial(page, serial_number)
                            network_dates = await self._try_extract_dates_from_network(
                                page,
                                timeout_seconds=10 if quick_mode else max(12, int(self.timeout_ms / 1000)),
                            )
                            if network_dates and network_dates.end_date:
                                return network_dates

                            await self._wait_for_lookup_response(
                                page,
                                timeout_seconds=10 if quick_mode else max(15, int(self.timeout_ms / 1000)),
                            )

                            start_date, end_date = await self._extract_dates(page)
                            if end_date:
                                return WarrantyDates(start_date=start_date, end_date=end_date)

                    except Exception as exc:
                        last_error = exc
                        if browser_name == "chromium":
                            allow_firefox_fallback = self._is_transport_error(exc)
                        LOGGER.warning(
                            "Intento fallido en %s para serial %s: %s",
                            browser_name,
                            serial_number,
                            exc,
                        )
                    finally:
                        if context:
                            await context.close()
                        if browser:
                            await browser.close()

            if last_error:
                raise last_error

            raise ScraperError("No se pudo obtener la fecha fin de garantía.")

        except PlaywrightTimeoutError as exc:
            raise ScraperError("Timeout consultando Lenovo Warranty Lookup.") from exc
        except ScraperError:
            raise
        except Exception as exc:
            LOGGER.exception("Error inesperado en scraping")
            raise ScraperError(f"Error en scraping: {exc}") from exc

    async def _goto_with_retry(self, page, url: str, timeout_ms: int, max_attempts: int) -> None:
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                return
            except Exception as exc:
                last_error = exc
                is_http2_error = "ERR_HTTP2_PROTOCOL_ERROR" in str(exc)
                if attempt < max_attempts and is_http2_error:
                    await asyncio.sleep(1.2 * attempt)
                    continue
                raise

        if last_error:
            raise last_error

    async def _submit_serial(self, page, serial_number: str) -> None:
        input_selectors = [
            "input#serialNumber",
            "input[name='serialNumber']",
            "input[placeholder*='serial']",
            "input[type='text']",
        ]
        button_selectors = [
            "button:has-text('Search')",
            "button:has-text('Submit')",
            "button:has-text('Consultar')",
            "button[type='submit']",
        ]

        input_filled = False
        for selector in input_selectors:
            try:
                if await page.locator(selector).first.is_visible(timeout=1500):
                    await page.locator(selector).first.fill(serial_number)
                    input_filled = True
                    break
            except Exception:
                continue

        if not input_filled:
            raise ScraperError("No se encontró campo de serial en Lenovo.")

        clicked = False
        for selector in button_selectors:
            try:
                if await page.locator(selector).first.is_visible(timeout=1200):
                    await page.locator(selector).first.click()
                    clicked = True
                    break
            except Exception:
                continue

        if not clicked:
            # Fallback con Enter si el botón no existe en la vista actual.
            await page.keyboard.press("Enter")

    async def _extract_dates(self, page) -> tuple[Optional[date], Optional[date]]:
        page_text = await page.inner_text("body")

        # Patrones tolerantes para distintos labels.
        start_matches = re.findall(
            r"(?:Start Date|Warranty Start|Inicio de garant[ií]a)\s*[:\-]?\s*([0-9]{4}[\-/.][0-9]{1,2}[\-/.][0-9]{1,2}|[A-Za-z]{3,9}\s+[0-9]{1,2},\s*[0-9]{4})",
            page_text,
            flags=re.IGNORECASE,
        )
        end_matches = re.findall(
            r"(?:End Date|Expiration Date|Warranty End|Fin de garant[ií]a|Valid Through)\s*[:\-]?\s*([0-9]{4}[\-/.][0-9]{1,2}[\-/.][0-9]{1,2}|[A-Za-z]{3,9}\s+[0-9]{1,2},\s*[0-9]{4})",
            page_text,
            flags=re.IGNORECASE,
        )

        start_date = self._parse_date(start_matches[0]) if start_matches else None
        end_date = self._parse_date(end_matches[0]) if end_matches else None

        return start_date, end_date

    async def _wait_for_lookup_response(self, page, timeout_seconds: int) -> None:
        # `networkidle` no es confiable en sitios con tracking continuo;
        # esperamos señales de resultado o de error funcional.
        deadline = asyncio.get_event_loop().time() + timeout_seconds

        serial_not_found_patterns = [
            r"not\s+found",
            r"no\s+results",
            r"could\s+not\s+find",
            r"no\s+se\s+encontr[oó]",
            r"serial\s+number\s+is\s+invalid",
        ]

        while asyncio.get_event_loop().time() < deadline:
            body_text = (await page.inner_text("body")).lower()

            has_date_signal = any(
                key in body_text
                for key in [
                    "start date",
                    "end date",
                    "expiration date",
                    "warranty end",
                    "valid through",
                    "inicio de garant",
                    "fin de garant",
                ]
            )
            if has_date_signal:
                return

            for pattern in serial_not_found_patterns:
                if re.search(pattern, body_text, flags=re.IGNORECASE):
                    raise ScraperError("Lenovo no encontró resultados para ese número de serie.")

            await asyncio.sleep(1.0)

        raise ScraperError(
            "Timeout consultando Lenovo Warranty Lookup. "
            "No hubo respuesta de resultado en el tiempo esperado."
        )

    async def _try_extract_dates_from_network(self, page, timeout_seconds: int) -> WarrantyDates | None:
        relevant_keywords = ["warranty", "lookup", "entitlement", "serial", "supportapi", "api"]
        deadline = asyncio.get_event_loop().time() + timeout_seconds

        while asyncio.get_event_loop().time() < deadline:
            remaining_ms = int((deadline - asyncio.get_event_loop().time()) * 1000)
            if remaining_ms <= 0:
                break

            try:
                response = await page.wait_for_response(
                    lambda r: any(k in r.url.lower() for k in relevant_keywords),
                    timeout=min(6000, remaining_ms),
                )
            except PlaywrightTimeoutError:
                continue
            except Exception:
                continue

            try:
                payload_text = await response.text()
            except Exception:
                continue

            if not payload_text:
                continue

            # Mensaje de "serial no encontrado" si Lenovo lo devuelve por API.
            if re.search(
                r"not\s+found|no\s+results|could\s+not\s+find|serial\s+number\s+is\s+invalid|no\s+se\s+encontr[oó]",
                payload_text,
                flags=re.IGNORECASE,
            ):
                raise ScraperError("Lenovo no encontró resultados para ese número de serie.")

            start_date, end_date = self._extract_dates_from_text(payload_text)
            if end_date:
                return WarrantyDates(start_date=start_date, end_date=end_date)

        return None

    @staticmethod
    def _is_transport_error(exc: Exception) -> bool:
        text = str(exc).lower()
        transport_markers = [
            "err_http2_protocol_error",
            "err_connection",
            "err_name_not_resolved",
            "ssl",
            "tls",
            "connection reset",
            "net::",
        ]
        return any(marker in text for marker in transport_markers)

    def _extract_dates_from_text(self, text: str) -> tuple[Optional[date], Optional[date]]:
        labeled_start_matches = re.findall(
            r"(?:Start Date|Warranty Start|Inicio de garant[ií]a)\s*[:\-]?\s*([0-9]{4}[\-/.][0-9]{1,2}[\-/.][0-9]{1,2}|[A-Za-z]{3,9}\s+[0-9]{1,2},\s*[0-9]{4})",
            text,
            flags=re.IGNORECASE,
        )
        labeled_end_matches = re.findall(
            r"(?:End Date|Expiration Date|Warranty End|Fin de garant[ií]a|Valid Through)\s*[:\-]?\s*([0-9]{4}[\-/.][0-9]{1,2}[\-/.][0-9]{1,2}|[A-Za-z]{3,9}\s+[0-9]{1,2},\s*[0-9]{4})",
            text,
            flags=re.IGNORECASE,
        )

        if labeled_end_matches:
            start_date = self._parse_date(labeled_start_matches[0]) if labeled_start_matches else None
            end_date = self._parse_date(labeled_end_matches[0])
            return start_date, end_date

        # Fallback para payloads JSON donde vienen fechas sin labels.
        raw_dates = re.findall(r"([0-9]{4}[\-/.][0-9]{1,2}[\-/.][0-9]{1,2})", text)
        parsed_dates = [self._parse_date(item) for item in raw_dates]
        parsed_dates = [item for item in parsed_dates if item is not None]
        if len(parsed_dates) >= 2:
            parsed_dates.sort()
            return parsed_dates[0], parsed_dates[-1]
        if len(parsed_dates) == 1:
            return None, parsed_dates[0]

        return None, None

    @staticmethod
    def _parse_date(value: str) -> Optional[date]:
        try:
            parsed = pd.to_datetime(value, errors="coerce", dayfirst=False)
            if pd.isna(parsed):
                return None
            return parsed.date()
        except Exception:
            return None
