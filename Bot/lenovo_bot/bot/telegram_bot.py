import logging

from telegram.error import Conflict
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from bot.handlers import BotHandlers


LOGGER = logging.getLogger(__name__)


class TelegramWarrantyBot:
    def __init__(self, token: str, handlers: BotHandlers, max_serials_per_message: int) -> None:
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN no configurado.")

        self.application = Application.builder().token(token).build()
        self.handlers = handlers
        self.application.bot_data["max_serials_per_message"] = max_serials_per_message

    def register_handlers(self) -> None:
        self.application.add_handler(CommandHandler("start", self.handlers.start_command))
        self.application.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self.handlers.serial_message)
        )
        self.application.add_error_handler(self._error_handler)

    async def _error_handler(self, update, context) -> None:
        error = context.error
        if isinstance(error, Conflict):
            LOGGER.error(
                "Conflicto 409: hay otra instancia usando este bot token. "
                "Cierra la instancia duplicada y deja solo una ejecución."
            )
            return

        LOGGER.exception("Error no controlado en el bot", exc_info=error)

    def run(self) -> None:
        self.register_handlers()
        LOGGER.info("Bot iniciado. Esperando mensajes...")
        self.application.run_polling(close_loop=False)
