"""
Support services: timestamped battle event logging (EventLogger) and
procedurally synthesised retro sound effects (SoundManager).
"""

from __future__ import annotations

import datetime
import io
import math
import os
import struct
import wave
from typing import Callable, List, Tuple

import pygame

from canopy.config import DEFAULT_LOG_FILENAME


# ---------------------------------------------------------------------------
# Core OOP Domain Classes
# ---------------------------------------------------------------------------
class EventLogger:
    """
    Writes timestamped [YYYY-MM-DD HH:MM:SS] battle events simultaneously to
    an in-memory list (rendered on the scrollable sidebar) and a local plain-text
    file (`battle_event_log.txt`).
    """

    def __init__(self, filepath: str = DEFAULT_LOG_FILENAME, reset_file: bool = False) -> None:
        self.filepath: str = filepath
        self.entries: List[Tuple[str, str]] = []  # (formatted_line, category)
        self.scroll_offset: int = 0
        if reset_file:
            try:
                with open(self.filepath, "w", encoding="utf-8") as fh:
                    fh.write("")
            except OSError:
                pass

    def log(self, message: str, category: str = "info") -> str:
        """Format message with timestamp, store for UI sidebar, and append to disk."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        formatted = f"[{timestamp}] {message}"
        self.entries.append((formatted, category))
        # Auto-pin to newest message when scrolled to bottom
        self.scroll_offset = 0
        try:
            parent = os.path.dirname(os.path.abspath(self.filepath))
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.filepath, "a", encoding="utf-8") as fh:
                fh.write(formatted + "\n")
        except OSError:
            pass
        return formatted

    def clear_sidebar(self) -> None:
        """Clear on-screen entries when starting a new match while keeping disk log."""
        self.entries.clear()
        self.scroll_offset = 0


class SoundManager:
    """
    Generates procedural retro sound effects in memory using `wave`, `struct`,
    and `math` so zero external `.wav` assets are required.
    """

    SOUND_NAMES: Tuple[str, ...] = (
        "throw",
        "hit",
        "shield",
        "climb",
        "promote",
        "win",
        "lose",
    )

    def __init__(self, muted: bool = False) -> None:
        self.muted: bool = muted
        self.available: bool = False
        self.wav_bytes: dict[str, bytes] = {}
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self._build_all_waveforms()
        self._init_mixer_sounds()

    def _synthesize_wav(
        self, duration: float, sample_fn: Callable[[float, float], float], sample_rate: int = 22050
    ) -> bytes:
        """Synthesize 16-bit mono PCM WAV bytes in memory."""
        n_samples = max(1, int(duration * sample_rate))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            frames = bytearray()
            for i in range(n_samples):
                t = i / sample_rate
                progress = i / n_samples
                val = max(-1.0, min(1.0, sample_fn(t, progress)))
                frames.extend(struct.pack("<h", int(val * 26000)))
            wav_file.writeframes(bytes(frames))
        return buf.getvalue()

    def _build_all_waveforms(self) -> None:
        """Generate all required procedural retro sound buffers."""
        # 1. Throw: rising breezy whoosh-chirp
        self.wav_bytes["throw"] = self._synthesize_wav(
            0.15,
            lambda t, p: (1.0 - p)
            * 0.55
            * math.sin(2.0 * math.pi * (240.0 + 360.0 * p) * t),
        )
        # 2. Hit: punchy low impact + deterministic crunch harmonics
        self.wav_bytes["hit"] = self._synthesize_wav(
            0.17,
            lambda t, p: (1.0 - p) ** 1.4
            * 0.75
            * (
                0.65 * math.sin(2.0 * math.pi * (185.0 - 120.0 * p) * t)
                + 0.35 * math.sin(2.0 * math.pi * 613.0 * t * (1.0 + 0.4 * math.sin(97.0 * t)))
            ),
        )
        # 3. Shield: crystalline cyan harmonic shimmer
        self.wav_bytes["shield"] = self._synthesize_wav(
            0.25,
            lambda t, p: math.sin(math.pi * p)
            * 0.55
            * (
                0.5 * math.sin(2.0 * math.pi * (520.0 + 260.0 * p) * t)
                + 0.5 * math.sin(2.0 * math.pi * (780.0 + 390.0 * p) * t)
            ),
        )
        # 4. Climb: quick wooden bark tap
        self.wav_bytes["climb"] = self._synthesize_wav(
            0.08,
            lambda t, p: (1.0 - p)
            * 0.45
            * math.sin(2.0 * math.pi * (310.0 if p < 0.5 else 430.0) * t),
        )
        # 5. Promote: ascending 4-note retro fanfare (C5-E5-G5-C6)
        notes_promote = (523.25, 659.25, 783.99, 1046.50)
        self.wav_bytes["promote"] = self._synthesize_wav(
            0.36,
            lambda t, p: 0.55
            * (1.0 - 0.3 * p)
            * math.sin(
                2.0 * math.pi * notes_promote[min(3, int(p * 4))] * t
            ),
        )
        # 6. Win: upbeat 5-note victory melody
        notes_win = (523.25, 659.25, 783.99, 987.77, 1046.50)
        self.wav_bytes["win"] = self._synthesize_wav(
            0.55,
            lambda t, p: 0.60
            * (1.0 - 0.25 * p)
            * math.sin(2.0 * math.pi * notes_win[min(4, int(p * 5))] * t),
        )
        # 7. Lose: descending 4-note defeat cadence
        notes_lose = (392.00, 369.99, 349.23, 293.66)
        self.wav_bytes["lose"] = self._synthesize_wav(
            0.55,
            lambda t, p: 0.55
            * (1.0 - 0.35 * p)
            * math.sin(2.0 * math.pi * notes_lose[min(3, int(p * 4))] * t),
        )

    def _init_mixer_sounds(self) -> None:
        """Load synthesized WAV bytes into pygame.mixer if audio hardware exists."""
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            for name, raw in self.wav_bytes.items():
                self.sounds[name] = pygame.mixer.Sound(file=io.BytesIO(raw))
            self.available = True
        except pygame.error:
            self.available = False

    def toggle_mute(self) -> bool:
        """Flip mute state and return the new muted boolean."""
        self.muted = not self.muted
        return self.muted

    def play(self, name: str) -> None:
        """Play a named procedural sound effect unless muted or unavailable."""
        if self.muted or not self.available:
            return
        snd = self.sounds.get(name)
        if snd is not None:
            try:
                snd.play()
            except pygame.error:
                pass
