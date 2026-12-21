"""Synthesized sound effects for Neon Snake (SPEC.md §8).

No audio assets: every effect is generated in pure Python as mono
16-bit PCM at :data:`SAMPLE_RATE`, wrapped in an in-memory WAV and
handed to ``pygame.mixer.Sound``. The theme is *fun and bubbly* —
sine-based pitch sweeps with fast bubble envelopes and light vibrato.

* :func:`eat_samples`   — rising bubbly blip for picking up food; four
  pitch variants (:data:`_EAT_MULTIPLIERS`) so rapid pickups don't sound
  machine-gunned.
* :func:`death_samples` — descending warble over a low thud, like a
  deflating balloon.
* :func:`start_samples` — rising four-note bubble arpeggio (C5-E5-G5-C6)
  played when a run starts.

``pygame`` is imported at module scope like ``music``/``renderer`` —
this module is only ever imported from ``run_windowed()``, keeping the
lazy-pygame rule (SPEC §5) intact for the smoke path. Every mixer call
is best-effort: without an audio device the game runs silent.
"""

from __future__ import annotations

import array
import io
import math
import random
import sys
import wave

import pygame

SAMPLE_RATE = 22050
SFX_VOLUME = 0.85
_PEAK = 0.95  # every effect is normalized to this loudest-sample value

# Eat-variant pitch multipliers (see module docstring).
_EAT_MULTIPLIERS = (1.0, 1.18, 0.88, 1.36)

# Run-start arpeggio: C5, E5, G5, C6.
_ARPEGGIO = (523.25, 659.25, 783.99, 1046.50)
_ARP_NOTE_S = 0.085
_ARP_GAP_S = 0.06


# -- pure synthesis (no pygame, no device) ----------------------------------


def _envelope(n: int, attack_s: float, decay_tau_s: float) -> list[float]:
    """Linear attack then exponential-decay bubble envelope, ``n`` samples."""
    attack = max(1, int(attack_s * SAMPLE_RATE))
    tau = max(1e-9, decay_tau_s * SAMPLE_RATE)
    return [
        (i / attack if i < attack else math.exp(-(i - attack) / tau))
        for i in range(n)
    ]


def _sweep(
    f0: float,
    f1: float,
    duration: float,
    *,
    vibrato_hz: float = 0.0,
    vibrato_depth: float = 0.0,
    attack_s: float = 0.004,
    decay_tau_s: float = 0.03,
) -> list[float]:
    """One bubbly sine blip sweeping ``f0``→``f1`` Hz over ``duration``.

    The phase is integrated per sample so the instantaneous frequency can
    move; an optional shallow vibrato adds the wobble that makes a tone
    read as *bubble* rather than *beep*.
    """
    n = max(1, int(duration * SAMPLE_RATE))
    env = _envelope(n, attack_s, decay_tau_s)
    out: list[float] = []
    phase = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        p = i / max(1, n - 1)
        f = f0 + (f1 - f0) * p
        if vibrato_hz:
            f += vibrato_depth * math.sin(2.0 * math.pi * vibrato_hz * t)
        phase += 2.0 * math.pi * f / SAMPLE_RATE
        out.append(math.sin(phase) * env[i])
    return out


def _mix(*layers: tuple[float, list[float]]) -> list[float]:
    """Weighted sum of sample layers, zero-padded to the longest."""
    n = max(len(samples) for _, samples in layers)
    out = [0.0] * n
    for weight, samples in layers:
        for i, v in enumerate(samples):
            out[i] += weight * v
    return out


def _normalize(samples: list[float], peak: float = _PEAK) -> list[float]:
    """Scale so the loudest sample hits ``peak`` — clipping is impossible."""
    hi = max((abs(v) for v in samples), default=0.0)
    if hi <= 0.0:
        return samples
    scale = peak / hi
    return [v * scale for v in samples]


def eat_samples(multiplier: float = 1.0) -> list[float]:
    """Rising bubbly blip for picking up food (one pitch variant)."""
    body = _sweep(
        330.0 * multiplier, 900.0 * multiplier, 0.085,
        vibrato_hz=21.0, vibrato_depth=14.0 * multiplier,
        attack_s=0.003, decay_tau_s=0.028,
    )
    sparkle = _sweep(
        660.0 * multiplier, 1800.0 * multiplier, 0.05,
        attack_s=0.002, decay_tau_s=0.015,
    )
    return _normalize(_mix((1.0, body), (0.18, sparkle)))


