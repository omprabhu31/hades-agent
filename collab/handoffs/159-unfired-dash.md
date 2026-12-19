# 159: Dash presses that never fire
Status: DONE (evidence and design only, no policy change)
Owner: Claude (research sub-agent)

## Goal

Find out why some dash presses never fire, whether the policy could notice or avoid it, and whether that is worth a change.

## Context

- Base `2dd6806`. Read 157 and 158 (`fix/158-two-dashes`) first. The 158 review found hits landing after dash presses that never fired.
- Data: live084 to live095 without live085 (no input log): 12 runs, 4,373 fresh presses, 4,662 logged hits, 18,365 HP lost. All of it had been looked at before, so **nothing here is held out**.
- The fire and damage ledgers are used for scoring only.

## Scope

This file. Scripts and outputs are in the ignored `runtime/analysis/159/`.

## Acceptance criteria

Causes, detector figures, opportunity in HP, the "wait" alternative, and a recommendation with tests and live limits.

## Result in short

- **An ordinary hit reaction does not stop a dash.** Only a few attacks do: those whose hit effect sets `DisableAttack`. The game drops a dash pressed during that effect, which lasts 0.1 s for Berserker combos and 0.2 s for Grenadier bombs.
- Of 735 presses made just after an HP drop, 39 were dropped: 32 to such an attack and 7 to Death Defiance. The other 696 fired. Avoiding the dash in every hit reaction would delay 696 good dashes to save 39.
- **Recommendation: a one-decision wait for Berserker hits only, at low priority, and no retry.** It concerns 12 presses in 12 runs. At most 126 HP followed them (0.7% of all HP lost), of which 42 HP fell inside the immunity of the later dash.

## 1. Why presses do not fire

A press counts as fired if a `RushWeapon` fire follows within 0.30 s and before the next press. That gives 74 unfired presses. The review's 65 ignores the "before the next press" part: in 9 cases the fire it found belonged to the next press.

| Cause | Of 74 | Of the 65 | HP lost later* |
|---|---:|---:|---:|
| Hit by an attack that disables attacking | 36 | 35 | 185 |
| Empty clip (both charges used) | 18 | 11 | 0 |
| Death Defiance (the killing hit, then the slow-motion scene) | 12 | 12 | 0 |
| Dash queued behind a swing or cast, then a hit cancelled it | 5 | 5 | 58 |
| Tisiphone's arena change (the hero is moved by the game) | 2 | 2 | 0 |
| Unclear (0.2 s into a dash-strike, possibly recharging) | 1 | 0 | 0 |

\* From the next decision until the next dash that fired, or 1.0 s if sooner.

- The arena change is inferred: the hero's position jumps 1,378 units just before one press and 493 units 0.74 s after the other, with no hit logged.
- **Not causes:** no press was made while petrified or in a menu. A navigator veto can't be one, because these are the inputs actually sent.
- **The attacks behind the 36:** Berserker combo 12, Grenadier bombs 12, Exalted sword 4, Asterius combo 3, blast cube 3 (one sequence), Tisiphone's lasso 2.

### What the game does

- Most enemy hits carry `ZagreusOnHitStun` (0.2 to 0.5 s). It stops movement, not attacks, and is `Cancelable` (`Game/Projectiles/EnemyProjectiles.sjson`). `RushWeapon` has `CanCancelDisables = true` (`Game/Weapons/PlayerWeapons.sjson`). Dashes pressed in it fire as usual.
- The blocking hits carry `OnHitStun` or a relative, with `DisableAttack = true`:

| Block | Attacks met in these runs |
|---|---|
| 0.1 s | `BloodlessMeleeBerserker1/2`, `ShadeSwordWeapon/2`, `HarpyWhipArc`, `Minotaur5AxeCombo*`, `MinotaurLeapCombo*` |
| 0.2 s | `BloodlessGrenadierRanged/Cluster/DeathDrop`, `BloodlessSelfDestructDeathLob` |
| 0.35 s | spike and phalanx traps (one press 0.02 s after a spike trap still fired) |
| 0.7 to 0.75 s | `BlastCubeExplosion`, `HarpyWhipLasso` |

  Hades' bident combos (0.1 s) and Charon's attacks (0.2 to 0.5 s) have it too, but did not occur.
