# Uncertainty-aware grasp selection from real robot logs (CS258 final project)

Individual project for CS258/EE227. A Kinova Gen3 arm (Robotiq 2F-140 gripper) picks cups and computer mice. The question
(from the professor's feedback on the proposal): **do improvements that a learned reward model predicts for a grasp policy
actually show up on the real robot, and does an ensemble-uncertainty penalty make them more reliable?**

## What was done
- **Data.** ~990 live pick attempts from the lab arm: 201 from the rule-based default controller, 549 with randomized grasp
  parameters (exploration mode) and the rest older runs. `analysis/dataset/picks_v1.csv` holds the 750 cup/mouse picks (726 with a logged grasp method are used for
  training): state before the pick, action = method / grasp offset / hover height, outcome, scene-level train/test split.
  Label audit: 50 sampled records hand-checked, 0 label errors (`analysis/task6_label_audit/`).
- **One-step problem.** In 277 live top-grasp picks, success (91-92%) did not depend on neighbours or pick order, so the task is a
  one-step grasp selection, not a multi-step MDP.
- **Reward model.** Ensembles of success predictors (5, 8 and 20 members) on pre-pick state and action. Held-out AUC 0.947 on all
  153 test picks, 0.833 without the 28 trivially predictable mouse side grasps (Brier 0.086 vs 0.093 for a constant).
- **Policies.** Behavior cloning from successful grasps, PPO fine-tuning against the reward model, with and without an
  uncertainty penalty (ensemble disagreement, or distance to the logged data).
- **Offline sweep.** 10 seeds x {narrow, wide} action range x penalty type/strength (`analysis/sweep/`).
- **Real-arm evaluation.** 168 scored first-attempt picks, paired positions, 7 conditions x cups and mice (`analysis/eval/`).

## Main findings
1. In the model's eyes PPO beats BC (independent judge 0.92-0.95 vs 0.89). Exploitation of the reward model appears only outside the
   range of the logged data (gap 0.065 +/- 0.050 wide vs 0.012 +/- 0.021 narrow).
2. A data-distance (kNN) penalty removes the gap (-0.001 at mu = 4); the ensemble-disagreement penalty barely does
   (0.010 +/- 0.015 reduction), and a 20-member ensemble does not fix it. Members extrapolate the same way, so disagreement stays low
   exactly where the model is wrong.
3. On the real arm the default controller is already at ceiling on a clear table: 13 of 14 runs 12/12, one 10/12 (one perception
   refusal and one grip slip). Predicted gains did not transfer because there was no real gain to be had: the arm is insensitive to the
   exploited parameters (grasp height is clamped by the table floor; hover height changes speed, not success).
4. The learned policies are ~40% faster on cups (14-18 s vs 30 s per pick), because they skip the side-grasp attempt.

## Limits (stated honestly)
- 12 scored picks per condition per object cannot detect differences under ~10-15 points; one seed per policy on the arm.
- The behavior-cloning demonstrations are successful *random* choices, not expert behavior.
- The side-zone and clutter stress tests could not be completed: the controller's place check intermittently refuses when the carried
  cup is re-detected as a neighbour (about 1 place in 6-8). Partial results are in `CHANGELOG.md`.

## Report and slides
`report/overleaf/` is the IEEE two-column report source (main.tex, references.bib, figures/); `report/IEEE_report_overleaf.zip` uploads
directly to Overleaf (steps in `report/OVERLEAF_STEPS.md`). `report/figures/` holds all figures; `scripts/make_figures.py` regenerates them.

## Layout
`proposal/` proposal text (v2 = revised after feedback) - `scripts/` data building, training, policies, sweep, evaluation runners -
`analysis/` results, figures and run logs - `models/` trained policies (`exported/` = JSON used by the arm) - `CHANGELOG.md` the full
dated record of decisions and results.

## Reproducing
`python -m venv .venv && .venv/bin/pip install -r requirements.txt`, then `scripts/build_dataset.py`, `train_ensemble.py`,
`policies.py` / `policies_v2.py`, `sweep_offline.py`, `plot_sweep.py`. The real-arm scripts need the (private) lab ROS 2 code base
(`thesis_robot`) and the arm; the raw logs (`~/.ros/outcomes`) and rosbags are not part of this repository.
