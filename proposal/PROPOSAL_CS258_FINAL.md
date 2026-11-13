# Uncertainty-Aware Reinforcement Learning from Real Robot Logs: CS258 Final Project Proposal

Nov 12, 2026 · Shashwat Shah · Individual project for CS258/EE227 (Prof. Ioannis Karamouzas)

## Overview
My lab's Kinova Gen3 arm picks objects with fixed rules and succeeds on 67% of picks (163 of 242 live attempts). Its logs hold 242 real pick attempts and 187 place attempts, each with the scene, the chosen parameters, and a success or failure label. I will use these logs to learn a model that predicts pick success, treat it as a learned environment, and train RL policies in it that choose the pick order, grasp method, and grasp and hover heights. A policy trained on a learned model tends to exploit the model's errors, so the central question is whether penalizing the reward where an ensemble of models disagrees prevents this. The policies are then compared with the arm's current default behaviour on the real robot, where the best policy also keeps learning from new picks. All real-arm work is supervised by a person next to the arm, uses a typed confirmation before each session, and stays inside parameter limits that were checked against the motion planner.

## What will be done
1. **Prepare the data.** Re-label false successes (for example a pinch on a cup rim or handle) using grip readings, checked by hand on about 50 records. Mark failures unrelated to the grasp (perception, planning, hardware) and keep them in the model as a baseline failure rate. Use only information known before acting as inputs, and split by time because the system changed during collection.
2. **Collect detailed, unbiased data.** Run 150 to 500 real picks per object (cups and mice; the target depends on arm time) with randomly drawn grasp parameters inside the checked limits. This breaks the link between scene and choice and gives a held-out test set. Scenes contain 1 to 4 objects at varied spacing so that pick order and clutter matter. Every run is recorded in full: one outcome record per pick (scene, parameters, grip readings, result, code version, scene and policy ids), the arm's joint states, gripper and end-effector pose over time, and camera frames at decision time and after the pick.
3. **Learn the environment.** Train an ensemble of 5 success-prediction models. Their mean is the success probability and their disagreement measures uncertainty.
4. **Train RL.** In the learned environment (a table-clearing MDP with up to 4 objects: the state is the remaining objects and their positions, the action is the object, grasp method and heights, and the reward is +1 per successful pick minus a small time cost), train PPO with a mixed discrete and continuous action space, and DQN on a discretized version. Compare the plain learned reward (lambda = 0) with an uncertainty-penalized one (lambda > 0).
5. **Test and keep learning on the real arm.** Run four policies (default, greedy, and RL with and without the penalty) on the same 12 to 15 table layouts. Then run a live loop: in batches of about 50 picks, retrain on all data so far, let the policy mostly choose its best-scoring actions while still exploring inside the checked limits, and plot real success per batch.

Everything except data collection and the final tests runs on a laptop or PC. There is no physics simulation: the learned success model is the simulator.

## Evaluation
- **Offline:** prediction accuracy and calibration on held-out scenes; whether disagreement tracks error; the exploitation gap (a policy's return under its training model minus its return under a model trained on independent data) as lambda changes; learning curves for PPO and DQN with 5 seeds each; and a bias check comparing models trained on the logs alone with models trained on the logs plus the randomized data.
- **Real arm:** pick success, objects cleared per scene, and time, compared on identical layouts. About 40 picks per policy can only show large differences, so results are reported with confidence intervals. The batch loop gives a real-arm learning curve.
- **Expected outcome:** without the penalty the policy exploits the model; with it, predicted and real success agree more closely. Because RL plans the order of picks, it may beat the greedy policy, which looks only one pick ahead; this is a hypothesis, and a negative result will be reported as well.

## Course principles emphasized
Markov decision processes (formulating the task from logs); reward learning (learned from real outcomes); policy gradients and actor-critic (PPO); temporal-difference learning (DQN); exploration versus exploitation and offline versus online learning (the randomized data, the live batch loop, distribution shift, and the uncertainty penalty); multi-step credit assignment (discounted return versus greedy).

## Timeline and deliverables
- Nov 12: proposal. Nov 12 to 15: data schema, label audit, policy runner built and dry-run tested (laptop and dry run only).
- Nov 16 to 22: randomized data collection on the arm.
- Nov 23 to 29: offline experiments (ensemble, PPO, DQN).
- Nov 30 to Dec 4: real-arm tests and live loop.
- Dec 10: report (IEEE format), code, and a 5 to 7 minute video (due by noon). Dec 11: presentation.

**Fallback:** if robot time is short, the randomized campaign shrinks to about 100 to 150 picks and the real test to the default versus the best RL policy, without the live loop. The offline results stand on their own.
