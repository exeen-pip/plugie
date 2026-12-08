import logging
import time

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery

logger = logging.getLogger("plugie")

THROTTLE_SECONDS = 0.6


class ThrottleMiddleware(BaseMiddleware):
    def __init__(self):
        self._last: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None:
            return await handler(event, data)
        now = time.monotonic()
        prev = self._last.get(user.id, 0.0)
        if now - prev < THROTTLE_SECONDS:
            if isinstance(event, CallbackQuery):
                await event.answer("⌁ Слишком часто, подожди секунду", show_alert=False)
            return
        self._last[user.id] = now
        return await handler(event, data)


async def log_errors(event, exc: Exception) -> bool:
    logger.exception("Ошибка обработки: %s", exc)
    update = getattr(event, "update", None)
    text = "⚠ Что-то сломалось. Попробуй ещё раз или начни с /start"
    try:
        if getattr(update, "message", None):
            await update.message.answer(text)
        elif getattr(update, "callback_query", None):
            await update.callback_query.answer("⚠ Ошибка, попробуй ещё раз", show_alert=True)
    except Exception:
        pass
    return True
