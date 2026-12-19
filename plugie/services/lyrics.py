import asyncio
import re

from plugie import config
from plugie.services.http import OfflineError, get_json

API = "https://lrclib.net/api"

# Неразрывные пробелы и прочий мусор из веб-страниц (Spotify отдаёт \xa0 между артистами)
_WS = re.compile(r"[\u00a0\u2007\u202f\s]+")

# «(feat. X)», «(with Y)» в названии
_FEAT_TITLE = re.compile(r"\s*\((?:feat|ft|with)\.?\s+[^)]*\)", re.I)
# «[From "Фильм"]», «[Official Video]» и прочие квадратные скобки
_BRACKETS = re.compile(r"\s*\[[^\]]*\]")
# Хвосты вида «- Remastered 2011», «- Radio Edit», «- Live», «- From "..."»
_SUFFIX = re.compile(
    r"\s+-\s+(?:remaster(?:ed)?\S*|radio edit|extended (?:mix|version)?|deluxe[^-]*|bonus track|"
    r"acoustic (?:version)?|live|from\s+\"[^\"]+\")\s*$",
    re.I,
)
# «Шумные» скобки целиком: «(Remastered 2015)», «(Live)», «(Radio Edit)», «(Bonus Track)»...
_PAREN_NOISE = re.compile(
    r"\s*\([^)]*(?:remaster|live|edit|version|mono|stereo|bonus|deluxe|acoustic|"
    r"instrumental|sped up|slowed)[^)]*\)",
    re.I,
)
# Разделители списка артистов: «A, B», «A & B», «A feat. B», «A vs B»...
_ART_SPLIT = re.compile(
    r"\s*(?:,|/|&|\+|\bfeat\.?\b|\bft\.?\b|\bfeaturing\b|\bvs\.?\b|\bwith\b)\s*", re.I
)


def _clean(s: str) -> str:
    s = _WS.sub(" ", (s or "")).strip()
    return re.sub(r"\s{2,}", " ", s).strip(" -–—")


def title_variants(title: str) -> list[str]:
    """«Song (feat. X) [From "Y"] - Remastered» → чистые кандидаты, самые точные первыми."""
    t = _clean(title)
    out = [t] if t else []
    t1 = re.sub(r"\s{2,}", " ", _SUFFIX.sub("", _BRACKETS.sub("", _PAREN_NOISE.sub("", _FEAT_TITLE.sub("", t))))).strip(" -–—")
    if t1 and t1.lower() not in {x.lower() for x in out}:
        out.append(t1)
    # Заголовки из YouTube часто вида «Артист - Название» — берём хвост как название
    if " - " in t1:
        right = t1.split(" - ", 1)[1].strip()
        if right and right.lower() not in {x.lower() for x in out}:
            out.append(right)
    return [x for x in out if x]


def artist_variants(artist: str) -> list[str]:
    """«Don Toliver, Tame Impala, FKA twigs» → весь список + основной артист."""
    a = _clean(artist)
    out = [a] if a else []
    parts = [p.strip(" -–—") for p in _ART_SPLIT.split(a) if p and p.strip(" -–—")]
    if parts and parts[0].lower() != a.lower():
        out.append(parts[0])
    return [x for x in out if x]


def _pairs(artist: str, title: str) -> list[tuple[str, str]]:
    """Уникальные комбинации (артист, название), до 4 штук."""
    pairs: list[tuple[str, str]] = []
    for t in title_variants(title)[:2]:
        for a in artist_variants(artist)[:2]:
            if (a, t) not in pairs:
                pairs.append((a, t))
    return pairs[:4]


def _pick(results: list | None, artist: str) -> str | None:
    """Из выдачи LRCLIB выбираем самый правдоподобный текст."""
    items = [i for i in (results or []) if i.get("plainLyrics")]
    if not items:
        return None
    al = (artist or "").lower()
    if al:
        # сначала треки, где артист совпадает (полностью или это первый из списка)
        for item in items:
            name = (item.get("artistName") or "").lower()
            if name == al or name.startswith(al) or al.startswith(name):
                return item["plainLyrics"]
    return items[0]["plainLyrics"]


async def search_lyrics(q: str, limit: int = 15) -> list[dict]:
    data = await get_json(f"{API}/search", {"q": q})
    return data[:limit] if isinstance(data, list) else []


