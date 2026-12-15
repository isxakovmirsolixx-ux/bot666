import os
import aiosqlite
from pathlib import Path

DB_PATH = Path(__file__).with_name("cheat_hub.sqlite3")

# Подставьте сюда свою ссылку на платный чит (или задайте PAID_CHEAT_URL в .env)
PAID_CHEAT_URL = (os.getenv("PAID_CHEAT_URL") or "https://t.me/your_paid_cheat_link").strip()

INITIAL_RESOURCES = [
    (
        "roblox_pc",
        "Xeno Executor (Roblox PC)",
        "Исполнитель скриптов для Roblox на ПК.",
        "https://www.xeno.onl/executor"
    ),
    (
        "roblox_android",
        "Delta Executor Android (Roblox Mobile)",
        "Версия Delta Executor для Roblox на Android.",
        "https://deltaexploits.gg/delta-executor-android"
    ),
    (
        "minecraft",
        "New Launchers (Minecraft PC)",
        "Подборка лаунчеров и сборок для Minecraft на ПК.",
        "https://t.me/newlaunchers"
    ),
    (
        "cs16",
        "ExLoader CS 1.6",
        "Софт и сборки для Counter-Strike 1.6.",
        "https://exloader.net/tree/games/cs16/"
    ),
    (
        "cs2",
        "CS2 Aim / WH Build",
        "Сборка Counter-Strike 2 с функциями Aim и WH.",
        "https://cs16-go.ru/build/counter-strike-2/cs2-s-chitami-aim-wh"
    ),
    (
        "paid_all_games",
        "Платный чит на все игры (VIP)",
        "Доступ выдаётся после оплаты звёздами (от 1 ⭐).",
        PAID_CHEAT_URL
    ),
]


