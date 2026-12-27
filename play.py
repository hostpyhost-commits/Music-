"""KAYAMAT DJ MULTI BOT: direct audio-source playback with no song-file downloads.

Use only sources you are authorized to access and play. yt-dlp is used in
metadata-only mode to resolve a playable audio URL; audio is passed to FFmpeg /
PyTgCalls directly. No MP3/RAW copy is written to Render's disk.
"""
import asyncio
import time
from pyrogram import filters
from pyrogram.types import Message

import config
import botstate
import music_queue
import daily_stats
from clients import bot, assistant, call_py, LOGGER

try:
    from pytgcalls.types import AudioPiped
except Exception as exc:
    AudioPiped = None
    LOGGER.error("PyTgCalls AudioPiped import failed: %s", exc)

try:
    from assistant_join import ensure_assistant_in_chat
except Exception:
    ensure_assistant_in_chat = None

try:
    import yt_dlp
except Exception as exc:
    yt_dlp = None
    LOGGER.error("yt-dlp import failed: %s", exc)

MAX_QUEUE = 5
MAX_TRACK_SECONDS = 60 * 15
PLAY_LOCKS: dict[int, asyncio.Lock] = {}
END_TASKS: dict[int, asyncio.Task] = {}
END_AT: dict[int, float] = {}
PAUSED_REMAINING: dict[int, float] = {}


def _lock(chat_id: int) -> asyncio.Lock:
    return PLAY_LOCKS.setdefault(chat_id, asyncio.Lock())


def _resolve_audio(query: str) -> dict:
    """Resolve one audio URL only; download=False prevents song files on disk."""
    if yt_dlp is None:
        raise RuntimeError("yt-dlp install nahi hai; requirements.txt install karo.")
    opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
        "skip_download": True,
        "cachedir": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch1:{query}", download=False)
        if info and "entries" in info:
            info = next((entry for entry in info["entries"] if entry), None)
        if not info or not info.get("url"):
            raise RuntimeError("Is naam ka playable audio source nahi mila.")
        duration = int(info.get("duration") or 0)
        if duration <= 0:
            duration = MAX_TRACK_SECONDS
        if duration > MAX_TRACK_SECONDS:
            raise RuntimeError("Track 15 minute se lamba hai; chhota version search karo.")
        return {
            "url": info["url"],
            "title": info.get("title") or query,
            "duration": duration,
            "webpage_url": info.get("webpage_url", ""),
        }


async def _cancel_end_task(chat_id: int):
    task = END_TASKS.pop(chat_id, None)
    END_AT.pop(chat_id, None)
    if task and task is not asyncio.current_task():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


async def _end_after(chat_id: int, seconds: float):
    try:
        await asyncio.sleep(max(1, seconds))
        await _stop_playback(chat_id, announce=False)
    except asyncio.CancelledError:
        raise
    except Exception:
        LOGGER.exception("Playback end timer failed for %s", chat_id)


async def _schedule_end(chat_id: int, seconds: float):
    await _cancel_end_task(chat_id)
    PAUSED_REMAINING.pop(chat_id, None)
    END_AT[chat_id] = time.monotonic() + seconds
    END_TASKS[chat_id] = asyncio.create_task(_end_after(chat_id, seconds))


async def _stop_playback(chat_id: int, announce: bool = False):
    await _cancel_end_task(chat_id)
    PAUSED_REMAINING.pop(chat_id, None)
    try:
        await call_py.leave_group_call(chat_id)
    except Exception as exc:
        LOGGER.debug("leave_group_call(%s): %s", chat_id, exc)
    music_queue.clear(chat_id)
    daily_stats.mark_inactive(chat_id)
    if announce:
        try:
            await bot.send_message(chat_id, "⏹️ Music stopped. Voice Chat se leave kar diya.")
        except Exception:
            pass


@bot.on_message(filters.group & filters.command(["start"], prefixes=["/", "."]))
async def start_handler(_, message: Message):
    await message.reply_text(
        "🎧 **KAYAMAT DJ MULTI BOT**\n\n"
        "Song name: `/play song name`\n"
        "Controls: `/pause` `/resume` `/skip` `/stop`"
    )


@bot.on_message(filters.group & filters.command(["id"], prefixes=["/", "."]))
async def id_handler(_, message: Message):
    await message.reply_text(f"**Chat ID:** `{message.chat.id}`")


