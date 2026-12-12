from plugie import config
from plugie.services.http import OfflineError, get_json

API = "https://lrclib.net/api"


async def search_lyrics(q: str, limit: int = 15) -> list[dict]:
    data = await get_json(f"{API}/search", {"q": q})
    return data[:limit] if isinstance(data, list) else []


async def fetch_lyrics(artist: str, title: str, db_lookup=None, db_save=None) -> str | None:
    if db_lookup:
        cached = await db_lookup(artist, title)
        if cached:
            return cached
    text = None
    try:
        data = await get_json(
            f"{API}/get",
            {"artist_name": artist, "track_name": title},
        )
        text = data.get("plainLyrics")
    except OfflineError:
        pass
    if not text:
        try:
            results = await get_json(f"{API}/search", {"track_name": title, "artist_name": artist})
            for item in results or []:
                if not artist or artist.lower() in (item.get("artistName") or "").lower():
                    text = item.get("plainLyrics")
                    break
            text = text or (results[0].get("plainLyrics") if results else None)
        except OfflineError:
            pass
    if not text:
        try:
            results = await get_json(f"{API}/search", {"q": f"{artist} {title}".strip()})
            text = results[0].get("plainLyrics") if results else None
        except OfflineError:
            pass
    if text and db_save:
        await db_save(artist, title, text)
    if text and len(text) > config.MAX_LYRICS_LEN + 1200:
        text = text[: config.MAX_LYRICS_LEN + 1200]
    return text
