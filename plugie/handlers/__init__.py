import logging

from aiogram import Router
from aiogram.types import ErrorEvent

from plugie.handlers import group, inline, library, misc, search, start, track

logger = logging.getLogger("plugie")


def build_routers() -> Router:
    root = Router(name="root")
    errors = Router(name="errors")

    @errors.error()
    async def on_error(event: ErrorEvent):
        logger.exception("Ошибка обработки: %s", event.exception)
        update = event.update
        text = "⚠ Что-то сломалось. Попробуй ещё раз или начни с /start"
        try:
            if getattr(update, "message", None):
                await update.message.answer(text)
            elif getattr(update, "callback_query", None):
                await update.callback_query.answer("⚠ Ошибка, попробуй ещё раз", show_alert=True)
        except Exception:
            pass
        return True

    root.include_router(errors)
    root.include_router(start.router)
    root.include_router(track.router)
    root.include_router(library.router)
    root.include_router(misc.router)
    root.include_router(group.router)
    root.include_router(search.router)
    root.include_router(inline.router)
    return root
