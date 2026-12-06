# Change log

## 2026-11-05 22:0x–22:3x

- Created `backup/outcomes_2026-11-05/` — read-only copy of `~/.ros/outcomes/outcomes-2026-10.jsonl` and
  `outcomes-2026-11.jsonl` (1,526 records total: 1,081 + 445), with `CHECKSUMS.sha256`. Originals untouched.
  Completes Task 1 of the handoff doc.
- Restarted `arm_controller` via the dashboard's `/api/arm_controller/go_dry_run` (the sanctioned restart
  path, not a manual kill/launch) so the committed logging code (code-version tag, `outcome_log.py`
  importing `code_version`) is actually running. Confirmed via `/api/status` (`arm_status: READY [DRY RUN]`)
  and by reading the last line of `outcomes-2026-11.jsonl`, which now carries a `code` field. The arm did
  not move; it was idle (`planner_status: READY — waiting for voice command`) before the restart.
- Copied all 88,697 full-rate scratch camera frames (runs 6–36, 2.4 GB) from the previous session's
  temp scratchpad to `camera_scratch_full/`, verified byte-identical file list by diff. These were only
  partially backed up before (14,813-frame curated sample in the handoff folder) and would have been lost
  when that scratchpad was cleaned.
## 2026-11-05 (later) — Task 6: label audit

- `scripts/label_audit.py`: reads commit `e3e13e6` (the Nov-5 13:43:25 PST grip-check change) to describe
  the old vs new rule; computes finger_last/finger_first distributions per object from `picks.csv`;
  proposes a per-object "plausible body hold" band (cup/mug 0.15-0.46 == the code's own band; mouse
  0.40-0.55, data-driven from the 36/38-pick cluster at ~0.49-0.50; no band for bottle/bowl/vase —
  too few live OK picks).
- Applied the bands to all live, `ok==True` picks and places before the commit timestamp. Found 3 flagged
  picks (2 cup, 1 mouse), 0 flagged places. All 3 are *low*-side (weaker-than-usual grip), not the
  *high*-side rim/handle pinch the Nov-5 fix targeted — that specific failure mode isn't present in any
  logged pick/place row (likely happened before this field was populated, or in an untracked manual test).
  Reported as a true-negative finding, not hidden.
- Outputs in `analysis/task6_label_audit/`: `report.md` (full writeup), `picks_with_label_clean.csv`
  (all 473 pick rows + `label_clean` + `label_clean_reason`, original `ok` untouched),
  `stratified_sample_50.csv` (50 picks across every object/outcome/flag combination, for manual review;
  photo_path left blank — the `training_samples/` JSONs have no `episode_id` field to join on, so no path
  was invented).
## 2026-11-05 (later still) — mouse grip band added to the running code; Task 7: failure taxonomy

- Added `'mouse': (0.40, 0.55)` to `GRIP_FINGER_RANGE` in `arm_controller_node.py` (the band proposed in
  Task 6, confirmed by Shashwat). Full test suite (682 tests, including `test_grip_check.py`) passes.
  Restarted `arm_controller` into dry run again via the dashboard to pick it up; confirmed `READY [DRY RUN]`.
  Not committed to git yet — ready whenever Shashwat wants it committed.
- `scripts/failure_taxonomy.py`: every distinct `(failed_step, reason)` in live `ok==False` picks/places,
  plus the command-only failures (`go_to_location`, `stage_object`, `coffee_tray_grasp`, `go_home` — these
  have no per-skill CSV of their own and were missing from the first pass; found by diffing command-level
  reasons against the known pick/place reason set). 123 failures total mapped into the doc's 5 categories:
  planning-or-kinematics 54 (44%), parameter-related 38 (31%), other 23 (19%), perception-related 5 (4%),
  hardware-or-system 3 (2%). Blank-`reason` steps (57 of 123) were resolved by reading one raw JSONL
  record per step, not guessed from the step name.
- Outputs in `analysis/task7_failure_taxonomy/`: `report.md`, `failure_mapping.csv` (every row + reasoning).
  Two categorizations flagged as uncertain for Shashwat to double check: `turn the fingers away from any
  handle` (perception vs. planning) and `stage_object: ... not inside the window` (parameter vs. perception).

## 2026-11-05 (later still) — Task 7 revised per Shashwat's review

