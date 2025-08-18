import os
import json
import logging
import random
import asyncio

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from psycopg2 import pool, Error
from psycopg2.extras import DictCursor

# 環境変数・ロギング設定
load_dotenv()
DEBUG_MODE = os.getenv("DEBUG_MODE", "False").lower() in ("true", "1", "t")
log_level = logging.DEBUG if DEBUG_MODE else logging.INFO
logging.basicConfig(
    level=log_level,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()]
)

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")
THREAD_ID = os.getenv("THREAD_ID")
if not (DISCORD_TOKEN and DATABASE_URL and THREAD_ID):
    logging.error("必要な環境変数が足りません（DISCORD_TOKEN/DATABASE_URL/THREAD_ID）")
    exit(1)
try:
    THREAD_ID = int(THREAD_ID)
except ValueError:
    logging.error("THREAD_IDは数値で指定してください")
    exit(1)

# リアクションID（例）
REACTIONS = {
    "b431": 999999999999999001,
    "b434": 999999999999999002,
    "b435": 999999999999999003,
}
READ_LATER_REACTION_ID = REACTIONS["b434"]
FAVORITE_REACTION_ID = REACTIONS["b435"]
RANDOM_EXCLUDE_ID = REACTIONS["b431"]
SPECIFIC_EXCLUDE_USER = 111111111111111111

# DBコネクションプール
try:
    db_pool = pool.SimpleConnectionPool(
        minconn=1,
        maxconn=10,
        dsn=DATABASE_URL,
        sslmode='require'
    )
    logging.info("Database connection pool initialized.")
except Error as e:
    logging.error(f"Database connection pool initialization error: {e}")
    db_pool = None

def get_db_connection():
    if db_pool:
        try:
            return db_pool.getconn()
        except Error as e:
            logging.error(f"Error getting database connection: {e}")
    return None

def release_db_connection(conn):
    if db_pool and conn:
        try:
            db_pool.putconn(conn)
        except Error as e:
            logging.error(f"Error releasing database connection: {e}")

