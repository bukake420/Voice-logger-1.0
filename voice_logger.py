# voice_logger.py — simple join-only voice logger (Background Worker)
# Service type: Background Worker (Render)

import os, sys, asyncio, logging
from typing import Optional, Set
import discord
from discord import Intents

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
log = logging.getLogger("voice-logger")

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    log.error("DISCORD_TOKEN env var is not set.")
    sys.exit(1)

_guild_allowlist: Optional[Set[int]] = None
_raw = os.getenv("GUILD_ALLOWLIST")
if _raw:
    try:
        _guild_allowlist = {int(x.strip()) for x in _raw.split(",") if x.strip()}
    except Exception:
        log.warning("Invalid GUILD_ALLOWLIST format, ignoring.")

intents = Intents.default()
intents.guilds = True
intents.voice_states = True
client = discord.Client(intents=intents)

initial_seen_in_voice: Set[tuple[int, int]] = set()

@client.event
async def on_ready():
    initial_seen_in_voice.clear()
    for guild in client.guilds:
        try:
            for member in guild.members:
                if member.voice and member.voice.channel:
                    initial_seen_in_voice.add((guild.id, member.id))
        except Exception:
            pass
    log.info(f"Logged in as {client.user} (voice logger)")

def allowed_guild(gid: int) -> bool:
    return True if _guild_allowlist is None else gid in _guild_allowlist

@client.event
async def on_voice_state_update(member, before, after):
    if member.bot:
        return
    if not allowed_guild(member.guild.id):
        return
    if before.channel is None and after.channel is not None:
        key = (member.guild.id, member.id)
        if key in initial_seen_in_voice:
            initial_seen_in_voice.discard(key)
            return
        log.info(f"🔔 {member.display_name} joined '{after.channel.name}' in '{member.guild.name}'")

async def main():
    try:
        await client.start(TOKEN)
    except KeyboardInterrupt:
        await client.close()
    except Exception as e:
        log.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == '__main__':
    asyncio.run(main())
