import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    ChosenInlineResult,
    FSInputFile,
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultCachedAudio,
    InputMediaAudio,
    InputTextMessageContent,
    Message,
)

from plugie import db
from plugie.i18n import t
from plugie.formatting import esc, fmt_duration, track_card
from plugie.keyboards import package_kb as track_kb, song_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer, downloader, itunes, lyrics
from plugie.services.cache import cached_audio
from plugie.services.http import OfflineError

router = Router(name="inline")
logger = logging.getLogger("plugie.inline")

# Прогрев: задачи фоновой загрузки треков, начатые ещё до тапа пользователя
_warming: dict[str, asyncio.Task] = {}


def _start_warm(track: Track) -> None:
    """Качаем трек в фоне ЗАРАНЕЕ (пока пользователь смотрит на результаты) —
    тогда выбор карточки превращается в песню почти мгновенно. Так делают все
    «аурные» боты: inline-карточка заменяется аудио через editMessageMedia,
    а скорость даёт именно предзагрузка."""
    key = track.key
    if key in _warming:
        return

    async def _run() -> None:
        try:
            await downloader.download(track)
            # Текст подтянем туда же — подпись будет готова к моменту выбора
            from plugie.handlers.track import get_lyrics_cached

            await get_lyrics_cached(track)
        except Exception:
            pass
        finally:
            _warming.pop(key, None)

    _warming[key] = asyncio.create_task(_run())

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
    for item in tracks:
        if not item.title or item.key in seen:
            continue
        seen.add(item.key)
        out.append(item)
    return out[:limit]


@router.inline_query()
async def inline_search(query: InlineQuery):
    lang = await db.user_lang(query.from_user.id)
    mode, term = _parse_query(query.query)
    offset = int(query.offset or 0)
    if not term:
        await query.answer([], cache_time=5, is_personal=True)
        return
    try:
        tracks = await _search(mode, term)
    except OfflineError:
        await query.answer([], cache_time=10, is_personal=True)
        return
    if not tracks:
        await query.answer([], cache_time=30, is_personal=True)
        return

    results = []
    uncached: list[Track] = []

    for trk in tracks[offset:offset + 30]:
        key = cch.remember_track(trk)
        # Если трек уже скачивали — отправляем сам аудиофайл, а не карточку
        cached_file_id = await db.get_audio_file(trk.key)
        if cached_file_id:
            caption = f"<b>{trk.title[:80]}</b> — {trk.artist[:80]}"
            # Если текст уже в кэше — отправляем его прямо с аудио (≤1024 символов)
            lyr = await db.get_lyrics(trk.artist, trk.title)
            if lyr and len(caption) + len(lyr) + 60 <= 1024:
                cut = lyr if len(lyr) <= 900 else lyr[:900] + " …"
                caption += f"\n<blockquote expandable>{esc(cut)}</blockquote>"
            results.append(
                InlineQueryResultCachedAudio(
                    id=f"tr:{key}",
                    audio_file_id=cached_file_id,
                    caption=caption,
                    parse_mode="HTML",
                )
            )
            continue
        uncached.append(trk)
        cached_lyrics = await db.get_lyrics(trk.artist, trk.title)
        text = track_card(trk, lyrics=cached_lyrics, note=t(lang, "inline_note"))
        results.append(
            InlineQueryResultArticle(
                id=f"tr:{key}",
                title=trk.label[:90],
                description=fmt_duration(trk.duration),
                thumbnail_url=trk.thumbnail_small() or None,
                input_message_content=InputTextMessageContent(
                    message_text=text, parse_mode="HTML"
                ),
                reply_markup=track_kb(trk),
            )
        )
    next_offset = str(offset + 30) if len(tracks) > offset + 30 else ""
    await query.answer(
        results,
        cache_time=20,
        is_personal=True,
        next_offset=next_offset,
    )
    # Пока пользователь выбирает — топ-3 уже качаются в фоне (секрет «мгновенного» инлайна)
    for trk in uncached[:3]:
        _start_warm(trk)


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
        found = await lyrics.search_by_text(term)
        return _dedupe(
            [Track(title=i.get("trackName") or "", artist=i.get("artistName") or "") for i in found]
        )
    it, dz = await asyncio.gather(itunes.search(term), deezer.search(term))
    return _dedupe(it + dz)


