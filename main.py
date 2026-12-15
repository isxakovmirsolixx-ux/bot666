import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

import database as db
from admin import router as admin_router, is_admin, ADMIN_IDS
from translations import TEXT

load_dotenv()

DEFAULT_TOKEN = "9238884166:AAGO5bHj1PD0DdtGN02QupNAnP-T-B9wVyY"
TOKEN = (os.getenv("BOT_TOKEN") or DEFAULT_TOKEN).strip()

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()
dp.include_router(admin_router)


class StarInputState(StatesGroup):
    paid_cheat_stars = State()
    support_stars = State()


GAMES = ["roblox_pc", "minecraft", "roblox_android", "cs16", "cs2", "paid_all_games"]
GAME_NAMES = {
    "roblox_pc": {"ru": "🎮 Roblox ПК", "en": "🎮 Roblox PC", "kz": "🎮 Roblox ДБ"},
    "minecraft": {"ru": "⛏️ Minecraft ПК", "en": "⛏️ Minecraft PC", "kz": "⛏️ Minecraft ДБ"},
    "roblox_android": {"ru": "📱 Roblox Android", "en": "📱 Roblox Android", "kz": "📱 Roblox Android"},
    "cs16": {"ru": "🔫 CS 1.6", "en": "🔫 CS 1.6", "kz": "🔫 CS 1.6"},
    "cs2": {"ru": "🎯 CS2", "en": "🎯 CS2", "kz": "🎯 CS2"},
    "paid_all_games": {
        "ru": "💎 Платный чит на все игры",
        "en": "💎 Paid cheat for all games",
        "kz": "💎 Барлық ойынға ақылы чит",
    },
}
LANGS = {
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "kz": "🇰🇿 Қазақша",
}


def tr(lang: str | None, key: str) -> str:
    safe_lang = lang if lang in TEXT else "ru"
    return TEXT[safe_lang].get(key, TEXT["ru"].get(key, key))


async def get_paid_cheat_link() -> str:
    items = await db.get_resources("paid_all_games")
    if items and items[0].get("url"):
        return items[0]["url"]
    return db.PAID_CHEAT_URL


async def send_stars_invoice(
    bot: Bot,
    chat_id: int,
    title: str,
    description: str,
    payload: str,
    label: str,
    stars: int,
):
    await bot.send_invoice(
        chat_id=chat_id,
        title=title[:32],
        description=description[:255],
        payload=payload,
        currency="XTR",
        prices=[LabeledPrice(label=label[:32], amount=stars)],
    )


async def purge_chat_messages(bot: Bot, chat_id: int, last_message_id: int, limit: int = 120):
    min_id = max(1, last_message_id - limit + 1)
    ids = list(range(last_message_id, min_id - 1, -1))
    for i in range(0, len(ids), 100):
        chunk = ids[i : i + 100]
        try:
            await bot.delete_messages(chat_id=chat_id, message_ids=chunk)
        except Exception:
            for mid in chunk:
                try:
                    await bot.delete_message(chat_id=chat_id, message_id=mid)
                except Exception:
                    pass


def language_keyboard(include_back: bool = False):
    kb = InlineKeyboardBuilder()
    for code, name in LANGS.items():
        kb.button(text=name, callback_data=f"lang:{code}")
    if include_back:
        kb.button(text=tr("ru", "back"), callback_data="home")
    kb.adjust(1)
    return kb.as_markup()


def main_menu(lang: str, user_id: int | None):
    kb = InlineKeyboardBuilder()
    kb.button(text=tr(lang, "catalog"), callback_data="catalog")
    kb.button(text=tr(lang, "favorites"), callback_data="favorites")
    kb.button(text=tr(lang, "support"), callback_data="support")
    kb.button(text=tr(lang, "language"), callback_data="language")
    kb.button(text=tr(lang, "clear_chat"), callback_data="clear_chat")
    if is_admin(user_id):
        kb.button(text="⚙️ Admin panel", callback_data="admin_home")
    kb.adjust(1)
    return kb.as_markup()


def games_menu(lang: str):
    kb = InlineKeyboardBuilder()
    kb.button(text=GAME_NAMES["roblox_pc"][lang], callback_data="game:roblox_pc")
    kb.button(text=GAME_NAMES["minecraft"][lang], callback_data="game:minecraft")
    kb.button(text=GAME_NAMES["roblox_android"][lang], callback_data="game:roblox_android")
    kb.button(text=GAME_NAMES["cs16"][lang], callback_data="game:cs16")
    kb.button(text=GAME_NAMES["cs2"][lang], callback_data="game:cs2")
    kb.button(text=GAME_NAMES["paid_all_games"][lang], callback_data="game:paid_all_games")
    kb.button(text=tr(lang, "back"), callback_data="home")
    kb.adjust(1, 1, 2, 1, 1, 1)
    return kb.as_markup()


