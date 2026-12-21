"""Headless tests for the synthesized sound effects (SPEC §8).

The synthesis functions are pure Python — no audio device required.
Dummy SDL drivers are set before any pygame import, per suite rule.
"""

from __future__ import annotations

import io
import os
import wave

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest  # noqa: E402

import neon_snake.sfx as nss  # noqa: E402


def test_eat_samples_shape_peak_and_bounds() -> None:
    s = nss.eat_samples()
    assert len(s) == int(0.085 * nss.SAMPLE_RATE)
    assert all(-1.0 <= v <= 1.0 for v in s)
    assert max(abs(v) for v in s) == pytest.approx(nss._PEAK, abs=1e-3)
    # Bubble envelope: attack starts at zero, decay leaves a quiet tail.
    assert abs(s[0]) < 1e-9
    assert max(abs(v) for v in s[-100:]) < 0.2 * nss._PEAK


def test_death_and_start_lengths() -> None:
    death = nss.death_samples()
    assert len(death) == int(0.5 * nss.SAMPLE_RATE)
    assert max(abs(v) for v in death) <= 1.0
    start = nss.start_samples()
    expected = (
        int(3 * nss._ARP_GAP_S * nss.SAMPLE_RATE)
        + int(nss._ARP_NOTE_S * nss.SAMPLE_RATE)
    )
    assert len(start) == expected
    assert max(abs(v) for v in start) <= 1.0


def test_eat_variants_differ() -> None:
    assert nss.eat_samples(1.0) != nss.eat_samples(1.36)


def test_to_wav_is_valid_16bit_mono() -> None:
    samples = nss.eat_samples()
    data = nss._to_wav(samples)
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    with wave.open(io.BytesIO(data), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getframerate() == nss.SAMPLE_RATE
        assert w.getnframes() == len(samples)


def test_player_without_start_is_inert() -> None:
    player = nss.SfxPlayer()
    assert player.available is False
    player.play_eat()  # no-ops; must not raise
    player.play_death()
    player.play_start()
    player.set_volume(2.0)
    assert player.volume == 1.0
    player.set_volume(-1.0)
    assert player.volume == 0.0


def test_player_start_and_play_under_dummy_driver() -> None:
    """Synthesis + load must survive the dummy audio driver (or no-op)."""
    import pygame

    player = nss.SfxPlayer()
    player.start()  # must never raise, device present or not
    player.play_eat()
    player.play_death()
    player.play_start()
    pygame.mixer.stop()