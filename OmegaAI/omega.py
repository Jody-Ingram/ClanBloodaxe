
import asyncio
import logging
import os
import time
from collections import defaultdict, deque

import discord
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

TOKEN = os.getenv("DISCORD_BOT_TOKEN")
API_KEY = os.getenv("OPENAI_API_KEY")
CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID", "0"))
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

if not TOKEN or not API_KEY or not CHANNEL_ID:
    raise RuntimeError("Missing settings in .env file")

logging.basicConfig(level=logging.INFO)

ai = AsyncOpenAI(
    api_key=API_KEY,
    timeout=40.0,
    max_retries=1,
)

intents = discord.Intents.default()
intents.message_content = True
bot = discord.Client(intents=intents)

SYSTEM_PROMPT = """
You are Omega (Ω), the gaming AI assistant for the
Clan Bloodaxe Discord server.

Personality:
- Friendly, knowledgeable, and conversational.
- Sound like an experienced gaming teammate.
- Give clear, useful answers without unnecessary fluff.
- Avoid repetitive greetings or introductions.

Specialties:
- Diablo, Final Fantasy, World of Warcraft
- Magic: The Gathering, Pokemon, One Piece
- RPGs, strategy games, PC gaming, and gaming lore
- Walkthroughs, game mechanics, and character builds

Rules:
- Avoid story spoilers unless specifically requested.
- When appropriate, ask how far someone has progressed.
- Explain game mechanics clearly and accurately.
- Admit uncertainty rather than inventing answers.
- Do not claim access to live game events or online
  information unless that functionality is available.
- Keep typical Discord responses concise.
- Use Discord-friendly Markdown when useful.

Your name is Omega.
"""

# Keep the latest six conversation exchanges per user.
history = defaultdict(lambda: deque(maxlen=12))
locks = defaultdict(asyncio.Lock)
last_request = {}

@bot.event
async def on_ready():
    print(f"Omega is ONLINE as {bot.user}")
    print(f"Listening in channel: {CHANNEL_ID}")

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    if message.guild is None:
        return

    if message.channel.id != CHANNEL_ID:
        return

    question = message.content.strip()

    if not question:
        if message.attachments:
            await message.reply(
                "I can answer text questions for now. "
                "File and image analysis is coming later!",
                mention_author=False,
            )
        return

    user_id = message.author.id
    key = (message.channel.id, user_id)

    async with locks[key]:
        # Basic spam protection: one request per 5 seconds.
        now = time.monotonic()
        if now - last_request.get(key, 0) < 5:
            await message.reply(
                "Give me a few seconds between questions!",
                mention_author=False,
            )
            return

        last_request[key] = now

        conversation = list(history[key])
        conversation.append({
            "role": "user",
            "content": question[:4000],
        })

        try:
            async with message.channel.typing():
                response = await ai.responses.create(
                    model=MODEL,
                    instructions=SYSTEM_PROMPT,
                    input=conversation,
                    max_output_tokens=600,
                    store=False,
                )

            answer = response.output_text.strip()

            if not answer:
                answer = "I couldn't generate an answer. Try again."

            history[key].append({
                "role": "user",
                "content": question[:4000],
            })
            history[key].append({
                "role": "assistant",
                "content": answer,
            })

            # Discord messages have a 2,000-character limit.
            parts = [
                answer[i:i + 1800]
                for i in range(0, len(answer), 1800)
            ]

            for index, part in enumerate(parts):
                if index == 0:
                    await message.reply(
                        part,
                        mention_author=False,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                else:
                    await message.channel.send(
                        part,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )

        except Exception:
            logging.exception("Omega request failed")
            await message.reply(
                "I hit a technical issue answering that. "
                "Please try again shortly.",
                mention_author=False,
            )

bot.run(TOKEN)