async def init_db():
    async with aiosqlite.connect(DB_PATH) as con:
        await con.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            language TEXT,
            ref_source TEXT,
            joined_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS resources(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            url TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS favorites(
            user_id INTEGER,
            resource_id INTEGER,
            PRIMARY KEY(user_id, resource_id)
        );
        CREATE TABLE IF NOT EXISTS referral_sources(
            code TEXT PRIMARY KEY,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS referrals(
            source_code TEXT,
            user_id INTEGER UNIQUE,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS paid_access(
            user_id INTEGER PRIMARY KEY,
            stars_paid INTEGER NOT NULL,
            unlocked_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS star_donations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT,
            purpose TEXT NOT NULL,
            stars INTEGER NOT NULL,
            telegram_charge_id TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
        await con.execute("UPDATE resources SET game='roblox_pc' WHERE game='roblox'")

        cur = await con.execute("SELECT COUNT(*) FROM resources")
        count = (await cur.fetchone())[0]
        if count == 0:
            for game, title, desc, url in INITIAL_RESOURCES:
                await con.execute(
                    "INSERT INTO resources(game, title, description, url) VALUES(?, ?, ?, ?)",
                    (game, title, desc, url)
                )
        else:
            cur_paid = await con.execute("SELECT COUNT(*) FROM resources WHERE game='paid_all_games'")
            if (await cur_paid.fetchone())[0] == 0:
                await con.execute(
                    "INSERT INTO resources(game, title, description, url) VALUES(?, ?, ?, ?)",
                    (
                        "paid_all_games",
                        "Платный чит на все игры (VIP)",
                        "Доступ выдаётся после оплаты звёздами (от 1 ⭐).",
                        PAID_CHEAT_URL,
                    )
                )
        await con.commit()


async def has_paid_cheat_access(user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT 1 FROM paid_access WHERE user_id=?", (user_id,))
        return bool(await cur.fetchone())


async def grant_paid_cheat_access(user_id: int, stars_paid: int):
    async with aiosqlite.connect(DB_PATH) as con:
        await con.execute(
            """INSERT INTO paid_access(user_id, stars_paid) VALUES(?, ?)
               ON CONFLICT(user_id) DO UPDATE SET stars_paid = stars_paid + excluded.stars_paid""",
            (user_id, stars_paid)
        )
        await con.commit()


async def record_star_payment(user_id: int, username: str | None, purpose: str, stars: int, charge_id: str | None):
    async with aiosqlite.connect(DB_PATH) as con:
        await con.execute(
            """INSERT INTO star_donations(user_id, username, purpose, stars, telegram_charge_id)
               VALUES(?, ?, ?, ?, ?)""",
            (user_id, username, purpose, stars, charge_id)
        )
        await con.commit()


async def get_stars_summary():
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT COALESCE(SUM(stars), 0), COUNT(*) FROM star_donations")
        total_stars, tx_count = await cur.fetchone()
        return int(total_stars), int(tx_count)


async def get_recent_star_donations(limit: int = 10):
    async with aiosqlite.connect(DB_PATH) as con:
        con.row_factory = aiosqlite.Row
        cur = await con.execute(
            """SELECT id, user_id, username, purpose, stars, created_at
               FROM star_donations
               ORDER BY id DESC
               LIMIT ?""",
            (limit,)
        )
        return [dict(x) for x in await cur.fetchall()]


async def add_user(user_id, username, ref_source=None):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,))
        exists = await cur.fetchone()
        if exists:
            return False
        valid_source = None
        if ref_source:
            cur = await con.execute("SELECT 1 FROM referral_sources WHERE code=?", (ref_source,))
            if await cur.fetchone():
                valid_source = ref_source
        await con.execute(
            "INSERT INTO users(user_id, username, language, ref_source) VALUES(?, ?, NULL, ?)",
            (user_id, username, valid_source)
        )
        await con.commit()
        return True


async def get_language(user_id):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT language FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if not row:
            return None
        return row[0]


async def set_language(user_id, lang):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,))
        if await cur.fetchone():
            await con.execute("UPDATE users SET language=? WHERE user_id=?", (lang, user_id))
        else:
            await con.execute("INSERT INTO users(user_id, language) VALUES(?, ?)", (user_id, lang))
        await con.commit()


async def add_resource(game, title, description, url):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute(
            "INSERT INTO resources(game, title, description, url) VALUES(?, ?, ?, ?)",
            (game, title, description, url)
        )
        await con.commit()
        return cur.lastrowid


async def delete_resource(resource_id):
    async with aiosqlite.connect(DB_PATH) as con:
        await con.execute("DELETE FROM favorites WHERE resource_id=?", (resource_id,))
        cur = await con.execute("DELETE FROM resources WHERE id=?", (resource_id,))
        await con.commit()
        return cur.rowcount > 0


async def update_resource(resource_id, title, description, url):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute(
            "UPDATE resources SET title=?, description=?, url=? WHERE id=?",
            (title, description, url, resource_id)
        )
        await con.commit()
        return cur.rowcount > 0


async def get_resources(game):
    async with aiosqlite.connect(DB_PATH) as con:
        con.row_factory = aiosqlite.Row
        cur = await con.execute("SELECT * FROM resources WHERE game=? ORDER BY id DESC", (game,))
        return [dict(x) for x in await cur.fetchall()]


async def get_all_resources():
    async with aiosqlite.connect(DB_PATH) as con:
        con.row_factory = aiosqlite.Row
        cur = await con.execute("SELECT * FROM resources ORDER BY game, id DESC")
        return [dict(x) for x in await cur.fetchall()]


async def get_favorites(user_id):
    async with aiosqlite.connect(DB_PATH) as con:
        con.row_factory = aiosqlite.Row
        cur = await con.execute(
            """SELECT r.* FROM resources r
               JOIN favorites f ON r.id = f.resource_id
               WHERE f.user_id = ?
               ORDER BY r.id DESC""",
            (user_id,)
        )
        return [dict(x) for x in await cur.fetchall()]


async def toggle_favorite(user_id, resource_id):
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute(
            "SELECT 1 FROM favorites WHERE user_id=? AND resource_id=?",
            (user_id, resource_id)
        )
        if await cur.fetchone():
            await con.execute(
                "DELETE FROM favorites WHERE user_id=? AND resource_id=?",
                (user_id, resource_id)
            )
            saved = False
        else:
            await con.execute(
                "INSERT OR IGNORE INTO favorites(user_id, resource_id) VALUES(?, ?)",
                (user_id, resource_id)
            )
            saved = True
        await con.commit()
        return saved


async def create_referral_source(code):
    async with aiosqlite.connect(DB_PATH) as con:
        await con.execute("INSERT OR IGNORE INTO referral_sources(code) VALUES(?)", (code,))
        await con.commit()


async def count_referral(code, user_id):
    async with aiosqlite.connect(DB_PATH) as con:
        await con.execute(
            "INSERT OR IGNORE INTO referrals(source_code, user_id) VALUES(?, ?)",
            (code, user_id)
        )
        await con.commit()


async def referral_stats():
    async with aiosqlite.connect(DB_PATH) as con:
        con.row_factory = aiosqlite.Row
        cur = await con.execute(
            """SELECT s.code, COUNT(r.user_id) AS total
               FROM referral_sources s
               LEFT JOIN referrals r ON s.code = r.source_code
               GROUP BY s.code
               ORDER BY total DESC"""
        )
        return [dict(x) for x in await cur.fetchall()]


async def stats():
    async with aiosqlite.connect(DB_PATH) as con:
        cur = await con.execute("SELECT COUNT(*) FROM users")
        total = (await cur.fetchone())[0]
        cur = await con.execute("SELECT COUNT(*) FROM users WHERE date(joined_at)=date('now')")
        today = (await cur.fetchone())[0]
        cur = await con.execute("SELECT COUNT(*) FROM referrals")
        referred = (await cur.fetchone())[0]
        return total, today, referred