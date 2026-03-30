import logging
import re
from typing import Iterable

from telegram import Update
from telegram.ext import ContextTypes

from services.scraper import ScraperError


LOGGER = logging.getLogger(__name__)


SERIAL_SPLIT_PATTERN = re.compile(r"[\n,;\s]+")


class BotHandlers:
    def __init__(self, checker, storages: Iterable):
        self.checker = checker
        self.storages = list(storages)

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(
            "Hola. Envía uno o varios números de serie Lenovo (separados por espacios, comas o saltos de línea)."
        )

    async def serial_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message_text = (update.message.text or "").strip()
        if not message_text:
            await update.message.reply_text("Debes enviar al menos un número de serie.")
            return

        max_serials = context.application.bot_data.get("max_serials_per_message", 20)

        serials = self._extract_serials(message_text)
        if not serials:
            await update.message.reply_text("No se detectaron números de serie válidos.")
            return

        if len(serials) > max_serials:
            await update.message.reply_text(
                f"Solo se permiten {max_serials} seriales por mensaje."
            )
            return

        await update.message.reply_text(f"Procesando {len(serials)} serial(es)...")

        responses = []
        for serial in serials:
            response = await self._process_serial(serial)
            responses.append(response)

        await update.message.reply_text("\n\n".join(responses))

    def _extract_serials(self, text: str) -> list[str]:
        parts = [p.strip().upper() for p in SERIAL_SPLIT_PATTERN.split(text) if p.strip()]
        seen = set()
        result = []
        for serial in parts:
            if serial not in seen:
                seen.add(serial)
                result.append(serial)
        return result

    async def _process_serial(self, serial: str) -> str:
        try:
            result = await self.checker.check(serial)
            record = {
                "serial_number": result.serial_number,
                "start_date": result.start_date.isoformat() if result.start_date else "",
                "end_date": result.end_date.isoformat() if result.end_date else "",
                "warranty_years": result.warranty_years,
                "meets_5_years": result.meets_minimum_years,
                "checked_at": result.checked_at.isoformat(timespec="seconds"),
            }

            duplicate = False
            for storage in self.storages:
                if storage.is_duplicate(result.serial_number):
                    duplicate = True
                else:
                    storage.save_record(record)

            duplicate_text = " (duplicado detectado, no se guardó)" if duplicate else ""
            yes_no = "Sí" if result.meets_minimum_years else "No"
            start_date = result.start_date.isoformat() if result.start_date else "N/D"
            end_date = result.end_date.isoformat() if result.end_date else "N/D"

            return (
                f"Serial: {result.serial_number}\n"
                f"Inicio: {start_date}\n"
                f"Garantía válida hasta: {end_date}\n"
                f"Cumple 5 años: {yes_no}{duplicate_text}"
            )

        except ValueError as exc:
            return f"Serial: {serial}\nError: {exc}"
        except ScraperError as exc:
            LOGGER.warning("No se pudo consultar serial %s: %s", serial, exc)
            return f"Serial: {serial}\nError: {exc}"
        except Exception as exc:
            LOGGER.exception("Error inesperado procesando serial %s", serial)
            return f"Serial: {serial}\nError inesperado: {exc}"
