from plugie.models import Track
from plugie.services.http import get_json
from plugie.services.cache import search_cache

SEARCH_URL = "https://api.deezer.com/search"
CHART_URL = "https://api.deezer.com/chart"


def _mk(t: dict) -> Track:
    album = t.get("album") or {}
    artist = t.get("artist") or {}
    return Track(
        title=t.get("title_short") or t.get("title") or "",
        artist=artist.get("name") or "",
        album=album.get("title") or "",
        artwork=album.get("cover_xl") or album.get("cover_big") or "",
        preview=t.get("preview") or "",
        duration=t.get("duration") or 0,
        rank=int(t.get("rank") or 0),
        source_id=str(t.get("id") or ""),
        collection_id=str((album.get("id")) or ""),
        source="deezer",
    )


async def search(q: str, limit: int = 25, order: str | None = None) -> list[Track]:
    ck = f"dz:{order}:{q.lower()}:{limit}"
    cached = search_cache.get(ck)
    if cached is not None:
        return cached
    params: dict = {"q": q, "limit": limit}
    if order:
        params["order"] = order
    data = await get_json(SEARCH_URL, params)
    tracks = [_mk(t) for t in data.get("data", [])]
    search_cache.set(ck, tracks)
    return tracks


async def top(limit: int = 25, genre_id: int = 0) -> list[Track]:
    ck = f"dzchart:{genre_id}:{limit}"
    cached = search_cache.get(ck)
    if cached is not None:
        return cached
    url = f"{CHART_URL}/{genre_id}/tracks" if genre_id else f"{CHART_URL}/0/tracks"
    data = await get_json(url, {"limit": limit})
    tracks = [_mk(t) for t in data.get("data", [])]
    tracks.sort(key=lambda t: t.rank, reverse=True)
    search_cache.set(ck, tracks)
    return tracks
