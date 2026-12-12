import aiohttp

_session: aiohttp.ClientSession | None = None


def session() -> aiohttp.ClientSession:
    global _session
    if _session is None or _session.closed:
        _session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15),
            # trust_env: на бесплатном PythonAnywhere весь интернет идёт через их прокси —
            # aiohttp должен подхватывать адрес прокси из переменных окружения
            trust_env=True,
            headers={
                "User-Agent": "PlugieBot/1.0 (Telegram music bot; lrclib compliant)",
            },
        )
    return _session


async def close() -> None:
    global _session
    if _session and not _session.closed:
        await _session.close()
    _session = None


class OfflineError(RuntimeError):
    pass


async def get_json(url: str, params: dict | None = None) -> dict | list:
    try:
        async with session().get(url, params=params) as resp:
            if resp.status != 200:
                raise OfflineError(f"HTTP {resp.status}")
            return await resp.json(content_type=None)
    except OfflineError:
        raise
    except Exception as exc:
        raise OfflineError(str(exc)) from exc
