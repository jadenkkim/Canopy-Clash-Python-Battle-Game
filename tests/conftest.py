"""Shared pytest configuration and headless Pygame fixtures."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterator

# Enforce headless SDL drivers before importing pygame or canopy_clash
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pygame  # noqa: E402
import pytest  # noqa: E402
from canopy_clash import CanopyClashGame  # noqa: E402


@pytest.fixture
def temp_log_path(tmp_path: Path) -> str:
    """Return an isolated temporary battle log file path."""
    return str(tmp_path / "test_battle_event_log.txt")


@pytest.fixture
def game_app(temp_log_path: str) -> Iterator[CanopyClashGame]:
    """Provide a headless CanopyClashGame instance backed by a temp log file."""
    app = CanopyClashGame(headless=True, log_path=temp_log_path)
    yield app
    pygame.quit()
