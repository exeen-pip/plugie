import asyncio
import re

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from plugie import config, db
from plugie.formatting import esc, track_list_line
from plugie.i18n import t
from plugie.keyboards import back_to_menu_kb, results_kb
from plugie.models import Track
from plugie.services import cache as cch
from plugie.services import deezer, itunes, lyrics
from plugie.services.http import OfflineError

router = Router(name="search")


class SearchStates(StatesGroup):
    waiting = State()


MODES = {
    "title": ("♪ По названию", "Напиши название песни — покажу список вариантов."),
    "artist": ("🎤 По автору", "Напиши имя исполнителя."),
    "album": ("💿 По альбому", "Напиши название альбома."),
    "genre": ("◈ По жанру", "Напиши жанр: rock, rap, jazz, поп, рок…"),
    "year": ("⌛ По дате", "Напиши год или диапазон: <code>2019</code> или <code>2015-2020</code>. "
                        "Можно добавить ключевое слово: <code>2019 рок</code>."),
    "top": ("▲ По популярности", "Напиши запрос — отсортирую по популярности."),
    "instrument": ("♪— По инструменту", "Напиши инструмент: гитара, пианино, скрипка, барабаны…"),
    "link": ("🔗 По ссылке", "Пришли ссылку с YouTube, SoundCloud, VK, Bandcamp и других сервисов — "
                             "скачаю аудио. Ссылки Spotify не содержат аудио, их треки ищи по названию."),
}

INSTRUMENT_HINTS = {
    "гитара": "guitar", "guitar": "guitar",
    "пианино": "piano", "фортепиано": "piano", "piano": "piano",
    "скрипка": "violin", "violin": "violin",
    "барабаны": "drums", "drums": "drums",
    "саксофон": "saxophone", "saxophone": "saxophone",
    "флейта": "flute", "flute": "flute",
    "виолончель": "cello", "cello": "cello",
    "синтезатор": "synthesizer", "synth": "synthesizer",
}


@router.callback_query(F.data.startswith("sm:"))
async def choose_mode(call: CallbackQuery, state: FSMContext):
    mode = call.data.split(":", 1)[1]
    if mode not in MODES:
        await call.answer()
        return
    lang = await db.user_lang(call.from_user.id)
    await state.set_state(SearchStates.waiting)
    await state.update_data(mode=mode)
    text = f"<b>{t(lang, f'mode_{mode}')}</b>\n\n{t(lang, f'prompt_{mode}')}"
    if call.message and getattr(call.message, "message_id", 0):
        await call.message.edit_text(text, reply_markup=back_to_menu_kb())
    else:
        await call.message.answer(text, reply_markup=back_to_menu_kb())
    await call.answer()


@router.message(SearchStates.waiting, F.text)
async def search_by_state(message: Message, state: FSMContext):
    data = await state.get_data()
    mode = data.get("mode", "title")
    await state.clear()
    await run_mode(message, mode, message.text.strip())


URL_RE = re.compile(r"https?://\S+|www\.\S+")

INTENT_BUTTONS = {
    "рандом": ("🎲", "misc:random"),
    "случайн": ("🎲", "misc:random"),
    "чарт": ("▲", "misc:charts"),
    "топ": ("▲", "misc:charts"),
    "избран": ("♥", "lib:fav:0"),
    "истори": ("🕘", "lib:hist:0"),
    "плейлист": ("▤", "pl:list:0"),
}


async def add_last_to_playlist(message: Message, name: str) -> None:
    """Добавляет последний скачанный трек в плейлист (создаёт при необходимости)."""
    lang = await db.user_lang(message.from_user.id)
    data = cch.last_track.get(message.chat.id)
    if not data:
        await message.answer(t(lang, "need_track_first"))
        return
    key, track_dict = data
    name = (name or "").strip()[:40]
    if not name:
        # Нет имени — покажем плейлисты кнопками: тап добавит ПОСЛЕДНИЙ трек
        from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

        names = await db.playlist_list(message.from_user.id)
        rows = [
            [InlineKeyboardButton(text=f"➕ {n[:28]}", callback_data=f"pl:add:{n[:24]}:{key}:0:0")]
            for n in names
        ]
        kb = InlineKeyboardMarkup(inline_keyboard=rows) if rows else None
        await message.answer(t(lang, "pl_pick_name"), reply_markup=kb)
        return
    created = await db.playlist_create(message.from_user.id, name)
    await db.playlist_add_track(message.from_user.id, name, key, track_dict)
    if created:
        await message.answer(t(lang, "pl_created_added", name=esc(name)))
    else:
        await message.answer(t(lang, "pl_added", name=esc(name)))


