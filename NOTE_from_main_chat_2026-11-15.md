# Note from the main-project chat about the exploration campaign (2026-11-15, 21:26)

Checked ~/.ros/outcomes/outcomes-2026-11.jsonl: 138 live exploration picks (107 ok), all cups, one controller process (session sess_1794781873, started 14:31). Do not trust `code.git` for what ran: it is the git HEAD when the record was written, not the code the process loaded; use `session_id`.

## Good, keep it
- Schema fields complete on every record; failure_category fills in (30 planning-or-kinematics, 1 parameter-related).
- Positions well spread (x 0.11..0.56, y -0.50..+0.43); 92 of 138 picks are outside the proven side-grasp zone (x 0.30-0.52, y +-0.22), which is where new information is.
- 112 picks reached the grasp; 108 succeeded. The 4 failures: 3 at `descend`, 1 grip-check catch (finger 0.693 = pinch, drawn method top).

## Please fix or change
1. **Stop retrying impossible positions.** 11 consecutive duplicate failures at (0.55, -0.47), all `hover` refusals. After one refusal mark the position unreachable and skip it. The duplicates inflate failures and distort the split.
2. **Scenes and pools are unbalanced.** 34 scene ids hold 138 picks: 18 scenes have 1 pick, two have 24 and 33. Test pool success is 28/44 (64%) vs train 79/94 (84%): the hard edge-of-reach scenes landed in test. A scene should be a LAYOUT with >= ~5 picks, and the pool split should be stratified so both pools contain easy and hard scenes.
3. **Reproducibility.** Every record has `explore.seed = 0` (= no seed, random.Random(None)). Use a fixed non-zero seed and log a draw index per pick.
4. **`method` is null for forced top grasps** (the drawn method is only in `explore.method`). Either use `explore.method` as the method, or make the controller write the forced method into `method` (ask the main chat; one-line change in arm_controller_node). The grasp learner (commit d59a813) already uses `explore.method` for top picks that got past the early steps.
5. **Parameters barely matter at these ranges.** corr(pick seconds, hover_above_m / grasp_z_offset / smooth_vel_scale) is about 0 (|r| <= 0.11) and only 1 grasp failure in 112. Failures are decided by position and method feasibility. For a reward model: (a) emphasise position/reachability and method as features; (b) to learn parameter effects, widen ranges only after a plan-only safety sweep (scripts/dev/grasp_param_safety_sweep.py), or add parameters that do drive failures (approach azimuth, standoff, wrist yaw).
6. **Add mice** (and other classes if wanted); there are none yet. Vary clutter: every pick has `neighbours` but vary their distances.
7. **Interleave default-mode picks** at the same positions (for example 1 in 5) so there is a paired baseline for the reward model.
8. **Label audit.** On a cup, a finger reading above 0.46 is a rim/handle pinch (band 0.15-0.46 for cups, 0.40-0.55 for mice). Any `ok` pick with a higher reading should be relabelled; the 0.693 one was already caught.

## Do not
- Do not restart the arm controller mid-campaign. The grasp-learner change (exploration picks now count toward grasp-method success rates; commits 2e24307, d59a813) only takes effect at the next controller restart, so restart once after the campaign.
- Do not mix exploration records into the controlled results: filter `mode == "default"` for those (30/30 controlled trials, 2026-11-15, docs/data/pick_trials_2026-11-15_1531.txt).
