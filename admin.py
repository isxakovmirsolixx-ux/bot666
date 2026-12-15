import os
import re
from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from dotenv import load_dotenv
import database as db

load_dotenv()


def _parse_admin_ids() -> set[int]:
    raw = os.getenv("ADMIN_IDS") or os.getenv("ADMIN_ID") or "6614462564"
    result = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            val = int(part)
            if val != 0:
                result.add(val)
    return result


ADMIN_IDS = _parse_admin_ids()
router = Router()

GAMES = {
    "roblox_pc": "Roblox PC",
    "roblox_android": "Roblox Android",
    "minecraft": "Minecraft PC",
    "cs16": "CS 1.6",
    "cs2": "CS2",
    "paid_all_games": "Платный чит на все игры",
}

URL_REGEX = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)


def is_admin(user_id: int | None) -> bool:
    return bool(user_id and user_id in ADMIN_IDS)


class AddResource(StatesGroup):
    game = State()
    title = State()
    description = State()
    url = State()


class DeleteResource(StatesGroup):
    resource_id = State()


class EditResource(StatesGroup):
    resource_id = State()
    title = State()
    description = State()
    url = State()


class AddSource(StatesGroup):
    code = State()


def panel():
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить ресурс", callback_data="adm:add")
    kb.button(text="📋 Список ресурсов (ID)", callback_data="adm:list")
    kb.button(text="✏️ Изменить ресурс", callback_data="adm:edit")
    kb.button(text="🗑 Удалить ресурс", callback_data="adm:delete")
    kb.button(text="🔗 Создать ссылку-приглашение", callback_data="adm:source")
    kb.button(text="⭐ Баланс и транзакции звёзд", callback_data="adm:stars")
    kb.button(text="📊 Статистика", callback_data="adm:stats")
    kb.adjust(1)
    return kb.as_markup()