- **The boundary is sharp.** For the 0.1 s attacks every press up to 0.082 s after the hit was dropped. Of the three from 0.090 to 0.096 s, two fired. Every later one fired.
- **The game does not keep a press made during the block.** It does keep one made during a swing: 80 dashes fired more than 0.09 s late, 48 of them after the key was already up. A hit during that wait can cancel it (the 5 cases above).
- **Holding longer does not help.** In 23 of the 36 the key was still down more than 0.03 s after the block ended, by up to 0.21 s. None fired.
- **Pressing again once the block is over works.** All 19 presses made 0 to 0.15 s after a 0.1 or 0.2 s block ended fired. There is only one recorded sequence of repeated presses with a charge available: in live087 `A_Combat14`, three presses during a blast cube's 0.7 s block failed and the fourth, 0.70 s after the hit, fired.

## 2. Can the policy tell that a press did not fire?

Yes, but not quickly and cleanly at once. Walking covers about 54 units per 0.1 s, so displacement separates the two only after about 0.2 s. Median movement was 99 units (fired) against 5 (unfired) at the next decision, about 0.1 s after the press, and 282 against 35 at the second.

| Test | Decided after | Unfired presses caught | False alarms |
|---|---:|---:|---:|
| Moved under 30 | 0.1 s | 55 of 74 | 296 of 4,289 |
| Moved under 60 | 0.1 s | 72 of 74 | 782 |
| Moved under 130 | 0.2 s | 74 of 74 | 306 of 4,276 |
| Moved under 30, HP fell up to 0.15 s before | 0.1 s | 29 | 48 |
| Moved under 130, HP fell up to 0.15 s before | 0.2 s | 40 | 70 |
| Moved under 60, HP fell, and a Berserker, Grenadier or Exalted sword near | 0.1 s | 27 | 3 |
| Moved under 60, swing just before, HP fell since the press | 0.1 s | 5 | 17 |
| Moved under 130, swing just before, HP fell since the press | 0.2 s | 5 | 2 |

- At 0.2 s, 227 of the 306 false alarms are dashes into walls or cut short, and 73 are dashes still queued behind a swing. The other 6 fit neither.
- The enemy gate does most of the work, not the displacement. That row and the HP rows use HP from every 0.05 s bridge frame. Section 4 uses only what the policy sees at its decisions.
- I did not separate out knockback or walking speed boosts. The largest movement in 0.2 s without a fire was 129 units.

## 3. What a retry would be worth

I replayed `origin/main` with room geometry and recorded inputs up to each of the 56 unfired presses that were not an empty clip. The replay wanted the dash in all 56. A copy then continued with the dash available again. A retry can come no earlier than the second decision, since the key must come up first.

| | Policy dashes before it really did | Median delay | HP lost later, upper bound | HP within 0.24 s of the new dash |
|---|---:|---:|---:|---:|
| Retry, all 56 | 33 | 0.22 s | 185 | 97 (11 presses) |
| Wait, all 56 (needs to know the cause in advance) | 41 | 0.11 s | 227 | 79 (9 presses) |

- "Upper bound" is every hit after the new dash until the next recorded dash, or 1.0 s. "Within 0.24 s" is nominal immunity. Neither is a saving: the recorded path is fixed, and the dash also moves him away, which this cannot show.
- Upper bound for a retry by attack: Berserker 98, Alecto's whip 28, Megaera's beams 16, Asterius 30, Exalted overhead 13. By room: `B_Combat07` 42, `C_Boss01` 30, `A_Boss02` 28, `B_Combat01` 21, `B_Combat04` 21, `A_Boss01` 16, `B_Combat08` 14, `C_Combat06` 13.
- **Cost:** with the HP test alone at 0.1 s there are 48 false retries for 29 real ones, and every one would spend the second charge. With the enemy gate it is 3 for 27.
- Retrying after Death Defiance is worth nothing here: no damage followed any of the 12.

## 4. Waiting instead

The rule uses what the policy has: HP lower than at its previous decision, and an enemy type near on either decision.

| Hold the dash for one decision if HP fell and... | Held | Would have been dropped | Would have fired |
|---|---:|---:|---:|
| (nothing else) | 735 | 39 | 696 |
| **a Berserker within 450** | **15** | **12** | **3** |
| a Grenadier anywhere* | 20 | 13 | 7 |
| an Exalted swordsman within 450 | 7 | 4 | 3 |
| Asterius within 600 | 11 | 3 | 8 |

\* Goes by who is near, so some of the 13 were dropped by another enemy's hit.

