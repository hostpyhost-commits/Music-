# KAYAMAT DJ MULTI BOT

Telegram group Voice Chat music bot for Render / GitHub deployment.

## Playback
- Start a group Voice Chat and add the assistant account to the group.
- Send `/play song name` or `.play song name`.
- The bot resolves a direct audio source in metadata-only mode (`download=False`) and passes its URL to PyTgCalls/FFmpeg. It does not download MP3/RAW files to the Render filesystem.
- Controls: `/pause`, `/resume`, `/skip`, `/stop`.
- A track is limited to 15 minutes; one playback per group and no more than one active track per chat.

Only use audio sources you are authorized to access and play, and comply with the source platform's terms. Source availability and compatibility can change; direct URLs may fail or expire.

## Daily owner report
The owner must open the bot and send `/start` once so Telegram allows the DM. At 10:00 PM Asia/Kolkata, the bot attempts to DM `OWNER_ID` with groups that played a song, active playback groups, songs started, host disk used/free, bot folder size, song temporary storage, and process RAM usage. Counters are in memory and reset after a successful report; a Render restart resets that day's counters. Render sleep/restarts/network outages can delay or prevent the scheduled DM. UptimeRobot pings do not guarantee that a free Render instance stays awake.

Disk used/free are host filesystem totals, not the bot's own disk usage. Song temp storage is zero in this build because songs are not saved as files.

## Environment variables
Required: `API_ID`, `API_HASH`, `BOT_TOKEN`, `STRING_SESSION`, `OWNER_ID`, `MONGO_DB_URI`. Optional: `LOG_GROUP_ID`, `RENDER_EXTERNAL_URL`, `PING_INTERVAL`, `PORT`.

Generate `STRING_SESSION` with `python generate_session.py` in a trusted environment. Protect tokens and session strings; never commit them to GitHub.

## Install / run
- Python 3.10
- FFmpeg (included in Dockerfile)
- `pip install -r requirements.txt`
- `python app.py`

A Telegram group Voice Chat must already be active. The assistant user account must be a group member and allowed to join the Voice Chat. MongoDB URI must be configured because the existing bot status/user database uses MongoDB.

## Reliability notes
No code can guarantee zero crashes. This version avoids permanent song downloads, limits track duration, applies per-group command locks, times out source lookup, and cleans up voice calls after the track duration or a stop/skip. Free Render instances can sleep, restart, run out of memory, or lose network access.
