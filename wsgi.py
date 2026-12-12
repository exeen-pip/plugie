"""
Запуск Plugie на PythonAnywhere (бесплатный тариф).

Бесплатный тариф не даёт «Always-on tasks» и перезапускает консоли,
но ВЕБ-ПРИЛОЖЕНИЕ работает постоянно. Поэтому бот запускается как
фоновый поток внутри веб-приложения, а сама страница отвечает на пинги.

Как подключить (кратко):
  1. Web tab -> Add new web app -> Manual configuration -> Python 3.10
  2. В настройках web app укажи Virtualenv и Source code (папку проекта)
  3. В WSGI configuration file пропиши: from wsgi import application
  4. Reload — и бот в сети. Чтобы веб-воркер не засыпал, повесь
     бесплатный пинг (например UptimeRobot) на свой адрес.
"""

import asyncio
import threading

from bot import main as _run_bot
from plugie import config

_started = False


def _start_bot() -> None:
    global _started
    if _started or not config.BOT_TOKEN:
        return
    _started = True

    def _runner() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(_run_bot())
        except Exception:  # noqa: BLE001
            import logging

            logging.getLogger("plugie").exception("Бот упал в веб-воркере")

    threading.Thread(target=_runner, name="plugie-bot", daemon=True).start()


def application(environ, start_response):  # noqa: ANN001, ANN201
    """WSGI-страница: отвечает 200 на пинги и держит бота запущенным."""
    _start_bot()
    body = f"Plugie {config.VERSION} is alive".encode()
    start_response("200 OK", [("Content-Type", "text/plain; charset=utf-8")])
    return [body]