def initialize_db():
    conn = get_db_connection()
    if not conn:
        return
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS messages (
                    id SERIAL PRIMARY KEY,
                    message_id BIGINT NOT NULL UNIQUE,
                    thread_id BIGINT NOT NULL,
                    author_id BIGINT NOT NULL,
                    reactions JSONB DEFAULT '{}',
                    content TEXT
                )
            """)
            conn.commit()
            logging.info("Database initialized successfully.")
    except Error as e:
        logging.error(f"Error initializing tables: {e}")
    finally:
        release_db_connection(conn)

initialize_db()

intents = discord.Intents.default()
intents.message_content = True
intents.messages = True
intents.reactions = True
intents.guilds = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

last_chosen_authors = {}

async def safe_fetch_message(channel, message_id):
    try:
        return await channel.fetch_message(message_id)
    except (discord.NotFound, discord.HTTPException):
        return None

async def ensure_message_in_db(message):
    if not message:
        return
    await asyncio.to_thread(_ensure_message_in_db_sync, message)

def _ensure_message_in_db_sync(message):
    conn = get_db_connection()
    if not conn:
        return
    try:
        with conn.cursor(cursor_factory=DictCursor) as cur:
            cur.execute("SELECT id FROM messages WHERE message_id = %s", (message.id,))
            if cur.fetchone():
                return
            cur.execute("""
                INSERT INTO messages (message_id, thread_id, author_id, content)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT DO NOTHING
            """, (message.id, message.channel.id, message.author.id, message.content))
            conn.commit()
    except Error as e:
        logging.error(f"Error ensuring message in DB: {e}")
    finally:
        release_db_connection(conn)

async def update_reactions_in_db(message_id, emoji_id, user_id, add=True):
    await asyncio.to_thread(_update_reactions_in_db_sync, message_id, emoji_id, user_id, add)

def _update_reactions_in_db_sync(message_id, emoji_id, user_id, add=True):
    conn = get_db_connection()
    if not conn:
        return
    try:
        with conn.cursor(cursor_factory=DictCursor) as cur:
            cur.execute("SELECT reactions FROM messages WHERE message_id = %s", (message_id,))
            row = cur.fetchone()
            if not row:
                return
            reactions = row['reactions'] or {}
            if isinstance(reactions, str):
                try:
                    reactions = json.loads(reactions)
                except json.JSONDecodeError:
                    reactions = {}
            str_emoji_id = str(emoji_id)
            user_list = reactions.get(str_emoji_id, [])
            if add:
                if user_id not in user_list:
                    user_list.append(user_id)
            else:
                if user_id in user_list:
                    user_list.remove(user_id)
            reactions[str_emoji_id] = user_list
            new_json = json.dumps(reactions)
            cur.execute("""
                UPDATE messages
                SET reactions = %s
                WHERE message_id = %s
            """, (new_json, message_id))
            conn.commit()
    except Error as e:
        logging.error(f"Error updating reactions in DB: {e}")
    finally:
        release_db_connection(conn)

def user_reacted(msg, reaction_id, user_id):
    reaction_data = msg.get('reactions', {})
    if isinstance(reaction_data, str):
        try:
            reaction_data = json.loads(reaction_data)
        except json.JSONDecodeError:
            reaction_data = {}
    return (user_id in reaction_data.get(str(reaction_id), []))

async def get_random_message(thread_id, filter_func=None, button_name="N/A"):
    return await asyncio.to_thread(_get_random_message_sync, thread_id, filter_func, button_name)

def _get_random_message_sync(thread_id, filter_func=None, button_name="N/A"):
    conn = get_db_connection()
    if not conn:
        return None
    try:
        with conn.cursor(cursor_factory=DictCursor) as cur:
            cur.execute("SELECT * FROM messages WHERE thread_id = %s", (thread_id,))
            rows = cur.fetchall()
            for m in rows:
                if m['reactions'] is None:
                    m['reactions'] = {}
                elif isinstance(m['reactions'], str):
                    try:
                        m['reactions'] = json.loads(m['reactions']) or {}
                    except json.JSONDecodeError:
                        m['reactions'] = {}
            if filter_func:
                rows = [row for row in rows if filter_func(row)]
            if not rows:
                return None
            return random.choice(rows)
    except Error as e:
        logging.error(f"Error fetching random message: {e}")
        return None
    finally:
        release_db_connection(conn)

class CombinedView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def get_author_name(self, author_id):
        user = bot.get_user(author_id) or await bot.fetch_user(author_id)
        return user.display_name if user else f"UnknownUser({author_id})"

    async def handle_selection(self, interaction, random_message, user_id):
        if random_message:
            last_chosen_authors[user_id] = random_message['author_id']
            author_name = await self.get_author_name(random_message['author_id'])
            await interaction.channel.send(
                f"{interaction.user.mention} さんには、{author_name} さんの投稿がおすすめだよ！\n"
                f"https://discord.com/channels/{interaction.guild_id}/{THREAD_ID}/{random_message['message_id']}"
            )
        else:
            await interaction.channel.send(
                f"{interaction.user.mention} さん、該当する投稿がありませんでした。リアクションを見直してみてください！"
            )
        await send_panel(interaction.channel)

    # 各ボタンのコールバックは用途に応じて追加

current_panel_message_id = None

async def send_panel(channel):
    global current_panel_message_id
    if current_panel_message_id:
        try:
            old_msg = await channel.fetch_message(current_panel_message_id)
            await old_msg.delete()
        except Exception:
            pass
    embed = create_panel_embed()
    view = CombinedView()
    sent_msg = await channel.send(embed=embed, view=view)
    current_panel_message_id = sent_msg.id

def create_panel_embed():
    embed = discord.Embed(
        title="漫画ルーレット",
        description=(
            "ボタンを押して漫画を選んでください！\n\n"
            "🔵：自分の b431 を除外しない\n"
            "🔴：自分の b431 を除外する\n\n"
            "ランダム／あとで読む／お気に入り…等の説明"
        ),
        color=0xFF69B4
    )
    return embed

if __name__ == "__main__":
    if DISCORD_TOKEN:
        try:
            bot.run(DISCORD_TOKEN)
        except Exception as e:
            logging.error(f"Error starting the bot: {e}")
        finally:
            if db_pool:
                db_pool.closeall()
                logging.info("Closed all database connections.")
    else:
        logging.error("DISCORD_TOKEN が設定されていません。")
