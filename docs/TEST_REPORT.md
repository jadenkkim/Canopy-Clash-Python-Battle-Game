# QA & Verification Test Report

**Project:** Canopy Clash: Tree-Climbing Monkey Battle (`canopy_clash.py`)
**Date:** 2026-11-30
**Platform Tested:** macOS Darwin (`arm64`), SDL `2.28.4` / `2.32.10`

---

## 1. Python & Dependency Compatibility Matrix

Compatibility was determined empirically on installed local interpreters rather than assumed:

| Python Interpreter | Pygame Package | Pytest Version | Result | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Python 3.12.10** | `pygame 2.6.1` | `pytest 8.4.2` | **PASS** | Primary recommended environment; prebuilt wheel installs cleanly via `requirements-dev.txt`. |
| **Python 3.9.6** | `pygame 2.6.1` | Standard / Headless | **PASS** | Prebuilt `cp39` macOS `arm64` wheel installs and runs cleanly. |
| **Python 3.14.7** | `pygame-ce 2.5.8` | Headless Smoke | **PASS*** | Source code runs without modification under `pygame-ce`, though upstream `pygame 2.6.1` on PyPI currently provides prebuilt wheels primarily for Python `3.9–3.12` (`3.10` and `3.12` configured in GitHub Actions CI). |

---

## 2. Automated Headless Pytest Suite (`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`)

Command executed:

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m pytest -v
```

### Summary
- **Total Tests Collected:** `27`
- **Passed:** `27`
- **Failed:** `0`
- **Skipped:** `0`
- **Execution Time:** `~1.60s`
- **Log Isolation:** All test runs route `EventLogger` output to `pytest` `tmp_path` directories; zero log artifacts are left in the working tree.

### Module Breakdown

| Test Module | Tests | Mechanics Verified |
| :--- | :---: | :--- |
| `tests/test_monkey_unit.py` | `7` | Warrior (`ATK 5–20`, `DEF 1–10`) & Tanker (`ATK 1–10`, `DEF 5–15`) bounds, invalid profession error handling, `climb()` trunk limits (`165..435`), `height_bonus()` (`0..+3`), Warrior `+1 ATK/turn` & heavy/altitude bonuses, Tanker `+4 HP` (`<60 HP`) & `-20%` damage mitigation (`min 1`), multi-rank `while exp >= 100:` promotion loop. |
| `tests/test_combat.py` | `4` | Standard Attack formula & clamping (`>= 0`), Trash Can (`20`), Coconut (`30`), and Spiky Durian (`40`) damage formulas, direct (`<=38 px`) / graze (`38..95 px`) / miss (`>95 px`) accuracy tiers, defender EXP (`+20%` on `>10` DMG, `+50%` on `<=0` DMG). |
| `tests/test_team.py` | `3` | Canopy Shield activation, `0` DMG hit absorption, 1-round expiration, `3`-charge per-team cap, immediate `remove_defeated()` elimination when `HP <= 0`. |
| `tests/test_projectile.py` | `3` | Launch velocity decomposition (`vx`, `vy`), downward gravity, spin angle, 28-point trail cap, direct-hit collision detection, `solve_ballistic_aim` accuracy, `sample_preview_points` bounds, and surface rendering of all 4 projectile types. |
| `tests/test_ai.py` | `4` | `AI##` regex naming, `Easy` / `Medium` / `Hard` difficulty switching, statistical aim error ordering (`Hard < Medium < Easy`), heavy throwable weight scaling, smart climb heuristics, `HP < 50` shield priority, lowest-HP targeting, and per-turn non-overlapping `tree_x` & `tree_y` relocation. |
| `tests/test_game_state.py` | `4` | `1v1` and `3v3` match initialization, full turn cycle (`SETUP -> PLAYER_TURN -> PROJECTILE -> AI_THINK -> PROJECTILE -> PLAYER_TURN`), immediate `GAME_OVER` victory & defeat states, Quick Rematch, Return-to-Setup, `EventLogger` timestamp format, `SoundManager` PCM WAV generation, and `FloatingText` lifecycle. |
| `tests/test_gui.py` | `2` | Setup screen mouse/keyboard name editing (verifying typing `'d'`/`'m'` inside focused name slots does not trigger global hotkeys), profession/mode/difficulty buttons, HUD climb/angle/power clamping, ally/target cycling, mute & scroll controls, button lockout outside `PLAYER_TURN`, and `QUIT` handling. |

---

## 3. Windowed GUI Acceptance Testing vs. Manual Testing Distinction

To maintain strict QA transparency, headless automated tests, scripted live-window GUI acceptance checks, and human manual playtesting are distinguished below:

1. **Automated Headless Pytest Suite (`27/27 PASS`)**: Runs in CI and locally using `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy` with no display server required.
2. **Scripted Live Windowed GUI Acceptance Run (`16/16 PASS`)**: Executed locally against the real macOS `cocoa` SDL2 graphical window (`1280x760`, `headless=False`) and `coreaudio` stereo mixer (`44100 Hz, 16-bit`). Real Pygame `MOUSEBUTTONDOWN`, `KEYDOWN`, and `QUIT` events were posted through `CanopyClashGame` while rendering live frames via `pygame.display.flip()` and saving verified screenshots to `docs/screenshots/`:
   - [x] Setup screen renders cleanly (`01_setup_screen.png`)
   - [x] Player names edited via keyboard (`Kong` -> `Wukong`)
   - [x] Warrior and Tanker professions selected
   - [x] 1v1 Duel Mode and 3v3 Squad Mode launched (`02_1v1_battle.png`, `03_3v3_squad_battle.png`)
   - [x] Difficulty switching (`Easy` / `Medium` / `Hard` buttons & `'D'` key) verified
   - [x] Monkeys climb up and down along tree trunks
   - [x] Throw angle and power controls update HUD & golden preview arc (`04_trajectory_preview.png`)
   - [x] Projectile flight & spin animations render across frames (`02_1v1_battle.png`)
   - [x] All four attack types (`Standard`, `Trash Can`, `Coconut`, `Durian`) executed
   - [x] Canopy Shield dome renders and absorbs incoming hit (`05_canopy_shield.png`)
   - [x] AI turns (relocation, climb, shield/attack) complete and transition back to player
   - [x] Overhead HP and EXP bars update after impacts
   - [x] Victory and Defeat modal screens render (`06_victory_screen.png`)
   - [x] Quick Rematch resets match cleanly into Round 1
   - [x] Sound mute toggle (`M` key & `Audio: ON/OFF` button) verified
   - [x] `pygame.QUIT` exits with `exit code 0`
3. **Human Interactive Playtesting**: The original implementation (`tree_climbing_monkey_battle.py`) was previously launched interactively on the desktop across multiple sessions; during this repository packaging workflow, GUI verification was performed via the scripted live-window acceptance harness above rather than unrecorded manual mouse input.