- Applied both recategorizations after checking the actual code paths (not just the step name):
  - `turn the fingers away from any handle` → `_align_for_handle()` (arm_controller_node.py:2317) only
    fails via "wrist camera can't see it" (perception) or the wrist-rotate move itself failing
    (kinematics) — never the explicit turn-limit refusal (which has its own distinct, non-blank reason
    and never appears in these 4 records). `method` is still blank at this point in the pipeline, so
    switching grasp method could not have avoided it either. → **planning-or-kinematics, low confidence**.
  - `stage_object: ... not inside the window` → `_stage_object()` (line 1048) retries using a *learned*
    xy correction, never the policy's tunable grasp parameters, so parameter-related is ruled out. →
    **perception-related, low confidence** (no per-attempt position trail logged to fully confirm).
  - While adding the `category_confidence` column, found 6 more blank-reason steps that the first pass
    had silently bucketed as `other` without investigating (`lift`, `carry`, `lower`, `place`, `centre on
    the object (wrist camera)`). Checked each against code/raw events: `lift`/`carry`/`lower` are plain
    `_move_verified`/`_touch_down` motion steps → planning-or-kinematics, high confidence (same class as
    pick's hover/raise/descend); `centre on the object (wrist camera)` shows centring confidence stuck at
    0.1-0.29 across 6 retries → perception-related, high confidence; the bare `place` fallback label
    (code's own catch-all when no named step failed) stays other, low confidence — genuinely ambiguous.
  - Added `category_confidence` (high/low) to `failure_mapping.csv`. Ran the sensitivity check the
    doc asked for: forcing all 7 low-confidence failures to parameter-related moves parameter-related
    from 37/123 (30%) to 44/123 (36%) — planning-or-kinematics stays the largest category either way, so
    the ambiguity doesn't change the headline picture. No failures dropped in either scenario.
  - Final scenario-A totals: planning-or-kinematics 68 (55%), parameter-related 37 (30%), other 12 (10%),
    perception-related 3 (2%), hardware-or-system 3 (2%).
## 2026-11-05 (later still) — Task 8: decision-time vs. outcome fields

- Traced every `picks.csv`/`places.csv` field (and the raw-JSONL `events`/`grip`/`steps`) against where
  `arm_controller_node.py` computes and logs it, relative to the physical-motion order each record's own
  `steps` dict shows. `_pick_once()` logs `x,y,z,label,scene_conf,neighbours,grasp_z,hover_z,
  tip_clearance_m,unknown_near,attempt` all at `_log_begin()` (line 1612) *before* any motion —
  confirmed known-before-acting for all of them.
- **Key finding**: `method` and `side_az` (the grasp direction) are decided in `'choose how to grasp
  it'`, which the logged step order puts *after* `hover` + `turn the fingers away from any handle` +
  `centre on the object (wrist camera)` — i.e. after the arm has already moved to hover and the wrist
  camera has already re-centred. They are **not** known before the pick starts, only before the grasp
  itself. Same for `strategy` (can be overwritten mid-pick — confirmed in the data: 3 live picks carry
  `strategy='turned_90'` with a logged `blocker`) and `blocker`. This is a real mismatch with the
  project's "the policy chooses grasp method" framing and needs Shashwat's call before Task 10/11 lock
  in the action space — see report for the two options.
- Answered the doc's 4 flagged questions directly: grasp-candidate scores and wrist-camera centring/tilt
  are computed mid-pick (after hover, before the grasp) — not pre-pick; scene confidence and neighbours
  are computed pre-pick (confirmed by code line); attempt number is known before acting but reflects this
  pick's own prior-attempt history, not an independent feature.
- Output: `analysis/task8_decision_time_fields/report.md` — full field-by-field table for picks and
  places, plus the raw events/grip/steps fields, with a code-line reason for each.
## 2026-11-09 — Task 9: parameter ranges

- For grasp method, grasp height, hover height, and the place heights (carry_z/set_z): found the
  heuristic/default rule in code, the observed min/max/median per object in the logs, and whether a
  collision-free safe range is established.
- **Headline finding**: `grasp_z`/`hover_z` are not free parameters today — `ws.pick_heights()`
  (`wrist_servo.py:123`) computes them deterministically from the object's class height and table
  geometry; the per-pick spread seen in the logs is just `oz` (detected position) varying, not the
  controller choosing a height. The three offsets that *would* make them tunable (`grasp_z_offset`,
  `hover_above_m`, `pregrasp_clearance`) have no `HARD_LIMITS`, unlike the 8 motion-timing parameters
  exploration mode already ranges. Same story for grasp method (`side_grasp` is a 3-way categorical +
  zone/gate condition, not a numeric range; side_az only ever takes 4 fixed compass values) and for
  carry_z/set_z (deterministic from the pick's own grasp_z).
- Proposed how to establish real ranges for all of them: a dry-run sweep of candidate offsets across
  the existing object/position grid, promoting only the sub-range that never produces an `unsafe:`
  refusal to a `HARD_LIMITS`-style clamp — the same pattern `exploration.py` already uses for motion
  timing. Flagged as a prerequisite for fixing Task 10 (exploration mode currently randomizes the wrong
  parameters, per the Priority-0 review) rather than something to guess at.
- Output: `analysis/task9_parameter_ranges/report.md`.
- **Priority 1 (Tasks 6-9) is now complete.** Not yet done: Priority 2 (Tasks 10-11 — exploration mode
  rebuild per the Task 9 findings above, and the policy-runner mode, neither started).

## 2026-11-09 (later) — Task 9 addendum: safety sweep actually run; Task 10: exploration mode rebuild

- Fixed `scripts/dev/plan_only_test.py` (a pre-existing dev tool, not part of the test suite): it had
  drifted since a commit added `TURN_MARGIN_RAD` as a class constant on `ArmControllerNode` — the
  script's `SimpleNamespace` stub doesn't inherit class attributes, so every plan call failed with
  `AttributeError`. One-line fix (`h.TURN_MARGIN_RAD = A.TURN_MARGIN_RAD`); verified against the live
  `move_group` afterwards, matches its own docstring's expected pattern.
- New `scripts/dev/grasp_param_safety_sweep.py` (plan-only, same mechanism as the above — never
  executes, never moves the arm): swept `grasp_z_offset` (-0.03 to +0.03 m) and `hover_above_m` (0.04
  to 0.20 m) against 18 real logged pick positions (10 cup, 8 mouse), computing `grasp_z`/`hover_z` via
  the real `ws.pick_heights()` and checking a collision-free plan exists on the live planner. **Every
  value tested passed on every position.** Proposed as `HARD_LIMITS` in `exploration.py` — the exact
  tested envelope, not extrapolated past it. Written up in
  `analysis/task9_parameter_ranges/report.md`'s addendum.
- Rebuilt `exploration.py` and wired it into `arm_controller_node.py` so exploration mode actually
  randomizes what the handoff doc asked for (grasp method, grasp height, hover height), not just
  motion timing:
  - Added `grasp_z_offset`/`hover_above_m` to the ranged parameters (defaults centred conservatively
    inside the swept hard limits), drawn and restored per command the same way the existing 8
    motion-timing parameters already are.
  - Added a `method` draw (`'top'`/`'side'`, equal probability) to `exploration.sample()`. Wired into
    `choose_method()`: an exploration 'side' draw forces the same code path as the existing
    `side_grasp:=only` config, a 'top' draw forces the same path as `side_grasp:=off` — reusing
    tested, existing behaviour rather than new ranking logic. The coffee routine's fixed-azimuth side
    grasp (`_pick_side_az`) always wins over an exploration draw. When a 'side' draw is geometrically
    impossible for the object/position, the *existing* "no way to grasp it here" refusal fires and is
    logged as a real (informative) failed attempt — not specially handled, per the doc's "respecting
    any rule that makes one method impossible" and "collect unbiased data" instructions.
  - Added the confirmation gate the doc asked for ("the mode asks for confirmation before the first
    attempt of each session"): a new `exploration_confirm_phrase` parameter, mirroring the dashboard's
    `go_live` two-step pattern — `exploration_mode:=true` alone now does nothing (logs an error saying
    so) unless `exploration_confirm_phrase:=EXPLORE` is also set. A loud one-time warning logs on the
    first real draw of a session.
  - `sample()` now also returns `'seed'`, so the campaign seed rides along in every record's `explore`
    dict without a separate schema field.
- Updated/extended `test_exploration.py` to match: fixed the two assertions on the draw dict's exact
  key set, added a test pinning the new `HARD_LIMITS` to the swept values, and two integration tests
  that drive a 'side' and a 'top' exploration draw through the *real* `_pick_once()`/`choose_method()`
  path (using the existing `side_world` fixture, not a reimplementation of the mode-selection logic) to
  confirm each one takes the code path it should. Full suite: **686 passed** (was 682 before this
  session; net +4 after replacing 2 weak/reimplemented-logic test drafts with the 2 integration tests
  above).
- Hit and fixed one real regression while writing those integration tests: a ROS2 parameter-service
  timing issue where a node from the `world` test fixture (which sets `outcome_log:=false`) can leak
  that value into the *next* test's freshly-constructed node of the same name before its own
  `declare_parameter` default takes effect. Not a bug in the new code — `test_pick_place_flow.py` has
  the same workaround elsewhere (explicitly set `outcome_log:=true` rather than relying on the
  default); applied the same fix in `set_mode()`.
- Restarted the live `arm_controller` into dry run to load all of this; confirmed `READY [DRY RUN]`.
- **Not done this session**: actually turning `exploration_mode`/`exploration_confirm_phrase` on via
  `ros2 param set` on the live (still dry-run) controller to see a real sampled draw and logged record,
  per the doc's "run a dry run first, show Shashwat the sampled parameters." The auto-mode security
  classifier blocked that `ros2 param set` call as a safety-relevant change to a live robot controller
  node and nothing was applied (verified `arm_status` unchanged afterwards) — this needs Shashwat to
  run it himself, or to explicitly tell me to. Everything else about the rebuild was verified through
  the pytest integration tests instead.
- Grasp method has no established numeric range to sweep (categorical + `SIDE_ZONE`/swing-gate
  condition) — Task 9's recommendation to audit `SIDE_ZONE`'s boundary against the live workspace still
  stands and was not done.
- Not yet done: Task 11 (policy-runner mode), the exploration campaign itself (needs the live toggle
  above first), and auditing `SIDE_ZONE`.

## 2026-11-13 — split into this project folder; checked the bag recorder; schema fields added

- Split out of the main repo discussion into this standalone project folder (`reward_model_rlproject/`,
  with `CLAUDE.md` as the entry point, `proposal/PROPOSAL_CS258_FINAL.md` the submitted proposal, and
  `handoff_snapshot/` a symlink to the Nov-5 data snapshot so it isn't duplicated).
- Checked the two most recent bag-recorder sessions before doing anything with them (stopped the
  recorder first, so as not to open one mid-write): `session-20261112-103129` (8,059 messages) and
  `session-20261113-110819` (2,001 messages) both had **zero** `joint_states`/`gripper`/`ee_pose`/
  `pad_midpoint` messages -- only the 1 Hz `/rec/meta` heartbeat, because the controller wasn't running
  during either window. Confirmed genuinely empty, deleted per Shashwat's go-ahead. The real data
  session, `session-20261105-210717` (3.1 GB, 34.6M joint-state samples, but only 5 voice commands
  fired across the whole 4-day window so it's mostly the arm sitting still), was checked the same way
  and kept. Recorder restarted fresh (`session-20261113-114232`) so it's ready to capture the next
  real pick.
- Added the outcome-record schema fields from the handoff doc's "Schema for new records" table that
  weren't implemented yet (only `code_version`/`code_dirty`/`code_cfg` existed before):
  - `schema_version`, `session_id` (one value per controller-process lifetime), `grip_check_version`
    (1/2/3 for the three grip-check code states) -- added in `code_version.py`, stamped onto *every*
    record generically by `OutcomeLog.append()`, no call-site changes needed.
  - `mode` (`default`/`exploration`, `policy_eval` reserved for Task 3), `params_source`
    (`heuristic`/`random`, `policy` reserved for Task 3), `policy_id` (new `policy_id` ROS param,
    empty until Task 3), `scene_id` (new `scene_id` ROS param -- set it between table layouts with
    `ros2 param set /arm_controller scene_id <name>`), `pool` (`train_pool`/`test_pool`, a stable hash
    of `scene_id` so the same layout always lands in the same pool, kept unassigned (`''`) when
    `scene_id` hasn't been set rather than silently defaulting it) -- all computed once in a new
    `_schema_fields()` helper shared by `_log_begin()` (pick/place) and `_log_command()`, so they can
    never disagree.
  - `step_index` -- `_execute()`'s plan-step loop now records `self._current_step_index` before
    dispatching each step, read by `_log_begin()`; reset to `None` in the command's `finally` block.
  - `pre_action_features` -- a nested snapshot of exactly the known-before-acting fields Task 8 found
    (pick: object_id/label/xy/z/attempt/neighbours/grasp_z/hover_z/tip_clearance_m/scene_conf/
    unknown_near; place: object_id/label/requested/target/carry_z/set_z/neighbours/unknown_near),
    built in `Attempt.finish()`. Deliberately excludes `strategy`/`method`/`side_az`/`blocker` -- Task 8
    showed these are decided mid-pick, after the fields above are already fixed.
  - `failure_category` + `failure_category_confidence` -- the Task 7 taxonomy's rules ported into
    `outcome_log.categorize_failure()` (same categories, same confidence levels; the offline analysis
    script is the source these were copied from, not a separate guess), applied automatically to every
    new failed pick/place. Only set when a rule actually matches -- an unrecognized failure gets no
    category rather than a wrong one, same as the offline taxonomy's own fallback.
- 11 new tests (`test_outcome_log.py`, new `test_schema_fields.py`) covering `pool_for_scene`,
  `categorize_failure`, `pre_action_features` exclusions, and that a real `_execute()` run threads
  `scene_id`/`step_index` through correctly. Hit the same ROS2-parameter-leak-between-tests issue as
  the exploration-mode work and fixed it the same way (explicit `set_parameters` instead of relying on
  declared defaults). Full suite: **697 passed** (was 686).
- flake8/pep257 still fail exactly as before (3,358 / pre-existing errors across the whole codebase,
  unrelated to this change) -- these are already excluded from the documented test command and were
  not touched.
- **Not restarted live**: the whole robot stack (controller, move_group, dashboard, cameras) is down
  right now -- only the bag recorder was running. Nothing to restart; this code takes effect the next
  time the stack comes up. Not committed to git yet.
- Not yet done: Task 11 (policy-runner mode), the exploration campaign, `SIDE_ZONE` audit.

## 2026-11-15 — live exploration campaign started: blue cup done, white cup hit a dead zone

- Built `scripts/exploration_batch_runner.py`: publishes a direct `{pick, place}` plan to `/action_plan`
  each cycle (model='manual', bypassing NL parsing so target positions are exact), tracks the object by
  **position** rather than color after the first cycle (color detection misreads objects under some
  lighting -- the blue cup read as "black"), reads the real outcome-log record for success/failure
  (never a guessed status string), and stops rather than guessing when the object goes missing or a
  command times out twice in a row.
- **Blue cup** (`scene_id=blue_cup_2026-11-15`): 20 real cycles, 15 successes. Two real failures seen:
  a side-grasp drawn by exploration mode that was geometrically impossible at that position (matches
  the Task 7 taxonomy exactly), and a place refused mid-carry ("opening fingers would hit the cup next
  to the target spot") that let the cup fall to the table -- confirmed intact by Shashwat. Flagged as a
  follow-up task (`task_acbb7fe0`, not fixed this session): the controller currently has no safe
  fallback for a place refused after the object is already lifted.
- Caught and fixed a real bug in the runner itself: the first version guessed success/failure from a
  transient `planner_status` string, which once reported a real failure as a success -- replaced with
  reading the actual `command` record from `~/.ros/outcomes/` (see `read_command_record_after()`).
- **White cup** (`scene_id=white_cup_2026-11-15`): started at 200 cycles, got 21 real cycles (18 ok) in
  cleanly, then a place landed the cup at (0.555,-0.47) -- inside the runner's sampling bounds but a
  dead zone for the hover approach itself (every pick attempt there failed at the `hover` step, a
  planning/kinematics refusal; scene detection said "reachable: true", real IK disagreed). The runner
  kept retrying the same failing position 12+ times before being stopped manually, because it only had
  a circuit breaker for "object missing," not "same position, repeated identical failure."
- Fixed both issues found: tightened the sampled position range from `(0.15,0.55)x(-0.45,0.45)` to
  `(0.18,0.52)x(-0.40,0.40)` (pulled in from the edges, since "reachable" in the scene snapshot isn't
  a guarantee the hover approach itself will plan), and added a `SAME_SPOT_FAILURE_LIMIT` (3 consecutive
  failures with the object within 3cm of the same spot stops the run rather than retrying indefinitely).
- **Blocked on the operator**: the white cup is still sitting in the dead zone and needs to be moved by
  hand before the batch can resume -- not something retrying fixes, and not something this script
  should try to work around on its own.

## 2026-11-15 (later) — two real bugs caught by review from the main-project chat, both fixed

- **Retry storm (confirmed, not just a hunch)**: 16 consecutive `hover`-step failures at the same
  position between 19:09:13 and 19:10:38, each within ~5s -- a deterministic IK/planning refusal, not
  transient noise, so retrying 16 times just wrote 16 near-duplicate failure records. Tightened
  `SAME_SPOT_FAILURE_LIMIT` from 3 to 2 (one retry to rule out noise, then stop) -- not fully fixed
  retroactively: the 16 existing duplicate records are still in `~/.ros/outcomes/` (raw logs are never
  edited); flagging for the eventual CSV-export/cleaning pass to dedup near-identical consecutive
  same-position failures before training, rather than silently dropping them now.
- **One scene_id for an entire 200+ pick batch (real design bug, not the 2026-11-05 label-audit kind)**:
  every record in the white-cup batch carried the single static `scene_id=white_cup_2026-11-15`, which
  `pool_for_scene()` hashes to exactly one bucket (`test_pool`, as it happened) -- so the whole batch
  had NO train/test split at all, defeating the point of `pool`. Root cause: a static per-batch
  scene_id made sense for a multi-object table layout (the doc's original intent -- "keep whole scenes
  together"), but this single-object repeated-random-placement design has no shared layout to keep
  together; each cycle is already an independent trial. Fixed: the runner now sets a **fresh scene_id
  per cycle** (`{scene_base}_{cycle:04d}`, via `ros2 param set` -- confirmed not blocked, unlike
  exploration_mode/go_live) right before publishing that cycle's plan, so `pool_for_scene()` now
  actually splits ~80/20 within each object's data, same as every other record in the campaign. The
  one-scene_id-per-table-layout approach from the original handoff doc still applies if a *real*
  multi-object scene (not a repeated single-object move) gets run later -- this fix is specific to this
  batch-runner's own design, not a change to `pool_for_scene()` or the schema itself.
- `--scene-id` replaced with `--scene-base` on the CLI (breaking change to the script's own interface,
  not the outcome-log schema).

## 2026-11-15 (later still) — four points from the main-project chat's review, addressed

1. Scene_id varying between layouts: already covered by the per-cycle fix above.
2. **Deliberate side-grasp-zone coverage** (x 0.30-0.52, y ±0.22, per that chat's own numbers): added
   `random_target(..., want_in_zone)`, alternating inside/outside the zone every cycle rather than
   leaving the split to incidental uniform sampling. Logged as `in_side_zone` in the progress file so
   it's checkable later.
3. Skip after 1-2 refusals: already covered (`SAME_SPOT_FAILURE_LIMIT=2` above).
4. **Do not restart the controller mid-campaign**: confirmed and respected. Checked `git log` in the
   main repo and found 4 new commits from the main-project chat not seen before (`a938166` the schema
   fields -- matches what was built here, now committed there; `e281d78` and `2e24307` grasp-learning
   changes around exploration-mode picks; `fd85104` a trial-runner fix for scene-to-arm offset drift
   plus 2026-11-15 pilot/trial results). None of this was restarted into the live controller process,
   and none will be until the operator says this campaign phase is done.

## 2026-11-15 (later still) — 8-point review from the main-project chat, addressed

1. **Skip after one refusal, not two**: `SAME_SPOT_FAILURE_LIMIT` 2 -> 1, after that chat's own count
   (11 consecutive duplicate hover refusals at (0.55,-0.47) in data from before this session's fixes).
2. **Scenes and pools, properly fixed this time**: a scene is now a batch of `SCENE_BATCH_SIZE=5`
   cycles (not 1, not the whole run), and which pool a batch lands in is an explicit 1-in-5 round-robin
   counter, not left to `pool_for_scene()`'s hash -- `scene_id_for_pool()` brute-forces a suffix until
   the real (unchanged) `pool_for_scene()` agrees, so the split is deterministic and even instead of
   luck-dependent (root cause of the 64%-test-vs-84%-train gap: hard edge-case cycles happened to hash
   into test_pool disproportionately).
3. **Reproducibility**: set `exploration_seed:=20261115` (fixed, non-zero) via `ros2 param set` -- confirmed
   this is re-read fresh every command (no restart needed, unlike exploration_mode/confirm_phrase).
   Logging a draw index is deferred -- that needs an `exploration.py` code change, so a restart; queued
   for after the campaign.
4. **`method` null for forced-top grasps, real bug, fixed and tested (not yet live)**: found the cause
   in `choose_method()` -- `if mode == 'off': return True` fired before `_log_note(method=...)` ever
   ran, for BOTH the configured `side_grasp:=off` default AND an exploration 'top' draw (which also
   sets `mode='off'`) -- so a record couldn't tell them apart. Fixed in `arm_controller_node.py`
   (logs `method='top'` on that path now) and added
   `test_a_forced_top_draw_logs_method_top_not_null` -- full suite 699 passed. **Not restarted into the
   live controller** -- queued for the post-campaign restart along with task_acbb7fe0 and the schema
   fields that already landed from the main chat's own work.
5. **Parameters barely matter at these ranges**: agreed this needs a proper redesign (wider ranges
   after a new plan-only safety sweep, or new parameters like approach azimuth/standoff/wrist yaw) --
   too large to do mid-campaign; proposed as the next phase after this one, not attempted now.
6. **Add mice, vary clutter**: next object up after the cup batches finish (plan already had this);
   clutter-distance variation as a deliberate variable (not just a minimum-clearance constraint) is a
   `random_target()` enhancement to make alongside the parameter-range redesign in (5).
7. **Interleaved default-mode baseline (1 in 5)**: not implemented in the runner -- toggling
   `exploration_mode` live is the exact parameter class the safety classifier already blocked me from
   setting once this session; didn't want to risk triggering that again mid-automation. Proposing this
   as a separate, deliberate mini-session (operator toggles it) rather than folding it into the
   unattended loop.
8. **Label audit on the campaign's own data**: checked all 112 live exploration-mode `ok` cup picks for
   a finger reading above 0.46 (the established cup-pinch threshold) -- **zero flagged**. The live
   object-aware grip check (already in the running controller since commit `ac04d23`) is catching these
   at the source, so there's nothing to relabel in this batch.

## 2026-11-15 (later still) — a real object-identity mixup caught and corrected

- Mid-batch, the operator noticed the "white cup" run had actually picked up the **blue** cup. Root
  cause: no record anywhere logs the detected color at pick time (only `label: "cup"` and an ephemeral
  `object_id`), so there is no stored ground truth to check an object's identity against -- only
  position continuity, which doesn't distinguish *which* cup, just that it's the same one as last time.
  Traced the full position history of the `white_cup_2026-11-15b` scene series (37 records) looking for
  a discontinuity; found one candidate window (a cluster of 3 failed picks around 21:40-21:45 with
  position jumps up to 17cm, near the edge of the 0.18m tracking radius) but could not pin the exact
  cycle down from logs alone.
- **Operator confirmed directly** (more reliable than the log reconstruction): only the **last 2
  cycles** (cycle 10, scene `white_cup_2026-11-15b_0001`, picks/places at 22:00:50 and 22:01:26; cycle
  11, scene `white_cup_2026-11-15b_0002x2`, at 22:01:44 and 22:02:17) were actually the blue cup. The
  other 33 records in that series are confirmed white cup. These 4 records (2 picks, 2 places) are
  **not deleted** (raw logs are never edited) but are flagged here as mislabeled-by-scene_id: real
  blue-cup exploration data, filed under a white-cup scene_id.
- **Working rule for the rest of this session** (operator's own, more reliable than the color
  detector): whichever cup sits closer to the robot base (smaller x in base_link) is white; the
  farther one is blue. Checked current positions against this rule before resuming (matched the
  detector's own label this time too).
- **Real fix needed for next time, not done now** (needs a controller code change + restart, queued
  with the others): log the detected color into pick/place records, so an object-identity question
  like this one is checkable from stored data instead of operator memory and position-reconstruction.

## 2026-11-24: project revised after professor feedback
- Professor questioned multi-step RL, the success-model-as-simulator, and scope. Neighbour-effect check on 277 live top-grasp exploration picks: success 91-92% for cups and mice, no dependence on number of other objects or pick order (only position, e.g. cups at x>0.42 ~80%). Caveat: clutter never varied on purpose (1-3 neighbours), small cells.
- New scope (professor agreed): one-step grasp selection; compare heuristic, BC, BC+PPO, BC+PPO+ensemble penalty; key question is predicted-vs-real transfer. Real-arm tests still planned Nov 30-Dec 4.
- Revised proposal written: proposal/v2/proposal_v2.{pdf,docx,html}. CLAUDE.md objective updated (it previously forbade reducing to one-step).
- Data on hand: ~990 live picks (201 mode=default, 75% ok; 549 exploration), mouse side grasp 0/~90, mouse top ~92%.

## 2026-11-25: modelling dataset v1 (offline phase starts)
- New `scripts/build_dataset.py` -> `analysis/dataset/picks_v1.csv` + `summary.md` (reads raw logs read-only, no data copied). 750 live cup/mouse picks, modes default (201) + exploration (549).
- State = pre-pick fields only (label, x, y, obj_z, scene_conf, neighbours); action = method, grasp_z, hover_z (logged heights, same columns for default and exploration picks); outcome = ok, label_clean, failure_category.
- Scenes regrouped offline: 5 consecutive picks per (object type, mode); every 5th scene is test_pool (even ~20%; the controller's crc32 split on the original scene ids was skewed, e.g. mouse 98 train / 2 test).
- New category `method-infeasible` for "no way to grasp ... side grasp only" refusals (151 picks; previously uncategorised). Label audit: 0 ok picks outside the grip band in this set.
- Gaps: 24 default picks have no logged method; 12 failures unclassified; default-mode picks carry no scene_id.
- Environment: torch, pandas, gymnasium, stable-baselines3 not installed (GPU RTX 4080 present); install needs user's OK.

## 2026-11-25: environment + first reward-model ensemble
- `.venv/` (git-ignored; `requirements.txt` frozen): torch 2.14 (CUDA ok), pandas, gymnasium 1.4, stable-baselines3 2.9, scikit-learn, matplotlib.
- `scripts/train_ensemble.py` -> `models/ensemble.pt`, `analysis/ensemble/report.md`: 5 MLPs, scene-level bootstrap, 573 train / 153 test picks, target label_clean.
- Test pool, all picks: AUC 0.96, Brier 0.067 vs 0.199 for a constant. HEADLINE IS INFLATED: 28 of the 153 are mouse/side (always fail, trivially predicted).
- Excluding mouse/side (125 picks, 90% ok): AUC 0.88, Brier 0.082 vs 0.093 constant (small gain). By method: top AUC 0.975 (n=86), side AUC 0.63 (n=39).
- Mid-range calibration is off (pred 0.27 vs real 0.50; pred 0.50 vs real 0.79) but bins hold 10-14 picks.
- Disagreement-vs-error Spearman 0.95-0.97 is partly mechanical (both grow when the mean is mid-range); needs the stricter check (error on held-out, out-of-distribution actions).

## 2026-11-25: BC, PPO and ensemble penalty (first run)
- `scripts/policies.py` (run from scripts/ with .venv): one-step env, state (is_mouse, x, y, neighbours, machine dist), action (method, grasp offset, hover-above) clipped to the logged support. Ens_A (reward model) and Ens_B (independent judge) each trained on half the train scenes. BC = max-likelihood on successful grasps; PPO 60k steps from BC init; lambda in {0, 1, 3}; 3 seeds. Outputs: analysis/policies/{summary.md,results_per_seed.csv}, models/{bc,ppo}_*.zip.
- Results on test-pool states (mean predicted success): default-logged A 0.76 / B 0.91; BC A 0.91 / B 0.90 (gap 0.015); PPO lambda 0: A 0.995 / B 0.87 (gap 0.126); lambda 1: 0.995 / 0.88 (0.119); lambda 3: 0.994 / 0.86 (0.138).
- Reading: PPO exploits Ens_A (always top, hover-above pushed to 0.16-0.17, the edge of the data), and Ens_A's members agree there (std ~0.01), so the penalty does nothing. The disagreement penalty as built does not prevent exploitation; needs a more diverse ensemble or a data-support penalty. Real-arm test is the real check (data weakly supports higher hover: 19 picks above 0.15 m, 100% ok, but few).
- Caveat: Ens_A underestimates the default controller's real test success (0.76 vs 0.895 on 43 picks).

## 2026-11-25: diverse ensemble + penalty comparison (scripts/policies_v2.py)
- Ens_A now heterogeneous (8 members: random width/depth/weight decay/epochs, random drop of 0-3 optional state features). Judge Ens_B unchanged. Results: analysis/policies_v2/{summary.md,results_per_seed.csv}, models/v2_*. 3 seeds, 60k PPO steps, BC init.
- Ensemble std on random off-support actions 0.117 vs 0.116 in-data; at PPO's chosen actions it falls to 0.03-0.04 (PPO finds actions the members agree on).
- Predicted success A / judge B / gap: BC 0.891/0.896/-0.005; PPO std lambda 0: 0.983/0.748/0.236; lambda 1: 0.983/0.789/0.194; lambda 3: 0.981/0.851/0.130; lambda 10: 0.979/0.883/0.096; kNN data-support penalty mu 0.5: 0.969/0.882/0.087; mu 1.0: 0.966/0.885/0.082.
- Reading: with a diverse ensemble the penalty works as hypothesised (gap and judge score improve monotonically with lambda; kNN penalty similar), but no PPO variant beats BC (0.896) on the independent judge; all policies choose top everywhere. Real-arm check is what decides whether any predicted gain is real.

## 2026-11-26: CORRECTION to the action definition + policy runner built (not run)
- Flaw found: in the 2026-11-25 runs the action "grasp height" was grasp_z minus a per-label median, which mixes object height with the controller's offset, so it is not something the arm can be told. Fixed: the action is now the controller's own `grasp_z_offset` and `hover_above_m` (dataset columns g_off / h_above; default mode = 0.0 / 0.12), object height (obj_z) moved into the state. Ensemble, policies.py and policies_v2.py re-run. THE EARLIER GAP NUMBERS (0.12-0.24) WERE LARGELY AN ARTIFACT OF THAT FLAW; ignore them.
- Corrected results (analysis/policies/, analysis/policies_v2/; predicted success on test states, A = trained against, B = independent judge): default logged A 0.82 / B 0.915; BC 0.90 / 0.90; uniform ensemble PPO lambda 0/1/3: 0.997 / 0.93 / gap 0.065. Diverse ensemble: BC 0.867/0.899; PPO std lambda 0: 0.987/0.901 (gap 0.086); lambda 1: 0.918; lambda 3: 0.923 (gap 0.065); lambda 10: 0.918; kNN mu 0.5/1.0: 0.896/0.898. Diversity: std 0.11 in-data and off-support, 0.025 at PPO's actions.
- Reading: the exploitation is much weaker than first thought, the penalty helps only a little (lambda 0 -> 3: +0.02 on B), and no learned policy clearly beats the default controller under judge B (0.915). All policies choose top grasps; PPO moves grasp offset to the low edge (-0.015) and hover to ~0.15-0.16. Parameters barely matter in the logs (as Task 9 suggested), so the real-arm differences are expected to be small.
- Main repo (UNCOMMITTED, tests 712 pass): `thesis_robot/policy_runner.py` (numpy MLP policy -> method / grasp_z_offset / hover_above_m, clamped into exploration.HARD_LIMITS); `arm_controller_node.py` gains params policy_mode / policy_file / policy_confirm_phrase (POLICY), `_policy_ready/_policy_apply/_policy_end`, mode='policy' / params_source='policy' / `policy` dict in records. OFF by default, needs policy_id + confirm phrase, ignored while exploration is on, any load error -> heuristic. Needs a controller restart to take effect. Tests: `test_policy_runner.py` (8).
- `scripts/export_policy.py` exports an SB3 zip to JSON and checks numpy == SB3; exported to models/exported/{bc_v2_seed0, ppo_lam0_v2_seed0, ppo_lam3_v2_seed0}.json.

## 2026-11-26: real-arm evaluation tooling (built, NOT run; lab day planned for 2026-11-27)
- `scripts/make_eval_layout.py` -> `analysis/eval/layout_{cup,mouse}.json`: fixed seeded 13-position layouts (index 0 = unscored setup), mixing far / mid / near / +y zones; same list for every condition (paired design).
- `scripts/policy_eval_runner.py`: one run = condition x round, 1 setup + 12 scored pick/place cycles; sets only scene_id (`eval_<label>_<condition>_r<round>`), verifies from the first pick record that the controller really ran the condition (mode / policy_id), stops on mismatch, missing object, two timeouts, or two same-spot failures; refuses to overwrite an existing progress file.
- `scripts/eval_condition.sh`: prints the ros2 param commands for a condition (operator pastes them; nothing switches the arm automatically).
- `scripts/analyze_eval.py` -> `analysis/eval/report.md`: success per condition with Wilson CI, paired comparison vs default (sign test), predicted vs measured (full train-pool ensemble), by-zone table. Smoke-tested on synthetic files only.
- `analysis/eval/RUNBOOK.md`: run sheet (controller restart, recorder, balanced run order, 3 rounds x 4 conditions, ~36 scored picks per condition per object type).

## 2026-12-01: real-arm evaluation, cups, round 1 (all four conditions)
- Setup issues fixed on the day: first plan was lost because the runner published 1 s after creating its publisher (now waits for the subscriber and confirms the arm started); controller restarted LIVE; table_slab + rear_safety_wall confirmed in MoveIt's planning scene (the startup "could not apply" error is only the early attempt, `_ensure_safety_scene` re-applies before every plan and fails closed). Policy-runner code committed (main repo 4f0b22d). Detector ids change between cycles (ghosts); runner tracks by position.
- Results (13 cycles per run, 12 scored, same positions for every condition): default 12/12, bc 12/12, ppo_lam0 12/12, ppo_lam3 12/12 (95% CI 0.76-1.00 each; no paired differences). Condition verified from the first pick record in every run.
- Time per scored pick: default 29.9 s (9 top, 3 side), bc 18.2 s (11 top, 1 side), ppo_lam0 18.3 s (12 top), ppo_lam3 17.0 s (12 top): the policies are ~40% faster because they avoid the slower side grasp.
- Predicted vs measured (full train-pool ensemble on the executed state/action): default 0.90, bc 0.72, ppo_lam0 0.96, ppo_lam3 0.97, measured 1.00 each: ceiling effect, no information about exploitation yet. BC's 0.72 prediction is unexplained (probably extrapolation at +y positions).
- Conclusion so far: cups at these positions are saturated, so success cannot separate the conditions; the informative objects are mice (default 69% historically).

## 2026-12-01: real-arm evaluation, mice, round 1 (all four conditions) -> report in analysis/eval/report.md
- Runner fix mid-session: the "controller is subscribed" check counted the bag recorder as a subscriber; it now waits for `arm_controller` by name (one run aborted harmlessly, nothing moved).
- Mice (12 scored each, same positions): default 12/12, bc 12/12, ppo_lam0 12/12, ppo_lam3 12/12; all picks used top grasps; mean s/pick 17.7 / 19.5 / 18.5 / 22.2 (no speed advantage for mice since the default already picks top). Predicted success 0.79-0.88 vs measured 1.00.
- Cups + mice together: 96 scored picks, 100% in every condition (24 each, 95% CI 0.86-1.00), no paired differences, by-zone all 100% incl. +y and far.
- Reading: at nominal parameters on a clear table the heuristic is already at ceiling; the reward models' predicted gains (about +0.02) are far below what 24 picks per condition can detect. Cups: policies ~40% faster (they avoid side grasps). Open: stress test (wide-range / out-of-support actions, clutter) to actually probe the model-exploitation question.

## 2026-12-01: wide-range policies (analysis/policies_v2_wide/summary.md, models/wide_*, models/exported/wide_*)
- Retrained over exploration.HARD_LIMITS (grasp_z_offset +-0.03, hover_above 0.04-0.20), where the logs hold no data. Predicted success A / judge B / gap (3 seeds): BC 0.867/0.893/-0.026; PPO std lambda 0: 0.991/0.847/0.144; lambda 3: 0.991/0.837/0.154; lambda 10: 0.991/0.841/0.149; kNN data-support mu 1.0: 0.976/0.932/0.044.
- Finding: out of support the ensemble-disagreement penalty does NOT prevent exploitation (members agree at the exploited actions, std ~0.02); the kNN data-support penalty does (judge B 0.932). Exploitation returns as soon as the action range leaves the data.
- Real-arm conditions added: wide_ppo_lam0, wide_ppo_lam3, wide_ppo_knn (seed 0), all pick top with grasp offset -0.03 and hover up to 0.20 m. Runner, eval_condition.sh, analyze_eval.py and RUNBOOK updated.

## 2026-12-02: real-arm evaluation, cups, wide-range policies (round 1)
- wide_ppo_lam0, wide_ppo_lam3, wide_ppo_knn (seed 0), cups, 12 scored picks each, same positions: 12/12 each. All seven cup conditions are now 12/12 (default, bc, ppo_lam0, ppo_lam3, wide_ppo_lam0, wide_ppo_lam3, wide_ppo_knn); 132 scored picks overall incl. mice, zero failures.
- Judge-B predicted ~0.85 for the unpenalized wide PPO, real result 1.00: the real arm is insensitive to these parameters over the whole checked range; the model's exploitation guesses were not punished.
- grasp_z was 0.253 in every condition: the table-floor clamp makes grasp_z_offset irrelevant for cups at these positions (same for mice, 0.232). The action space that actually reaches the arm is (method, hover_above).
- Hover drives time per pick: wide_ppo_lam0 (hover_z 0.407) 20.8 s, wide_ppo_lam3 14.5 s, wide_ppo_knn 14.2 s, default 29.9 s (3 of 12 side grasps), bc/ppo 17-18 s.

## 2026-12-02: real-arm evaluation complete (round 1, all conditions, cups and mice) -> analysis/eval/report.md
- 168 scored first-attempt picks from 14 runs (7 conditions x 2 object types x 12, same positions per condition): default, bc, ppo_lam0, ppo_lam3, wide_ppo_lam0, wide_ppo_lam3, wide_ppo_knn.
- Everything is 12/12 except mouse wide_ppo_lam3: 10/12 (0.83, CI 0.55-0.95; paired vs default b 0, c 2, sign test p 0.50). Its two failures: cycle 1 = refusal caused by stale "remote" ghost detections 11 cm from the mouse (perception, not policy; cleared on retry), cycle 10 = grip slip at the far -y edge (0.31,-0.34), finger 0.487 then 0.618 after a 3 cm lift; grasp_z was the floor value (0.232) so the -0.03 offset had no effect; consistent with the ~8-10% baseline mouse slip rate. Overall wide_ppo_lam3 24 picks: 22/24.
- Mean s/pick: cups default 30 (3 of 12 side grasps), policies 14-21 (hover height drives time: wide_ppo_lam0 hover 0.407 slowest); mice 16-22, no systematic speed difference.
- Predicted vs measured: models were pessimistic (predicted 0.72-1.00) except mouse wide_ppo_lam3 (pred 0.95, measured 0.83), n too small to say anything.
- Conclusion for the report: at nominal and even extreme parameters on a clear table the arm is at ceiling; no learned policy measurably beats the heuristic on success (24 picks per condition cannot detect differences under ~10-15 points); the learned policies are faster on cups because they avoid side grasps; the ensemble-disagreement penalty failed out of support in the model and the data-distance penalty worked, but the real arm could not confirm either because it was insensitive to the exploited parameters.
- Operational notes: runner fixes (subscriber check by node name, scene_id retry), flaky ros2 CLI ("Node not found"; check values with ros2 param get, `ros2 daemon stop`), recorder still running (session-20261201-190602).

## 2026-12-02: offline sweep prepared (not yet run in full)
- `scripts/sweep_offline.py`: 10 seeds x {narrow, wide} range x penalty {ensemble disagreement 8 members: lambda 0/1/3/10/30; data-distance kNN: mu 0.25/0.5/1/2/4; 20-member ensemble: lambda 0/3/10}. Every (seed, range) task re-draws the A/B scene split, the ensembles, BC and PPO (variability from model fitting as well as PPO). Results incremental in analysis/sweep/results.csv; ~260 PPO runs, ~1 h on 8 processes. Run at nice 19 and only while the arm is idle. `scripts/plot_sweep.py` makes the gap and judge-score figures with 95% intervals. Smoke test passed (10 s).

## 2026-12-02: 10-seed offline sweep finished (analysis/sweep/results.csv, sweep_gap.png, sweep_judge.png)
- 280 rows (10 seeds x 2 ranges x 14 configs; each seed redraws the A/B scene split, ensembles, BC, PPO). Gap = trained-against minus independent judge (mean, 95% CI over seeds).
- CORRECTION: the earlier 3-seed/one-split numbers (gaps 0.14-0.15 for the unpenalized wide PPO) overstated the exploitation; the 10-seed estimate is 0.065 +/- 0.050 (wide) and 0.012 +/- 0.021 (narrow). Use the sweep numbers in the report.
- Wide range, gap: std lambda 0 0.065; lambda 10 0.055 (reduction 0.010 +/- 0.015, 6/10 seeds); 20-member ensemble 0.037 at lambda 0 and 0.037 at lambda 10 (the bigger ensemble lowers the gap on its own, the penalty adds nothing); data-distance kNN mu 1: 0.012 (reduction 0.053 +/- 0.050, 7/10 seeds); mu 4: -0.001 (reduction 0.066 +/- 0.053, 8/10 seeds).
- Judge-predicted success: BC 0.892; every PPO config 0.92-0.95 (kNN 0.938-0.943, 20-member 0.943-0.944, 8-member std 0.918-0.928, narrow range 0.95-0.96): PPO improves model-judged success by about +0.03-0.06 over BC; kNN and bigger ensembles keep more of it under the judge.
- Narrow range: gaps 0.01-0.02, penalties make no difference, as expected inside the data's range.
- Seed-to-seed variation is large (gap CI +/- 0.05 for the unpenalized wide policy), so single-seed comparisons are unreliable.

## 2026-12-02: targeted side-zone test prepared (round 5), review sheet for the label audit
- Duplicate detections explained by the user: each camera sees the same object in different colours -> duplicate/mislabelled objects (not ghosts). RS1 white-balance fix re-applied at runtime (auto WB off, 3800); scene clean at rest, carry test pending.
- Side-zone attempts 1-2 (rounds 3 and 4, default) were stopped by place refusals caused by the carried cup being detected as a neighbour (3 of 11 scored cycles failed: 9/11 ok). Not a controller-vs-policy result.
- Model-based design of the next test: predicted top-minus-side advantage for cups is largest at x 0.44-0.52, y about 0..0.04 (side 0.23-0.53, top 0.87-0.96, side std ~0.3); but 4 default side grasps in that region all succeeded in round 2 (n=4): the model may underestimate side.
- Built: `layout_cup_target.json` (seed 4041, 33 positions, 16 weak-box picks), forced-side policy `models/exported/side_only.json` (condition `side_only`), `--stuck-limit`, analyzer additions (side_only, method column, per-zone paired comparison). Hypothesis and metrics written in RUNBOOK before running.
- Label audit: `analysis/task6_label_audit/review_sheet.csv` (+ .html) built from the 50-record sample and the raw logs for the hand check; 6 of 50 rows have photos (handoff frame index covers Nov 3 and 5 only).

## 2026-12-02: label audit hand check done
- Shashwat confirmed all 50 sampled records are labelled correctly (0 errors, including the 3 auto-flagged ones). Blanket confirmation; photos exist for only 6 rows. Recorded in task6_label_audit/report.md section 6 and review_sheet.csv (verdict column filled).

## 2026-12-02: targeted side-zone test stopped; clutter test prepared
- Round 5 default (targeted layout): stopped at cycle 8 of 32 by a place refusal ("fingers would hit the cup next to the target spot"). Cause found: the carried cup itself is detected above the place target (single grey cup at the target) and, because the detector re-labels it every cycle (cup_00 -> cup_01 -> cup_02), the controller does not recognise it as the held cup. Not a colour/ghost problem (the RS1 white-balance fix did not help); a main-project place-check limitation, about 1 place in 6-8 across the side-zone runs (3/11 and 1/8 scored cycles). Controller not modified.
- What the 8 cycles show: in the weak box (x 0.44-0.49, y -0.06..0.04) the default used a TOP grasp on all 4 picks (all ok, 23-28 s); its own feasibility check already falls back from side to top there. So the model's predicted side-grasp weakness is protected against by the controller; the default's cost is time (23-28 s vs 14-18 s for the top policies).
- Clutter test (round 6): `policy_eval_manual.py` + `layout_cup_clutter.json` (12 trials, 4 distances x 3 directions, manual cup placement, safe drop spot), see RUNBOOK. Analyzer: progress `pick_zone` honoured.

## 2026-12-03: report figures, requirements, correction on the speed claim
- Course page (sites.google.com/ucr.edu/drl/final-project, read through a summariser, re-check before submitting): report in US-Letter IEEE format with sections Introduction, Methodology, Results, "Code Status & Resources Used (things that are working, issues/bugs)", Conclusion, Future Directions (page limit not specified); 5-7 min video due 12/10 noon (played 12/11 in MSE 103); report and code due 12/10; all via Canvas; no rubric published.
- Figures script `scripts/make_figures.py` -> `report/figures/` (fig1 pipeline, fig2 data overview, fig3 calibration + failure taxonomy, fig5 real-arm success, fig6 time per pick); validated palette (blue/orange/aqua + grey; value labels everywhere because aqua < 3:1). Analyzer now also writes `*_picks.csv`.
- CORRECTION: the cup speed advantage (policies 14-21 s vs default 30 s) was explained as "the default tries a side grasp first". The step records do not show a side step. On TOP-grasp picks alone the default takes 27.6 s vs 17.0 s for ppo_lam3; the difference is "turn the fingers away from any handle" (9.4 vs 2.4 s) and "hover" (5.4 vs 2.3 s). Report it as the default's approach costing ~10 s, cause not isolated.

## 2026-12-05: report, slides, corrections
- Report source (IEEE two-column, LaTeX): `report/overleaf/{main.tex,references.bib,figures/}`, package `report/IEEE_report_overleaf.zip`, steps `report/OVERLEAF_STEPS.md`. Syntax-checked locally with a stand-in two-column class (7 pages); the real IEEEtran class is on Overleaf and was not available here.
- Slide deck (13 slides, speaker notes = the narration, about 7 minutes) built as a Claude artifact.
- CORRECTION: the final reward model's held-out AUC is 0.947 on all 153 test picks and 0.833 (Brier 0.086 vs 0.093 constant) without the 28 trivially predictable mouse side grasps (top 0.893, side 0.596). The earlier "0.88" belonged to the first model, before the action definition was corrected. The modelling set is 726 picks (750 minus 24 with no logged method).
- Figure 7 uses real camera frames from the 2026-11-03 handoff recording (no frames were recorded during the final evaluation).

## 2026-12-05: speed claims, report v2, deck in the UCR template style
- Pick-and-place CYCLE time on cups (paired, 12 positions, command-level seconds): default 65.2 s; policies 47.1-53.5 s; saving 11.6-18.1 s (18-28%), 95% bootstrap CI excludes 0 for all six, positions faster 9-12/12, Wilcoxon p 0.0005-0.021 (five of six survive Bonferroni over six). Mice: no speed difference (default 54.9 s vs 47.4-59.4 s; only wide PPO + data distance has a CI above 0: 3.6 s [0.1, 7.4], Wilcoxon p 0.09). Table: analysis/eval/cycle_time_cups.csv; figure fig8_cycle_time_cups.png (scripts/make_figures.py cycle).
- Caveat recorded in the report: the speed-up was not a training objective (reward = success only), it comes from choosing straight top grasps; a hand-written "always top for cups" rule would match it; the cause inside the default's slower steps (finger turn 9.4 vs 2.4 s, hover 5.4 vs 2.3 s on top-grasp picks) is not isolated.
- Report (report/overleaf/main.tex): abstract and contributions now state the speed benefit; new Speed subsection with Fig. 8 and Table III; "What the project delivered" paragraph in the Conclusion (speed-up, validated dataset and schema, safe evaluation mode, baseline, two defects found). Local syntax check with a stand-in two-column class: 8 pages, no undefined references.
- Slide deck rebuilt on the user's template (UC Riverside blue/gold background image, logos, dark rounded cards, gold badges and tags), 14 slides including "What the project delivered"; narration in the speaker notes.

## 2026-12-05 (later): title, video, more figures
- Title changed to the proposal's: "Uncertainty-Aware Policy Learning from Real Robot Grasps" (subtitle "Does a predicted gain transfer to the robot?") in deck and report.
- New figures (scripts/make_figures.py): fig9 model maps, fig10 policy actions, fig11 step breakdown, fig13 data timeline, fig14 predicted vs measured. Report now includes fig9/10/11/14 and a filmstrip of one real pick.
- scripts/make_video.py: 16 s time-lapse (report/media/pick_timelapse.mp4) from the 2026-11-03 run19 camera frames.
- Deck: 19 slides (added maps, actions, predicted-vs-measured, why-faster, video).
- Report text fix: hover 5.9 vs 2.7 s (matches fig11).

## 2026-12-05 (evening): off-policy evaluation, algorithm comparison, 30-seed sweep
- scripts/ope.py: kernel doubly-robust off-policy evaluation from the randomized exploration picks (uniform behaviour, checked by K-S tests). `validate` = synthetic check (DR bias <= 0.001); `exported` = the policies that ran on the arm (analysis/ope/).
- scripts/compare_algorithms.py: 9 methods (fixed top grasp, BC, PPO, PPO+std, PPO+kNN, 3 argmax rules without RL, model-free CQL) x 5-fold scene-grouped CV x 10 seeds x {narrow, wide}; results in analysis/compare/results.csv.
- Two bugs found and fixed in my own OPE code before any numbers were used: (1) float32 policy outputs landed ~1e-8 outside the box edge and were given zero weight (flattered PPO); (2) a first fix clipped actions into the box before the inside-check, so out-of-range actions were evaluated as if at the edge. Results of the buggy runs kept as results_buggy_*.csv for the record only.
- scripts/sweep_offline.py --start: seeds 10-29 added, merged in analysis/sweep/results_30seeds.csv. Wide-range gap: PPO 0.084, disagreement lambda=10 reduces it by 0.004 (14/30 seeds), 20 members 0.021 (n.s.), kNN mu=4 by 0.089 (22/30, p=0.0001).
- Findings: inside the data no learned method reliably beats a fixed top grasp (PPO +0.021, 7/10 seeds, p=0.19; BC and CQL lower); on the wide range PPO+kNN has gap -0.015 (99.6% of actions in data) vs argmax+kNN 0.033 (26%), lower in 10/10 seeds.
- Report (main.tex) and deck sources updated with these; the report intro no longer says the problem was reduced "after instructor feedback" (the 277-pick check is the reason). Not yet rebuilt/published.

## 2026-12-05 (night): sequential test, replay, reward-model baselines, robustness
- scripts/sequential_test.py: no sequential effect in 399 top-grasp picks (all 3 terms' intervals include 0; held-out log-loss gain -0.004; detectable ~7 points pick order, ~11 neighbours).
- scripts/replay_default.py: replay of 177 logged default picks. Time confound found: default success fell 1.00 (15 Nov) -> 0.35 (19 Nov) (stuck gripper / recalibration), exploration data are 15-16 Nov only. Matched days (64 picks): default 0.984, policies 0.98-0.99 estimated (no gain). The all-picks gain (+0.10..+0.16) is NOT claimed.
- scripts/reward_model_baselines.py: scene-grouped CV, MLP ensemble AUC 0.857 (0.63 without trivial mouse side grasps), gradient boosting 0.921 (0.80). Temperature scaling fixes log-loss only.
- compare_algorithms.py REWARD_MODEL=gb (5 seeds): same conclusions with a gradient-boosting reward model (PPO below fixed top grasp inside data; wide gap PPO 0.052, +kNN 0.007 with 99.9% in data).
- scripts/ope_sensitivity.py: bandwidth/clipping sweep (order of top methods not stable), per-object breakdown, power analysis (baseline 0.93: ~465 picks per condition for +4 points).
- Report grew to ~13 pages in the stand-in build: needs trimming for the real IEEEtran / page limit. Not published or pushed.
