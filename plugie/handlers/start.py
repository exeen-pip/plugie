from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from plugie import config, db
from plugie.i18n import t
from plugie.keyboards import main_menu, misc_menu, search_menu, settings_kb

router = Router(name="start")


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    lang = await db.user_lang(message.from_user.id)
    await message.answer(t(lang, "welcome", version=config.VERSION), reply_markup=main_menu(lang))


@router.message(Command("help"))
async def cmd_help(message: Message):
    lang = await db.user_lang(message.from_user.id)
    await message.answer(t(lang, "how_text"), reply_markup=commands_kb(lang))


def commands_kb(lang: str):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "btn_settings"), callback_data="menu:settings")],
            [InlineKeyboardButton(text=t(lang, "btn_back"), callback_data="menu:main")],
        ]
    )


@router.message(Command("commands"))
async def cmd_commands(message: Message):
    lang = await db.user_lang(message.from_user.id)
    await message.answer(t(lang, "commands_text"), reply_markup=commands_kb(lang))


@router.message(Command("settings"))
async def cmd_settings(message: Message):
    lang = await db.user_lang(message.from_user.id)
    await send_settings(message, lang)


async def send_settings(target, lang: str) -> None:
    text = (
        f"{t(lang, 'settings_title')}\n\n"
        f"{t(lang, 'settings_body', version=config.VERSION)}"
    )
    await target.answer(text, reply_markup=settings_kb(lang))


@router.callback_query(F.data == "menu:main")
async def cb_main(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.user_lang(call.from_user.id)
    await edit_or_answer(call, t(lang, "welcome", version=config.VERSION), main_menu(lang))


@router.callback_query(F.data == "menu:search")
async def cb_search_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.user_lang(call.from_user.id)
    await edit_or_answer(call, t(lang, "search_title"), search_menu(lang))


@router.callback_query(F.data == "menu:misc")
async def cb_misc_menu(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    await edit_or_answer(call, t(lang, "misc_title"), misc_menu(lang))


@router.callback_query(F.data == "menu:settings")
async def cb_settings(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    text = (
        f"{t(lang, 'settings_title')}\n\n"
        f"{t(lang, 'settings_body', version=config.VERSION)}"
    )
    await edit_or_answer(call, text, settings_kb(lang))
    await call.answer()


@router.callback_query(F.data == "set:how")
async def cb_set_how(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    await edit_or_answer(call, t(lang, "how_text"), settings_kb(lang))
    await call.answer()


@router.callback_query(F.data == "set:author")
async def cb_set_author(call: CallbackQuery):
    lang = await db.user_lang(call.from_user.id)
    await edit_or_answer(call, t(lang, "author_text", version=config.VERSION), settings_kb(lang))
    await call.answer()


@router.callback_query(F.data.startswith("set:lang:"))
async def cb_set_lang(call: CallbackQuery):
    new_lang = call.data.split(":")[2]
    await db.set_user_lang(call.from_user.id, new_lang)
    lang_label = "English" if new_lang == "en" else "Русский"
    await call.answer(t(new_lang, "lang_done", lang=lang_label), show_alert=True)
    text = (
        f"{t(new_lang, 'settings_title')}\n\n"
        f"{t(new_lang, 'settings_body', version=config.VERSION)}"
    )
    await edit_or_answer(call, text, settings_kb(new_lang))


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
