# Game Rules & Combat Mechanics

**Canopy Clash** is a turn-based monkey throwing battle. Three monkey professions each have their own Standard attack, Special throwable and passive; stamina, height and aim decide the fight. These rules apply to both 1v1 and 3v3. All numbers live in `canopy/config.py`.

---

## 1. Match Setup

| Item | Rule |
|---|---|
| Mode | 1v1 (default) or 3v3 |
| Player squad | Custom names (up to 12 characters); each monkey picks Trash Can, Coconut or Durian Monkey |
| AI squad | Unique names `AI00`–`AI99`; each profession has a 1/3 chance |
| AI difficulty | Easy / Medium (default) / Hard, `D` cycles it |
| Start positions | 1v1: player x = 205, AI x = 725, y = 315 (height +1). 3v3: player x = 115 / 215 / 315, AI x = 615 / 715 / 815, y = 245 / 325 / 405 |
| First move | The player always moves first. To offset that, player monkeys start with 70 stamina and AI monkeys with 100 |
| Terms | Turn = one side acts once; Round = player turn + AI turn |

---

## 2. The Three Monkeys

All monkeys have 100 HP. ATK and DEF are random integers inside the profession's range (inclusive), rolled at match start.

| | Trash Can Monkey (tank) | Coconut Monkey (climber) | Durian Monkey (bruiser) |
|---|---|---|---|
| ATK | 8–12 | 10–14 | 12–16 |
| DEF | 6–10 | 4–8 | 2–6 |
| Passive | **Iron Skin**: unshielded hits × 0.8 (rounded, min 1) | **High Ground**: +1 damage at height bonus 2, +2 at 3; climbing costs no stamina | **Fury**: +1 ATK at the start of each own turn, max +5 |
| Standard | Bottle Cap: +1 damage, 8 stamina | Coconut Shell: +2 damage, 10 stamina | Durian Branch: +0 damage, 12 stamina |
| Special | Trash Can: base 12, 15 stamina | Coconut: base 10, 20 stamina | Durian: base 18, 30 stamina |
| Cooldown | every 3rd turn | every 2nd turn | every 3rd turn |
| Side effect | Stun: Standard only next turn | Slide: knocked to the bottom of the tree | Bleed: −2 HP for 3 turns |
| Weakness | lowest ATK | no edge when low in the tree | lowest DEF, priciest Standard |

In code these are `TrashCanMonkey`, `CoconutMonkey` and `DurianMonkey`, subclasses of `MonkeyUnit`.

---

## 3. Turn Flow and Actions

Each turn: free actions first, then exactly **one** action, which ends the turn.

**Free actions** (do not end the turn): angle 15°–75° (±1, Shift ±5), power 35%–100% (±1, Shift ±5), climb (max 2 steps per turn, team total in 3v3), and in 3v3 switching the acting monkey (`Tab`) or the target (`T`).

| Key | Action | Assignment term | Rule |
|---|---|---|---|
| `1` | Standard | Attack | Auto-aimed, always hits, no stamina spread |
| `2` | Special | Special | Your own throwable: manually aimed, stamina spread, cooldown, side effect on damage |
| `3` | Defend | Defend | Next hit halved; +15 extra stamina this turn; 3 per team per match |

Cooldown "every 3rd turn" = after throwing, the next 2 own turns are locked and the 3rd is free again; "every 2nd turn" = 1 locked turn.

Unusable actions are greyed out: on cooldown, not enough stamina, no shields left or already shielded, or stunned.

**Turn start order** (each own turn): shields expire → stamina +15 (not on turn 1) → cooldown −1 → bleed tick (death check) → Fury +1 → stun check.

---

## 4. Damage

$$\text{Standard} = \max(0,\ \text{ATK} - \text{DEF} + R + H + B)$$
$$\text{Special} = \max\bigl(0,\ \text{round}((\text{Base} + \text{ATK} - \text{DEF} + R + H) \times \text{Acc})\bigr)$$

- **R**: random integer −5 … +10, rolled every attack
- **H**: height bonus 0–3, plus the Coconut Monkey's High Ground (+1 / +2)
- **B**: Standard bonus (+1 / +2 / +0)
- **Base**: Special base damage (12 / 10 / 18)
- **Acc**: accuracy 0–100 % (section 5)
- **ATK** includes level-ups and Fury

**Resolution order**
1. Raw damage from the formula.
2. Low-HP critical: attacker HP ≤ 30 and damage > 0 → 25 % chance of × 1.5 (rounded). Applies to Standard too; shows `CRITICAL!`.
3. Shield → damage halved (rounded down) and the shield is used up. No shield and Trash Can Monkey → × 0.8 (rounded, min 1).
4. Subtract HP, award EPX to both sides.
5. Damage > 0 and not shielded → apply the side effect.
6. HP ≤ 0 → eliminated, check for victory.

"Rounded" always means .5 rounds up.

---

## 5. Aiming, Accuracy and the Preview

| Item | Rule |
|---|---|
| Physics | speed = power % × 780 px/s, gravity 520 px/s², 4 integration sub-steps per frame |
| Preview | golden dashed arc up to the apex + 0.2 s, plus two faint edge arcs showing the largest possible deviation |
| Flight ends | within 38 px of an enemy, hits the ground (y ≥ 515) or leaves the arena |
| Who is hit | a direct hit is that monkey; otherwise the enemy closest to the path (never a teammate) |

