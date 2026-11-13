# Task 8: decision-time vs. outcome fields

Method: for every field in `picks.csv` / `places.csv` (plus the raw-JSONL fields the CSV flattens
into `events`/`grip`/`steps`), I traced where in `arm_controller_node.py` it is computed and logged,
relative to the sequence of physical motions the record's own `steps` dict shows (confirmed from the
raw JSONL `steps` key order, e.g. a pick's `['open gripper', 'raise', 'hover', 'turn the fingers away
from any handle', 'centre on the object (wrist camera)', 'choose how to grasp it', 'check the open
fingers are clear of its neighbours', 'record the grasp direction', 'descend', 'close gripper', 'check
the grip', ...]`). "Known before acting" means: available before the robot starts moving for this pick
or place attempt, from information that does not depend on anything this attempt itself does.

## The key finding (answers the doc's 4 flagged questions)

**`_pick_once()` (arm_controller_node.py:1573) logs `x, y, z, label, scene_conf, neighbours, grasp_z,
hover_z, tip_clearance_m, unknown_near, attempt` all at `_log_begin()` (line 1612), *before* the first
physical motion (`open gripper`/`raise`/`hover`) runs.** `grasp_z` and `hover_z` are a deterministic
function of the scene-detected object height and fixed config (`ws.pick_heights(...)`, line 1600) — no
camera refinement involved. So:

- **Scene confidence and neighbours**: computed and logged before any motion (`_log_begin`, line
  1612-1619) — **known before acting, confirmed by code.**
- **Grasp candidate scores** (the `grasp_candidates` / `grasp_methods` event): computed during the
  `'choose how to grasp it'` step, which the logged `steps` order shows runs *after* `hover`, `turn the
  fingers away from any handle` and `centre on the object (wrist camera)` — i.e. after the arm has
  already physically moved to hover and the wrist camera has already re-centred. **Known before the
  grasp itself (descend + close), but NOT known before the pick attempt starts** — they depend on a
  wrist-camera view only available once the arm is already at the hover pose.
- **Wrist-camera centring offsets and tilt choices**: same bucket as grasp candidate scores — computed
  in the `'centre on the object (wrist camera)'` and `'choose how to grasp it'` steps, both *after* the
  hover move. Pre-grasp decisions, but mid-*pick*, not pre-pick.
- **Attempt number**: logged before acting for that attempt (line 1616), but it is a count of this
  pick's own prior failed attempts within the same command — it reflects outcomes of earlier actions in
  the same episode, not an exogenous state feature. Safe to use as a before-acting input, but it is
  *informative of history*, not independent of it.

