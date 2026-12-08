from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from plugie import config
from plugie.formatting import fmt_duration
from plugie.models import Track
from plugie.services import cache as cch


def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 Поиск музыки", callback_data="menu:search")
    kb.button(text="♥ Избранное", callback_data="lib:fav:0")
    kb.button(text="🕘 История", callback_data="lib:hist:0")
    kb.button(text="🎲 Случайный трек", callback_data="misc:random")
    kb.button(text="✦ Ещё функции", callback_data="menu:misc")
    kb.adjust(1, 2, 2)
    return kb.as_markup()


def search_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="♪ По названию", callback_data="sm:title")
    kb.button(text="✎ По тексту песни", callback_data="sm:lyrics")
    kb.button(text="🎤 По автору", callback_data="sm:artist")
    kb.button(text="💿 По альбому", callback_data="sm:album")
    kb.button(text="◈ По жанру", callback_data="sm:genre")
    kb.button(text="⌛ По дате (году)", callback_data="sm:year")
    kb.button(text="▲ По популярности", callback_data="sm:top")
    kb.button(text="♪— По инструменту", callback_data="sm:instrument")
    kb.button(text="🔗 Скачать по ссылке", callback_data="sm:link")
    kb.button(text="‹ В главное меню", callback_data="menu:main")
    kb.adjust(1, 1, 2, 2, 2, 1, 1)
    return kb.as_markup()


def misc_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="▤ Мои плейлисты", callback_data="pl:list:0")
    kb.button(text="▲ Чарты по жанрам", callback_data="misc:charts")
    kb.button(text="🆓 Как держать бота бесплатным", callback_data="misc:free")
    kb.button(text="ⓘ О боте и фишках", callback_data="misc:about")
    kb.button(text="‹ В главное меню", callback_data="menu:main")
    kb.adjust(1, 1, 1, 1, 1)
    return kb.as_markup()


def _row_label(track: Track) -> str:
    title = track.title if len(track.title) <= 26 else track.title[:25] + "…"
    artist = track.artist if len(track.artist) <= 22 else track.artist[:21] + "…"
    dur = f" · {fmt_duration(track.duration)}" if track.duration else ""
    return f"♪ {title} — {artist}{dur}"


def results_kb(qh: str, keys: list[str], page: int) -> InlineKeyboardMarkup:
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    kb = InlineKeyboardBuilder()
    for key in keys[page * per:(page + 1) * per]:
        track = cch.get_track(key)
        if not track:
            continue
        kb.button(
            text=_row_label(track),
            callback_data=f"tr:{key}:getall:{qh}:{page}",
        )
    if total_pages > 1:
        kb.button(text="◀", callback_data=f"pg:{qh}:{page - 1}")
        kb.button(text=f"· {page + 1}/{total_pages} ·", callback_data="noop")
        kb.button(text="▶", callback_data=f"pg:{qh}:{page + 1}")
    kb.button(text="🔍 Новый поиск", callback_data="menu:search")
    kb.button(text="‹ Меню", callback_data="menu:main")
    sizes = [1] + ([3] if total_pages > 1 else []) + [2]
    kb.adjust(*sizes)
    return kb.as_markup()


def package_kb(track: Track, fav: bool = False, qh: str = "", page: int = 0) -> InlineKeyboardMarkup:
    key = track.key
    kb = InlineKeyboardBuilder()
    kb.button(text="⬇ Получить трек", callback_data=f"tr:{key}:getall:{qh}:{page}")
    kb.button(text="♥ В избранное" if not fav else "♡ Убрать", callback_data=f"tr:{key}:fav:{qh}:{page}")
    kb.button(text="➕ В плейлист", callback_data=f"tr:{key}:topl:{qh}:{page}")
    if track.collection_id:
        kb.button(text="💿 Весь альбом", callback_data=f"alb:{track.source}:{track.collection_id}:list")
    kb.button(text="↗ Поделиться", switch_inline_query=track.label)
    if qh:
        kb.button(text="‹ К результатам", callback_data=f"pg:{qh}:{page}")
    sizes = [1, 2]
    if track.collection_id:
        sizes.append(1)
    sizes.append(1)
    if qh:
        sizes.append(1)
    kb.adjust(*sizes)
    return kb.as_markup()


def album_tracks_kb(source: str, cid: str, keys: list[str], page: int = 0) -> InlineKeyboardMarkup:
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    kb = InlineKeyboardBuilder()
    for key in keys[page * per:(page + 1) * per]:
        track = cch.get_track(key)
        if not track:
            continue
        kb.button(text=_row_label(track), callback_data=f"tr:{key}:getall:alb{cid[:6]}:{page}")
    if total_pages > 1:
        kb.button(text="◀", callback_data=f"albpg:{source}:{cid}:{page - 1}")
        kb.button(text=f"· {page + 1}/{total_pages} ·", callback_data="noop")
        kb.button(text="▶", callback_data=f"albpg:{source}:{cid}:{page + 1}")
    kb.button(text="⬇ Скачать весь альбом", callback_data=f"alb:{source}:{cid}:dlall")
    kb.button(text="🔍 Новый поиск", callback_data="menu:search")
    kb.adjust(1)
    return kb.as_markup()


def playlists_kb(names: list[str], page: int = 0) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for name in names:
        kb.button(text=f"▤ {name}", callback_data=f"pl:open:{name[:32]}")
    kb.button(text="➕ Создать плейлист", callback_data="pl:new")
    kb.button(text="‹ Ещё функции", callback_data="menu:misc")
    kb.adjust(1, 1, 1)
    return kb.as_markup()


def playlist_pick_kb(playlist_names: list[str], track_key: str, qh: str, page: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for name in playlist_names:
        kb.button(text=f"➕ {name}", callback_data=f"pl:add:{name[:24]}:{track_key}:{qh}:{page}")
    kb.button(text="› Создать новую…", callback_data="pl:new")
    kb.button(text="‹ Отмена", callback_data=f"pg:{qh}:{page}" if qh else "menu:main")
    kb.adjust(1)
    return kb.as_markup()


def playlist_open_kb(name: str, keys: list[str], page: int = 0) -> InlineKeyboardMarkup:
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    kb = InlineKeyboardBuilder()
    for key in keys[page * per:(page + 1) * per]:
        track = cch.get_track(key)
        if not track:
            continue
        kb.button(text=_row_label(track), callback_data=f"tr:{key}:getall:pl:{page}")
    kb.button(text="⬇ Скачать плейлист", callback_data=f"pl:dlall:{name[:32]}")
    kb.button(text="🗑 Удалить плейлист", callback_data=f"pl:del:{name[:32]}")
    kb.button(text="‹ Все плейлисты", callback_data="pl:list:0")
    kb.adjust(1, 2, 1)
    return kb.as_markup()


def back_to_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="‹ В главное меню", callback_data="menu:main")
    return kb.as_markup()