- **Berserkers:** the rule catches all 12 dropped presses. 18 hits, 126 HP, followed them; 6 hits, 42 HP, fell within 0.24 s of the later dash. 9 of the 12 were hit again within 1 s. Of the 15 dashes that did fire within 0.3 s of a Berserker hit, 4 were (2.8 against 10.5 HP per press). That comparison is suggestive only: the situations differ.
- The 3 that would have fired came 0.10 to 0.11 s after the hit, right at the end of the block. Holding them costs about 0.1 s.
- **Grenadiers:** no hit was logged within 1 s of any of the 12 presses their bombs dropped, so there is nothing to gain.
- **Exalted swordsman and Asterius:** 13 HP and 30 HP at most, none of it in the immunity window, with as many or more good dashes delayed.

## 5. Recommendation

**Wait, for Berserkers only. No retry.** A retry is 0.1 s later, needs a detector, spends the second charge when wrong, and has to undo spent cues. Its only extra reach is the 5 presses cancelled behind a swing (44 HP at most), too few to design for.

The gain is small, about one press per run. It is worth taking only because the change is tiny. Leaving it out would also be reasonable; larger causes should come first.

### Smallest change (on top of 158)

- **State:** one flag, say `_dash_blocked`, recomputed at the start of every `act` before `_previous_hp` is overwritten. True when HP is below the previous decision's in the same room visit and a `BloodlessNakedBerserker*` is within 450 now or was at the previous decision (keep that as a second boolean). It clears itself, because the next decision recomputes it. Reset both with the room.
- **Effect:** the dash counts as still cooling for that decision. `_protective_dash_ready` returns False, and passes that read `_dash_wait` directly must see at least 1. Setting `_dash_wait = max(1, _dash_wait)` alone is **not enough after 158**, whose clock test can overrule the counter.
- **`_dash_at`:** leave it alone. No dash was pressed.
- **`_previous_button`:** becomes whatever is sent instead, so the key is up and the next decision can press.
- **Cues:** `_dodge_cue` and `_whirl_cue` need no undoing. They are stored only when a dash is returned, and a cooling dash already takes the walking branch.
- **Second charge:** untouched. The held press never happened.
- **Navigator:** its own gap dashes bypass this.

I replayed this rule on the 15 held presses, forcing the same effect from outside the policy. For all 12 dropped presses it held the dash, then dashed outside the block: 11 at the next decision, one 0.33 s later. Results were identical on `origin/main` and on `fix/158-two-dashes` (`b29fd2d`). For the 3 that had fired, the copy dashed later in one and not at all in two. The recorded hero had already dashed away there, so this says little.

The rule is active on 49 decisions in the 12 runs: 15 sent a dash, 9 an attack and 25 neither. I did not replay its effect on the other 34.

### Tests it needs (through `policy.act`)

1. HP falls with a Berserker near and a dash cue active: no dash on that decision, dash on the next.
2. The same with another enemy, or a Berserker beyond 450: dash at once.
3. After a hold, `_dodge_cue` or `_whirl_cue` is unspent and `_dash_at` unchanged.
4. The dash recharged by 158's clock but not by its counter: still held.
5. A second hit on the next decision holds again; no HP change releases it.
6. A new room visit with lower HP does not hold.
7. The attack and walking choice on a held decision with no dash wanted is unchanged, or the change is intended.

### Live limits (proposals)

Baseline: 12 of 15 presses in this situation did not fire, and 9 of those 12 were hit again within 1 s.

- **Keep** if, over at least 10 held dashes, at least 9 of the next presses fire and at most 5 are followed by another Berserker hit within 1 s.
- **Revert** if two held dashes are followed, before the next press, by a hit, lava or petrify that a dash at that moment could have avoided (he was more than 0.1 s past the Berserker hit), or if sword fires per minute in Berserker rooms fall by more than 5%.
- At about one case per run this takes around 10 runs. HP per run cannot show an effect this size.

## Report

- Changed: this file only.
- Ran: `frames.py`, `presses.py`, `classify.py`, `detect.py`, `score.py`, `buf.py`, `opp.py`, `probe.py`, `final.py`, `decision_rule.py`, `cool.py`, `trigger.py`, `check.py`, with `stuns.py` reading the installed game files. At most two processes. No game session.
- `python -m pytest -q tests` with `HADES_TEST_RUNTIME` set: 2,232 passed, 23 skipped. `python -m pyflakes scripts agent`: clean.

### Open

- Whether a dash after the block really avoids the next Berserker hit. Only live play can show it.
- The game's block lengths come from its data files and fit the recordings, but the engine itself is closed. Why one press fired 0.02 s into a spike trap's 0.35 s block is unexplained.
- The gate attributes a hit by who is near. It can't tell a Berserker's hit from another enemy's next to it.
- Hades' combos carry the same 0.1 s block. Worth checking when the agent reaches him.
