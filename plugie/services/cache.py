import hashlib
import re
import time
from collections import OrderedDict
from pathlib import Path

from plugie import config


class TTLCache:
    def __init__(self, ttl: int = 900, maxsize: int = 512):
        self.ttl = ttl
        self.maxsize = maxsize
        self._data: OrderedDict[str, tuple[float, object]] = OrderedDict()

    def get(self, key: str):
        item = self._data.get(key)
        if not item:
            return None
        ts, value = item
        if time.time() - ts > self.ttl:
            self._data.pop(key, None)
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: str, value) -> None:
        self._data[key] = (time.time(), value)
        self._data.move_to_end(key)
        while len(self._data) > self.maxsize:
            self._data.popitem(last=False)


search_cache = TTLCache(ttl=900, maxsize=256)
track_store: OrderedDict[str, dict] = OrderedDict()
last_results: dict[int, tuple[str, list[str], int, str]] = {}
last_track: dict[int, tuple[str, dict]] = {}
message_track: dict[tuple[int, int], str] = {}
LAST_LIMIT = 2000


def remember_track(track) -> str:
    # Принимаем и Track, и словарик (из БД) — раньше словарик ронял обработчики
    if isinstance(track, dict):
        from plugie.models import Track

        track = Track.from_dict(track)
    key = track.key
    track_store[key] = track.to_dict()
    track_store.move_to_end(key)
    while len(track_store) > LAST_LIMIT:
        track_store.popitem(last=False)
    return key


def get_track(key: str):
    data = track_store.get(key)
    if data is None:
        return None
    track_store.move_to_end(key)
    from plugie.models import Track

    return Track.from_dict(data)


def query_hash(query: str) -> str:
    return hashlib.sha1(query.lower().encode()).hexdigest()[:10]


def safe_name(value: str) -> str:
    return re.sub(r"[^\w\-]+", "_", value, flags=re.UNICODE)[:60].strip("_") or "track"


def cached_audio(key: str) -> Path | None:
    for ext in ("mp3", "m4a", "opus", "ogg", "webm"):
        path = config.AUDIO_DIR / f"{key}.{ext}"
        if path.exists() and path.stat().st_size > 10_000:
            return path
    return None


def cover_file(url: str) -> Path | None:
    if not url:
        return None
    name = hashlib.sha1(url.encode()).hexdigest()[:16]
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        path = config.COVER_DIR / f"{name}{ext}"
        if path.exists():
            return path
    return None


async def fetch_cover(session, url: str) -> Path | None:
    existing = cover_file(url)
    if existing:
        return existing
    if not url:
        return None
    name = hashlib.sha1(url.encode()).hexdigest()[:16]
    path = config.COVER_DIR / f"{name}.jpg"
    try:
        async with session.get(url) as resp:
            if resp.status != 200:
                return None
            data = await resp.read()
            if len(data) < 1000:
                return None
            path.write_bytes(data)
            return path
    except Exception:
        return None


async def cleanup_audio_cache() -> int:
    removed = 0
    deadline = time.time() - config.AUDIO_TTL_HOURS * 3600
    for path in config.AUDIO_DIR.glob("*"):
        try:
            if path.stat().st_mtime < deadline:
                path.unlink(missing_ok=True)
                removed += 1
        except OSError:
            pass
    return removed
