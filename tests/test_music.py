"""Headless tests for the music module (SPEC §8).

No audio device is required: the player degrades to silence, and the
duration estimator is tested on synthetic constant-bitrate MP3 bytes.
Dummy SDL drivers are set before any pygame import, per suite rule.
"""

from __future__ import annotations

import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

from pathlib import Path

import neon_snake.music as nsm


def _syncsafe(value: int) -> bytes:
    """Encode an ID3v2 size as 4 syncsafe bytes (7 bits each)."""
    return bytes(
        ((value >> 21) & 0x7F, (value >> 14) & 0x7F, (value >> 7) & 0x7F, value & 0x7F)
    )


def _fake_cbr_mp3(seconds: float, mpeg1: bool = True, bitrate_idx: int = 11) -> bytes:
    """Synthesize a CBR Layer-III MP3 with a declared-size ID3v2 tag."""
    tag_size = 256
    id3 = b"ID3\x04\x00\x00" + _syncsafe(tag_size) + b"\x00" * tag_size
    sync2 = 0xFB if mpeg1 else 0xF3  # MPEG1 resp. MPEG2; both Layer III
    frame = bytes((0xFF, sync2, (bitrate_idx << 4) | 0x05, 0x00))
    table = nsm._BITRATES_V1_L3 if mpeg1 else nsm._BITRATES_V2_L3
    kbps = table[bitrate_idx]
    payload = bytes(int(kbps * 1000 / 8 * seconds))
    return id3 + frame + payload


def test_estimate_duration_cbr_mpeg1(tmp_path: Path) -> None:
    path = tmp_path / "tone.mp3"
    # MPEG1 Layer III, bitrate id 11 = 192 kbps, 10 s of payload.
    path.write_bytes(_fake_cbr_mp3(10.0, mpeg1=True, bitrate_idx=11))
    est = nsm.estimate_duration(path)
    assert est is not None
    assert abs(est - 10.0) < 0.05


def test_estimate_duration_cbr_mpeg2(tmp_path: Path) -> None:
    path = tmp_path / "v2.mp3"
    # MPEG2 Layer III, bitrate id 2 = 16 kbps, 2 s of payload.
    path.write_bytes(_fake_cbr_mp3(2.0, mpeg1=False, bitrate_idx=2))
    est = nsm.estimate_duration(path)
    assert est is not None
    assert abs(est - 2.0) < 0.05


def test_estimate_duration_garbage_and_missing(tmp_path: Path) -> None:
    junk = tmp_path / "junk.mp3"
    junk.write_bytes(b"this is not an mp3" * 100)
    assert nsm.estimate_duration(junk) is None
    assert nsm.estimate_duration(tmp_path / "missing.mp3") is None


def test_player_without_track_is_inert() -> None:
    player = nsm.MusicPlayer(None)
    player.start()  # no-op; must not raise
    assert player.available is False
    player.update(1.0)  # no-op
    player.adjust(-5.0)
    assert player.volume == 0.0
    player.adjust(0.3)
    assert abs(player.volume - 0.3) < 1e-9


def test_volume_is_clamped() -> None:
    player = nsm.MusicPlayer(Path("whatever.mp3"))
    player.set_volume(2.0)
    assert player.volume == 1.0
    player.set_volume(-1.0)
    assert player.volume == 0.0
    player.update(0.0)  # unavailable player: safe no-op


def test_find_track_tolerates_missing_dir(tmp_path: Path, monkeypatch) -> None:
    # Real asset root: a sorted-first track is found, or nothing is.
    track = nsm.find_track()
    assert track is None or track.suffix.lower() in nsm._TRACK_SUFFIXES
    # Isolated missing-dir case: empty fake root -> None, never raises.
    monkeypatch.setattr(nsm, "_asset_root", lambda: tmp_path)
    assert nsm.find_track() is None


def test_quick_end_guard_unknown_duration() -> None:
    """A short ogg/wav track (duration unestimateable) must keep looping."""
    player = nsm.MusicPlayer(Path("short.ogg"))
    player._available = True
    player._est_duration = None
    player._play_started = 0.0
    player._enter_break(2.0)  # 2 s played: legit short track, not a fault
    assert player.available is True
    assert player._quick_ends == 0
    # Near-instant ends DO count, and after 3 the player gives up quietly.
    for _ in range(3):
        player._play_started = 10.0
        player._enter_break(10.2)
    assert player.available is False


def test_quick_end_guard_known_duration() -> None:
    player = nsm.MusicPlayer(Path("tone.mp3"))
    player._available = True
    player._est_duration = 3.0  # genuinely short mp3: fine, loops forever
    player._play_started = 0.0
    player._enter_break(3.0)
    assert player.available is True
    assert player._quick_ends == 0
    # A 4-minute track that "ends" instantly means a broken device.
    player._est_duration = 240.0
    player._play_started = 5.0
    player._enter_break(5.1)
    assert player._quick_ends == 1