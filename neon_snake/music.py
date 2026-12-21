"""Background music for Neon Snake (SPEC.md §8).

Track discovery, the fade-in/fade-out loop and the music volume live
here so the game loop and renderer stay lean. ``pygame`` is imported at
module scope like ``renderer``/``particles`` — this module is only ever
imported from ``run_windowed()``, keeping the lazy-pygame rule (SPEC
§5) intact for the smoke path.

The track itself is user-supplied: drop an ``.mp3``/``.ogg``/``.wav``
into ``assets/music/`` (gitignored — the repo ships no audio). Without
a track, or without a working audio device, the game simply runs
silently; every mixer call here is best-effort.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pygame

DEFAULT_VOLUME = 0.7
VOLUME_STEP = 0.05
FADE_IN_MS = 1500
FADE_OUT_MS = 2000
FADE_OUT_LEAD_S = 2.0  # start the fade-out this long before the end
BREAK_S = 1.5  # silence between plays ("a one or two second break")
_TRACK_SUFFIXES = frozenset({".mp3", ".ogg", ".wav"})

# MPEG frame bitrate tables, Layer III only (index = bitrate id).
# Index 0 is "free" and 15 is "reserved"; both map to 0 (unknown).
_BITRATES_V1_L3 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
_BITRATES_V2_L3 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)


def _asset_root() -> Path:
    """Directory ``assets/`` resolves against (repo root, or _MEIPASS)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def find_track() -> Path | None:
    """Return the first audio file in ``assets/music/`` (sorted), else None."""
    music_dir = _asset_root() / "assets" / "music"
    if not music_dir.is_dir():
        return None
    for path in sorted(music_dir.iterdir()):
        if path.is_file() and path.suffix.lower() in _TRACK_SUFFIXES:
            return path
    return None


def estimate_duration(path: Path) -> float | None:
    """Approximate duration of a constant-bitrate MP3 in seconds.

    Reads the ID3v2 tag size and the first MPEG audio frame header,
    then estimates ``(payload bytes * 8) / bitrate`` — accurate for
    constant-bitrate files, approximate for VBR (the fade-out may then
    start slightly early or late; the loop itself does not depend on
    it). Unreadable files or non-MP3 formats return ``None`` and the
    player simply lets the track end naturally before the break.
    """
    try:
        data = path.read_bytes()
    except OSError:
        return None
    offset = 0
    if data[:3] == b"ID3":
        if len(data) < 10:
            return None
        tag_size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        offset = 10 + tag_size
    # Scan a bounded window for the first frame sync (0xFFF...E0).
    limit = min(len(data), offset + 65536)
    p = offset
    while p + 4 <= limit:
        if data[p] == 0xFF and (data[p + 1] & 0xE0) == 0xE0:
            version_bits = (data[p + 1] >> 3) & 0x03  # 3 = MPEG1
            layer_bits = (data[p + 1] >> 1) & 0x03  # 1 = Layer III
            bitrate_idx = data[p + 2] >> 4
            if layer_bits == 1 and 0 < bitrate_idx < 15:
                table = _BITRATES_V1_L3 if version_bits == 3 else _BITRATES_V2_L3
                kbps = table[bitrate_idx]
                if kbps:
                    payload = len(data) - (p + 4)
                    return payload * 8 / (kbps * 1000)
        p += 1
    return None


class MusicPlayer:
    """Best-effort looping background music with fades and a volume knob.

    Lifecycle: :meth:`start` loads the track and fades it in; call
    :meth:`update` once per frame with a monotonic clock in seconds
    (only deltas matter). Near the end of the track the music fades
    out, waits :data:`BREAK_S`, then replays from the top with a
    fade-in — forever. :meth:`set_volume`/``adjust`` clamp to ``[0, 1]``
    and apply immediately, so the pause-screen knob gives instant
    feedback.
    """

    def __init__(self, track: Path | None, volume: float = DEFAULT_VOLUME) -> None:
        """Store the track path and the initial (clamped) volume."""
        self._track = track
        self._volume = min(1.0, max(0.0, volume))
        self._available = False
        self._state = "idle"  # idle | playing | fading | breaking
        self._est_duration: float | None = None
        self._play_started: float | None = None
        self._fade_started = 0.0
        self._break_until = 0.0
        self._quick_ends = 0

    # -- public API ------------------------------------------------------

    @property
    def available(self) -> bool:
        """True when a track is loaded and the mixer is actually playing."""
        return self._available

    @property
    def volume(self) -> float:
        """Current music volume in ``[0, 1]``."""
        return self._volume

    def start(self) -> None:
        """Load the track and begin playback; a silent no-op if impossible."""
        if self._track is None or not self._mixer_ready():
            return
        try:
            self._est_duration = estimate_duration(self._track)
            pygame.mixer.music.load(str(self._track))
            pygame.mixer.music.set_volume(self._volume)
            pygame.mixer.music.play(fade_ms=FADE_IN_MS)
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            return
        self._available = True
        self._state = "playing"

    def update(self, now: float) -> None:
        """Advance the fade/break/replay state machine; call every frame."""
        if not self._available:
            return
        try:
            if self._state == "breaking":
                if now >= self._break_until:
                    self._replay(now)
                return
            if self._state == "playing":
                if self._play_started is None:
                    self._play_started = now
                if not pygame.mixer.music.get_busy():
                    self._enter_break(now)
                    return
                est = self._est_duration
                if est and now - self._play_started >= est - FADE_OUT_LEAD_S:
                    pygame.mixer.music.fadeout(FADE_OUT_MS)
                    self._fade_started = now
                    self._state = "fading"
            elif self._state == "fading":
                if now - self._fade_started >= FADE_OUT_MS / 1000.0 + 0.15:
                    self._enter_break(now)
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            self._available = False

    def set_volume(self, volume: float) -> None:
        """Clamp ``volume`` to ``[0, 1]`` and apply it immediately."""
        self._volume = min(1.0, max(0.0, volume))
        if not self._available:
            return
        try:
            pygame.mixer.music.set_volume(self._volume)
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            pass

    def adjust(self, delta: float) -> None:
        """Nudge the volume by ``delta`` (the pause screen uses ±5%)."""
        self.set_volume(self._volume + delta)

    # -- internals ---------------------------------------------------------

    @staticmethod
    def _mixer_ready() -> bool:
        """True when an initialised pygame mixer can accept output."""
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init()
            return pygame.mixer.get_init() is not None
        except Exception:  # noqa: BLE001 — no audio device is not fatal
            return False

    def _enter_break(self, now: float) -> None:
        """Track ended: pause ``BREAK_S`` seconds, then replay (guarded)."""
        played_for = now - (self._play_started if self._play_started is not None else now)
        est = self._est_duration
        # With a known duration, a track that "ends" within 5 s while it
        # should run >10 s means playback never really started (broken/no
        # audio device). With an unknown duration (ogg/wav) only a
        # near-instant end counts, so legitimately short tracks keep
        # looping instead of being written off.
        if played_for < (0.5 if est is None else 5.0) and (est is None or est > 10.0):
            self._quick_ends += 1
            if self._quick_ends >= 3:
                self._available = False
                return
        else:
            self._quick_ends = 0
        self._state = "breaking"
        self._break_until = now + BREAK_S

    def _replay(self, now: float) -> None:
        """Restart the track from the top with a fade-in."""
        try:
            pygame.mixer.music.play(fade_ms=FADE_IN_MS)
            pygame.mixer.music.set_volume(self._volume)
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            self._available = False
            return
        self._state = "playing"
        self._play_started = now