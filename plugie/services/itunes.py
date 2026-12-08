from plugie.models import Track
from plugie.services.http import get_json
from plugie.services.cache import search_cache

SEARCH_URL = "https://itunes.apple.com/search"
LOOKUP_URL = "https://itunes.apple.com/lookup"


def _mk(res: dict) -> Track:
    artwork = (res.get("artworkUrl100") or "").replace("100x100", "600x600")
    return Track(
        title=res.get("trackName") or res.get("collectionName") or "",
        artist=res.get("artistName") or "",
        album=res.get("collectionName") or "",
        genre=res.get("primaryGenreName") or "",
        year=(res.get("releaseDate") or "")[:4],
        artwork=artwork,
        preview=res.get("previewUrl") or "",
        duration=(res.get("trackTimeMillis") or 0) // 1000,
        source_id=str(res.get("trackId") or ""),
        collection_id=str(res.get("collectionId") or ""),
        source="itunes",
    )


async def search(
    term: str,
    entity: str = "song",
    limit: int = 25,
    attribute: str | None = None,
    country: str = "US",
) -> list[Track]:
    ck = f"it:{entity}:{attribute}:{country}:{term.lower()}:{limit}"
    cached = search_cache.get(ck)
    if cached is not None:
        return cached
    params: dict = {"term": term, "entity": entity, "limit": limit, "country": country}
    if attribute:
        params["attribute"] = attribute
    data = await get_json(SEARCH_URL, params)
    tracks = [_mk(r) for r in data.get("results", []) if r.get("wrapperType") in ("track", "collection")]
    search_cache.set(ck, tracks)
    return tracks


async def lookup_album(collection_id: str) -> list[Track]:
    ck = f"italb:{collection_id}"
    cached = search_cache.get(ck)
    if cached is not None:
        return cached
    data = await get_json(LOOKUP_URL, {"id": collection_id, "entity": "song", "limit": 100})
    tracks = [
        _mk(r)
        for r in data.get("results", [])
        if r.get("wrapperType") == "track"
    ]
    tracks.sort(key=lambda t: t.title)
    search_cache.set(ck, tracks)
    return tracks