def paid_cheat_keyboard(lang: str):
    kb = InlineKeyboardBuilder()
    for amount in (1, 5, 15, 50):
        kb.button(
            text=tr(lang, "pay_stars_btn").format(stars=amount),
            callback_data=f"buy_paid:{amount}",
        )
    kb.button(text=tr(lang, "custom_stars_btn"), callback_data="buy_paid_custom")
    kb.button(text=tr(lang, "back"), callback_data="catalog")
    kb.adjust(2, 2, 1, 1)
    return kb.as_markup()


def support_keyboard(lang: str):
    kb = InlineKeyboardBuilder()
    for amount in (1, 10, 25, 50, 100):
        kb.button(text=f"{amount} ⭐", callback_data=f"donate:{amount}")
    kb.button(text=tr(lang, "custom_stars_btn"), callback_data="donate_custom")
    kb.button(text=tr(lang, "back"), callback_data="home")
    kb.adjust(3, 2, 1, 1)
    return kb.as_markup()


@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    ref_source = payload[4:] if payload.startswith("ref_") else None

    is_new = await db.add_user(message.from_user.id, message.from_user.username, ref_source)
    if is_new and ref_source:
        await db.count_referral(ref_source, message.from_user.id)

    lang = await db.get_language(message.from_user.id)
    if not lang:
        await message.answer(
            tr("ru", "choose_lang"),
            reply_markup=language_keyboard(include_back=False)
        )
        return

    await message.answer(
        tr(lang, "welcome") + "\n\n" + tr(lang, "safety_note"),
        reply_markup=main_menu(lang, message.from_user.id)
    )


@dp.message(Command("clear"))
async def clear_chat_cmd(message: Message, state: FSMContext):
    await state.clear()
    lang = await db.get_language(message.from_user.id) or "ru"
    await purge_chat_messages(message.bot, message.chat.id, message.message_id)
    await message.answer(
        tr(lang, "chat_cleared") + "\n\n" + tr(lang, "welcome") + "\n\n" + tr(lang, "safety_note"),
        reply_markup=main_menu(lang, message.from_user.id)
    )


@dp.callback_query(F.data == "clear_chat")
async def clear_chat_cb(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.get_language(call.from_user.id) or "ru"
    await call.answer()
    chat_id = call.message.chat.id
    last_id = call.message.message_id
    await purge_chat_messages(call.bot, chat_id, last_id)
    await call.bot.send_message(
        chat_id=chat_id,
        text=tr(lang, "chat_cleared") + "\n\n" + tr(lang, "welcome") + "\n\n" + tr(lang, "safety_note"),
        reply_markup=main_menu(lang, call.from_user.id)
    )


@dp.message(Command("help"))
async def help_cmd(message: Message):
    lang = await db.get_language(message.from_user.id) or "ru"
    await message.answer(tr(lang, "help"))


@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.get_language(call.from_user.id) or "ru"
    await call.message.edit_text(
        tr(lang, "welcome") + "\n\n" + tr(lang, "safety_note"),
        reply_markup=main_menu(lang, call.from_user.id)
    )
    await call.answer()


@dp.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.get_language(call.from_user.id) or "ru"
    await call.message.edit_text(tr(lang, "choose_game"), reply_markup=games_menu(lang))
    await call.answer()


@dp.callback_query(F.data == "game:paid_all_games")
async def paid_cheat_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.get_language(call.from_user.id) or "ru"
    url = await get_paid_cheat_link()
    kb = InlineKeyboardBuilder()

    if await db.has_paid_cheat_access(call.from_user.id):
        kb.button(text=f"🔗 {tr(lang, 'open_link')}", url=url)
        kb.button(text=tr(lang, "back"), callback_data="catalog")
        kb.adjust(1)
        await call.message.edit_text(
            f"{tr(lang, 'paid_already_unlocked')}\n<a href=\"{url}\">{tr(lang, 'open_link')}</a>",
            reply_markup=kb.as_markup(),
            disable_web_page_preview=True,
        )
        await call.answer()
        return

    await call.message.edit_text(
        f"<b>{tr(lang, 'paid_title')}</b>\n\n{tr(lang, 'paid_desc')}",
        reply_markup=paid_cheat_keyboard(lang),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("buy_paid:"))
async def buy_paid_preset(call: CallbackQuery):
    lang = await db.get_language(call.from_user.id) or "ru"
    stars = int(call.data.split(":", 1)[1])
    if stars < 1:
        await call.answer(tr(lang, "invalid_stars_range").format(min_s=1, max_s=2500), show_alert=True)
        return
    await send_stars_invoice(
        bot=call.bot,
        chat_id=call.message.chat.id,
        title=tr(lang, "paid_title"),
        description=f"{tr(lang, 'paid_title')} ({stars} ⭐)",
        payload=f"paid_cheat:{stars}",
        label=f"{stars} ⭐",
        stars=stars,
    )
    await call.answer()


@dp.callback_query(F.data == "buy_paid_custom")
async def buy_paid_custom_start(call: CallbackQuery, state: FSMContext):
    lang = await db.get_language(call.from_user.id) or "ru"
    await state.set_state(StarInputState.paid_cheat_stars)
    await call.message.answer(tr(lang, "paid_custom_prompt"))
    await call.answer()


@dp.message(StarInputState.paid_cheat_stars)
async def buy_paid_custom_amount(message: Message, state: FSMContext):
    lang = await db.get_language(message.from_user.id) or "ru"
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) < 1:
        await message.answer(tr(lang, "invalid_stars_range").format(min_s=1, max_s=2500))
        return
    stars = int(raw)
    await state.clear()
    await send_stars_invoice(
        bot=message.bot,
        chat_id=message.chat.id,
        title=tr(lang, "paid_title"),
        description=f"{tr(lang, 'paid_title')} ({stars} ⭐)",
        payload=f"paid_cheat:{stars}",
        label=f"{stars} ⭐",
        stars=stars,
    )


