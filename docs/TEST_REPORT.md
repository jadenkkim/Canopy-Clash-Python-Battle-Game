# QA & Verification Test Report

**Project:** Canopy Clash: Tree-Climbing Monkey Battle (`canopy/` package, entry point `canopy_clash.py`)
**Date:** 2026-12-02 (rule set v2: three professions, Standard / Special / Defend)
**Platforms Tested:** Windows 11 (`x64`, SDL `2.28.4`) for this rule set; macOS Darwin (`arm64`, SDL `2.28.4` / `2.32.10`) for v1.0.0

---

## 1. Python & Dependency Compatibility Matrix

| Python Interpreter | Pygame Package | Pytest Version | Result | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Python 3.12.10** (Windows 11) | `pygame 2.6.1` | `pytest 8.4.2` | **PASS** | Environment used for the current rule set (50 tests). |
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
- **Total Tests Collected:** `50`
- **Passed:** `50`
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
| `tests/test_game_state.py` | `12` | 1v1 / 3v3 setup (stamina 70 vs 100, positions, AI professions), full turn cycle into round 2 with regen, Standard always hitting its target, shield halving and blocking the side effect, unshielded Special effect and a complete miss keeping the shield, cooldown and stamina gates, Special cooldown through real player/AI turns for all three professions (2 / 1 / 2 locked turns), bleed ending the match at turn start, victory / defeat / rematch / setup, `EventLogger`, `SoundManager` and `FloatingText`. |
| `tests/test_gui.py` | `3` | Setup screen name editing (typed `d` does not cycle difficulty, 12-character cap), profession / mode / difficulty buttons, HUD climbing with stamina cost and budget, ±1 angle/power steps and clamping, ally/target cycling, mute and log scroll, key `2` Special, lockout outside `PLAYER_TURN`, action button labels and enable states (cooldown, stun, no shields), key `3` Defend. |

---

## 3. Headless Match Smoke Runs

A scripted driver played complete matches through the real `CanopyClashGame.update()` loop (dummy video and audio drivers), with random player actions in 1v1 and 3v3 at all three difficulties. **70 matches** ran to `GAME_OVER` with no exceptions and no stuck states. The screenshots in `docs/screenshots/` were rendered from real game states of this build the same way.

---

## 4. Balance Check (real game code)

1v1 simulation on the actual game code (`CanopyClashGame.update()` loop, headless). Both sides are driven by the AI's climbing and aiming; the side moving first gets the player's 70-stamina start. **2,000 matches per pairing** (18,000 per row), so each matchup figure (both seatings averaged, 4,000 matches) is within about ±1.5 %. Percentages are the first-named monkey's win rate. Two action policies:

- **AI policy**: the AI's weighted choice (Standard / Special / Defend 60/25/15, below 50 % HP 40/15/45).
- **Special-first**: throw the Special whenever it is ready, otherwise Standard — closer to how a human is likely to play.

### Current numbers (Durian ATK 11–15, Coconut Special base 12)

| Policy | Difficulty | Avg. rounds | First mover wins | Durian vs Trash Can | Durian vs Coconut | Trash Can vs Coconut |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| AI policy | **Easy** | `10.5` | `57%` | `54%` | `58%` | `53%` |
| AI policy | **Medium** | `9.8` | `58%` | `55%` | `56%` | `51%` |
| AI policy | **Hard** | `9.3` | `59%` | `53%` | `50%` | `46%` |
| Special-first | **Medium** | `6.4` | `60%` | `55%` | `55%` | `57%` |
| Special-first | **Hard** | `6.2` | `60%` | `52%` | `44%` | `47%` |

Every matchup is now within **44–58 %**. Before tuning (Durian ATK 12–16, Coconut base 10, corrected cooldown) the same runs gave:

| Policy | Difficulty | Durian vs Trash Can | Durian vs Coconut | Trash Can vs Coconut |
| :--- | :--- | :---: | :---: | :---: |
| AI policy | **Easy** | `60%` | `68%` | `55%` |
| AI policy | **Medium** | `61%` | `65%` | `55%` |
| AI policy | **Hard** | `61%` | `59%` | `49%` |
| Special-first | **Medium** | `64%` | `69%` | `62%` |
| Special-first | **Hard** | `61%` | `58%` | `53%` |

**How the tuning was chosen.** Eleven candidate changes were simulated in memory on the real game code (1,000 matches per pairing, all five scenarios above), then the best one was re-checked with a different seed and finally applied to `canopy/config.py` and re-run at 2,000 matches per pairing. Mean distance from 50 % across all matchups and scenarios:

| Candidate | Mean distance from 50 % | Worst matchup |
| :--- | :---: | :---: |
| No change | `10.2%` | `70%` |
| Coconut cooldown 0, Trash Can / Durian 1 (the rulebook's simulated cooldowns) | `9.0%` | `68%` |
| Durian Special stamina 30 → 35 | `8.9%` | `67%` |
| Durian Special base 18 → 16 | `7.7%` | `65%` |
| Coconut Special base 10 → 13 | `7.7%` | `64%` |
| Durian ATK 12–16 → 11–15 | `5.6%` | `62%` |
| Durian base 18 → 15 **and** Coconut base 10 → 12 | `5.5%` | `60%` |
| **Durian ATK 11–15 and Coconut base 12 (applied)** | **`4.0%`** | **`58%`** |

**Cooldown fix (2026-12-02).** The first version of this rule set locked the Special for one own turn fewer than the rules say (Trash Can / Durian every 2nd turn instead of every 3rd; Coconut every turn instead of every 2nd), because the cooldown was set to 2 / 1 and the very next turn start already subtracted 1. The same off-by-one is in the simulation behind the rulebook's balance table, so the rulebook's 42–58 % figures were measured with the shorter cooldowns. Effect of the fix, same seed and sample size:

| Policy, difficulty | Durian vs Trash Can | Durian vs Coconut | Trash Can vs Coconut | Coconut Specials per match |
| :--- | :---: | :---: | :---: | :---: |
| AI policy, Medium (before → after) | `62% → 61%` | `65% → 65%` | `55% → 55%` | `1.9 → 1.7` |
| Special-first, Medium (before → after) | `58% → 64%` | `51% → 69%` | `67% → 62%` | `4.4 → 2.9` |
| Special-first, Hard (before → after) | `43% → 61%` | `38% → 58%` | `55% → 53%` | `4.2 → 2.8` |

Findings:
- With the AI's own weights the fix changes little (≤ 3 points): the AI picks Special only 15–25 % of the time, so the cooldown rarely blocks it.
- With Special-first play the fix matters: the Coconut Monkey loses its every-turn Special, and the Durian Monkey became the strongest in every scenario (58–69 %) until the tuning above.
- The first mover still wins 57–60 %; the 70 vs 100 starting stamina does not fully offset moving first. Lowering the player's start to 60 was tried and made one matchup swing to 32 %, so it was not applied.
- These are simulations with the AI's own climbing and aiming; human playtesting should confirm them.

---

## 5. Windowed and Manual Testing

1. **Automated headless suite (`50/50 PASS`)**: runs in CI and locally with no display server.
2. **Scripted live-window acceptance run (`16/16 PASS`)**: executed for **v1.0.0** on macOS (`cocoa` SDL window, `coreaudio`). It covered the old rule set (Warrior/Tanker, four attack types, AI tree relocation) and has **not** been repeated for the current rule set.
3. **Human playtesting** of the current rule set is still to do; the balance numbers above are the starting point for it.
