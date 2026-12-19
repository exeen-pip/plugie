from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from plugie import config
from plugie.i18n import t
from plugie.models import Track


def main_menu(lang: str = "ru") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_search"), callback_data="menu:search")
    kb.button(text=t(lang, "btn_fav"), callback_data="lib:fav:0")
    kb.button(text=t(lang, "btn_hist"), callback_data="lib:hist:0")
    kb.button(text=t(lang, "btn_random"), callback_data="misc:random")
    kb.button(text=t(lang, "btn_more"), callback_data="menu:misc")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


def search_menu(lang: str = "ru") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_m_title"), callback_data="sm:title")
    kb.button(text=t(lang, "btn_m_lyrics"), callback_data="sm:lyrics")
    kb.button(text=t(lang, "btn_m_artist"), callback_data="sm:artist")
    kb.button(text=t(lang, "btn_m_album"), callback_data="sm:album")
    kb.button(text=t(lang, "btn_m_genre"), callback_data="sm:genre")
    kb.button(text=t(lang, "btn_m_year"), callback_data="sm:year")
    kb.button(text=t(lang, "btn_m_top"), callback_data="sm:top")
    kb.button(text=t(lang, "btn_m_instrument"), callback_data="sm:instrument")
    kb.button(text=t(lang, "btn_m_link"), callback_data="sm:link")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:main")
    kb.adjust(1, 1, 2, 2, 2, 1, 1)
    return kb.as_markup()


def misc_menu(lang: str = "ru") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_playlists"), callback_data="pl:list:0")
    kb.button(text=t(lang, "btn_charts"), callback_data="misc:charts")
    kb.button(text=t(lang, "btn_free"), callback_data="misc:free")
    kb.button(text=t(lang, "btn_about"), callback_data="misc:about")
    kb.button(text=t(lang, "btn_settings"), callback_data="menu:settings")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:main")
    kb.adjust(1, 2, 2, 1)
    return kb.as_markup()


def settings_kb(lang: str = "ru") -> InlineKeyboardMarkup:
    lang_label = "English" if lang == "en" else "Русский"
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "set_how"), callback_data="set:how")
    kb.button(text=t(lang, "set_features"), callback_data="misc:about")
    kb.button(text=t(lang, "set_author"), callback_data="set:author")
    kb.button(text=t(lang, "set_lang", lang=lang_label), callback_data=f"set:lang:{'en' if lang == 'ru' else 'ru'}")
    kb.button(text=t(lang, "set_back"), callback_data="menu:main")
    kb.adjust(2, 1, 1, 1)
    return kb.as_markup()


def results_kb(qh: str, keys: list[str], page: int, mode: str = "title", lang: str = "ru") -> InlineKeyboardMarkup:
    """Минимально: цифры в один ряд, пагинация (если надо) и одна кнопка меню."""
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    chunk = keys[page * per:(page + 1) * per]
    kb = InlineKeyboardBuilder()
    action = "open" if mode == "album" else "getall"
    for i, key in enumerate(chunk, start=1):
        kb.button(text=str(i), callback_data=f"tr:{key}:{action}:{qh}:{page}")
    sizes = [len(chunk)]
    if total_pages > 1:
        kb.button(text="◀", callback_data=f"pg:{qh}:{page - 1}")
        kb.button(text=f"{page + 1}/{total_pages}", callback_data="noop")
        kb.button(text="▶", callback_data=f"pg:{qh}:{page + 1}")
        sizes.append(3)
    kb.button(text="☰", callback_data="menu:main")
    sizes.append(1)
    kb.adjust(*sizes)
    return kb.as_markup()


def package_kb(track: Track, fav: bool = False, qh: str = "", page: int = 0) -> InlineKeyboardMarkup:
    """Кнопки только для inline-карточек: у скачанных песен кнопок нет."""
    key = track.key
    kb = InlineKeyboardBuilder()
    kb.button(text="⬇ Скачать", callback_data=f"tr:{key}:getall:{qh}:{page}")
    kb.button(text="♥" if not fav else "♡", callback_data=f"tr:{key}:fav:{qh}:{page}")
    if track.collection_id:
        kb.button(text="💿", callback_data=f"alb:{track.source}:{track.collection_id}:list")
    kb.button(text="↗", switch_inline_query=track.label)
    sizes = [2]
    if track.collection_id:
        sizes.append(1)
    sizes.append(1)
    kb.adjust(*sizes)
    return kb.as_markup()


def song_kb(key: str) -> InlineKeyboardMarkup:
    """Ненавязчивые символы на аудио: ♥ избранное, ＋ в плейлист."""
    kb = InlineKeyboardBuilder()
    kb.button(text="♥", callback_data=f"tr:{key}:fav::0")
    kb.button(text="＋", callback_data=f"tr:{key}:topl::0")
    kb.adjust(2)
    return kb.as_markup()


def album_tracks_kb(source: str, cid: str, keys: list[str], page: int = 0) -> InlineKeyboardMarkup:
    per = config.RESULTS_PER_PAGE
    total_pages = max(1, (len(keys) + per - 1) // per)
    page = max(0, min(page, total_pages - 1))
    kb = InlineKeyboardBuilder()
    for i, key in enumerate(keys[page * per:(page + 1) * per], start=1):
        kb.button(text=str(i), callback_data=f"tr:{key}:getall:alb{cid[:6]}:{page}")
    if total_pages > 1:
        kb.button(text="◀", callback_data=f"albpg:{source}:{cid}:{page - 1}")
        kb.button(text=f"· {page + 1}/{total_pages} ·", callback_data="noop")
        kb.button(text="▶", callback_data=f"albpg:{source}:{cid}:{page + 1}")
    kb.button(text="⬇ Скачать весь альбом", callback_data=f"alb:{source}:{cid}:dlall")
    kb.button(text="🔍 Новый поиск", callback_data="menu:search")
    kb.adjust(1)
    return kb.as_markup()


def playlists_kb(names: list[str]) -> InlineKeyboardMarkup:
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
    for i, key in enumerate(keys[page * per:(page + 1) * per], start=1):
        kb.button(text=str(i), callback_data=f"tr:{key}:getall:pl:{page}")
    kb.button(text="⬇ Скачать плейлист", callback_data=f"pl:dlall:{name[:32]}")
    kb.button(text="🗑 Удалить плейлист", callback_data=f"pl:del:{name[:32]}")
    kb.button(text="‹ Все плейлисты", callback_data="pl:list:0")
    kb.adjust(1, 2, 1)
    return kb.as_markup()


def group_results_kb(keys: list[str]) -> InlineKeyboardMarkup:
    """Номера вариантов для группового голосования."""
    kb = InlineKeyboardBuilder()
    for i, key in enumerate(keys, start=1):
        kb.button(text=str(i), callback_data=f"gvpick:{key}")
    kb.button(text="✕ Отмена", callback_data="gvcancel")
    kb.adjust(max(1, len(keys)), 1)
    return kb.as_markup()


def group_vote_kb(yes: int = 0, no: int = 0) -> InlineKeyboardMarkup:
    """Кнопки группового голосования со живым счётом."""
    kb = InlineKeyboardBuilder()
    kb.button(text=f"✓ За ({yes})", callback_data="gv:yes")
    kb.button(text=f"✗ Против ({no})", callback_data="gv:no")
    kb.adjust(2)
    return kb.as_markup()


def back_to_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="‹ В главное меню", callback_data="menu:main")
    return kb.as_markup()
