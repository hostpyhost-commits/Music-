"""Daily owner DM report at 22:00 Asia/Kolkata."""
import asyncio
import os
import shutil
from datetime import datetime, time as dt_time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import daily_stats
import config
from clients import bot, LOGGER

IST = ZoneInfo("Asia/Kolkata")


def _bytes(value: int) -> str:
    n = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


def _memory_usage() -> str:
    try:
        import psutil
        return _bytes(psutil.Process(os.getpid()).memory_info().rss)
    except Exception:
        return "unavailable"


async def send_daily_report():
    if not config.OWNER_ID:
        LOGGER.warning("OWNER_ID missing; daily report cannot be sent")
        return
    stats = daily_stats.snapshot()
    disk = shutil.disk_usage("/")
    app_dir = Path(__file__).resolve().parent
    try:
        app_size = sum(p.stat().st_size for p in app_dir.rglob("*") if p.is_file())
    except Exception:
        app_size = 0
    temp_size = 0  # song audio is not written to disk by this build
    now = datetime.now(IST).strftime("%d-%m-%Y %I:%M %p")
    message = (
        "📊 **KAYAMAT DJ — DAILY REPORT**\n"
        f"🗓️ Date: `{now}` (IST)\n\n"
        f"👥 Groups played in today: **{stats['groups_played']}**\n"
        f"🟢 Active playback groups now: **{stats['active_now']}**\n"
        f"🎵 Songs started today: **{stats['songs']}**\n\n"
        f"💾 Render disk used: **{_bytes(disk.used)}**\n"
        f"🆓 Render disk free: **{_bytes(disk.free)}**\n"
        f"📦 Bot folder size: **{_bytes(app_size)}**\n"
        f"🧹 Song temp storage: **{_bytes(temp_size)}** (no song files saved)\n"
        f"🧠 Bot RAM in use: **{_memory_usage()}**\n\n"
        "ℹ️ Disk used/free is the host filesystem total, not only this bot."
    )
    try:
        await bot.send_message(config.OWNER_ID, message)
        daily_stats.reset()
    except Exception as exc:
        LOGGER.warning("Daily report DM failed: %s", exc)


async def daily_report_loop():
    while True:
        now = datetime.now(IST)
        target = datetime.combine(now.date(), dt_time(hour=22, minute=0), tzinfo=IST)
        if target <= now:
            target += timedelta(days=1)
        await asyncio.sleep((target - now).total_seconds())
        await send_daily_report()
