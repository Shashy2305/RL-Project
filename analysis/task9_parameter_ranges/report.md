# Task 9: parameter ranges

For each parameter the project description says the policy chooses (grasp method, grasp height,
hover height) plus the place-side equivalents, this reports: the default/heuristic rule, the values
actually seen in the logs, and whether a collision-free safe range exists on the real arm. Where one
doesn't exist, a way to establish it is proposed rather than guessed.

## Addendum (2026-11-09): the proposed dry-run sweep, actually run

`scripts/dev/grasp_param_safety_sweep.py` (plan-only — never executes, same mechanism as
`scripts/dev/plan_only_test.py`: pretends the arm is at home, plans against the live `move_group`
with a temporary table+wall collision scene, never moves) swept `grasp_z_offset` and `hover_above_m`
against 18 real logged pick positions (10 cup, 8 mouse, spread across the live table region) by
computing `grasp_z`/`hover_z` via the real `ws.pick_heights()` with each offset, then checking a
collision-free plan exists.

| parameter | range tested | result |
|---|---|---|
| `grasp_z_offset` | &minus;0.03 to +0.03 m, step 0.01 | **18/18 positions plan ok at every value tested** |
| `hover_above_m` | 0.04 to 0.20 m, step ~0.02 (plus 0.24, cut off by a wall-clock limit on the sweep run) | **18/18 positions plan ok at every value tested up to 0.20 m** |

**Proposed `HARD_LIMITS` for exploration mode**: `grasp_z_offset: (-0.03, 0.03)`, `hover_above_m: (0.04,
0.20)` — the exact tested envelope, not extrapolated beyond it. This is narrower evidence than the
existing motion-timing `HARD_LIMITS` in `exploration.py` (those were set by judgement, not a sweep);
here every endpoint was actually plan-checked against the live planner on 18 real positions, so it's
more conservative where tested and intentionally not claimed outside the tested band. Caveats:
(1) 18 positions is a reasonable spread but not the full observed range (picks.csv covers more); (2) a
full plan-only check sometimes logs an internal `Planning failed! Error code: INVALID_MOTION_PLAN`
retry that the planner itself recovers from before returning a trajectory — those still count as "ok"
here (the real controller would see the same retry-then-succeed behaviour live); (3) this only checks
the terminal grasp/hover flange pose is reachable without collision — it does not check the whole
approach trajectory the way a live pick's wrist-camera-driven path would, so it is a necessary but not
fully sufficient safety check. A second pass checking the full trajectory (not just the endpoint) before
these limits go into exploration mode is worth doing, but this is a solid first real safety range
where previously there was none.
`grasp_method` has no numeric range to sweep (categorical + `SIDE_ZONE`/swing-gate condition); the
dry-run-sweep recommendation for it from the first pass (confirm `SIDE_ZONE`'s boundary against the
live workspace) still stands and was not run this session.

## Headline finding

**`grasp_z` and `hover_z` are not currently free parameters at all.** They are a deterministic
function of the object's class height and the table geometry (`ws.pick_heights()`,
`wrist_servo.py:123`) — the heuristic controller doesn't choose a height per pick, it computes one.
The only things that could make them policy-tunable are three small config offsets
(`grasp_z_offset`, `hover_above_m`, `pregrasp_clearance`), and **none of these three has an
established safe range in the code** — they're just defaults (0.0, 0.12, 0.10 m), with no
`HARD_LIMITS`-style clamp like the exploration-mode motion-timing parameters got in commit `6afdb30`.
This is the same gap already flagged for exploration mode (it randomizes motion timing, not grasp
parameters) — Task 9 is the piece that has to close before that can be fixed properly.

## Grasp method