@router.message(Command("admin"))
async def admin_command(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Доступ к админ-панели разрешён только администратору.")
        return
    await message.answer("⚙️ CHEAT HUB — ADMIN PANEL", reply_markup=panel())


@router.callback_query(F.data == "admin_home")
async def admin_home(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await call.message.edit_text("⚙️ CHEAT HUB — ADMIN PANEL", reply_markup=panel())
    await call.answer()


@router.callback_query(F.data == "adm:stars")
async def stars_balance_and_tx(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return

    db_total, db_count = await db.get_stars_summary()
    recent_db = await db.get_recent_star_donations(limit=8)

    api_lines = []
    net_stars = 0
    total_in = 0
    total_out = 0
    api_error = None

    try:
        offset = 0
        all_txs = []
        while True:
            batch = await call.bot.get_star_transactions(offset=offset, limit=100)
            txs = getattr(batch, "transactions", []) or []
            all_txs.extend(txs)
            if len(txs) < 100:
                break
            offset += len(txs)

        for tx in all_txs:
            amount = int(getattr(tx, "amount", 0) or 0)
            is_incoming = getattr(tx, "source", None) is not None
            is_outgoing = getattr(tx, "receiver", None) is not None
            if is_incoming and not is_outgoing:
                total_in += amount
                net_stars += amount
            elif is_outgoing and not is_incoming:
                total_out += amount
                net_stars -= amount
            else:
                total_in += amount
                net_stars += amount

        for tx in reversed(all_txs[-8:]):
            amount = int(getattr(tx, "amount", 0) or 0)
            ts = getattr(tx, "date", None)
            dt_str = (
                datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%d.%m %H:%M UTC")
                if isinstance(ts, int)
                else str(ts or "")
            )
            src = getattr(tx, "source", None)
            user_obj = getattr(src, "user", None) if src else None
            if user_obj:
                uname = f"@{user_obj.username}" if user_obj.username else f"ID {user_obj.id}"
            else:
                uname = "Telegram / расход"
            sign = "+" if src is not None else "-"
            api_lines.append(f"• {dt_str} | <b>{sign}{amount} ⭐</b> ({uname})")
    except Exception as e:
        api_error = str(e)

    parts = [
        "⭐ <b>Баланс и транзакции Telegram Stars</b>",
        "",
    ]

    if api_error:
        parts.append(f"⚠️ Не удалось запросить Telegram API: <code>{api_error}</code>")
    else:
        parts.append(f"💰 Расчётный баланс (Telegram API): <b>{net_stars} ⭐</b>")
        parts.append(f"📥 Всего получено: <b>{total_in} ⭐</b> | 📤 Списано/выведено: <b>{total_out} ⭐</b>")
        parts.append("")
        parts.append("<b>Последние транзакции (Telegram API):</b>")
        parts.extend(api_lines if api_lines else ["• Транзакций пока нет."])

    parts.append("")
    parts.append(f"🗄 <b>В базе бота:</b> {db_total} ⭐ (платежей: {db_count})")
    if recent_db:
        for row in recent_db[:5]:
            who = f"@{row['username']}" if row["username"] else f"ID {row['user_id']}"
            parts.append(f"• #{row['id']} | <b>{row['stars']} ⭐</b> — {who} (<code>{row['purpose']}</code>)")

    text = "\n".join(parts)
    if len(text) > 3900:
        text = text[:3900] + "\n..."

    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Обновить", callback_data="adm:stars")
    kb.button(text="⬅️ В админ-панель", callback_data="admin_home")
    kb.adjust(1)

    await call.message.edit_text(text, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "adm:list")
async def list_resources(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    items = await db.get_all_resources()
    if not items:
        await call.message.answer("Список ресурсов пуст.", reply_markup=panel())
        await call.answer()
        return
    lines = ["📋 <b>Все ресурсы в базе:</b>", ""]
    for item in items:
        gname = GAMES.get(item["game"], item["game"])
        lines.append(f"ID <code>{item['id']}</code> | <b>{gname}</b> — {item['title']}\n{item['url']}")
    text = "\n\n".join(lines)
    if len(text) > 3900:
        text = text[:3900] + "\n..."
    await call.message.answer(text, reply_markup=panel(), disable_web_page_preview=True)
    await call.answer()


@router.callback_query(F.data == "adm:add")
async def add_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for key, name in GAMES.items():
        kb.button(text=name, callback_data=f"admgame:{key}")
    kb.button(text="⬅️ Отмена", callback_data="admin_home")
    kb.adjust(2, 2, 1, 1)
    await state.set_state(AddResource.game)
    await call.message.answer("Выбери категорию:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(AddResource.game, F.data.startswith("admgame:"))
async def add_game(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        return
    game = call.data.split(":", 1)[1]
    await state.update_data(game=game)
    await state.set_state(AddResource.title)
    await call.message.answer("Отправь название ресурса:")
    await call.answer()


@router.message(AddResource.title)
async def add_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(title=(message.text or "").strip()[:80])
    await state.set_state(AddResource.description)
    await message.answer("Отправь краткое описание:")


@router.message(AddResource.description)
async def add_description(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(description=(message.text or "").strip()[:500])
    await state.set_state(AddResource.url)
    await message.answer("Отправь ссылку (https://... или https://t.me/...):")


@router.message(AddResource.url)
async def add_url(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    url = (message.text or "").strip()
    if not URL_REGEX.match(url):
        await message.answer("Нужна корректная ссылка (начинающаяся с http:// или https://). Попробуй ещё раз.")
        return
    data = await state.get_data()
    rid = await db.add_resource(data["game"], data["title"], data["description"], url)
    await state.clear()
    await message.answer(f"✅ Ресурс добавлен! ID: <code>{rid}</code>", reply_markup=panel())


@router.callback_query(F.data == "adm:delete")
async def delete_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await state.set_state(DeleteResource.resource_id)
    await call.message.answer("Введи ID ресурса для удаления:")
    await call.answer()


@router.message(DeleteResource.resource_id)
async def delete_finish(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        rid = int((message.text or "").strip())
    except ValueError:
        await message.answer("ID должен быть числом.")
        return
    ok = await db.delete_resource(rid)
    await state.clear()
    await message.answer("✅ Удалено." if ok else "Ресурс с таким ID не найден.", reply_markup=panel())


@router.callback_query(F.data == "adm:edit")
async def edit_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await state.set_state(EditResource.resource_id)
    await call.message.answer("Введи ID ресурса для редактирования:")
    await call.answer()


@router.message(EditResource.resource_id)
async def edit_id(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        rid = int((message.text or "").strip())
    except ValueError:
        await message.answer("ID должен быть числом.")
        return
    await state.update_data(resource_id=rid)
    await state.set_state(EditResource.title)
    await message.answer("Новое название:")


@router.message(EditResource.title)
async def edit_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(title=(message.text or "").strip()[:80])
    await state.set_state(EditResource.description)
    await message.answer("Новое описание:")


@router.message(EditResource.description)
async def edit_description(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(description=(message.text or "").strip()[:500])
    await state.set_state(EditResource.url)
    await message.answer("Новая ссылка:")


@router.message(EditResource.url)
async def edit_url(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    url = (message.text or "").strip()
    if not URL_REGEX.match(url):
        await message.answer("Нужна корректная ссылка (http:// или https://).")
        return
    d = await state.get_data()
    ok = await db.update_resource(d["resource_id"], d["title"], d["description"], url)
    await state.clear()
    await message.answer("✅ Ресурс обновлён." if ok else "Ресурс не найден.", reply_markup=panel())


@router.callback_query(F.data == "adm:source")
async def source_start(call: CallbackQuery, state: FSMContext):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    await state.set_state(AddSource.code)
    await call.message.answer("Введи короткий код источника, например instagram или tiktok (латиница, цифры, _):")
    await call.answer()


@router.message(AddSource.code)
async def source_finish(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    code = (message.text or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{2,24}", code):
        await message.answer("Код: 2–24 символа, только a-z, цифры и _.")
        return
    await db.create_referral_source(code)
    await state.clear()
    me = await message.bot.get_me()
    await message.answer(f"✅ Ссылка создана:\nhttps://t.me/{me.username}?start=ref_{code}", reply_markup=panel())


@router.callback_query(F.data == "adm:stats")
async def show_stats(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("Доступ запрещён", show_alert=True)
        return
    total, today, referred = await db.stats()
    rows = await db.referral_stats()
    stars_total, tx_count = await db.get_stars_summary()
    text = (
        f"📊 Статистика CHEAT HUB\n\n"
        f"👥 Всего пользователей: {total}\n"
        f"🆕 Сегодня: {today}\n"
        f"🔗 По реферальным ссылкам: {referred}\n"
        f"⭐ Получено звёзд: {stars_total} (платежей: {tx_count})\n\n"
        f"Источники:\n" + ("\n".join(f"• {r['code']}: {r['total']}" for r in rows) if rows else "Пока нет ссылок.")
    )
    await call.message.answer(text, reply_markup=panel())
    await call.answer()