"""Regression test for the windowed presentation path (HOTFIX H1).

User-reported defect: the game window was completely black because
``run_windowed()`` painted onto the display surface every frame but
never presented it (no ``pygame.display.flip()``/``update()`` call).

Every previous headless verification missed this: the smoke mode is
logic-only, and frame captures taken via ``pygame.image.save(surface)``
read surface memory directly, bypassing presentation entirely. This
test therefore counts real presentation calls under the dummy video
driver instead of inspecting surface pixels.

Strict TDD: written BEFORE the one-line fix; it fails on the unfixed
code (``flips == 0``) and passes once ``run_windowed`` flips after
every drawn frame.
"""

from __future__ import annotations

import os

# Headless guarantee: dummy SDL drivers MUST be set before pygame import.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pygame  # noqa: E402  (imported only after the dummy drivers above)
import pytest  # noqa: E402

import neon_snake.main as nm  # noqa: E402
import neon_snake.renderer as nsr  # noqa: E402

FRAMES_BEFORE_QUIT = 3


def test_windowed_loop_presents_every_drawn_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_windowed must flip the display once per drawn frame, then quit.

    The event pump is scripted: the first ``FRAMES_BEFORE_QUIT`` polls
    return no events (the loop draws frames), the next poll returns a
    QUIT event so the loop terminates deterministically and fast.
    """
    draws = {"n": 0}
    flips = {"n": 0}
    polls = {"n": 0}

    real_draw = nsr.Renderer.draw

    def counting_draw(
        self: nsr.Renderer,
        game,
        dt: float,
        elapsed: float,
        music_volume: float | None = None,
    ) -> None:
        draws["n"] += 1
        return real_draw(self, game, dt, elapsed, music_volume=music_volume)

    def counting_flip() -> None:
        flips["n"] += 1

    quit_event = pygame.event.Event(pygame.QUIT)

    def scripted_event_get() -> list:
        polls["n"] += 1
        if polls["n"] > FRAMES_BEFORE_QUIT:
            return [quit_event]
        return []

    monkeypatch.setattr(nsr.Renderer, "draw", counting_draw)
    monkeypatch.setattr(pygame.display, "flip", counting_flip)
    monkeypatch.setattr(pygame.event, "get", scripted_event_get)

    rc = nm.run_windowed(seed=1, fps=240)

    assert rc == 0, "run_windowed must return 0 after a clean QUIT"
    assert polls["n"] == FRAMES_BEFORE_QUIT + 1
    assert draws["n"] >= FRAMES_BEFORE_QUIT, "loop must have drawn frames"
    assert flips["n"] >= 1, (
        "run_windowed never presented a frame (no pygame.display.flip) — "
        "the real window stays black"
    )
    assert flips["n"] == draws["n"], "every drawn frame must be presented"