**Consequence for the reward model / policy**: `grasp_z` and `hover_z` are genuinely decided from
pre-pick scene state and match the doc's "the policy chooses grasp height and hover height." **`method`
(and `side_az`, the grasp direction) are not** — in the real system they are only settled after the arm
has already hovered and the wrist camera has re-centred, using information the pre-pick state does not
contain. If the policy is meant to choose `method` as part of a single pre-pick action (as the project
description implies), this is a mismatch between what the real controller does and what the learned
model would be asked to predict from a pre-pick state. Options: (a) train the success model on
pre-pick state and treat `method` as an outcome-ish mid-episode variable the simulator also has to
emulate (more faithful to the real system, more complex), or (b) keep the simplification that method is
chosen pre-pick (simpler, but diverges from the real controller's own behaviour). This needs Shashwat's
call before Task 10/11 lock in the action space.

## Full field classification

### picks.csv

| field | known before acting? | reason |
|---|---|---|
| object_id, label | yes | scene detection, logged at `_log_begin` before any motion |
| x, y, z | yes | the scene-detected position passed into `_pick_once`, before motion (line 1573-1579) |
| scene_conf | yes | read from `self.latest_scene` at `_log_begin`, before motion (line 1620) |
| n_neighbours, nearest_label, nearest_m, nearest_bearing_deg | yes | computed from `_scene_obstacles()` at `_log_begin`, before motion (line 1615) |
| grasp_z, hover_z | yes | deterministic from object height + config, computed before `_log_begin` (line 1600) |
| tip_clearance_m | yes | a fixed config parameter, read before motion (line 1596) |
| unknown_near | yes | computed at `_log_begin`, before motion (line 1621) |
| attempt | yes, but history-dependent | counts this pick's own prior attempts in the same command — a valid input, but reflects earlier outcomes, not an independent feature |
| strategy | **no** | starts as `'full_open'` at `_log_begin` but can be overwritten mid-pick (`_log_note(strategy=...)`, lines 1667/1677) once the grasp-width/neighbour check runs *during* execution — the logged value can be the post-adjustment one |
| method | **no** | decided in `'choose how to grasp it'`, which runs after hover + wrist-camera centring (confirmed by `steps` key order) — needs the wrist-camera view, not available pre-pick |
| side_az | **no** | the grasp direction, set alongside `method` in the same post-hover step ("record the grasp direction") |
| blocker | **no** | computed inside the grasp-ranking/alignment code (`blocker_for(...)`, line 1660) during the post-hover `'choose how to grasp it'` step |
| ok, failed_step, reason, seconds | no (outcome) | the result of the attempt — must not be a model input |
| n_grip_checks, finger_first, finger_last | no (outcome) | grip readings taken after the fingers close |
| code_git, code_dirty, code_cfg | before acting, but provenance not a feature | static per session; known before, but it identifies *which code ran*, not scene/task state — exclude from model features, keep only for filtering/joining data by code version |

### places.csv

| field | known before acting? | reason |
|---|---|---|
| object_id, label, strategy | yes | the held object's identity/strategy, carried over from the pick, known at place-start |
| requested_json | yes | the commanded target, known before the place starts |
| carry_z, set_z | yes | deterministic from `grasp_z` + fixed clearances, computed at the start of `_place()` (lines 2836-2844), before motion |
| carried_far | yes | `bool(far)`, computed from current vs. target position before any place motion (line 2876) |
| n_neighbours, nearest_label, nearest_m, nearest_bearing_deg | yes | computed before motion, same pattern as picks |
| unknown_near | yes | computed before motion (line 2876) |
| target_json | yes | the resolved target position, known before the carry/lower moves |
| ok, failed_step, reason, seconds, failed_in | no (outcome) | the result of the attempt |
| n_grip_checks, finger_first, finger_last | no (outcome) | grip readings during the place's own re-checks (e.g. `still_held()`), taken during/after motion |
| code_git, code_dirty, code_cfg | before acting, but provenance not a feature | same as picks — exclude from model features |

### Raw-JSONL fields not broken out in the CSV (events / grip / steps)

| field | known before acting? | reason |
|---|---|---|
| events: `grasp_candidates` / `grasp_methods` (ranked scores) | **mid-pick, not pre-pick** | computed after hover + wrist-camera centring (see "key finding" above) |
| events: `center` (wrist-camera centring offset) | **mid-pick, not pre-pick** | same step, needs the wrist-camera view at the hover pose |
| events: `align` / `tilt` choices | **mid-pick, not pre-pick** | decided in the same post-hover alignment/ranking code |
| events: `touch_down` | no (outcome) | logged during the touch-down descent itself (place) |
| grip readings | no (outcome) | taken after the fingers close |
| steps (per-step seconds) | no (outcome) | timing of what already happened |

## What this means for Task 9 / the reward model

The pre-pick, known-before-acting feature set is: `label, x, y, z, scene_conf, n_neighbours,
nearest_label, nearest_m, nearest_bearing_deg, grasp_z, hover_z, tip_clearance_m, unknown_near,
attempt`. `method`/`side_az`/`strategy`/`blocker` are decided mid-pick from wrist-camera data and
should **not** be treated as pre-pick policy inputs without first deciding how to handle the timing
mismatch flagged above. All outcome fields (`ok`, `failed_step`, `reason`, grip readings, timing) are
excluded from inputs by definition — they are the thing the model predicts, or data used only for
labels/validation.
