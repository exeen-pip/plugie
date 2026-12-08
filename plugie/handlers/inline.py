from aiogram import F, Router
from aiogram.types import (
    ChosenInlineResult,
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultsButton,
    InputTextMessageContent,
)

from plugie import db
from plugie.formatting import track_card
from plugie.keyboards import track_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer, itunes, lyrics
from plugie.services.http import OfflineError

router = Router(name="inline")

MODE_PREFIXES = {
    "artist:": "artist",
    "album:": "album",
    "genre:": "genre",
    "year:": "year",
    "top:": "top",
    "text:": "lyrics",
}

SYNTAX_HINT = "Синтаксис: запрос или префикс artist: album: genre: year: top: text: — например «@plugie artist: Кино»"


def _parse_query(q: str) -> tuple[str, str]:
    low = q.lower()
    for prefix, mode in MODE_PREFIXES.items():
        if low.startswith(prefix):
            return mode, q[len(prefix):].strip()
    return "title", q.strip()


def _dedupe(tracks: list[Track], limit: int = 20) -> list[Track]:
    seen = set()
    out = []
    for t in tracks:
        if not t.title or t.key in seen:
            continue
        seen.add(t.key)
        out.append(t)
    return out[:limit]


@router.inline_query()
async def inline_search(query: InlineQuery):
    mode, term = _parse_query(query.query)
    offset = int(query.offset or 0)
    if not term:
        await query.answer(
            [],
            cache_time=5,
            is_personal=True,
            button=InlineQueryResultsButton(text="♪ Введи запрос. " + SYNTAX_HINT),
        )
        return
    try:
        tracks = await _search(mode, term)
    except OfflineError:
        await query.answer(
            [],
            cache_time=10,
            is_personal=True,
            button=InlineQueryResultsButton(text="⌁ Сеть недоступна — попробуй позже"),
        )
        return
    if not tracks:
        await query.answer([], cache_time=30, is_personal=True)
        return

    results = []
    for t in tracks[offset:offset + 20]:
        key = cch.remember_track(t)
        cached_lyrics = await db.get_lyrics(t.artist, t.title)
        text = track_card(t, lyrics=cached_lyrics, note="⬇ Кнопка «Скачать трек» — полная версия файлом.")
        results.append(
            InlineQueryResultArticle(
                id=f"tr:{key}",
                title=t.label[:90],
                description=" · ".join(x for x in (t.album, t.year, t.genre) if x)[:90],
                thumbnail_url=t.thumbnail_small() or None,
                input_message_content=InputTextMessageContent(
                    message_text=text, parse_mode="HTML"
                ),
                reply_markup=track_kb(t),
            )
        )
    next_offset = str(offset + 20) if len(tracks) > offset + 20 else ""
    await query.answer(
        results,
        cache_time=60,
        is_personal=True,
        next_offset=next_offset,
        button=InlineQueryResultsButton(text="♪ " + SYNTAX_HINT),
    )


async def _search(mode: str, term: str) -> list[Track]:
    if mode == "artist":
        return _dedupe(await itunes.search(term, attribute="artistTerm"))
    if mode == "album":
        return _dedupe(await itunes.search(term, entity="album"))
    if mode == "genre":
        return _dedupe(await itunes.search(term, attribute="genreTerm"))
    if mode == "top":
        return _dedupe(await deezer.search(term, order="RANK_DESC"))
    if mode == "lyrics":
        found = await lyrics.search_lyrics(term)
        return _dedupe(
            [Track(title=i.get("trackName") or "", artist=i.get("artistName") or "") for i in found]
        )
    return _dedupe(await itunes.search(term) + await deezer.search(term))


@router.chosen_inline_result(F.result_id.startswith("tr:"))
async def inline_chosen(chosen: ChosenInlineResult):
    key = chosen.result_id.split(":", 1)[1]
    track = cch.get_track(key)
    if not track:
        return
    await db.add_history(chosen.from_user.id, key, track.to_dict())