@dp.callback_query(F.data == "support")
async def support_menu(call: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await db.get_language(call.from_user.id) or "ru"
    await call.message.edit_text(
        f"<b>{tr(lang, 'support_title')}</b>\n\n{tr(lang, 'support_desc')}",
        reply_markup=support_keyboard(lang),
    )
    await call.answer()


@dp.callback_query(F.data.startswith("donate:"))
async def donate_preset(call: CallbackQuery):
    lang = await db.get_language(call.from_user.id) or "ru"
    stars = int(call.data.split(":", 1)[1])
    if not (1 <= stars <= 100):
        await call.answer(tr(lang, "invalid_stars_range").format(min_s=1, max_s=100), show_alert=True)
        return
    await send_stars_invoice(
        bot=call.bot,
        chat_id=call.message.chat.id,
        title=tr(lang, "support_title"),
        description=f"{tr(lang, 'support_title')} — {stars} ⭐",
        payload=f"support_bot:{stars}",
        label=f"{stars} ⭐",
        stars=stars,
    )
    await call.answer()


@dp.callback_query(F.data == "donate_custom")
async def donate_custom_start(call: CallbackQuery, state: FSMContext):
    lang = await db.get_language(call.from_user.id) or "ru"
    await state.set_state(StarInputState.support_stars)
    await call.message.answer(tr(lang, "support_custom_prompt"))
    await call.answer()


@dp.message(StarInputState.support_stars)
async def donate_custom_amount(message: Message, state: FSMContext):
    lang = await db.get_language(message.from_user.id) or "ru"
    raw = (message.text or "").strip()
    if not raw.isdigit() or not (1 <= int(raw) <= 100):
        await message.answer(tr(lang, "invalid_stars_range").format(min_s=1, max_s=100))
        return
    stars = int(raw)
    await state.clear()
    await send_stars_invoice(
        bot=message.bot,
        chat_id=message.chat.id,
        title=tr(lang, "support_title"),
        description=f"{tr(lang, 'support_title')} — {stars} ⭐",
        payload=f"support_bot:{stars}",
        label=f"{stars} ⭐",
        stars=stars,
    )


@dp.pre_checkout_query()
async def pre_checkout_handler(pre_checkout_query: PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment_handler(message: Message):
    sp = message.successful_payment
    user = message.from_user
    lang = await db.get_language(user.id) or "ru"
    stars = sp.total_amount
    payload = sp.invoice_payload or ""

    await db.record_star_payment(
        user_id=user.id,
        username=user.username,
        purpose=payload,
        stars=stars,
        charge_id=sp.telegram_payment_charge_id,
    )

    for admin_id in ADMIN_IDS:
        try:
            uname = f"@{user.username}" if user.username else f"ID {user.id}"
            await message.bot.send_message(
                admin_id,
                f"⭐ Поступил платёж: <b>{stars} ⭐</b> от {uname} (<code>{user.id}</code>)\nНазначение: <code>{payload}</code>"
            )
        except Exception:
            pass

    if payload.startswith("paid_cheat:"):
        await db.grant_paid_cheat_access(user.id, stars)
        url = await get_paid_cheat_link()
        kb = InlineKeyboardBuilder()
        kb.button(text=f"🔗 {tr(lang, 'open_link')}", url=url)
        kb.button(text=tr(lang, "back"), callback_data="catalog")
        kb.adjust(1)
        await message.answer(
            f"{tr(lang, 'paid_unlocked')}\n<a href=\"{url}\">{tr(lang, 'open_link')}</a>",
            reply_markup=kb.as_markup(),
            disable_web_page_preview=True,
        )
    else:
        await message.answer(
            tr(lang, "support_thanks").format(stars=stars),
            reply_markup=main_menu(lang, user.id),
        )


@dp.callback_query(F.data.startswith("game:"))
async def game_resources(call: CallbackQuery):
    lang = await db.get_language(call.from_user.id) or "ru"
    game = call.data.split(":", 1)[1]
    resources = await db.get_resources(game)
    kb = InlineKeyboardBuilder()
    lines = [f"<b>{GAME_NAMES.get(game, {}).get(lang, game)}</b>", ""]
    if not resources:
        lines.append(tr(lang, "empty"))
    row_sizes = []
    for item in resources:
        lines.append(
            f"• <b>{item['title']}</b>\n"
            f"{item['description']}"
        )
        label_prefix = f"{item['title'][:18]} — " if len(resources) > 1 else ""
        kb.button(text=f"🔗 {label_prefix}{tr(lang, 'open_link')}", url=item["url"])
        kb.button(text=f"⭐ {item['title'][:28]}", callback_data=f"fav:{item['id']}")
        row_sizes.extend([1, 1])
    kb.button(text=tr(lang, "back"), callback_data="catalog")
    row_sizes.append(1)
    kb.adjust(*row_sizes)
    await call.message.edit_text(
        "\n\n".join(lines),
        reply_markup=kb.as_markup(),
        disable_web_page_preview=True
    )
    await call.answer()


@dp.callback_query(F.data.startswith("fav:"))
async def favorite(call: CallbackQuery):
    rid = int(call.data.split(":")[1])
    await db.toggle_favorite(call.from_user.id, rid)
    lang = await db.get_language(call.from_user.id) or "ru"
    await call.answer(tr(lang, "fav_saved"), show_alert=False)


@dp.callback_query(F.data == "favorites")
async def favorites(call: CallbackQuery):
    lang = await db.get_language(call.from_user.id) or "ru"
    items = await db.get_favorites(call.from_user.id)
    lines = [f"<b>{tr(lang, 'favorites')}</b>"]
    kb = InlineKeyboardBuilder()
    row_sizes = []
    if not items:
        lines.append(tr(lang, "empty"))
    for item in items:
        lines.append(f"• <b>{item['title']}</b>")
        label_prefix = f"{item['title'][:18]} — " if len(items) > 1 else ""
        kb.button(text=f"🔗 {label_prefix}{tr(lang, 'open_link')}", url=item["url"])
        row_sizes.append(1)
    kb.button(text=tr(lang, "back"), callback_data="home")
    row_sizes.append(1)
    kb.adjust(*row_sizes)
    await call.message.edit_text(
        "\n\n".join(lines),
        reply_markup=kb.as_markup(),
        disable_web_page_preview=True
    )
    await call.answer()


@dp.callback_query(F.data == "language")
async def language_menu(call: CallbackQuery):
    await call.message.edit_text(
        tr("ru", "choose_lang"),
        reply_markup=language_keyboard(include_back=True)
    )
    await call.answer()


@dp.callback_query(F.data.startswith("lang:"))
async def set_language_cb(call: CallbackQuery):
    lang = call.data.split(":", 1)[1]
    if lang not in LANGS:
        await call.answer()
        return
    await db.set_language(call.from_user.id, lang)
    await call.message.edit_text(
        tr(lang, "language_saved") + "\n\n" + tr(lang, "welcome") + "\n\n" + tr(lang, "safety_note"),
        reply_markup=main_menu(lang, call.from_user.id)
    )
    await call.answer()


async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing.")
    await db.init_db()
    bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())