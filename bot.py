import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from plugie import config, db
from plugie.handlers import build_routers
from plugie.handlers.group import group_votes_maintenance
from plugie.middlewares import ThrottleMiddleware
from plugie.services import cache as cch
from plugie.services import http

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s · %(levelname)s · %(name)s · %(message)s",
)
logging.getLogger("aiogram.event").setLevel(logging.WARNING)
logger = logging.getLogger("plugie")


async def weekly_reminder(bot: Bot) -> None:
    if not config.ADMIN_ID:
        return
    try:
        await bot.send_message(config.ADMIN_ID, config.FREE_REMINDER_TEXT)
        logger.info("Отправлено еженедельное напоминание админу")
    except Exception as exc:
        logger.warning("Не удалось отправить напоминание: %s", exc)


async def cache_maintenance(bot: Bot) -> None:
    removed = await cch.cleanup_audio_cache()
    if removed:
        logger.info("Очистка кэша: удалено %s старых файлов", removed)


async def main() -> None:
    if not config.BOT_TOKEN:
        sys.exit("BOT_TOKEN не задан. Скопируй .env.example в .env и вставь токен от @BotFather.")

    await db.init()
    bot = Bot(
        config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )
    dp = Dispatcher()
    dp.message.middleware(ThrottleMiddleware())
    dp.callback_query.middleware(ThrottleMiddleware())
    dp.include_router(build_routers())

    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        weekly_reminder,
        CronTrigger(**config.WEEKLY_REMINDER_CRON),
        args=[bot],
        id="weekly_free_reminder",
    )
    scheduler.add_job(
        cache_maintenance,
        "interval",
        hours=6,
        args=[bot],
        id="cache_maintenance",
    )
    scheduler.add_job(
        group_votes_maintenance,
        "interval",
        hours=1,
        args=[bot],
        id="group_votes_maintenance",
    )
    scheduler.start()

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        me = await bot.get_me()
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Главное меню"),
                BotCommand(command="random", description="Случайный трек"),
                BotCommand(command="chart", description="Чарты и топы"),
                BotCommand(command="playlists", description="Мои плейлисты"),
                BotCommand(command="commands", description="Фразы вместо кнопок"),
                BotCommand(command="settings", description="Настройки · версия · язык"),
                BotCommand(command="free", description="Бесплатный хостинг"),
                BotCommand(command="musicgroup", description="Групповой плейлист · настройки"),
                BotCommand(command="musicmode", description="Режим предложений в группе"),
                BotCommand(command="help", description="Как пользоваться"),
            ]
        )
        logger.info("Plugie запущен как @%s", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown(wait=False)
        await http.close()
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Plugie остановлен")
