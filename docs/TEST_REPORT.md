# QA & Verification Test Report

**Project:** Canopy Clash: Tree-Climbing Monkey Battle (`canopy/` package, entry point `canopy_clash.py`)
**Date:** 2026-12-02 (rule set v2: three professions, Standard / Special / Defend)
**Platforms Tested:** Windows 11 (`x64`, SDL `2.28.4`) for this rule set; macOS Darwin (`arm64`, SDL `2.28.4` / `2.32.10`) for v1.0.0

---

## 1. Python & Dependency Compatibility Matrix

| Python Interpreter | Pygame Package | Pytest Version | Result | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Python 3.12.10** (Windows 11) | `pygame 2.6.1` | `pytest 8.4.2` | **PASS** | Environment used for the current rule set (47 tests). |
| **Python 3.12.10** (macOS) | `pygame 2.6.1` | `pytest 8.4.2` | **PASS** | v1.0.0; primary recommended environment; prebuilt wheel installs cleanly via `requirements-dev.txt`. |
| **Python 3.9.6** (macOS) | `pygame 2.6.1` | Standard / Headless | **PASS** | v1.0.0; prebuilt `cp39` macOS `arm64` wheel. |
| **Python 3.14.7** (macOS) | `pygame-ce 2.5.8` | Headless Smoke | **PASS*** | v1.0.0; runs unmodified under `pygame-ce`; upstream `pygame 2.6.1` ships prebuilt wheels mainly for Python `3.9–3.12` (`3.10` and `3.12` run in GitHub Actions CI). |

---

## 2. Automated Headless Pytest Suite (`SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`)

Command executed:

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m pytest -v
```

### Summary
- **Total Tests Collected:** `47`
- **Passed:** `47`
- **Failed:** `0`
- **Skipped:** `0`
- **Stability:** the full suite was run repeatedly with identical results; random rolls in rule code are controlled through injected `rng` objects or monkeypatching.
- **Static check:** `pyflakes canopy tests` reports no issues.
- **Log Isolation:** every test routes `EventLogger` output to a `pytest` `tmp_path` directory; no log files are left in the working tree.

### Module Breakdown

| Test Module | Tests | Mechanics Verified |
| :--- | :---: | :--- |
| `tests/test_monkey_unit.py` | `11` | Profession stat ranges and the `MonkeyUnit` → `TrashCanMonkey` / `CoconutMonkey` / `DurianMonkey` hierarchy, Standard/Special numbers, unknown profession error and abstract base class, climbing limits (`165..435`) and dead-unit guard, height bonus table, Iron Skin ×0.8 (min 1), free Coconut climbing, Fury cap (+5), turn start order (stamina → cooldown → bleed → fury → stun), stun / slide / bleed side effects, Special availability (cooldown, stamina), EPX and multi-level-ups. |
| `tests/test_combat.py` | `7` | Standard formula with profession bonus and the `≥ 0` clamp, Special formula with base damage, accuracy and miss, height + High Ground + Fury in the formula, low-HP critical hit (HP ≤ 30, ×1.5), direct / graze / miss accuracy tiers, stamina spread size and clamped application, round-half-up and defender EPX (×1.2 / ×1 / ×1.5). |
| `tests/test_team.py` | `5` | Shield halves the next hit (rounded down) and gives +15 stamina, shield expiry, 3-per-team limit and no Defend while stunned, 2-step climb budget per team turn, first team turn without regen, `remove_defeated()` and living-unit queries. |
| `tests/test_projectile.py` | `4` | Launch velocity, gravity and trail, direct-hit detection and `solve_ballistic_aim`, preview arc ending at the apex + 0.2 s, drawing of all six throwables. |
| `tests/test_ai.py` | `8` | `AI##` naming, weighted action choice by HP and availability (60/25/15 vs 40/15/45), attacker and target selection, aim error ordering (`Hard < Medium < Easy`), smart climbing, Defend on the lowest-HP AI monkey, attack with climbing in its own tree (no tree jumping), stunned AI limited to Standard. |
| `tests/test_game_state.py` | `9` | 1v1 / 3v3 setup (stamina 70 vs 100, positions, AI professions), full turn cycle into round 2 with regen, Standard always hitting its target, shield halving and blocking the side effect, unshielded Special effect and a complete miss keeping the shield, cooldown and stamina gates, bleed ending the match at turn start, victory / defeat / rematch / setup, `EventLogger`, `SoundManager` and `FloatingText`. |
| `tests/test_gui.py` | `3` | Setup screen name editing (typed `d` does not cycle difficulty, 12-character cap), profession / mode / difficulty buttons, HUD climbing with stamina cost and budget, ±1 angle/power steps and clamping, ally/target cycling, mute and log scroll, key `2` Special, lockout outside `PLAYER_TURN`, action button labels and enable states (cooldown, stun, no shields), key `3` Defend. |

---

## 3. Headless Match Smoke Runs

A scripted driver played complete matches through the real `CanopyClashGame.update()` loop (dummy video and audio drivers), with random player actions in 1v1 and 3v3 at all three difficulties. **70 matches** ran to `GAME_OVER` with no exceptions and no stuck states. The screenshots in `docs/screenshots/` were rendered from real game states of this build the same way.

---

## 4. Balance Check (real game code)

AI-vs-AI simulation on the actual rule code: both sides use the AI's decision logic and the side moving first gets the player's 70-stamina start. Percentages are win rates.

| Difficulty | Avg. rounds | First mover wins | Durian vs Trash Can | Durian vs Coconut |
| :--- | :---: | :---: | :---: | :---: |
| **Easy** | `~10.3` | — | `~67–68%` | `~67–68%` |
| **Medium** | `~9.5` | `~58%` | `~59%` | `~64%` |
| **Hard** | `~9.1` | — | `~55%` | `~55%` |

- **Hard** lines up with the rulebook simulation (57–58 %).
- On **Easy** the Durian Monkey is stronger because inaccurate Specials rarely land, so its higher ATK on Standard attacks counts for more.
- **Durian vs Coconut (~64 % on Medium)** is the main tuning point. The numbers were not changed: the rulebook says to tune after playtesting.

---

## 5. Windowed and Manual Testing

1. **Automated headless suite (`47/47 PASS`)**: runs in CI and locally with no display server.
2. **Scripted live-window acceptance run (`16/16 PASS`)**: executed for **v1.0.0** on macOS (`cocoa` SDL window, `coreaudio`). It covered the old rule set (Warrior/Tanker, four attack types, AI tree relocation) and has **not** been repeated for the current rule set.
3. **Human playtesting** of the current rule set is still to do; the balance numbers above are the starting point for it.
