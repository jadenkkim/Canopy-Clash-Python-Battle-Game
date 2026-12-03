# Canopy Clash: Tree-Climbing Monkey Battle

![Python Headless Tests](https://github.com/leonardoTT-debug/Canopy-Clash-Python-Battle-Game/actions/workflows/python-tests.yml/badge.svg)

**Canopy Clash: Tree-Climbing Monkey Battle** is a standalone 2D turn-based tactical artillery and RPG battle game built in Python with Pygame. Originally developed as an extended **CS5001 Turn-Based Battle Game** project, it combines classic RPG combatant attributes, distinct **Warrior** and **Tanker** role passives, and multi-rank experience progression with vertical rainforest tree-climbing, real-time parabolic trajectory aiming, procedurally synthesized retro audio, and rule-based tactical AI opponents.

---

## Gameplay Screenshots

| Main Setup Screen (`3v3` & Custom Squad) | 1v1 Duel Battle (Spiky Durian Mid-Flight) |
| :---: | :---: |
| ![Main Setup Screen](docs/screenshots/01_setup_screen.png) | ![1v1 Battle](docs/screenshots/02_1v1_battle.png) |
| **3v3 Squad Battle (Dynamic AI Tree Relocation)** | **Parabolic Trajectory Aim Preview** |
| ![3v3 Squad Battle](docs/screenshots/03_3v3_squad_battle.png) | ![Projectile Trajectory Preview](docs/screenshots/04_trajectory_preview.png) |
| **Canopy Shield Activation** | **Victory Screen & Match Summary** |
| ![Canopy Shield Activation](docs/screenshots/05_canopy_shield.png) | ![Victory Screen](docs/screenshots/06_victory_screen.png) |

---

## Key Features

- **Dual Battle Modes**: Play classic **1v1 Duel Mode** or tactical **3v3 Squad Mode** across staggered rainforest trees.
- **Custom Squad Builder**: Edit monkey names (up to 12 characters), choose **Warrior** or **Tanker** professions with live character previews, and switch AI difficulty on the fly.
- **Vertical Tree-Climbing Positioning**: Climb up or down tree trunks (`165 px` to `435 px`) to alter launch geometry and earn up to **`+3` elevation bonus damage**.
- **2D Parabolic Projectile Physics**: Adjust **Throw Angle (`15°–75°`)** and **Throw Power (`35%–100%`)** guided by a live golden dotted parabolic trajectory preview arc.
- **Four Attack Options & Canopy Shields**: Choose between reliable **Standard Attacks** and aimed skill-shot throwables (**Trash Can**, **Coconut**, **Spiky Durian**), or deploy a 1-round **Canopy Shield** (`3` charges per team) to absorb an incoming hit for `0` damage.
- **Distinct Role Mechanics**: Warriors scale offensively every turn and hit harder with heavy/high-altitude throws; Tankers regenerate health when below `60 HP` and mitigate `20%` of unshielded hit damage.
- **Rule-Based Tactical AI (`Easy` / `Medium` / `Hard`)**: Opponents relocate across right-side canopy trees every turn, prioritize shields when injured, climb tactically, target your weakest unit, and solve closed-form ballistic trajectories scaled by difficulty.
- **Zero External Assets**: All visuals are rendered procedurally via Pygame primitives, and all 7 retro sound effects are synthesized in memory as 16-bit PCM WAV buffers using Python's standard `wave`, `struct`, and `math` modules.
- **Live & Persistent Battle Logging**: Timestamped `[YYYY-MM-DD HH:MM:SS]` combat events stream to a scrollable HUD sidebar and save automatically to `battle_event_log.txt`.

---

## Game Mechanics

### Warrior vs. Tanker Comparison

Every combatant starts at **Rank 1**, **100 / 100 HP**, and **0 EXP**, with randomized starting stats and distinct role functions:

| Feature | Warrior (Crimson Headband) | Tanker (Cobalt Headband) |
| :--- | :--- | :--- |
| **Initial ATK Range** | `5 – 20` | `1 – 10` |
| **Initial DEF Range** | `1 – 10` | `5 – 15` |
| **Turn-Start Passive (`role_turn_start_effect`)** | **Warrior Fury**: Gains **`+1 ATK`** at the start of every turn. | **Tanker Regen**: Recovers **`+4 HP`** at turn start when `HP < 60`. |
| **Attack Bonus (`role_attack_bonus`)** | **`+2` DMG** with Coconut, **`+4` DMG** with Durian, plus **`+1` / `+2` DMG** at height bonus `2` / `3`. | `+0` |
| **Armor Mitigation (`role_incoming_damage_modifier`)** | None (`100%` unshielded damage taken). | **Tanker Armor**: Reduces unshielded hit damage by **`20%`** (minimum `1` when raw damage `> 0`). |

### Attack Types & Damage Rules

| Key | Attack / Action | Base Damage | Mechanics & Formula |
| :---: | :--- | :---: | :--- |
| **`1`** | **Standard Attack** | Stat Clash | $\max(0,\ \text{ATK} - \text{DEF} + \text{random}(-5, 10) + \text{height\_bonus} + \text{role\_bonus})$. Auto-calibrates arc if current sliders would miss wide. |
| **`2`** | **Trash Can** | `20` | Aimed parabolic throwable scaled by `(20 + (ATK - DEF) + height_bonus + role_bonus) * aim_accuracy`. |
| **`3`** | **Coconut** | `30` | Aimed parabolic throwable (`+2` Warrior heavy bonus) scaled by stat offset, height bonus, and `aim_accuracy`. |
| **`4`** | **Spiky Durian** | `40` | Heavy 12-spike throwable (`+4` Warrior heavy bonus) scaled by stat offset, height bonus, and `aim_accuracy`. |
| **`5`** | **Canopy Shield** | `0` DMG Taken | Consumes `1` of `3` team shield charges; blocks the next incoming hit (`0` HP lost) for `1` round. |

- **Trajectory Accuracy (`compute_aim_accuracy`)**:
  - **Direct Hit (`<= 38 px`)**: `1.0` (`100%` damage)
  - **Canopy Graze (`38 px – 95 px`)**: Linearly interpolated between `0.90` and `0.45`
  - **Wide Miss (`> 95 px`)**: `0.0` (`0` damage; does not consume defender's shield)
- **Experience & Multi-Rank Promotion**:
  - **Attacker EXP**: Equal to actual HP damage dealt.
  - **Defender EXP** (when surviving): `DEF` for `1–10` DMG, `round(DEF * 1.20)` (**+20%**) for `> 10` DMG, or `round(DEF * 1.50)` (**+50%**) for `<= 0` DMG (including shield blocks).
  - **Promotion Loop**: Evaluated with `while exp >= 100:`, subtracting `100` EXP per promotion and granting **`+1 Rank`**, **`+2 ATK`**, and **`+1 DEF`**.

### Rule-Based Tactical AI & Difficulty Levels

> **Note on AI Implementation:** Opponents use deterministic rule-based heuristics and analytical ballistic equations — the game does **not** use machine learning, neural networks, or generative AI APIs.

On **every AI turn**, living AI units first leap to new non-overlapping right-side canopy trees (`tree_x` and `tree_y`), prioritize **Canopy Shield** if any unshielded AI unit has `HP < 50` and charges remain, or select their highest-`ATK` attacker to climb tactically and fire at the lowest-`HP` player monkey:

| Difficulty | Angle Variance | Power Variance | Weapon Weights (`Std / Can / Coco / Durian`) | Max Climb Steps | Smart Climb Rate |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Easy** | `±7.0°` | `±9.0%` | `45 / 25 / 20 / 10` | `1` | `40%` |
| **Medium** | `±2.4°` | `±3.0%` | `20 / 25 / 30 / 25` | `1` | `82%` |
| **Hard** | `±0.6°` | `±0.9%` | `8 / 12 / 35 / 45` | `2` | `100%` |

---

## Installation & Quick Start

### Supported Python Versions
Empirically verified with **`pygame 2.6.1`** on **Python 3.9 (`3.9.6`)** and **Python 3.12 (`3.12.10`)** (and CI-tested on **Python 3.10** and **Python 3.12**). Python `3.10–3.12` is recommended so `pip` installs prebuilt `pygame` wheels without compiling SDL from source.

### macOS / Linux

```bash
git clone https://github.com/leonardoTT-debug/Canopy-Clash-Python-Battle-Game.git
cd Canopy-Clash-Python-Battle-Game

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python canopy_clash.py
```

### Windows (PowerShell / Command Prompt)

```powershell
git clone https://github.com/leonardoTT-debug/Canopy-Clash-Python-Battle-Game.git
cd Canopy-Clash-Python-Battle-Game

python -m venv .venv
# PowerShell:
.\.venv\Scripts\Activate.ps1
# Or Command Prompt (cmd.exe):
.\.venv\Scripts\activate.bat

python -m pip install -r requirements.txt
python canopy_clash.py
```

---

## Controls Reference

| Control | Setup Screen | Battle (`PLAYER_TURN`) |
| :--- | :--- | :--- |
| **Mouse Click** | Toggle `1v1`/`3v3`, `Easy`/`Medium`/`Hard`, focus name box, pick `Warrior`/`Tanker`, start match | Click HUD buttons or click directly on any friendly/enemy monkey to select |
| **`W` / `Up`**, **`S` / `Down`** | Type into focused name slot | Climb Up / Climb Down active tree trunk (`+0..+3` height bonus) |
| **`Q` / `E`** | Type into focused name slot | Decrease / Increase Throw Angle (`15°–75°`, hold `Shift` for `±5°`) |
| **`Left` / `Right`** | — | Decrease / Increase Throw Power (`35%–100%`, hold `Shift` for `±5%`) |
| **`1` / `2` / `3` / `4`** | Type into focused name slot | Fire **Standard** / **Trash Can** / **Coconut** / **Spiky Durian** |
| **`Space` / `Enter`** | `Enter` launches match | Repeat throw with currently highlighted weapon (`Enter` rematches on `GAME_OVER`) |
| **`5`** | Type into focused name slot | Activate **Canopy Shield** (`3` per team, blocks 1 hit for 1 round) |
| **`Tab` / `T`** | `Tab` cycles name input slots | `Tab` cycles active ally (`3v3`); `T` cycles enemy target (`3v3`) |
| **`D`** | Cycles AI Difficulty (when name box unfocused) | Cycles AI Difficulty (`Easy -> Medium -> Hard`) |
| **`M`** | Mute/Unmute audio (when name box unfocused) | Toggle procedural sound effects (`Audio: ON / OFF`) |
| **Mouse Wheel** | Scroll Battle Event Log | Scroll Battle Event Log sidebar |

---

## Software Architecture & OOP Design

The game code lives in the `canopy/` package, one module per responsibility. `canopy_clash.py` stays the entry point (`python canopy_clash.py`) and re-exports every public name, so `from canopy_clash import ...` keeps working. Documentation is in `docs/` and unit tests in `tests/`.

```
canopy_clash.py          entry point + backward-compatible re-exports
canopy/
├── config.py            constants, tuning values, difficulty profiles, colours
├── services.py          EventLogger, SoundManager
├── rules.py             damage / EXP / profession stat formulas
├── units.py             MonkeyUnit, Team
├── ui.py                FloatingText, UIButton, SetupSlot
├── physics.py           solve_ballistic_aim, Projectile
├── ai.py                enemy AI climb & shot decisions
├── renderer.py          RenderMixin: every draw / _draw_* method
├── input_handler.py     InputMixin: keyboard & mouse handlers
└── game.py              CanopyClashGame state machine (inherits both mixins)
```

Lower modules never import higher ones (`config` → `services`/`rules` → `units` → `physics` → `ai` → `game`), which keeps the package free of circular imports.

```mermaid
flowchart TD
    Main["main()"] --> Game["CanopyClashGame (State Machine: SETUP / PLAYER_TURN / PROJECTILE / AI_THINK / GAME_OVER)"]
    Game --> PlayerTeam["Team (Player Squad, 3 Shields)"]
    Game --> AITeam["Team (AI Squad, 3 Shields)"]
    PlayerTeam --> UnitsP["MonkeyUnit (1 or 3 Combatants)"]
    AITeam --> UnitsA["MonkeyUnit (1 or 3 AI## Combatants)"]
    Game --> Proj["Projectile (Parabolic Physics & Preview Arc)"]
    Game --> UI["UIButton & FloatingText (HUD Controls & Combat Popups)"]
    Game --> Audio["SoundManager (In-Memory Procedural PCM WAV)"]
    Game --> Log["EventLogger (Sidebar Feed + battle_event_log.txt)"]
```

### Core Implemented Classes

- **`MonkeyUnit`**: Encapsulates unit identity (`name`, `profession`, `is_player`), combat stats (`hp`, `max_hp`, `atk`, `defense`, `exp`, `rank`), canopy coordinates (`tree_x`, `tree_y`), shield state, `climb()`, `height_bonus()`, profession hooks (`role_turn_start_effect`, `role_attack_bonus`, `role_incoming_damage_modifier`), `take_damage()`, and `gain_exp()`.
- **`Team`**: Aggregates `1` or `3` `MonkeyUnit` instances, tracks shared `shields_remaining` (`3`), enforces 1-round shield expiration (`expire_shields`), queries living combatants (`living_units`, `has_living_units`), and purges fallen units (`remove_defeated`).
- **`Projectile`**: Integrates 2D parabolic motion (`vx`, `vy`, `GRAVITY = 520 px/s²`) across 4 sub-steps per frame for anti-tunneling collision detection, records closest approach distances per enemy, renders spinning projectile artwork and fading trails, and exposes `sample_preview_points()` for the golden aiming arc.
- **`EventLogger`**: Formats battle events with `[YYYY-MM-DD HH:MM:SS]` timestamps, maintains categorized entries + scroll state for the right-hand HUD log, and appends entries immediately to disk.
- **`SoundManager`**: Synthesizes 7 retro 16-bit mono PCM `.wav` waveforms (`throw`, `hit`, `shield`, `climb`, `promote`, `win`, `lose`) in memory via `io.BytesIO`, gracefully supporting headless/dummy audio environments and live `M` muting.
- **`UIButton`**: Reusable Pygame control component handling hover highlights, gold selection borders, sublabels, hit-testing (`contains`), and strict visual/interactive lockout outside `PLAYER_TURN`.
- **`FloatingText`**: Rising, alpha-fading combat telemetry popups (`-HP`, `+EXP`, `+1 ATK`, `+4 HP`, `TREE LEAP!`, `SHIELD BLOCKED!`, `PROMOTION!`).
- **`CanopyClashGame`**: Top-level controller orchestrating the `60 FPS` loop, 5-state turn machine, AI relocation/climbing/ballistics (`relocate_ai_units`, `execute_ai_decision`), layered rainforest rendering, and input dispatch.

### Projectile Physics & Ballistic Solver

Given launch angle $\theta \in [15^\circ, 75^\circ]$ and power percentage $p \in [35\%, 100\%]$ with $v = \frac{p}{100} V_{\max}$ ($V_{\max} = 780\text{ px/s}$, $g = 520\text{ px/s}^2$):

$$x(t) = x_0 \pm v \cos(\theta)\,t, \qquad y(t) = y_0 - v \sin(\theta)\,t + \tfrac{1}{2} g t^2$$

Both `Projectile.sample_preview_points()` and `Projectile.update()` evaluate identical kinematics so the golden preview curve matches projectile flight. For AI turns (and uncalibrated Standard Attacks), `solve_ballistic_aim()` solves the exact speed $v$ required to intersect $(x_t, y_t)$ across candidate elevation angles:

$$v = \sqrt{\frac{g \, \Delta x^2}{2 \cos^2\theta \, (\Delta y + \Delta x \tan\theta)}}$$

---

## Testing & Verification

Install development dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run the full automated headless test suite:

```bash
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m pytest -v
```

Run individual test modules:

```bash
python -m pytest tests/test_combat.py -v
python -m pytest tests/test_ai.py -v
python -m pytest tests/test_gui.py -v
```

### Verified Test Results
- **Headless Automated Pytest Suite**: **`27 passed, 0 failed, 0 skipped`** across 7 test modules (`test_monkey_unit.py`, `test_combat.py`, `test_team.py`, `test_projectile.py`, `test_ai.py`, `test_game_state.py`, `test_gui.py`).
- **Scripted Live Windowed GUI Acceptance Harness**: **`16 / 16` checks passed** running on the native macOS `cocoa` display driver (`1280x760`) and `coreaudio` mixer, producing the 6 verified screenshots in `docs/screenshots/`.
- See [docs/TEST_REPORT.md](docs/TEST_REPORT.md) for full details and the distinction between headless unit tests, scripted live-window GUI acceptance checks, and interactive playtesting.

---

## Known Limitations & Future Opportunities

### Known Limitations
- **Fixed Window Resolution**: The UI layout is tailored to a fixed `1280x760` canvas rather than dynamic responsive window resizing.
- **Single Local Player vs. AI**: Multiplayer is currently single-player against rule-based AI (no local hot-seat or networked multiplayer mode).
- **Upstream Pygame Wheel Availability on Bleeding-Edge Python**: `pygame 2.6.1` provides prebuilt wheels on PyPI for Python `3.9–3.12`; newer pre-release/bleeding-edge interpreters (such as Python `3.14`) require `pygame-ce` or building SDL dependencies locally.

### Future Development Opportunities
- Local 2-player hot-seat turn mode and optional wind-vector modifiers affecting projectile horizontal acceleration.
- Destructible branch cover and environmental hazards (e.g., beehive knockdowns or bouncing vines).
- Persistent high-score leaderboard and JSON match replay export.

---

## Academic Attribution

Developed as an extended project for **CS5001 (Intensive Foundations of Computer Science)** — *Turn-Based Battle Game Specification*. All rights reserved by the author; no public open-source license has been granted unless explicitly added by the repository owner.
