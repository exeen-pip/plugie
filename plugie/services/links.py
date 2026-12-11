import json
import re

from plugie.models import Track
from plugie.services.http import session


def detect_service(url: str) -> str:
    low = url.lower()
    if "spotify.com" in low:
        return "spotify"
    if "music.apple.com" in low:
        return "apple"
    if "music.yandex." in low:
        return "yandex"
    return "generic"


def _scripts(html_text: str) -> list[str]:
    return re.findall(r"<script[^>]*>(.*?)</script>", html_text, re.S)


def _json_candidates(scripts: list[str]):
    for raw in scripts:
        raw = raw.strip()
        if raw.startswith("{") and len(raw) > 200:
            try:
                yield json.loads(raw)
            except Exception:
                continue


def _walk(node):
    if isinstance(node, dict):
        title = node.get("title") or node.get("trackName")
        if isinstance(title, str) and 1 < len(title) < 140:
            artist = None
            artists = node.get("artists")
            if isinstance(artists, list) and artists and isinstance(artists[0], dict):
                artist = artists[0].get("name") or artists[0].get("title")
            elif isinstance(artists, str):
                artist = artists
            artist = artist or node.get("artistName") or node.get("subtitle")
            if isinstance(artist, str) and artist and len(artist) < 120:
                yield title.strip(), artist.strip()
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


async def _extract_from_page(url: str) -> list[Track]:
    try:
        async with session().get(url) as resp:
            if resp.status != 200:
                return []
            text = await resp.text(errors="ignore")
    except Exception:
        return []
    pairs: list[tuple[str, str]] = []
    for data in _json_candidates(_scripts(text)):
        pairs.extend(_walk(data))
    seen: set[str] = set()
    out: list[Track] = []
    for title, artist in pairs:
        key = f"{artist.lower()}|{title.lower()}"
        if key in seen or title.lower() in ("untitled",):
            continue
        if artist.lower().strip() == "spotify":
            continue
        seen.add(key)
        out.append(Track(title=title, artist=artist, source="meta"))
        if len(out) >= 100:
            break
    return out


async def extract_tracks(url: str) -> tuple[list[Track], str]:
    """Для сервисов без прямого аудио (Spotify/Apple/Яндекс) вытаскиваем
    список треков из публичной страницы — затем каждый трек качается
    через yt-dlp поиск. Возвращает (треки, название сервиса)."""
    service = detect_service(url)
    if service == "generic":
        return [], "generic"

    fetch_url = url
    if service == "spotify":
        fetch_url = re.sub(r"open\.spotify\.com/(?:intl-[a-z]{2}/)?(playlist|album|track)",
                           r"open.spotify.com/embed/\1", url)
    try:
        tracks = await _extract_from_page(fetch_url)
    except Exception:
        tracks = []
    return tracks, service
