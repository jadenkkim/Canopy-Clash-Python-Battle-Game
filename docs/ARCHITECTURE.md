# Software Architecture

The game is an object-oriented Python package (`canopy/`) with strict separation between **domain combat logic**, **physics simulation**, **procedural audio/logging services**, and **Pygame state-machine presentation**. `canopy_clash.py` is the entry point and re-exports every public name for backward compatibility.

## 0. Module Layout

| Module | Contents | Imports from |
|---|---|---|
| `canopy/config.py` | Window layout and every rule number: professions, Standard/Special tables, stamina, spread, crit, shield, AI weights, difficulty profiles, colours | — |
| `canopy/services.py` | `EventLogger`, `SoundManager` | config |
| `canopy/rules.py` | Pure formulas: `roll_profession_stats`, `compute_aim_accuracy`, `stamina_spread`, `apply_stamina_spread`, `calculate_raw_damage`, `apply_low_hp_crit`, `calculate_target_epx`, `round_half_up`, `generate_ai_name` | config |
| `canopy/units.py` | `MonkeyUnit` base class, `TrashCanMonkey` / `CoconutMonkey` / `DurianMonkey`, `create_monkey()` factory, `Team` | config, rules, services |
| `canopy/ui.py` | `FloatingText`, `UIButton`, `SetupSlot`, setup-card layout helpers | config |
| `canopy/physics.py` | `launch_velocity`, `solve_ballistic_aim`, `Projectile` (flight, hit detection, preview arc, drawing) | config, units |
| `canopy/ai.py` | `choose_ai_action`, `select_ai_attacker` / `select_ai_target` / `select_shield_unit`, `compute_smart_climb_direction`, `compute_ai_shot_parameters` | config, units, physics |
| `canopy/renderer.py` | `RenderMixin` — `draw()` and every `_draw_*()` method | config, rules, ui, units, physics |
| `canopy/input_handler.py` | `InputMixin` — `handle_event()` and every `_handle_*()` method | config, ui |
| `canopy/game.py` | `CanopyClashGame(RenderMixin, InputMixin)` — setup, turn flow, actions, combat resolution, match stats, `update()`, `run()` | all of the above |

Rule: a module may only import modules listed above it. `rules.py` refers to `MonkeyUnit` in type hints only, so it imports it under `TYPE_CHECKING` to avoid a circular import with `units.py`.

The two mixins exist to keep `CanopyClashGame` readable: their methods use `self` like any other method, but drawing and input code live in their own files.

---

## 1. Inheritance: the Monkey classes

The assignment's OOD requirement (a base character class with specialised subclasses) maps onto `MonkeyUnit` and its three professions. The base class owns everything shared (HP, ATK/DEF, EPX/Level, stamina, cooldown, shield, status effects, climbing, `take_damage`, `begin_turn`, `gain_epx`). Each subclass sets its `PROFESSION` (which selects its numbers in `config.py`) and overrides only the hooks that make it different:

| Hook (base default) | `TrashCanMonkey` | `CoconutMonkey` | `DurianMonkey` |
|---|---|---|---|
| `modify_incoming_damage(d)` (unchanged) | Iron Skin: `max(1, round(d × 0.8))` | — | — |
| `passive_height_bonus()` (0) | — | High Ground: +1 at height 2, +2 at height 3 | — |
| `climb_cost(direction)` (5 up, 0 down) | — | always 0 | — |
| `turn_start_passive()` (0) | — | — | Fury: +1 ATK, max +5 |
| `special_attack(target)` (abstract) | Stun | Slide to the bottom | Bleed 2 HP × 3 turns |

`MonkeyUnit` itself cannot be instantiated (it raises `TypeError`); use `create_monkey(name, profession, ...)` or a subclass.

```mermaid
classDiagram
    class MonkeyUnit {
        +str PROFESSION
        +int hp, atk, defense, epx, level
        +int stamina, fury, special_cooldown
        +bool shield_active, stunned
        +int stun_turns, bleed_turns
        +effective_atk() int
        +height_bonus() int
        +attack_height_bonus() int
        +can_use_special() bool
        +can_defend() bool
        +can_climb(direction) bool
        +use_standard() str
        +use_special() str
        +take_damage(raw) int
        +begin_turn(first_turn, logger) dict
        +end_turn() None
        +gain_epx(amount, logger, sound) int
        +modify_incoming_damage(d) int
        +passive_height_bonus() int
        +climb_cost(direction) int
        +turn_start_passive(logger) int
        +special_attack(target) str
    }
    class TrashCanMonkey {
        +modify_incoming_damage(d) int
        +special_attack(target) str
    }
    class CoconutMonkey {
        +passive_height_bonus() int
        +climb_cost(direction) int
        +special_attack(target) str
    }
    class DurianMonkey {
        +turn_start_passive(logger) int
        +special_attack(target) str
    }
    class Team {
        +List~MonkeyUnit~ units
        +int shields_remaining
        +int climb_steps_used
        +int turns_taken
        +climbs_left() int
        +try_climb(unit, direction) bool
        +activate_shield(unit, logger, sound) bool
        +begin_turn(logger) List
        +end_turn() None
        +remove_defeated(logger) List
    }
    MonkeyUnit <|-- TrashCanMonkey
    MonkeyUnit <|-- CoconutMonkey
    MonkeyUnit <|-- DurianMonkey
    Team *-- MonkeyUnit : 1..3
```

---

## 2. Component Diagram