def death_samples() -> list[float]:
    """Descending warble over a low thud — a deflating-balloon 'wah'."""
    warble = _sweep(
        560.0, 105.0, 0.5,
        vibrato_hz=8.5, vibrato_depth=26.0,
        attack_s=0.006, decay_tau_s=0.16,
    )
    thud = _sweep(95.0, 60.0, 0.14, attack_s=0.002, decay_tau_s=0.05)
    return _normalize(_mix((1.0, warble), (0.55, thud)))


def start_samples() -> list[float]:
    """Rising bubble arpeggio played when a run starts (MENU or restart)."""
    layers: list[tuple[float, list[float]]] = []
    for k, f in enumerate(_ARPEGGIO):
        onset = int(k * _ARP_GAP_S * SAMPLE_RATE)
        blip = _sweep(
            f, f * 1.4, _ARP_NOTE_S,
            vibrato_hz=17.0, vibrato_depth=f * 0.03,
            attack_s=0.003, decay_tau_s=0.035,
        )
        layers.append((1.0, [0.0] * onset + blip))
    return _normalize(_mix(*layers))


def _to_wav(samples: list[float]) -> bytes:
    """Pack mono float samples as 16-bit PCM WAV bytes (in memory)."""
    pcm = array.array(
        "h",
        (max(-32768, min(32767, round(v * 32767))) for v in samples),
    )
    if sys.byteorder == "big":  # WAV PCM is little-endian by spec
        pcm.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


# -- player ------------------------------------------------------------------


class SfxPlayer:
    """Pre-synthesized sound effects; silent no-ops without a mixer."""

    def __init__(self, volume: float = SFX_VOLUME) -> None:
        """Store the initial (clamped) effect volume."""
        self._volume = min(1.0, max(0.0, volume))
        self._available = False
        self._eat: list[pygame.mixer.Sound] = []
        self._death: pygame.mixer.Sound | None = None
        self._start: pygame.mixer.Sound | None = None
        self._rng = random.Random()

    # -- public API ------------------------------------------------------

    @property
    def available(self) -> bool:
        """True when the effects were synthesized and loaded."""
        return self._available

    @property
    def volume(self) -> float:
        """Current effect volume in ``[0, 1]``."""
        return self._volume

    def start(self) -> None:
        """Synthesize and load every effect; no-op if no audio device."""
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init()
            eat = [
                pygame.mixer.Sound(file=io.BytesIO(_to_wav(eat_samples(m))))
                for m in _EAT_MULTIPLIERS
            ]
            death = pygame.mixer.Sound(file=io.BytesIO(_to_wav(death_samples())))
            start = pygame.mixer.Sound(file=io.BytesIO(_to_wav(start_samples())))
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            return
        for snd in (*eat, death, start):
            snd.set_volume(self._volume)
        self._eat, self._death, self._start = eat, death, start
        self._available = True

    def set_volume(self, volume: float) -> None:
        """Clamp ``volume`` to ``[0, 1]`` and apply it to loaded effects."""
        self._volume = min(1.0, max(0.0, volume))
        if not self._available:
            return
        try:
            sounds = [s for s in (*self._eat, self._death, self._start) if s]
            for snd in sounds:
                snd.set_volume(self._volume)
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            pass

    def play_eat(self) -> None:
        """Food picked up: bubbly blip at a random pitch variant."""
        self._play(self._rng.choice(self._eat) if self._eat else None)

    def play_death(self) -> None:
        """Round ended: deflating-balloon warble."""
        self._play(self._death)

    def play_start(self) -> None:
        """New run began (from MENU or after GAME_OVER restart)."""
        self._play(self._start)

    # -- internals ---------------------------------------------------------

    def _play(self, snd: pygame.mixer.Sound | None) -> None:
        """Best-effort ``play()``; a dead mixer must never crash the game."""
        if not self._available or snd is None:
            return
        try:
            snd.play()
        except Exception:  # noqa: BLE001 — audio is best-effort; never crash
            pass