async def add_last_to_favorites(message: Message) -> None:
    lang = await db.user_lang(message.from_user.id)
    data = cch.last_track.get(message.chat.id)
    if not data:
        await message.answer(t(lang, "need_track_first"))
        return
    key, track_dict = data
    await db.add_favorite(message.from_user.id, key, track_dict)
    await message.answer(t(lang, "fav_added"))


_bot_username: str | None = None


async def _mention_is_bot(message: Message, bot: Bot) -> tuple[bool, str]:
    """Проверяем, начинается ли текст с упоминания нашего бота (@plugie ...).
    Username кэшируем — лишний запрос к Telegram на каждое сообщение не нужен."""
    global _bot_username
    text = (message.text or "").strip()
    if not text.startswith("@"):
        return False, ""
    if _bot_username is None:
        me = await bot.get_me()
        _bot_username = (me.username or "").lower()
    mention, _, rest = text.partition(" ")
    if mention.lstrip("@").lower() == _bot_username:
        return True, rest.strip()
    return False, ""


async def mention_search(message: Message, bot: Bot, query: str) -> None:
    """@plugie запрос в чате: ищем и отправляем песню СЮДА, в этот чат.

    Inline-режим Telegram не даёт боту chat_id инлайн-сообщения, поэтому
    перехватываем само текстовое сообщение с упоминанием — в нём chat_id
    известен, и песня уходит в чат собеседнику, а не в личку."""
    lang = await db.user_lang(message.from_user.id)
    is_group = message.chat.type in ("group", "supergroup")
    if is_group:
        # Удаляем запрос участника до поиска: в чате остаются только
        # песня и её текст, отправленные ботом с одним голосованием
        try:
            await bot.delete_message(message.chat.id, message.message_id)
        except Exception:
            pass
    if not query:
        await message.answer(t(lang, "mention_hint"))
        return
    try:
        it, dz = await asyncio.gather(itunes.search(query), deezer.search(query))
    except Exception:
        it, dz = [], []
    tracks = _dedupe(it + dz)
    if not tracks:
        await message.answer(t(lang, "not_found"))
        return
    track = tracks[0]
    status = await message.answer(t(lang, "preparing", label=f"<b>{esc(track.label)}</b>"))
    from plugie.handlers.track import deliver_track

    await deliver_track(
        bot, message.chat.id, message.from_user.id, track, status,
        group_moderate=is_group,
    )


@router.message(F.text & ~F.text.startswith("/"))
async def search_fallback(message: Message, bot: Bot):
    is_mention, query = await _mention_is_bot(message, bot)
    if is_mention:
        await mention_search(message, bot, query)
        return
    if message.chat.type in ("group", "supergroup"):
        from plugie.handlers import group as group_handlers

        if await group_handlers.handle_group_text(message, bot):
            return
    text = message.text.strip()
    match = URL_RE.search(text)
    if match:
        lang = await db.user_lang(message.from_user.id)
        await handle_link(await message.answer(t(lang, "link_looking")), match.group(0))
        return
    low = text.lower()
    # «в плейлист …» / «в избранное» — добавить последний скачанный трек
    if "в плейлист" in low or low.startswith("плейлист:"):
        name = text.split("в плейлист", 1)[-1] if "в плейлист" in low else text.split(":", 1)[1]
        await add_last_to_playlist(message, name.strip(" :«»"))
        return
    if "в избранное" in low or low.startswith("избранное:"):
        await add_last_to_favorites(message)
        return
    for keyword, (icon, callback) in INTENT_BUTTONS.items():
        if keyword in low and len(low) <= 30:
            from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

            lang = await db.user_lang(message.from_user.id)
            kb = InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text=t(lang, "open_btn"), callback_data=callback)]]
            )
            await message.answer(t(lang, "intent_open", kw=esc(keyword)), reply_markup=kb)
            return
    await run_mode(message, "title", text)


def _dedupe(tracks: list[Track], limit: int = 25) -> list[Track]:
    seen: set[str] = set()
    out: list[Track] = []
    for item in tracks:
        if not item.title or item.key in seen:
            continue
        seen.add(item.key)
        out.append(item)
    return out[:limit]


def _relevance(title: str, artist: str, q: str) -> int:
    """0 — точное совпадение названия, 4 — совпадения нет вовсе."""
    tl, ql = (title or "").lower(), q.lower()
    if tl == ql:
        return 0
    if ql and tl.startswith(ql):
        return 1
    if ql and ql in tl:
        return 2
    if ql and ql in f"{artist} {title}".lower():
        return 3
    return 4


def _parse_years(q: str) -> tuple[list[str], str]:
    years = re.findall(r"(?:19|20)\d{2}", q)
    words = re.sub(r"(?:19|20)\d{2}", " ", q)
    keyword = re.sub(r"[^\w\sа-яёА-ЯЁ-]", " ", words).strip()
    return years, keyword


