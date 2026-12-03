# Canopy Clash: Tree-Climbing Monkey Battle

![Python Headless Tests](https://github.com/leonardoTT-debug/Canopy-Clash-Python-Battle-Game/actions/workflows/python-tests.yml/badge.svg)

**Canopy Clash: Tree-Climbing Monkey Battle** is a standalone 2D turn-based artillery and RPG battle game built in Python with Pygame for the **CS5001 Turn-Based Battle Game** project. Three monkey professions — **Trash Can**, **Coconut** and **Durian Monkey** — each bring their own Standard attack, aimed Special throwable with a side effect (stun, slide, bleed) and passive. Stamina, tree height and your aim decide the fight, with EPX/Level progression, procedurally synthesized retro audio, and rule-based AI opponents.

---

## Gameplay Screenshots

| Setup Screen (`3v3`, three professions) | 1v1 Duel (Durian Special mid-flight) |
| :---: | :---: |
| ![Main Setup Screen](docs/screenshots/01_setup_screen.png) | ![1v1 Battle](docs/screenshots/02_1v1_battle.png) |
| **3v3 Squad Battle (status icons: bleed, stun)** | **Aim Preview with Stamina Spread Lines** |
| ![3v3 Squad Battle](docs/screenshots/03_3v3_squad_battle.png) | ![Projectile Trajectory Preview](docs/screenshots/04_trajectory_preview.png) |
| **Defend: Canopy Shield halves the next hit** | **Victory Screen & Match Statistics** |
| ![Canopy Shield Activation](docs/screenshots/05_canopy_shield.png) | ![Victory Screen](docs/screenshots/06_victory_screen.png) |

---

## Key Features

- **Dual Battle Modes**: classic **1v1 Duel** or tactical **3v3 Squad** battles across rainforest trees.
- **Three Professions (class inheritance)**: `MonkeyUnit` base class with `TrashCanMonkey`, `CoconutMonkey` and `DurianMonkey` subclasses, each with its own stats, passive, Standard attack and Special throwable.
- **Three Actions per Turn**: **Standard** (auto-aimed, always hits), **Special** (manually aimed, cooldown, side effect) or **Defend** (halve the next hit).
- **Stamina & Aim**: Specials and climbing cost stamina; low stamina widens the random spread of your throw. The preview shows the arc to its apex plus two spread edge lines.
- **Tree Climbing**: climb up to 2 steps per turn for up to **+3 height bonus** damage (the Coconut Monkey climbs free and gets extra damage up high).
- **Status Effects**: Trash Can **stun** (Standard only), Coconut **slide** (knocked to the bottom), Durian **bleed** (−2 HP for 3 turns), with icons above each monkey.
- **Comeback Mechanics**: low-HP critical hits (HP ≤ 30 → 25 % chance of ×1.5) and EPX for the defender too.
- **Rule-Based AI (`Easy` / `Medium` / `Hard`)**: weighted random Attack / Special / Defend choice (favours Defend below 50 % HP), climbs in its own tree and aims with a difficulty-scaled error plus the same stamina spread as you.
- **Match Statistics**: the end screen shows total damage, Special hit rate, biggest hit and critical hits per side.
- **Zero External Assets**: visuals are drawn with Pygame primitives; all 7 sound effects are synthesized in memory with `wave`, `struct` and `math`.
- **Live & Persistent Battle Logging**: timestamped events stream to the sidebar and to `battle_event_log.txt`.

---

## Game Mechanics

The full rulebook is in [docs/GAME_RULES.md](docs/GAME_RULES.md). Summary:

### The Three Monkeys

Every monkey starts at **Level 1**, **100 HP**, **0 EPX**, with random ATK/DEF inside its range.

| | Trash Can Monkey | Coconut Monkey | Durian Monkey |
| :--- | :---: | :---: | :---: |
| **ATK / DEF** | `8–12` / `6–10` | `10–14` / `4–8` | `11–15` / `2–6` |
| **Passive** | Iron Skin: unshielded hits ×0.8 (min 1) | High Ground: +1 / +2 DMG at height 2 / 3, free climbing | Fury: +1 ATK each turn (max +5) |
| **Standard `[1]`** | Bottle Cap: +1 DMG, 8 stamina | Coconut Shell: +2 DMG, 10 stamina | Durian Branch: +0 DMG, 12 stamina |
| **Special `[2]`** | Trash Can: base 12, 15 stamina, every 3rd turn | Coconut: base 12, 20 stamina, every 2nd turn | Durian: base 18, 30 stamina, every 3rd turn |
| **Side effect** | Stun: Standard only next turn | Slide to the bottom of the tree | Bleed: −2 HP × 3 turns |

### Damage

- **Standard**: $\max(0,\ \text{ATK} - \text{DEF} + R + H + B)$ — auto-aimed, always hits.
- **Special**: $\max(0,\ \text{round}((\text{Base} + \text{ATK} - \text{DEF} + R + H) \times \text{Acc}))$.
- $R$ = random `−5…+10`, $H$ = height bonus (+ High Ground), $B$ = Standard bonus, Acc = accuracy.
- Order: raw damage → low-HP crit → shield halves (rounded down) **or** Iron Skin ×0.8 → HP & EPX → side effect (Special, damage > 0, not shielded) → eliminations.
- **Accuracy**: direct hit (`≤ 38 px`) 100 %, graze (`38–95 px`) 90 % → 45 %, miss (`> 95 px`) 0 % and the shield is not used up.
- **Stamina spread** at release: angle ±(2 + 10(1 − S/100))°, power ±(2 + 12(1 − S/100)) %, S = stamina left after paying.

### Stamina, Defend and EPX

- **Stamina** 0–100: player monkeys start at 70, AI at 100 (the player moves first); +15 each own turn (not the first); climbing up costs 5 per step.
- **Defend `[3]`**: 3 per team per match; halves the next hit and blocks its side effect; +15 extra stamina; fades at your next turn start.
- **EPX**: attacker gains the damage dealt; a surviving defender gains DEF (×1.2 if damage > 10, ×1.5 if 0). Every 100 EPX: Level +1, ATK +2, DEF +1 (multiple levels at once).

### Rule-Based AI & Difficulty Levels

> **Note on AI Implementation:** opponents use rule-based heuristics and analytical ballistic equations — no machine learning or generative AI APIs.

Each AI turn picks an action by weighted random — **HP ≥ 50 %: Standard 60 / Special 25 / Defend 15; HP < 50 %: 40 / 15 / 45** — after removing actions it cannot use. Defend goes to its lowest-HP monkey; otherwise its highest-ATK monkey climbs and attacks your lowest-HP monkey.

| Difficulty | Special Aim Error | Max Climb Steps | Follows Climb Strategy |
| :--- | :---: | :---: | :---: |
| **Easy** | `±7.0°`, `±9.0%` | `1` | `40%` |
| **Medium** | `±2.4°`, `±3.0%` | `1` | `82%` |
| **Hard** | `±0.6°`, `±0.9%` | `2` | `100%` |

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
| **Mouse Click** | Toggle `1v1`/`3v3`, `Easy`/`Medium`/`Hard`, focus name box, pick Trash Can / Coconut / Durian, start match | Click HUD buttons, or click a friendly/enemy monkey to select it |
| **`W` / `Up`**, **`S` / `Down`** | Type into focused name slot | Climb up (5 stamina, free for Coconut) / down (free); max 2 steps per turn |
| **`Q` / `E`** | Type into focused name slot | Angle −1 / +1 (`15°–75°`, hold `Shift` for `±5°`) |
| **`Left` / `Right`** | — | Power −1 / +1 (`35%–100%`, hold `Shift` for `±5%`) |
| **`1`** | Type into focused name slot | **Standard** attack (auto-aim, always hits) |
| **`2`** | Type into focused name slot | **Special** throw with the current angle/power |
| **`3`** | Type into focused name slot | **Defend** (Canopy Shield: next hit halved) |
| **`Space` / `Enter`** | `Enter` launches match | Repeat the last attack type (`Enter` rematches on `GAME_OVER`) |
| **`Tab` / `T`** | `Tab` cycles name input slots | `Tab` cycles active ally (`3v3`); `T` cycles enemy target (`3v3`) |
| **`D`** | Cycles AI Difficulty (when name box unfocused) | Cycles AI Difficulty (`Easy -> Medium -> Hard`) |
| **`M`** | Mute/Unmute audio (when name box unfocused) | Toggle sound effects (`Audio: ON / OFF`) |
| **Mouse Wheel** | Scroll Battle Event Log | Scroll Battle Event Log sidebar |

---

## Software Architecture & OOP Design

The game code lives in the `canopy/` package, one module per responsibility. `canopy_clash.py` stays the entry point (`python canopy_clash.py`) and re-exports every public name, so `from canopy_clash import ...` keeps working. Documentation is in `docs/` and unit tests in `tests/`.

```
canopy_clash.py          entry point + backward-compatible re-exports
canopy/
├── config.py            constants, tuning values, difficulty profiles, colours
├── services.py          EventLogger, SoundManager
├── rules.py             damage / spread / crit / EPX / stat formulas
├── units.py             MonkeyUnit base + 3 profession subclasses, Team
├── ui.py                FloatingText, UIButton, SetupSlot
├── physics.py           solve_ballistic_aim, Projectile
├── ai.py                enemy AI action, climb & shot decisions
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
    PlayerTeam --> UnitsP["MonkeyUnit subclasses (1 or 3)"]
    AITeam --> UnitsA["MonkeyUnit subclasses (1 or 3 AI##)"]
    UnitsP --> Prof["TrashCanMonkey / CoconutMonkey / DurianMonkey"]
    Game --> Proj["Projectile (Parabolic Physics & Preview Arc)"]
    Game --> UI["UIButton & FloatingText (HUD Controls & Combat Popups)"]
    Game --> Audio["SoundManager (In-Memory Procedural PCM WAV)"]
    Game --> Log["EventLogger (Sidebar Feed + battle_event_log.txt)"]
```

### Core Implemented Classes

- **`MonkeyUnit`** (base class): identity (`name`, `is_player`), stats (`hp`, `atk`, `defense`, `epx`, `level`, `stamina`), tree position, shield and status effects (`stun_turns`, `bleed_turns`, `slide_marker`), cooldown, `climb()`, `height_bonus()`, `take_damage()`, `begin_turn()` and `gain_epx()`. Subclasses override `modify_incoming_damage`, `passive_height_bonus`, `climb_cost`, `turn_start_passive` and `special_attack(target)`.
- **`TrashCanMonkey` / `CoconutMonkey` / `DurianMonkey`**: the three professions; `create_monkey(name, profession)` builds the right one.
- **`Team`**: 1 or 3 monkeys, the shared 3 shields (`activate_shield`, `expire_shields`), the 2-step climb budget per turn (`try_climb`), team turn start/end, and `remove_defeated`.
- **`Projectile`**: Integrates 2D parabolic motion (`vx`, `vy`, `GRAVITY = 520 px/s²`) across 4 sub-steps per frame for anti-tunneling collision detection, records closest approach distances per enemy, renders spinning artwork for all six throwables, and exposes `sample_preview_arc()` for the aim preview (to the apex + 0.2 s).
- **`EventLogger`**: Formats battle events with `[YYYY-MM-DD HH:MM:SS]` timestamps, maintains categorized entries + scroll state for the right-hand HUD log, and appends entries immediately to disk.
- **`SoundManager`**: Synthesizes 7 retro 16-bit mono PCM `.wav` waveforms (`throw`, `hit`, `shield`, `climb`, `promote`, `win`, `lose`) in memory via `io.BytesIO`, gracefully supporting headless/dummy audio environments and live `M` muting.
- **`UIButton`**: Reusable Pygame control component handling hover highlights, gold selection borders, sublabels, hit-testing (`contains`), and strict visual/interactive lockout outside `PLAYER_TURN`.
- **`FloatingText`**: Rising, fading combat popups (`-HP`, `+EPX`, `+1 ATK`, `CRITICAL!`, `STUNNED!`, `SHIELD UP!`, `LEVEL UP!`).
- **`CanopyClashGame`**: Top-level controller: the `60 FPS` loop, 5-state turn machine, turn start/end, the three player actions, AI turns (`execute_ai_decision`), combat resolution, match statistics, rendering and input dispatch.

### Projectile Physics & Ballistic Solver

Given launch angle $\theta \in [15^\circ, 75^\circ]$ and power percentage $p \in [35\%, 100\%]$ with $v = \frac{p}{100} V_{\max}$ ($V_{\max} = 780\text{ px/s}$, $g = 520\text{ px/s}^2$):

$$x(t) = x_0 \pm v \cos(\theta)\,t, \qquad y(t) = y_0 - v \sin(\theta)\,t + \tfrac{1}{2} g t^2$$

`Projectile.sample_preview_arc()` and `Projectile.update()` use the same kinematics, so the preview matches the flight (before the stamina spread). For Standard attacks and the AI's Special aim, `solve_ballistic_aim()` solves the exact speed $v$ required to intersect $(x_t, y_t)$ across candidate elevation angles:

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
- **Headless Automated Pytest Suite**: **`50 passed, 0 failed, 0 skipped`** across 7 test modules (`test_monkey_unit.py`, `test_combat.py`, `test_team.py`, `test_projectile.py`, `test_ai.py`, `test_game_state.py`, `test_gui.py`).
- **Headless match smoke runs**: dozens of complete 1v1 and 3v3 matches played through the real game loop at every difficulty with no errors or stuck states.
- The screenshots in `docs/screenshots/` were rendered from real game states of the current build (headless, dummy video driver).
- See [docs/TEST_REPORT.md](docs/TEST_REPORT.md) for details, including the balance check on the real game code.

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
