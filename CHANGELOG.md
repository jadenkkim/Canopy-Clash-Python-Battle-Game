# Changelog

All notable changes to **Canopy Clash: Tree-Climbing Monkey Battle** are documented in this file.

## [Unreleased]

### Changed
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