# Пустые припевы и междометия, которые ломают поиск («ла-ла-ла», «yeah yeah»...)
_FILLER_COMPACT = re.compile(
    r"(?:la+|ye+[ah]+|oh+|ooh+|ah+|uh+|mm+|na+|hey+|wo+|yo+)+", re.I
)
# Служебные метки секций [Припев], [Official Video] и пунктуация не нужны в запросе
_SECTION_TAG = re.compile(r"\[[^\]]*\]")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def _norm_line(line: str) -> str:
    line = _SECTION_TAG.sub(" ", line)
    line = _PUNCT.sub(" ", line)
    return _WS.sub(" ", line).strip().lower()


def query_variants(text: str) -> list[str]:
    """Нарезка фрагмента текста на варианты запроса: 2–3 самые «отличительные»
    строки по отдельности, затем их комбинации. Мусорные строки («ла-ла-ла»,
    «yeah yeah», служебные метки, повторы) отсеиваются."""
    lines: list[str] = []
    seen: set[str] = set()
    for raw in (text or "").splitlines():
        line = _norm_line(raw)
        if not line or len(line) < 4 or len(line) > 120:
            continue
        if _FILLER_COMPACT.fullmatch(line.replace(" ", "")):
            continue
        if line in seen:
            continue
        seen.add(line)
        lines.append(line)
    # Отличительнее строки с бо́льшим числом слов — обычно это припев или
    # специфичная фраза, а не короткая общая строка
    lines.sort(key=lambda s: (-len(s.split()), s))
    picked = lines[:3]
    variants = list(picked)
    if len(picked) > 1:
        for combo in (" ".join(picked[:2]), " ".join(picked)):
            if combo not in variants:
                variants.append(combo)
    return variants


async def search_by_text(fragment: str, limit: int = 15) -> list[dict]:
    """Поиск песен по фрагменту текста. Каждый вариант запроса пробуется
    параллельно; треки, найденные сразу несколькими строками фрагмента,
    поднимаются выше в выдаче."""
    variants = query_variants(fragment)
    if not variants:
        variants = [fragment.strip()] if fragment.strip() else []
    if not variants:
        return []
    responses = await asyncio.gather(
        *(get_json(f"{API}/search", {"q": v}) for v in variants),
        return_exceptions=True,
    )
    scored: dict[str, list] = {}
    for data in responses:
        if not isinstance(data, list):
            continue
        for item in data:
            name = item.get("trackName")
            if not name:
                continue
            key = f"{item.get('artistName') or ''}|{name}".lower()
            entry = scored.setdefault(key, [0, item])
            entry[0] += 1
    ranked = sorted(scored.values(), key=lambda e: -e[0])
    return [entry[1] for entry in ranked[:limit]]


async def fetch_lyrics(artist: str, title: str, db_lookup=None, db_save=None) -> str | None:
    artist, title = _clean(artist), _clean(title)
    if db_lookup:
        cached = await db_lookup(artist, title)
        if cached:
            return cached

    pairs = _pairs(artist, title)
    text = None

    # 1) Точное совпадение через /get — самое надёжное
    for a, t in pairs[:2]:
        try:
            data = await get_json(f"{API}/get", {"artist_name": a, "track_name": t})
            text = (data or {}).get("plainLyrics")
        except OfflineError:
            continue
        if text:
            break

    # 2) Поиск «название + артист» по каждому варианту — очистка feat/скобок спасает
    #    треки из Spotify-плейлистов и малоизвестные ремастеры
    if not text:
        for a, t in pairs:
            try:
                results = await get_json(f"{API}/search", {"track_name": t, "artist_name": a})
            except OfflineError:
                continue
            text = _pick(results, a)
            if text:
                break

    # 3) Свободный поиск «артист название»
    if not text:
        for a, t in pairs[:2]:
            try:
                results = await get_json(f"{API}/search", {"q": f"{a} {t}".strip()})
            except OfflineError:
                continue
            text = _pick(results, a)
            if text:
                break

    # 4) Последний шанс — только по названию (спасает малоизвестные треки с кривыми артистами)
    if not text and title:
        try:
            results = await get_json(f"{API}/search", {"q": title})
        except OfflineError:
            results = []
        text = _pick(results, "")

    if text and db_save:
        await db_save(artist, title, text)
    if text and len(text) > config.MAX_LYRICS_LEN + 1200:
        text = text[: config.MAX_LYRICS_LEN + 1200]
    return text
