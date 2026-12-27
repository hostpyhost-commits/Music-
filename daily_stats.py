"""Lightweight in-memory daily counters; no audio or report files are stored."""
from datetime import datetime, timezone

_song_count = 0
_groups_played: set[int] = set()
_active_groups: set[int] = set()


def record_song(chat_id: int):
    global _song_count
    _song_count += 1
    _groups_played.add(chat_id)
    _active_groups.add(chat_id)


def mark_inactive(chat_id: int):
    _active_groups.discard(chat_id)


def snapshot():
    return {
        "songs": _song_count,
        "groups_played": len(_groups_played),
        "active_now": len(_active_groups),
    }


def reset():
    global _song_count
    _song_count = 0
    _groups_played.clear()
    # Keep currently playing chats visible in the next report too.
