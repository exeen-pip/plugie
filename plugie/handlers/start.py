from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from plugie.keyboards import back_to_menu_kb, main_menu, misc_menu, search_menu

router = Router(name="start")

WELCOME = (
    "◆ <b>Plugie</b> — твой музыкальный центр в Telegram ◆\n\n"
    "<blockquote>Ищи, слушай и скачивай музыку бесплатно. "
    "Тексты песен приходят прямо в сообщении — читаются даже без интернета.</blockquote>\n\n"
    "<b>Что умеет:</b>\n"
    "◆ Поиск по названию, автору, альбому, жанру, году, популярности и даже по части текста песни\n"
    "◆ Скачивание треков, целых альбомов и плейлистов\n"
    "◆ Ссылки с YouTube, SoundCloud, VK и других сервисов — скачаю аудио\n"
    "◆ Текст песни — разворачиваемая цитата в самом сообщении\n"
    "◆ Обложки хранятся заранее — показываются мгновенно\n"
    "◆ Быстрый режим через <code>@plugie запрос</code> в любом чате\n"
    "◆ Избранное, история, свои плейлисты, чарты, случайный трек\n\n"
    "<b>Как пользоваться:</b> жми кнопки ниже или просто напиши название песни.\n"
    "<i>Все дополнительные функции спрятаны в «✦ Ещё функции».</i>"
)

HELP_TEXT = (
    "<b>✦ Шпаргалка по Plugie</b>\n\n"
    "◆ Пиши название песни — покажу варианты списком\n"
    "◆ <code>@plugie</code> в любом чате — быстрый поиск без открытия бота\n"
    "◆ Префиксы в inline: <code>artist:</code>, <code>album:</code>, <code>genre:</code>, "
    "<code>year:</code>, <code>top:</code>, <code>text:</code>\n"
    "◆ Кнопка «✎ Текст» разворачивает текст песни цитатой\n"
    "◆ «⬇ Скачать» — файл с обложкой и тегами\n"
    "◆ «▤ Весь альбом» — скачать альбом целиком\n\n"
    "Команды: /start · /help · /free (бесплатный хостинг) · /chart · /random · /about"
)


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(WELCOME, reply_markup=main_menu())


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(HELP_TEXT, reply_markup=back_to_menu_kb())


@router.callback_query(F.data == "menu:main")
async def cb_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await edit_or_answer(call, WELCOME, main_menu())


@router.callback_query(F.data == "menu:search")
async def cb_search_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await edit_or_answer(
        call,
        "<b>🔍 Поиск музыки</b>\n\nВыбери способ поиска — список вариантов покажу всегда, "
        "сам ничего не выберу за тебя.",
        search_menu(),
    )


@router.callback_query(F.data == "menu:misc")
async def cb_misc_menu(call: CallbackQuery):
    await edit_or_answer(
        call,
        "<b>✦ Ещё функции</b>\n\nПлейлисты, чарты, бесплатный хостинг и справка.",
        misc_menu(),
    )


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery):
    await call.answer()


def edit_or_answer(call: CallbackQuery, text: str, kb):
    if call.message and getattr(call.message, "message_id", 0):
        try:
            return call.message.edit_text(text, reply_markup=kb)
        except Exception:
            return call.message.answer(text, reply_markup=kb)
    return call.message.answer(text, reply_markup=kb)