@bot.on_message(filters.group & filters.command(["play"], prefixes=["/", "."]))
async def play_handler(_, message: Message):
    if not botstate.is_enabled():
        return
    if AudioPiped is None:
        return await message.reply_text("❌ PyTgCalls AudioPiped load nahi hua. Dependencies check karo.")
    query = " ".join(message.command[1:]).strip() if len(message.command) > 1 else ""
    if not query:
        return await message.reply_text("🎵 Aise use karo: `/play Kesariya Arijit Singh`")

    chat_id = message.chat.id
    async with _lock(chat_id):
        status = await message.reply_text("🔎 Song source search ho raha hai...")
        try:
            track = await asyncio.wait_for(asyncio.to_thread(_resolve_audio, query), timeout=45)
            if ensure_assistant_in_chat:
                joined, _ = await ensure_assistant_in_chat(chat_id)
                if not joined:
                    raise RuntimeError("Assistant account ko group mein add karo aur Voice Chat access do.")
            else:
                await assistant.get_chat(chat_id)

            await _stop_playback(chat_id)
            # URL is fed to PyTgCalls/FFmpeg directly; no local audio file is made.
            await call_py.join_group_call(chat_id, AudioPiped(track["url"]))
            music_queue.set_now_playing(chat_id, {
                "title": track["title"],
                "requested_by": message.from_user.id if message.from_user else 0,
            })
            daily_stats.record_song(chat_id)
            await _schedule_end(chat_id, track["duration"])
            await status.edit_text(
                f"🎶 **Now Playing**\n{track['title']}\n\n"
                "Direct audio playback • No permanent MP3/RAW download\n"
                "`.pause` • `.resume` • `.skip` • `.stop`"
            )
        except asyncio.TimeoutError:
            await status.edit_text("⌛ Song source search timeout ho gaya. Dobara try karo.")
        except Exception as exc:
            LOGGER.exception("Playback failed")
            await _stop_playback(chat_id)
            await status.edit_text(f"❌ **Play nahi ho paya:** `{str(exc)[:500]}`")


@bot.on_message(filters.group & filters.command(["pause"], prefixes=["/", "."]))
async def pause_handler(_, message: Message):
    chat_id = message.chat.id
    try:
        await call_py.pause_stream(chat_id)
        end_at = END_AT.get(chat_id)
        if end_at:
            PAUSED_REMAINING[chat_id] = max(1, end_at - time.monotonic())
            await _cancel_end_task(chat_id)
        music_queue.set_state(chat_id, "paused")
        await message.reply_text("⏸️ Music paused.")
    except Exception as exc:
        await message.reply_text(f"❌ Pause nahi hua: `{str(exc)[:250]}`")


@bot.on_message(filters.group & filters.command(["resume"], prefixes=["/", "."]))
async def resume_handler(_, message: Message):
    chat_id = message.chat.id
    try:
        await call_py.resume_stream(chat_id)
        remaining = PAUSED_REMAINING.pop(chat_id, None)
        if remaining:
            await _schedule_end(chat_id, remaining)
        music_queue.set_state(chat_id, "playing")
        await message.reply_text("▶️ Music resumed.")
    except Exception as exc:
        await message.reply_text(f"❌ Resume nahi hua: `{str(exc)[:250]}`")


@bot.on_message(filters.group & filters.command(["stop", "skip"], prefixes=["/", "."]))
async def stop_handler(_, message: Message):
    await _stop_playback(message.chat.id)
    await message.reply_text("⏹️ Music stopped. Voice Chat se leave kar diya.")


@bot.on_message(filters.group & filters.command(["on"], prefixes=["/", "."]))
async def on_handler(_, message: Message):
    if message.from_user and message.from_user.id == config.OWNER_ID:
        botstate.set_enabled(True)
        import db
        await db.set_bot_status(True)
        await message.reply_text("✅ KAYAMAT DJ ON")


@bot.on_message(filters.group & filters.command(["off"], prefixes=["/", "."]))
async def off_handler(_, message: Message):
    if message.from_user and message.from_user.id == config.OWNER_ID:
        botstate.set_enabled(False)
        import db
        await db.set_bot_status(False)
        await message.reply_text("🔕 KAYAMAT DJ OFF")
