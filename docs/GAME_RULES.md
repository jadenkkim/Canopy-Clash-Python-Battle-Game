# Game Rules & Combat Mechanics

**Canopy Clash: Tree-Climbing Monkey Battle** blends turn-based RPG attribute progression from the CS5001 Turn-Based Battle Game specification with 2D artillery physics and vertical rainforest positioning.

---

## 1. Match Modes & Team Setup

- **1v1 Duel Mode (Default)**: One player-controlled monkey faces one AI monkey across opposing canopy trees.
- **3v3 Squad Mode**: Three player monkeys battle three AI monkeys across staggered canopy trees. On each player turn, you may select which living ally acts (`Tab` or mouse click) and which enemy unit to target (`T` or mouse click).
- **AI Opponent Naming**: AI combatants are automatically assigned unique two-digit identifiers matching `AI##` (e.g., `AI07`, `AI84`) and randomized professions.

---

## 2. Professions: Warrior vs. Tanker

Every unit begins at **Rank 1**, **100 / 100 HP**, and **0 EXP**, with randomized starting attributes and distinct role functions:

| Attribute / Ability | Warrior (Crimson Headband) | Tanker (Cobalt Headband) |
| :--- | :--- | :--- |
| **Starting HP** | `100` | `100` |
| **Starting ATK** | Random `5–20` | Random `1–10` |
| **Starting DEF** | Random `1–10` | Random `5–15` |
| **Turn-Start Passive (`role_turn_start_effect`)** | **Warrior Fury**: Gains **`+1 ATK`** at the start of every turn. | **Tanker Regen**: Recovers **`+4 HP`** at turn start when `HP < 60`. |
| **Offensive Passive (`role_attack_bonus`)** | **`+2` DMG** on Coconut, **`+4` DMG** on Durian, plus **`+1` / `+2` DMG** at height bonus `2` / `3`. | None (`+0`). |
| **Defensive Passive (`role_incoming_damage_modifier`)** | None (`100%` unshielded damage). | **Tanker Armor**: Reduces unshielded hit damage by **`20%`** (minimum `1` when raw damage `> 0`). |

---

## 3. Tree-Climbing & Elevation Bonus

During `PLAYER_TURN`, the active monkey can climb up (`W` / `Up`) or down (`S` / `Down`) between `TREE_MIN_Y = 165.0` (canopy crown) and `TREE_MAX_Y = 435.0` (lower trunk) in `30 px` increments:

$$\text{height\_bonus} = \text{round}\!\left(3 \times \frac{\text{TREE\_MAX\_Y} - \text{tree\_y}}{\text{TREE\_MAX\_Y} - \text{TREE\_MIN\_Y}}\right) \in \{0, 1, 2, 3\}$$

Climbing changes both your projectile launch altitude and your elevation damage bonus (`+0` to `+3` DMG).

---

## 4. Attack Types, Trajectory Accuracy & Damage Formulas

### Trajectory Accuracy Multiplier (`compute_aim_accuracy`)
Projectiles are simulated with sub-stepped kinematics (`GRAVITY = 520 px/s²`, `MAX_LAUNCH_SPEED = 780 px/s`). Accuracy depends on the projectile's closest approach distance $d$ to the target monkey:

- **Direct Hit ($d \le 38\text{ px}$)**: `aim_accuracy = 1.0` (`100%`)
- **Canopy Splash / Graze ($38\text{ px} < d \le 95\text{ px}$)**: Scales linearly from `0.90` down to `0.45`
- **Wide Miss ($d > 95\text{ px}$)**: `aim_accuracy = 0.0` (`0` DMG)

### Attack Types
1. **Standard Attack (`[1]`)** — Reliable RPG attack (auto-calibrates ballistic arc if current sliders would miss wide):
   $$\text{Raw Damage} = \max\bigl(0,\ \text{ATK}_{\text{atk}} - \text{DEF}_{\text{def}} + \text{random}(-5, 10) + \text{height\_bonus} + \text{role\_bonus}\bigr)$$
2. **Trash Can (`[2]`)** — Base `20` damage, aimed parabolic skill-shot:
   $$\text{Raw Damage} = \max\Bigl(0,\ \text{round}\bigl((20 + (\text{ATK}_{\text{atk}} - \text{DEF}_{\text{def}}) + \text{height\_bonus} + \text{role\_bonus}) \times \text{aim\_accuracy}\bigr)\Bigr)$$
3. **Coconut (`[3]`)** — Base `30` damage (`+2` Warrior heavy bonus), aimed parabolic skill-shot.
4. **Spiky Durian (`[4]`)** — Base `40` damage (`+4` Warrior heavy bonus), aimed parabolic skill-shot.

---

## 5. Canopy Shield (`[5]`)

- Each team has **3 Canopy Shield charges per match** (`MAX_SHIELDS_PER_TEAM = 3`).
- Activating a Canopy Shield consumes the turn, surrounds the active unit with a translucent cyan shield dome for **1 round**, and **completely absorbs the next incoming hit (`0` HP lost)**.
- Any unconsumed shield expires automatically at the start of that team's next turn.

---

## 6. Experience (EXP), Multi-Rank Promotion & Victory

- **Attacker EXP**: Gains EXP equal to actual HP damage dealt (`actual_damage`).
- **Defender EXP** (if surviving the hit):
  - `actual_damage > 10`: $\text{round}(\text{DEF} \times 1.20)$ (**+20% bonus**)
  - `1 <= actual_damage <= 10`: $\text{DEF}$ (base)
  - `actual_damage <= 0` (including **Canopy Shield blocks**): $\text{round}(\text{DEF} \times 1.50)$ (**+50% bonus**)
- **Multi-Rank Promotion**: Processed via `while exp >= 100:`:
  - Subtracts `100` EXP, increments `rank += 1`, and permanently grants **`+2 ATK`** and **`+1 DEF`**.
- **Elimination & Victory**: Units reaching `HP <= 0` are immediately removed from their `Team`. The match ends immediately in `GAME_OVER` once either team has zero living units.

---

## 7. Rule-Based Tactical AI & Difficulty Levels

Opponents use deterministic ballistic solving combined with rule-based heuristics (no machine learning or external APIs):

1. **Dynamic Per-Turn Tree Relocation**: On every AI turn, all living AI units leap to new non-overlapping right-side canopy trees (`tree_x` across `560..860 px`) and new trunk elevations (`tree_y`).
2. **Shield Priority**: If any living AI unit has `HP < 50` (and is unshielded) while team shields remain, the AI prioritizes activating **Canopy Shield** on its lowest-HP vulnerable unit.
3. **Target Selection & Smart Climbing**: Selects the highest-`ATK` living AI attacker, targets the lowest-`HP` living player unit, climbs upward for height advantage or descends evasively when wounded near the canopy crown, and computes a ballistic trajectory modified by difficulty:

| Difficulty | Angle Spread | Power Spread | Weapon Weights (Standard / Trash Can / Coconut / Durian) | Max Climb Steps / Turn | Smart Climb Probability |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Easy** | `±7.0°` | `±9.0%` | `45 / 25 / 20 / 10` | `1` | `40%` |
| **Medium** | `±2.4°` | `±3.0%` | `20 / 25 / 30 / 25` | `1` | `82%` |
| **Hard** | `±0.6°` | `±0.9%` | `8 / 12 / 35 / 45` | `2` | `100%` |
