# voice_logger.py — posts a message in a specific text channel when someone joins voice
# Run as a background worker (no web port required)
# Env vars required:
#   DISCORD_TOKEN   — your bot token
#   LOG_CHANNEL_ID  — the text channel ID to post join messages into (as an integer string)

import os
import asyncio
import logging
import sys
from typing import Set

import discord
from discord.ext import commands

# ---------- Logging ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
log = logging.getLogger("voice-logger")

TOKEN = os.getenv("DISCORD_TOKEN")
CHANNEL_ID_STR = os.getenv("LOG_CHANNEL_ID")

if not TOKEN:
    log.error("DISCORD_TOKEN is missing. Set it in your environment variables.")
    sys.exit(1)

LOG_CHANNEL_ID = None
if CHANNEL_ID_STR:
    try:
        LOG_CHANNEL_ID = int(CHANNEL_ID_STR)
    except ValueError:
        log.error("LOG_CHANNEL_ID must be an integer. Got: %r", CHANNEL_ID_STR)
        sys.exit(1)
else:
    log.error("LOG_CHANNEL_ID is missing. Set it in your environment variables.")
    sys.exit(1)

# ---------- Intents ----------
intents = discord.Intents.none()
intents.guilds = True
intents.voice_states = True
intents.members = True  # needed to see display names reliably

bot = commands.Bot(command_prefix=".", intents=intents, help_command=None)

# Track members present at startup so we don't announce them immediately.
initial_seen: Set[int] = set()

async def _populate_initial_seen():
    initial_seen.clear()
    for g in bot.guilds:
        # members may not be chunked yet; request chunks
        try:
            await g.chunk(cache=True)
        except Exception:
            pass
        for m in g.members:
            if m.voice and m.voice.channel:
                initial_seen.add(m.id)

@bot.event
async def on_ready():
    await _populate_initial_seen()
    log.info("Logged in as %s (voice logger)", bot.user)

async def _send_log_message(content: str):
    channel = bot.get_channel(LOG_CHANNEL_ID)
    if channel is None:
        # try fetch if not in cache yet
        try:
            channel = await bot.fetch_channel(LOG_CHANNEL_ID)
        except Exception as e:
            log.error("Could not fetch log channel %s: %s", LOG_CHANNEL_ID, e)
            return
    try:
        await channel.send(content)
    except Exception as e:
        log.error("Failed to send message to channel %s: %s", LOG_CHANNEL_ID, e)

@bot.event
async def on_guild_join(guild: discord.Guild):
    # In case the bot is invited while users are already in voice
    # refresh initial seen for this guild
    try:
        await guild.chunk(cache=True)
    except Exception:
        pass
    for m in guild.members:
        if m.voice and m.voice.channel:
            initial_seen.add(m.id)

@bot.event
async def on_voice_state_update(member: discord.Member,
                                before: discord.VoiceState,
                                after: discord.VoiceState):
    # Only react to joins (before.channel is None, after.channel is not None)
    if member.bot:
        return
    if before.channel is not None or after.channel is None:
        return

    # Skip users who were already in a voice channel when the bot started
    if member.id in initial_seen:
        # Remove so future joins will be announced
        initial_seen.discard(member.id)
        return

    # Build a clean message without showing user ID
    display = member.display_name or member.name
    vch_name = after.channel.name if after.channel else "a voice channel"
    msg = f"📢 **{display}** joined **{vch_name}**"

    # Post it to the configured text channel
    await _send_log_message(msg)

def main():
    bot.run(TOKEN)

if __name__ == "__main__":
    main()