| | |
|---|---|
| **Heuristic rule** | `side_grasp` ROS param: `off` (never) / `auto` (default — the controller ranks straight-down vs. a side lean by clearance to neighbours, the handle, and past outcomes, only inside `grasp_options.SIDE_ZONE` and behind a "swing gate") / `only` (always side). Not a numeric range — a 3-way categorical plus a zone+gate condition on position. |
| **Values seen in logs** | Live picks: `top` 84, `side` 70, blank 88 (method not yet resolved when the pick failed before reaching that step — see Task 8). Of resolved methods, roughly even split top/side. `side_az` (the swing direction when method=side): only 4 distinct values across 62 side picks — {45°, 90°, 270°, 315°} — i.e. the controller only ever swings to one of 4 fixed compass directions, not a continuous angle. |
| **Collision-free range on the real arm** | Not established as a range at all, because it isn't numeric — `SIDE_ZONE` (the position window where a side grasp is attempted) and the swing gate exist in `grasp_options.py` but were never audited against the arm's actual reachable workspace outside of what the heuristic already restricts itself to. No incident of an *unsafe* method choice in the logs (all `unsafe:` refusals are for straight-down/side approach *moves*, not a method selected outside a safe zone — the heuristic already won't attempt a side grasp outside `SIDE_ZONE`). |
| **How to establish it, if the policy should choose it freely** | A supervised dry run that asks a human to confirm, for each of a grid of (x, y, object), whether `side_grasp:=only` would even attempt it (the code already refuses outside `SIDE_ZONE`) and whether a top-down attempt at the same spot is itself collision-free (dry-run planning check only, no motion) — effectively mapping `SIDE_ZONE`'s actual boundary over the live workspace rather than trusting the heuristic's own self-imposed zone as if it were a physics limit. |

## Grasp height (`grasp_z`) and hover height (`hover_z`)

| | |
|---|---|
| **Heuristic rule** | `grasp_z = max(oz + tcp_reach + grasp_offset, floor_z)` (clamped to `low_floor` for low/flat objects, and to the lower body for tall objects); `hover_z = max(approach_z, oz + tcp_reach + hover_above, grasp_z + pregrasp_clearance, top + tcp_reach + top_clearance)`, capped at `HOVER_MAX_Z = 0.58` m flange height. `oz` is the scene-detected height, overridden by the object's known class height when the two disagree by more than 4 cm. Defaults: `grasp_z_offset=0.0`, `hover_above_m=0.12`, `pregrasp_clearance=0.10` (declared in `arm_controller_node.py`). |
| **Values seen in logs** (live picks, flange z, metres) | cup: 0.253-0.287 (median 0.270); mouse: 0.232-0.253 (median 0.232); bottle: 0.269 (single value, n=9 — tall-object rule always gives the same height for this one bottle); bowl: 0.237 (n=2); vase: 0.263 (n=1). Hover: cup 0.362-0.444; mouse 0.333-0.379; bottle 0.492; bowl 0.358; vase 0.472. **The spread within each object class is entirely explained by the formula's dependence on `oz` (the per-pick detected position) — not by any parameter the controller varied on purpose.** |
| **Collision-free range on the real arm** | Not established. The three offsets that would make this tunable (`grasp_z_offset`, `hover_above_m`, `pregrasp_clearance`) have no `HARD_LIMITS` anywhere — unlike the 8 exploration-mode motion-timing parameters, which do have default/range/hard-limit triples (`exploration.py`). The nearest real safety data is indirect: the `unsafe:` refusals in the failure taxonomy (Task 7) show the planner *already* refuses specific flange positions below the table (`z<0.038` at various links, `z<0.068` for `forearm_link`) and behind the rear limit (`x<-0.10`) — these are planner-enforced limits, not a pre-cleared range for `grasp_z_offset`/`hover_above_m` as free parameters. |
| **How to establish it** | Exactly the pattern `exploration.py` already uses for motion timing: pick a candidate range for each offset (e.g. `grasp_z_offset` ±1-2 cm, `hover_above_m` 0.08-0.18 m, `pregrasp_clearance` 0.06-0.15 m), run it **dry-run first** across the object/position grid already used for picks, and only promote values that never produce an `unsafe:` refusal to a `HARD_LIMITS`-style clamp before any live use. This is a prerequisite for Task 10 (exploration mode) actually randomizing grasp parameters instead of motion timing. |

## Place parameters (`carry_z`, `set_z`)

| | |
|---|---|
| **Heuristic rule** | `carry_z = min(0.50, max(grasp_z + CARRY_CLEARANCE_M, floor + 0.02))` (then adjusted up to `CARRY_CEILING_Z` or a computed detour height `cz` when the carry path is blocked); `set_z = max(low_floor, grasp_z + SET_DOWN_GAP_M)`, raised further if the fingers would be closer to the table than `LINK_TABLE_CLEARANCE_M`. Both are deterministic from the *pick's* `grasp_z`, same gap as above: not a free parameter today. |
| **Values seen in logs** | cup carry_z: 0.179-0.500 (the widest spread — cup carries include the coffee-tray detour logic, which legitimately pushes `carry_z` up or down depending on the obstacle); mouse carry_z: 0.352-0.440; set_z cup: 0.063-0.290 (again widest — includes both table placements and the low coffee-tray surface at 0.0283); mouse set_z: 0.236-0.240 (narrow — always the same table placement). |
| **Collision-free range on the real arm** | Same situation as pick heights: no `HARD_LIMITS` exist for a free place-height parameter. The exploration-mode parameters `touch_step_m`, `touch_relieve_m`, `take_lift_m`, `cup_in_extra_m`, `take_in_m` (already ranged in `exploration.py`) cover *how* a place touches down and how deep a cup is gripped for the coffee tray, but not a general carry/set-down height offset. |
| **How to establish it** | Same recipe as grasp/hover: dry-run sweep of a candidate offset range against the existing place positions (table and coffee tray separately, since their floor heights differ), promote only the unsafe-free sub-range. |

## Bottom line for Tasks 10/11

None of grasp method, grasp height, or hover height has an established, code-enforced safe range
today — they're computed, not chosen, and the offsets that would make them policy-tunable have no
`HARD_LIMITS`. Task 10's exploration mode cannot correctly randomize "grasp method, grasp height, and
hover height" (as the handoff doc specifies) until this gap is closed with the dry-run sweep above;
right now it randomizes 8 unrelated motion-timing parameters instead (already flagged in the Priority-0
review). Recommend treating "establish safe ranges for grasp_z_offset / hover_above_m /
pregrasp_clearance / a place-height offset, via dry run" as an explicit task before touching Task 10's
code again.
