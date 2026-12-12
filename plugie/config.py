import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

VERSION = "1.6.1"

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID: int = int(os.getenv("ADMIN_ID", "0") or 0)

CACHE_DIR = Path(os.getenv("CACHE_DIR", BASE_DIR / "cache"))
COVER_DIR = CACHE_DIR / "covers"
AUDIO_DIR = CACHE_DIR / "audio"
DB_PATH = Path(os.getenv("DB_PATH", BASE_DIR / "plugie.db"))

for _d in (CACHE_DIR, COVER_DIR, AUDIO_DIR):
    _d.mkdir(parents=True, exist_ok=True)

REQUEST_TIMEOUT = 15
SEARCH_LIMIT = 25
RESULTS_PER_PAGE = 5
AUDIO_TTL_HOURS = 72
MAX_LYRICS_LEN = 3500
AUDIO_DOWNLOAD_TIMEOUT = 420

WEEKLY_REMINDER_CRON = dict(day_of_week="mon", hour=12, minute=0)

FREE_REMINDER_TEXT = (
    "⏰ <b>Планировщик Plugie · недельная проверка</b>\n\n"
    "Чтобы бот оставался <b>бесплатным и онлайн</b> 24/7, раз в неделю "
    "проверяй бесплатный хостинг:\n\n"
    "◆ <b>PythonAnywhere</b> — зайди в панель и нажми <b>Run</b> у always-on "
    "задачи (на бесплатном тарифе задача иногда останавливается — одного "
    "клика хватает, чтобы поднять бота снова).\n"
    "◆ <b>UptimeRobot</b> — проверь, что монитор зелёный и пингует "
    "health-страницу бота, это держит просыпающийся хостинг активным.\n\n"
    "Подробная инструкция: команда <code>/free</code> в боте.\n"
    "Бот стартует сам после перезапуска: <code>python bot.py</code>."
)