@router.chosen_inline_result(F.result_id.startswith("tr:"))
async def inline_chosen(chosen: ChosenInlineResult, bot: Bot):
    key = chosen.result_id.split(":", 1)[1]
    track = cch.get_track(key)
    if not track:
        logger.warning("inline_chosen: трек %s не найден в кэше", key)
        return
    await db.add_history(chosen.from_user.id, key, track.to_dict())
    logger.info("inline_chosen: трек %s, file_id в базе: %s", key, bool(await db.get_audio_file(key)))

    # Уже есть файл на серверах Telegram — инлайн сам отправил настоящее аудио.
    if await db.get_audio_file(key):
        return
    # Иначе Telegram не даёт отправить файл напрямую из инлайна — но мы можем
    # заменить карточку (текст) на настоящее аудио через editMessageMedia.
    imid = chosen.inline_message_id
    if not imid:
        return
    await deliver_inline_track(bot, track, imid)


async def _edit_inline_text(bot: Bot, imid: str, text: str) -> None:
    try:
        await bot.edit_message_text(text, inline_message_id=imid, parse_mode="HTML")
    except Exception as exc:
        logger.warning("inline edit_message_text failed: %s", exc)


async def deliver_inline_track(bot: Bot, track: Track, imid: str) -> None:
    """Превращает инлайн-карточку в песню прямо в сообщении чата.

    Инлайн-сообщение не привязано к чату (нет chat_id), поэтому единственный
    способ вставить аудио — editMessageMedia по inline_message_id. Используется
    и при выборе результата (chosen_inline_result), и при тапе по кнопке
    «⬇ Скачать» на самой карточке.
    """
    key = track.key
    # Файл мог догрузиться в фоне (прогрев) — тогда превращаем карточку сразу, без «⏳»
    path = cached_audio(key)
    if path is None:
        await _edit_inline_text(bot, imid, f"⏳ <b>{esc(track.title)}</b> — скачиваю…")
        warm = _warming.pop(key, None)
        try:
            if warm is not None:
                path = await warm
            if path is None:
                path = await downloader.download(track)
        except Exception as exc:
            logger.warning("inline download failed for %s: %s", key, exc)
            await _edit_inline_text(
                bot, imid, f"⚠ Не удалось скачать <b>{esc(track.title)}</b>: {esc(str(exc))}"
            )
            return
    caption = f"<b>{esc(track.title)}</b> — {esc(track.artist)}"
    lyr = None
    try:
        lyr = await asyncio.wait_for(asyncio.shield(_inline_lyrics(track)), timeout=5)
    except Exception:
        lyr = None
    if lyr and len(caption) + len(lyr) + 60 <= 1024:
        cut = lyr if len(lyr) <= 900 else lyr[:900] + " …"
        caption += f"\n<blockquote expandable>{esc(cut)}</blockquote>"
    try:
        sent = await bot.edit_message_media(
            inline_message_id=imid,
            media=InputMediaAudio(
                media=FSInputFile(path),
                title=track.title[:60] or "Plugie",
                performer=track.artist[:60] or "Plugie",
                caption=caption,
                parse_mode="HTML",
            ),
            reply_markup=song_kb(key),
        )
    except TelegramAPIError as exc:
        # Telegram отклонил редактирование — честно пишем пользователю
        logger.warning("inline editMessageMedia rejected for %s: %s", key, exc)
        await _edit_inline_text(
            bot, imid, f"✓ <b>{esc(track.title)}</b> скачана — открой бота, чтобы получить файл."
        )
        return
    except Exception:
        # Ошибка разбора ответа aiogram: Telegram мог уже применить правку,
        # поэтому сообщение не трогаем — иначе затёрли бы готовую песню
        logger.exception("inline editMessageMedia unexpected error for %s", key)
        return
    logger.info("inline audio inserted into message for %s", key)
    # Для инлайн-сообщений Telegram возвращает True, а не Message — file_id
    # так не получить, зато файл уже закэширован на диске (cached_audio)
    if isinstance(sent, Message) and sent.audio and sent.audio.file_id:
        try:
            await db.save_audio_file(key, sent.audio.file_id)
        except Exception:
            pass


async def _inline_lyrics(track: Track) -> str | None:
    from plugie.handlers.track import get_lyrics_cached

    try:
        return await get_lyrics_cached(track)
    except Exception:
        return None