```mermaid
classDiagram
    class CanopyClashGame {
        +str state
        +str mode
        +str difficulty
        +Team player_team
        +Team ai_team
        +Projectile active_projectile
        +dict match_stats
        +start_match() None
        +player_climb(direction) bool
        +player_fire_attack(attack_kind) bool
        +player_use_shield() bool
        +execute_ai_decision(ai_team, player_team) str
        +handle_event(event) bool
        +update(dt) None
        +draw() None
        +run(max_frames) None
    }
    class Projectile {
        +str item_type
        +str attack_kind
        +update(dt, enemy_units) None
        +sample_preview_arc(...) List
        +draw(surface) None
    }
    CanopyClashGame *-- Team : player & AI
    CanopyClashGame o-- Projectile : active flight
    CanopyClashGame *-- EventLogger : logs events
    CanopyClashGame *-- SoundManager : audio
    CanopyClashGame *-- UIButton : HUD & Setup controls
    CanopyClashGame *-- FloatingText : combat popups
    Projectile --> MonkeyUnit : attacker & target
```

---

## 3. Turn State Machine

```mermaid
stateDiagram-v2
    [*] --> SETUP
    SETUP --> PLAYER_TURN : start_match()
    PLAYER_TURN --> PROJECTILE : player_fire_attack("Standard" / "Special")
    PLAYER_TURN --> AI_THINK : player_use_shield()
    PROJECTILE --> AI_THINK : player throw resolved
    PROJECTILE --> PLAYER_TURN : AI throw resolved
    AI_THINK --> PROJECTILE : execute_ai_decision() == "attack" / "special"
    AI_THINK --> PLAYER_TURN : execute_ai_decision() == "defend"
    PROJECTILE --> GAME_OVER : a team has no living units
    AI_THINK --> GAME_OVER : bleed at turn start
    PLAYER_TURN --> GAME_OVER : bleed at turn start
    GAME_OVER --> PLAYER_TURN : Quick Rematch
    GAME_OVER --> SETUP : Setup Screen
    PLAYER_TURN --> SETUP : top-right Setup button
```

Every handoff goes through `_begin_ai_turn()` / `_begin_player_turn()`, which end the previous team's turn (`Team.end_turn()` clears stun and slide markers) and run the next team's turn start (`_start_team_turn()` → `Team.begin_turn()`): shields expire → stamina +15 (not on a team's first turn) → cooldown −1 → bleed tick → fury → stun check. The victory check runs after the bleed tick and after every resolved throw.

### Combat resolution (`_resolve_projectile_impact`)
1. Pick the hit target: Standard always hits its intended target; a Special hits the directly struck enemy, or the closest one with graze accuracy, or misses.
2. `calculate_raw_damage` → `apply_low_hp_crit` → `MonkeyUnit.take_damage` (shield halves and is consumed, otherwise the profession armor applies).
3. Side effect (`attacker.special_attack(target)`) only for a Special with damage > 0 that was not shielded.
4. EPX for both sides, eliminations, victory check, next turn.

### Input safety & lockout
`update()` → `_sync_buttons()` disables every climb, aim and action button outside `PLAYER_TURN`, and greys out actions the active monkey cannot use (cooldown, stamina, no shields, already shielded, stunned). Keyboard combat handlers only run in `PLAYER_TURN`, and every action method re-checks the rules itself.

---

## 4. Physics & Ballistic Solver Design

### Forward kinematics (`Projectile`)
Given launch speed $v = \frac{\text{power}}{100} \cdot V_{\max}$ and elevation angle $\theta \in [15^\circ, 75^\circ]$:
- $v_x = \pm v \cos\theta$ (`+1` for the player throwing right, `-1` for the AI throwing left)
- $v_y = -v \sin\theta$ (screen $y$-axis points downward)
- Each frame is split into `4` integration sub-steps so fast throws cannot tunnel past `DIRECT_HIT_RADIUS = 38 px`.

### Stamina spread
A Special's angle and power are deviated at release, uniformly within ±(2 + 10 × (1 − S/100))° and ±(2 + 12 × (1 − S/100))%, where S is the stamina left after paying for the throw. The preview (`sample_preview_arc`) draws the aimed arc up to the apex + 0.2 s plus the two extreme arcs.

### Analytical ballistic solver (`solve_ballistic_aim`)
For horizontal separation $\Delta x = |x_t - x_0|$ and vertical offset $\Delta y = y_t - y_0$, the launch speed for a candidate angle $\theta$ is:

$$v = \sqrt{\frac{g \, \Delta x^2}{2 \cos^2\theta \, (\Delta y + \Delta x \tan\theta)}}$$

Candidate angles across $[25^\circ, 75^\circ]$ are evaluated to find one whose power lies within `[35%, 100%]`. Standard attacks use it to auto-aim; the AI uses it for the perfect Special aim before adding its difficulty error.

---

## 5. Headless Testability

- `CanopyClashGame(headless=True, log_path=...)` initialises Pygame with `pygame.HIDDEN`, mutes audio playback, and routes `EventLogger` disk writes to temporary test directories.
- Rule code (`rules.py`, `units.py`, `ai.py`) takes optional `rng` arguments, so tests can make random rolls deterministic.
- `SoundManager` synthesises its 7 retro 16-bit PCM `.wav` buffers in memory and degrades gracefully (`available = False`) when `SDL_AUDIODRIVER=dummy` or audio hardware is absent.
