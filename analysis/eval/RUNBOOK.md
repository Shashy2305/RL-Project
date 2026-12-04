# Real-arm evaluation run sheet (lab day)

Goal: do real picks under 4 conditions on the SAME positions, so the comparison is pick-for-pick.
Conditions: `default` (existing heuristic), `bc`, `ppo_lam0` (PPO, no penalty), `ppo_lam3` (PPO + ensemble penalty).
Per object type: 3 rounds x 4 conditions x (1 unscored setup + 12 scored picks) = 36 scored picks per condition.
Arm time: about 8-10 min per run, 12 runs per object type, roughly 2 h per type plus resets.

## Before the first run (once)
1. Person next to the arm, hand on the e-stop. Table: cups and/or mice as usual, coffee machine in place. One object type per session block.
2. **Restart the arm controller once** so it loads `policy_runner` (new code in the main repo, not committed). Check the node comes up READY in DRY RUN, then switch the dashboard to LIVE as you normally do. Nothing else changes. Policy mode is OFF after the restart.
3. Start the recorder: `scripts/bag_recorder.sh start` (main repo). Never open a bag that is still being written.
4. `source scripts/ros_env.sh` in each terminal.
5. Confirm exploration mode is OFF (the controller was restarted, so it is).

## Run order (balanced so drift or fatigue does not favour one condition)
| round | order of conditions |
|---|---|
| 1 | default, bc, ppo_lam0, ppo_lam3 |
| 2 | bc, ppo_lam3, default, ppo_lam0 |
| 3 | ppo_lam3, ppo_lam0, bc, default |

## Each run
1. `scripts/eval_condition.sh <condition>` prints the ros2 param commands. Paste them (you run them, I never switch the arm's behaviour). Skipping this when the condition does not change between two runs is fine.
2. Put the object anywhere clear and reachable; note its id on the dashboard.
3. `python3 /mnt/ros_workspace/reward_model_rlproject/scripts/policy_eval_runner.py --label cup --condition <condition> --round <1|2|3> --seed-object-id <id>`
4. The runner sets `scene_id=eval_<label>_<condition>_r<round>`, does the setup move, then 12 scored cycles. After the first pick it checks the controller really ran that condition and stops with a message if not.
5. If it stops on "two failures at the same spot" or "object missing": move the object by hand, then start a NEW run with the same condition and round number only if the progress file does not exist yet; otherwise use the next round number and tell me (a partial run is kept, not overwritten).
6. If anything looks unsafe, e-stop first, then tell me. Do not retry a failed move to "finish" a run.

## After
- `scripts/bag_recorder.sh stop`
- `cd /mnt/ros_workspace/reward_model_rlproject/scripts && ../.venv/bin/python analyze_eval.py` -> `analysis/eval/report.md`
  (success with 95% CI per condition, paired comparison with the default, predicted vs measured, by zone).

## Extra data that fits in the same session (optional)
The `default` runs on the mouse layout (which includes +y positions) also fill the two data gaps: more default-controller mouse picks and the +y side.

## What the numbers can and cannot show
36 scored picks per condition at about 90% success gives a 95% interval roughly +/- 10 points, so only large differences are detectable. The main result is predicted versus measured success per policy, plus the paired pick-for-pick comparison; a null or negative result is a valid result.

## Stress test: wide-range policies (2026-12-01)
Policies trained over the full safety-checked ranges (grasp_z_offset +-0.03 m, hover_above 0.04-0.20 m = exploration.HARD_LIMITS, plan-checked by scripts/dev/grasp_param_safety_sweep.py), where the reward model has NO data and PPO exploits its extrapolation: `wide_ppo_lam0` (no penalty) and `wide_ppo_lam3` (ensemble penalty lambda 3). Both pick top grasps, grasp offset -0.03 (3 cm lower than the controller computes, still clamped by the table floor) and hover above up to 0.20 m. Run order: wide_ppo_lam0, then wide_ppo_lam3, each as round 1 on cups then mice (paired against the existing default round 1). Expected failure modes are the point: refusals (hover unreachable near the edges), grip failures from the low grasp. A refusal is a safe outcome; the controller never moves into the table or wall.

## Targeted side-zone test (round 5, layout cup_target) -- hypothesis fixed BEFORE running
Why: all earlier conditions tied at the ceiling, so predicted gains could not be tested. The reward model predicts the largest top-over-side advantage for cups at x 0.44-0.52, y -0.02..0.06 (side success 0.23-0.53, top 0.87-0.96), and the default controller prefers side grasps there. We already saw 4 default side grasps in that region all succeed (n = 4), i.e. the model may underestimate side.
- Layout `layout_cup_target.json`: 1 setup + 32 scored cycles; picks alternate between the targeted box ("weak", 16 picks, all distinct) and elsewhere on the table ("away", 16 control picks). Same positions for every condition.
- Conditions (3): `default` (the heuristic, prefers side), `side_only` (forced side grasp, default offsets: the controlled side-grasp evaluation), `ppo_lam3` (top grasp). Run order: default, side_only, ppo_lam3.
- Prediction (written before the data): the model says top > default >= side in the weak box; if the real arm shows default and side_only succeeding about as often as top there, the predicted advantage did not transfer (a negative transfer result, to be reported as such). If top clearly beats side/default in the weak box (paired, sign test), that is a positive transfer.
- Primary metric: first-attempt pick success on the 16 weak-box picks per condition, paired by position; secondary: seconds per pick, method used, refusals ("no way to grasp the cup here"). Report with `analyze_eval.py --round 5 --out report_target.md` (section "picks from zone weak").
- Forced-side runs refuse when no side grasp fits; run with `--stuck-limit 4`. A refusal is a result, not a runner bug.
- Commands: `python3 scripts/policy_eval_runner.py --label cup --condition <c> --round 5 --layout cup_target --scored 32 [--stuck-limit 4] --seed-object-id <id>`.

## Cluttered test with manual cup placement (round 6, layout cup_clutter)
One fixed mouse near (0.35,-0.10); the operator places the cup by hand 6 / 9 / 12 / 16 cm from the mouse in the direction printed (+x away from the robot, +y left, -y right), 12 trials in a fixed shuffled order (same for every condition). `policy_eval_manual.py` waits until the cup is seen still at the spot for 8 s, then publishes ONE plan: pick the cup, place it at a safe spot >= 22 cm from the mouse. Measurement: first-attempt pick success per distance bin (d06/d09/d12/d16), plus refusals ("too close to ... the fingers would hit"), method used and seconds. Conditions: default, ppo_lam3 (top), side_only (forced side). Expectation (before running): the controller's own clearance checks dominate, so all conditions refuse at the smallest distances and succeed at the larger ones; the policies differ only in method. Analyse with `analyze_eval.py --round 6 --out report_clutter.md`.