async def run_mode(message: Message, mode: str, q: str) -> None:
    lang = await db.user_lang(message.from_user.id)
    status = await message.answer("⌁ …")
    try:
        if mode == "link":
            await handle_link(status, q)
            return
        tracks, note = await collect(mode, q)
    except OfflineError:
        await status.edit_text(
            "⌁ <b>Нет доступа к сети.</b>\n\n"
            "Поиск работает онлайн, но у Plugie всё ещё есть:\n"
            "◆ ♥ Избранное и 🕘 История — из памяти бота\n"
            "◆ Тексты песен, ранее открывавшиеся, — в кэше\n"
            "◆ Скачанные треки — мгновенно, без ожидания\n\n"
            "Попробуй снова, когда интернет вернётся.",
            reply_markup=back_to_menu_kb(),
        )
        return
    except RuntimeError as exc:
        await status.edit_text(f"⚠ {exc}", reply_markup=back_to_menu_kb())
        return

    if not tracks:
        await status.edit_text(t(lang, "not_found"), reply_markup=back_to_menu_kb())
        return
    await render_results(status, mode, q, tracks, note=note)


async def collect(mode: str, q: str) -> tuple[list[Track], str]:
    note = ""
    if mode == "title":
        async def _scored(lst: list[Track], weight: int = 8000) -> dict[str, tuple[int, Track]]:
            # rank есть у Deezer; для источников без рейтинга (iTunes, LRCLIB, YouTube)
            # синтезируем его из позиции — чем выше в выдаче источника, тем популярнее.
            # Вес ниже реальных рангов Deezer у хитов, но iTunes-топ ещё конкурентоспособен
            out: dict[str, tuple[int, Track]] = {}
            for i, tr in enumerate(lst):
                if not tr.title:
                    continue
                sc = tr.rank or (25 - i) * weight
                cur = out.get(tr.key)
                if cur is None or sc > cur[0]:
                    out[tr.key] = (sc, tr)
            return out

        def _merge(base: dict[str, tuple[int, Track]], extra: dict[str, tuple[int, Track]]) -> None:
            for k, v in extra.items():
                cur = base.get(k)
                if cur is None or v[0] > cur[0]:
                    base[k] = v

        it, dz = await asyncio.gather(itunes.search(q), deezer.search(q))
        scored = await _scored(it)
        _merge(scored, await _scored(dz))
        # LRCLIB — сильный источник по русской и независимой сцене
        if len(scored) < 8:
            try:
                lrc = await lyrics.search_lyrics(q, limit=5)
                _merge(
                    scored,
                    await _scored(
                        [
                            Track(title=i.get("trackName") or "", artist=i.get("artistName") or "", source="lrclib")
                            for i in lrc
                        ],
                        weight=25000,
                    ),
                )
            except Exception:
                pass
        # YouTube-фолбэк: у части исполнителей треки есть только там
        if len(scored) < 3:
            try:
                from plugie.services import downloader

                _merge(scored, await _scored(await downloader.search_youtube(q, n=6), weight=25000))
            except Exception:
                pass
        scores: dict[str, int] = {}
        tracks = []
        for k, (sc, tr) in scored.items():
            tracks.append(tr)
            scores[k] = sc
        # Точное совпадение названия — всегда выше; внутри групп — по популярности
        tracks.sort(
            key=lambda x: (
                0 if _relevance(x.title, x.artist, q) == 0 else 1,
                -scores.get(x.key, 0),
                _relevance(x.title, x.artist, q),
            )
        )
    elif mode == "artist":
        tracks = _dedupe(await itunes.search(q, attribute="artistTerm"))
    elif mode == "album":
        tracks = _dedupe(await itunes.search(q, entity="album"))
        note = "album_note"
    elif mode == "genre":
        tracks = _dedupe(await itunes.search(q, attribute="genreTerm"))
    elif mode == "top":
        tracks = _dedupe(await deezer.search(q, order="RANK_DESC"))
        note = "▲ Отсортировано по популярности (▰ — чем больше закрашено, тем популярнее)."
    elif mode == "instrument":
        key = INSTRUMENT_HINTS.get(q.lower().strip(), q)
        tracks = _dedupe(await itunes.search(key) + await deezer.search(f"{key} instrumental"))
        note = "♪— Эвристический поиск по инструменту: проверь варианты в списке."
    elif mode == "year":
        years, keyword = _parse_years(q)
        if not years:
            raise RuntimeError("Укажи хотя бы один год: 2019 или 2015-2020")
        low, high = min(years), max(years)
        base = _dedupe(await itunes.search(keyword or "music", limit=100))
        tracks = [x for x in base if x.year and low <= x.year <= high]
        note = f"⌛ Треки {low}–{high}." if low != high else f"⌛ Треки {low} года."
    else:
        tracks = _dedupe(await itunes.search(q))
    return tracks, note


