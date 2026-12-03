# Changelog

All notable changes to **Canopy Clash: Tree-Climbing Monkey Battle** are documented in this file.

## [Unreleased]

### Changed — new rule set (see `docs/GAME_RULES.md`)
- **Three professions replace Warrior/Tanker**: `TrashCanMonkey` (ATK 8–12, DEF 6–10, Iron Skin ×0.8), `CoconutMonkey` (ATK 10–14, DEF 4–8, High Ground +1/+2 and free climbing) and `DurianMonkey` (ATK 11–15, DEF 2–6, Fury +1 ATK per turn, max +5). They are subclasses of `MonkeyUnit`, which is now an abstract base class; `create_monkey()` builds the right one.
- **Three actions per turn replace the four attack types**: `[1]` Standard (auto-aimed, always hits: Bottle Cap / Coconut Shell / Durian Branch), `[2]` Special (the profession's own throwable, manually aimed, with cooldown and a side effect) and `[3]` Defend. `Space`/`Enter` repeats the last attack type.
- **Side effects**: Trash Can stun (Standard only next turn), Coconut slide (to the bottom of the tree), Durian bleed (−2 HP for 3 turns, can eliminate), shown as icons above each monkey.
- **Stamina** (0–100): player monkeys start at 70, AI monkeys at 100; +15 per own turn (not the first), +15 more on Defend; Standard, Special and climbing up cost stamina.
- **Stamina spread**: a Special's angle and power deviate at release, more at low stamina (based on the stamina left after paying). The aim preview now stops at the apex + 0.2 s and shows two spread edge arcs.
- **Climbing**: at most 2 steps per turn (team total in 3v3); 5 stamina per step up, free for the Coconut Monkey.
- **Canopy Shield** now halves the next hit (rounded down) instead of blocking it, blocks its side effect, and is not used up by a complete miss.
- **Low-HP critical hit**: attacker HP ≤ 30 → 25 % chance of ×1.5 damage.
- **Damage formulas**: Standard `max(0, ATK − DEF + R + H + B)`, Special `max(0, round((Base + ATK − DEF + R + H) × Acc))` with `R` = −5…+10 and round-half-up everywhere.
- **EXP/Rank renamed to EPX/Level**; the defender also earns EPX (DEF ×1.2 / ×1 / ×1.5).
- **AI**: weighted random Standard / Special / Defend choice by HP (60/25/15, below 50 % HP 40/15/45), climbs in its own tree instead of jumping between trees, and gets the same stamina spread as the player on top of its difficulty aim error.
- **Angle and power** change by ±1 per press (`Shift` for ±5); the match starts at 45° / 67 %.
- **End screen** shows per-side match statistics: total damage, Special hit rate (direct / graze / miss), biggest hit and critical hits.
- Tests rewritten for the new rules (`50 passed`); README, `docs/GAME_RULES.md`, `docs/ARCHITECTURE.md`, `docs/TEST_REPORT.md` and all screenshots updated.

### Fixed
- **Special cooldown was one turn short**: Trash Can / Durian could throw every 2nd turn and Coconut every turn. It now locks 2 / 1 / 2 own turns as the rules say. A new test plays the cooldown through real player and AI turns; balance was re-run (see `docs/TEST_REPORT.md`).

### Balance
- With the corrected cooldown the Durian Monkey won 58–69 % of its matchups. Tuned after simulating eleven candidates on the real game code: **Durian ATK 12–16 → 11–15** and **Coconut Special base 10 → 12**. All matchups are now 44–58 % across Easy / Medium / Hard and both play styles.

### Changed — code structure
- Split the 3,100-line `canopy_clash.py` into the `canopy/` package (`config`, `services`, `rules`, `units`, `ui`, `physics`, `ai`, `renderer`, `input_handler`, `game`). Code was moved verbatim with no gameplay changes; drawing and input handling became `RenderMixin` and `InputMixin`, which `CanopyClashGame` inherits.
- `canopy_clash.py` is now the entry point plus backward-compatible re-exports; `python canopy_clash.py` and `from canopy_clash import ...` work as before.
- CI compiles the whole package (`compileall`) instead of only `canopy_clash.py`.

## [1.0.0] - 2026-11-30

### Added
- Standalone single-module Python + Pygame game engine (`canopy_clash.py`, `1280x760` @ `60 FPS`) preserving the complete CS5001 Turn-Based Battle Game implementation.
- **Game Modes & Setup Screen**:
  - Interactive **1v1 Duel Mode** (default) and **3v3 Squad Mode** toggle.
  - Editable custom monkey names (up to 12 characters), Warrior/Tanker profession cards with live character previews, and **Easy / Medium / Hard** AI difficulty selector (`D` shortcut).
- **Professions & Distinct Role Mechanics**:
  - **Warrior** (`ATK 5–20`, `DEF 1–10`, Crimson Headband): Gains `+1 ATK` at the start of every turn (`role_turn_start_effect`) and bonus damage on heavy throws (`+2` Coconut, `+4` Spiky Durian) and high-altitude shots (`+1` to `+2`, `role_attack_bonus`).
  - **Tanker** (`ATK 1–10`, `DEF 5–15`, Cobalt Headband): Recovers `+4 HP` at turn start when `HP < 60` (`role_turn_start_effect`) and reduces unshielded incoming hit damage by `20%` with a minimum of `1` when damage `> 0` (`role_incoming_damage_modifier`).
- **Tree-Climbing & Parabolic Projectile Physics**:
  - Vertical trunk climbing (`W`/`S` or `Up`/`Down`) granting `+0` to `+3` elevation bonus damage.
  - Adjustable throw angle (`15°–75°`) and power (`35%–100%`) with a live golden dotted parabolic trajectory preview arc.
  - Sub-stepped 2D projectile kinematics with spin animation and motion trails for **Standard**, **Trash Can** (`20`), **Coconut** (`30`), and **Spiky Durian** (`40`), plus **Canopy Shield** (`3` charges per team, 1-round / 1-hit `0` DMG absorption).
- **Rule-Based Tactical AI**:
  - Per-turn random right-side canopy tree relocation (`tree_x` and `tree_y`) with dynamic tree trunk rendering.
  - Shield prioritization (`HP < 50`), lowest-HP player targeting, smart elevation climbing, and difficulty-scaled ballistic aim variance and item weights.
- **Audio, Logging & Progression**:
  - Zero-asset procedural 16-bit PCM WAV synthesis (`SoundManager`) for `throw`, `hit`, `shield`, `climb`, `promote`, `win`, and `lose` with `M` mute toggle.
  - Simultaneous scrollable sidebar feed and timestamped disk log (`EventLogger`).
  - Multi-rank `while exp >= 100:` promotion loop (`+2 ATK`, `+1 DEF` per rank).
- **Quality Assurance & CI**:
  - Comprehensive 27-test headless `pytest` suite across 7 modules in `tests/`.
  - Automated GitHub Actions workflow (`.github/workflows/python-tests.yml`) and documentation in `docs/`.
