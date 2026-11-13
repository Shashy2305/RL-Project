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