**Stamina spread** (Specials only): at release, angle and power deviate uniformly within

- angle ± (2 + 10 × (1 − S/100))°
- power ± (2 + 12 × (1 − S/100)) %

where S is the stamina left after paying for the throw. HP does not affect accuracy.

| Closest distance to the target | Accuracy |
|---|---|
| ≤ 38 px (direct) | 100 % |
| 38–95 px (graze) | 90 % → 45 %, linear |
| > 95 px (miss) | 0 %; a shield is not used up |

---

## 6. Stamina

| Item | Rule |
|---|---|
| Range | 0–100, per monkey |
| Start | player monkeys 70, AI monkeys 100 |
| Regen | +15 for every monkey of the team at each own turn start (not on the first turn), max 100; Defend gives +15 more |
| Standard | 8 / 10 / 12 |
| Special | 15 / 20 / 30 |
| Climbing | 5 per step up, down is free; the Coconut Monkey climbs free |
| Not enough | that button is greyed out. Standard always works (stamina just floors at 0) |

---

## 7. Climbing and Height

| y (px) | Steps from the bottom | Height bonus |
|---|---|---|
| 435, 405 | 0–1 | +0 |
| 375, 345, 315 | 2–4 | +1 |
| 285, 255, 225 | 5–7 | +2 |
| 195, 165 | 8–9 | +3 |

- Height bonus = round(3 × (435 − y) / 270); 30 px per step, 10 positions.
- Max 2 moves per turn, up or down both count (team total in 3v3; the climber pays the stamina).
- Both sides climb only in their own tree; the AI no longer jumps between trees.
- A Coconut hit slides the target to y = 435 (height bonus 0).
- Height also moves the launch point, so the arc changes shape.

---

## 8. Side Effects

| Effect | Source | Rule | Lasts |
|---|---|---|---|
| Stun | Trash Can | no climbing, no Defend, no Special — Standard only | the target's next turn |
| Slide | Coconut | drops to the bottom of the tree, height bonus 0 | instant |
| Bleed | Durian | −2 HP at the start of each own turn; a re-hit resets it to 3 turns (no stacking) | 3 turns (6 HP) |

- Only a Special that deals damage (> 0) and is not shielded triggers its effect.
- In 3v3 only the monkey that was hit is affected.
- Bleed damage is not an attack: nobody earns EPX for it, and it can eliminate a monkey.
- Status icons above each monkey (blood drop, stars, slide arrow) show the turns left; the log records each effect.

---

## 9. Defend (Canopy Shield)

- 3 per team per match (shared in 3v3).
- Halves the next hit (rounded down) and blocks its side effect.
- Lasts until that team's next turn starts, used or not.
- Ends the turn; cannot stack on the same monkey; not allowed while stunned; a complete miss does not use it up.
- The shielding monkey gets +15 extra stamina that turn.
- Iron Skin does not stack with the shield.

---

## 10. EPX and Levels

| Item | Rule |
|---|---|
| Attacker | EPX = actual damage dealt (if > 0) |
| Defender (if alive) | damage > 10: DEF × 1.2; 1–10: DEF; 0 (miss or zero damage): DEF × 1.5; rounded |
| Level up | EPX ≥ 100 → Level +1, EPX −100 (the rest carries over), ATK +2, DEF +1; several levels at once are possible |
| No EPX | bleed damage |

---

## 11. Comebacks

- **Low-HP critical** (section 4) gives the side that is behind a chance to swing the fight.
- Accuracy depends on stamina, not HP, so taking damage never makes you miss more.
- Fury is capped at +5.
- The defender also earns EPX, so the side taking hits levels up faster.

---

## 12. AI Behaviour

The AI plays by the same rules. Each turn it picks an action by weighted random, then climbs and aims by difficulty.

| AI HP | Standard | Special | Defend |
|---|---|---|---|
| ≥ 50 % | 60 | 25 | 15 |
| < 50 % | 40 | 15 | 45 |

- Unavailable actions (cooldown, stamina, no shields, already shielded, stunned) are removed and the weights renormalised.
- It acts after 0.72 s of "thinking".
- 3v3: HP is judged by the lowest-HP AI monkey; Defend goes to the lowest-HP unshielded AI monkey; the attacker is the highest-ATK one; the target is the lowest-HP player monkey (tie: lower DEF).

| Difficulty | Climbing | Special aim error |
|---|---|---|
| Easy | up to 1 step, follows the strategy 40 % of the time | ±7°, ±9 % |
| Medium | up to 1 step, 82 % | ±2.4°, ±3 % |
| Hard | up to 2 steps, 100 % | ±0.6°, ±0.9 % |

The AI computes the perfect angle and power, adds its difficulty error, and then gets the same stamina spread as the player. When it does not follow the strategy, it climbs up, stays or climbs down at random.

---

## 13. Winning and the End Screen

- HP ≤ 0 removes the monkey immediately, including from bleed.
- Checked after every attack and after each turn start's bleed tick.
- A side with no living monkeys loses: Victory or Defeat screen and sound.
- End-screen stats per side: rounds, total damage, Special hit rate (direct / graze / miss counts), biggest single hit, critical hits.
- Then Quick Rematch (same setup) or back to the Setup screen.
- Everything is logged in the sidebar and in `battle_event_log.txt`.