async def render_results(
    target: Message,
    mode: str,
    q: str,
    tracks: list[Track],
    page: int = 0,
    note: str = "",
) -> None:
    lang = await db.user_lang(target.from_user.id) if target.from_user else "ru"
    keys = [cch.remember_track(tr) for tr in tracks]
    qh = cch.query_hash(f"{mode}:{q.lower()}")
    if target.chat:
        cch.last_results[target.chat.id] = (qh, keys, page, mode)
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    lines = []
    if note:
        lines.append(f"<i>{t(lang, note)}</i>")
        lines.append("")
    for i, key in enumerate(keys[page * per:(page + 1) * per], start=1):
        track = cch.get_track(key)
        if track:
            lines.append(track_list_line(i, track, mode))
    text = "\n".join(lines)
    kb = results_kb(qh, keys, page, mode, lang)
    try:
        await target.edit_text(text, reply_markup=kb)
    except Exception:
        await target.answer(text, reply_markup=kb)
    if mode != "album":
        from plugie.handlers.track import prefetch

        asyncio.create_task(prefetch(tracks))


SERVICE_LABELS = {
    "spotify": "Spotify",
    "apple": "Apple Music",
    "yandex": "Яндекс Музыка",
    "generic": "Плейлист",
}


async def handle_link(status: Message, url: str) -> None:
    import hashlib

    from aiogram.types import FSInputFile

    from plugie.handlers.track import batch_download_tracks
    from plugie.services import downloader, links

    chat_id = status.chat.id
    user_id = status.from_user.id if status.from_user else 0

    try:
        meta_tracks, service = await links.extract_tracks(url)
    except Exception:
        meta_tracks, service = [], "generic"
    lang = await db.user_lang(user_id)
    if meta_tracks:
        await status.edit_text(
            t(lang, "link_found", service=SERVICE_LABELS.get(service, service), count=len(meta_tracks))
        )
        await batch_download_tracks(status.bot, chat_id, user_id, meta_tracks, label=SERVICE_LABELS.get(service, "Плейлист"), status=status)
        return

    hint = hashlib.sha1(url.encode()).hexdigest()[:12]
    done_count = 0

    def _names(path) -> tuple[str, str]:
        # Файлы из плейлистов приходят как «001 - Исполнитель - Название» — причёсываем
        stem = re.sub(r"^\d+\s*-\s*", "", path.stem).strip()
        if " - " in stem:
            artist, title = stem.split(" - ", 1)
            return (title.strip() or stem)[:60], (artist.strip() or "Plugie")[:60]
        return stem[:60], "Plugie"

    async def on_file(count: int, path) -> None:
        nonlocal done_count
        done_count = count
        title, performer = _names(path)
        try:
            await status.bot.send_audio(chat_id, FSInputFile(path), title=title, performer=performer)
        except Exception:
            pass
        try:
            await status.edit_text(t(lang, "link_progress", count=count))
        except Exception:
            pass

    try:
        paths = await downloader.download_url_many(url, hint, on_file=on_file)
    except RuntimeError as exc:
        await status.edit_text(t(lang, "link_fail", err=esc(str(exc))))
        return
    except Exception as exc:  # noqa: BLE001
        await status.edit_text(t(lang, "link_fail", err=esc(str(exc))[:200]))
        return

    if not paths:
        await status.edit_text("∅ По ссылке не нашлось аудио.")
        return
    # Все файлы уже отправлены в on_file — здесь только убираем статусное сообщение
    # (раньше одиночный файл отправлялся здесь второй раз)
    await status.delete()


@router.callback_query(F.data.startswith("pg:"))
async def paginate(call: CallbackQuery):
    _, qh, page_raw = call.data.split(":")
    page = int(page_raw)
    chat_id = call.message.chat.id if call.message else call.from_user.id
    saved = cch.last_results.get(chat_id)
    if not saved or saved[0] != qh:
        await call.answer("⌁ Результаты устарели — найди заново", show_alert=True)
        return
    _, keys, _saved_page, mode = saved
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    if page < 0 or page >= total_pages:
        await call.answer()
        return
    cch.last_results[chat_id] = (qh, keys, page, mode)
    lines = [f"<b>🔍 Результаты</b> · стр. {page + 1}/{total_pages}", ""]
    for i, key in enumerate(keys[page * per:(page + 1) * per], start=1):
        track = cch.get_track(key)
        if track:
            lines.append(track_list_line(i, track, mode))
    await call.message.edit_text(
        "\n".join(lines),
        reply_markup=results_kb(qh, keys, page, mode),
    )
    await call.answer()
