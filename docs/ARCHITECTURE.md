# Software Architecture

The game is an object-oriented Python package (`canopy/`) with strict separation between **domain combat logic**, **physics simulation**, **procedural audio/logging services**, and **Pygame state-machine presentation**. `canopy_clash.py` is the entry point and re-exports every public name for backward compatibility.

## 0. Module Layout

| Module | Contents | Imports from |
|---|---|---|
| `canopy/config.py` | Window layout, gameplay tuning constants, difficulty profiles, colour palette | — |
| `canopy/services.py` | `EventLogger`, `SoundManager` | config |
| `canopy/rules.py` | `generate_ai_name`, `roll_profession_stats`, `compute_aim_accuracy`, `calculate_raw_damage`, `calculate_target_exp` | config |
| `canopy/units.py` | `MonkeyUnit`, `Team` | config, rules, services |
| `canopy/ui.py` | `FloatingText`, `UIButton`, `SetupSlot` | config |
| `canopy/physics.py` | `solve_ballistic_aim`, `Projectile` | config, units |
| `canopy/ai.py` | `compute_smart_climb_direction`, `compute_ai_shot_parameters` | config, units, physics |
| `canopy/renderer.py` | `RenderMixin` — `draw()` and every `_draw_*()` method | config, units, ui, physics |
| `canopy/input_handler.py` | `InputMixin` — `handle_event()` and every `_handle_*()` method | config |
| `canopy/game.py` | `CanopyClashGame(RenderMixin, InputMixin)` — setup, turns, combat resolution, `update()`, `run()` | all of the above |

Rule: a module may only import modules listed above it. `rules.py` refers to `MonkeyUnit` in type hints only, so it imports it under `TYPE_CHECKING` to avoid a circular import with `units.py`.

The two mixins exist to keep `CanopyClashGame` readable: their methods still use `self` exactly as before, but drawing and input code live in their own files.

---

## 1. High-Level Component Diagram

```mermaid
classDiagram
    class CanopyClashGame {
        +str state
        +str mode
        +str difficulty
        +Team player_team
        +Team ai_team
        +Projectile active_projectile
        +List~FloatingText~ floating_texts
        +SoundManager sound
        +EventLogger logger
        +start_match() None
        +player_fire_attack(attack_type) None
        +player_use_shield() None
        +relocate_ai_units(ai_team, rng) List
        +execute_ai_decision(ai_team, player_team) str
        +handle_event(event) bool
        +update(dt) None
        +draw() None
        +run(max_frames) None
    }

    class Team {
        +str name
        +bool is_player
        +List~MonkeyUnit~ units
        +int shields_remaining
        +living_units() List~MonkeyUnit~
        +has_living_units() bool
        +activate_shield(unit, logger, sound) bool
        +expire_shields(logger) None
        +remove_defeated(logger) List~MonkeyUnit~
    }

    class MonkeyUnit {
        +str name
        +str profession
        +bool is_player
        +int hp
        +int atk
        +int defense
        +int exp
        +int rank
        +float tree_x
        +float tree_y
        +bool shield_active
        +height_bonus() int
        +climb(direction) bool
        +role_turn_start_effect(logger) int
        +role_attack_bonus(attack_type) int
        +role_incoming_damage_modifier(raw_damage) int
        +take_damage(raw_damage) int
        +gain_exp(amount, logger, sound) int
    }

    class Projectile {
        +float x
        +float y
        +float vx
        +float vy
        +float spin_angle
        +str item_type
        +bool active
        +update(dt, enemy_units) None
        +sample_preview_points(...) List
        +draw(surface) None
    }

    class EventLogger {
        +str filepath
        +List entries
        +int scroll_offset
        +log(message, category) str
        +clear_sidebar() None
    }

    class SoundManager {
        +bool muted
        +bool available
        +dict wav_bytes
        +toggle_mute() bool
        +play(name) None
    }

    class UIButton {
        +Rect rect
        +str label
        +bool enabled
        +bool selected
        +contains(pos) bool
        +draw(surface, font_main, font_sub, mouse_pos) None
    }

    class FloatingText {
        +str text
        +float x
        +float y
        +update(dt) None
        +draw(surface, font) None
    }

    CanopyClashGame *-- Team : manages player & AI
    CanopyClashGame o-- Projectile : active flight
    CanopyClashGame *-- EventLogger : logs events
    CanopyClashGame *-- SoundManager : synthesizes audio
    CanopyClashGame *-- UIButton : HUD & Setup controls
    CanopyClashGame *-- FloatingText : combat popups
    Team *-- MonkeyUnit : contains 1..3 units
    Projectile --> MonkeyUnit : attacker & hit target
```

---

## 2. Turn State Machine

```mermaid
stateDiagram-v2
    [*] --> SETUP
    SETUP --> PLAYER_TURN : start_match()
    PLAYER_TURN --> PROJECTILE : player_fire_attack()
    PLAYER_TURN --> AI_THINK : player_use_shield()
    PROJECTILE --> AI_THINK : Player shot resolved (both teams alive)
    PROJECTILE --> PLAYER_TURN : AI shot resolved (both teams alive)
    AI_THINK --> PROJECTILE : execute_ai_decision() == "attack"
    AI_THINK --> PLAYER_TURN : execute_ai_decision() == "shield"
    PROJECTILE --> GAME_OVER : Team has 0 living units
    GAME_OVER --> PLAYER_TURN : Quick Rematch
    GAME_OVER --> SETUP : Setup Screen
    PLAYER_TURN --> SETUP : Top-right Setup button
```

### Input Safety & Lockout
During `PROJECTILE`, `AI_THINK`, and `GAME_OVER`, `CanopyClashGame.update()` sets `enabled = False` on all player climb, aim, throwable, and shield `UIButton` instances, and keyboard combat handlers only execute inside `state == "PLAYER_TURN"`.

---

## 3. Physics & Ballistic Solver Design

### Forward Kinematics (`Projectile`)
Given launch speed $v = \frac{\text{power}}{100} \cdot V_{\max}$ and elevation angle $\theta \in [15^\circ, 75^\circ]$:
- $v_x = \pm v \cos\theta$ (`+1` for player throwing right, `-1` for AI throwing left)
- $v_y = -v \sin\theta$ (screen $y$-axis points downward)
- Each frame (`dt`) is subdivided into `4` integration sub-steps (`sub_dt = dt / 4`) to prevent fast projectiles from tunneling past `DIRECT_HIT_RADIUS = 38 px`.

### Analytical Ballistic Solver (`solve_ballistic_aim`)
For horizontal separation $\Delta x = |x_t - x_0|$ and vertical offset $\Delta y = y_t - y_0$, the required launch speed $v$ for candidate angle $\theta$ is solved in closed form:

$$v = \sqrt{\frac{g \, \Delta x^2}{2 \cos^2\theta \, (\Delta y + \Delta x \tan\theta)}}$$

Candidate angles across $[25^\circ, 75^\circ]$ are evaluated to select a trajectory whose required power percentage $\frac{v}{V_{\max}} \times 100$ lies cleanly within `[35%, 100%]`.

---

## 4. Headless Testability

- `CanopyClashGame(headless=True, log_path=...)` initializes Pygame with `pygame.HIDDEN`, mutes audio playback by default, and routes all `EventLogger` disk writes to temporary test directories.
- `SoundManager` synthesizes all 7 retro 16-bit mono PCM `.wav` buffers in memory (`io.BytesIO`) prior to mixer initialization and gracefully degrades (`self.available = False`) when `SDL_AUDIODRIVER=dummy` or audio hardware is absent.
