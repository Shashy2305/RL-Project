#!/usr/bin/env bash
# Prints (does not run) the ros2 commands that put the arm controller into one evaluation condition.
# The operator pastes them: only they switch the arm's behaviour. Usage: scripts/eval_condition.sh default|bc|ppo_lam0|ppo_lam3
set -e
M=/mnt/ros_workspace/reward_model_rlproject/models/exported
case "$1" in
  default)  echo "ros2 param set /arm_controller policy_mode false"
            echo "ros2 param set /arm_controller exploration_mode false"
            echo "ros2 param set /arm_controller policy_id ''" ;;
  bc|ppo_lam0|ppo_lam3|wide_ppo_lam0|wide_ppo_lam3|wide_ppo_knn|side_only)
            case "$1" in bc) ID=bc_v2_seed0;; ppo_lam0) ID=ppo_lam0_v2_seed0;; ppo_lam3) ID=ppo_lam3_v2_seed0;; wide_ppo_lam0) ID=wide_ppo_lam0_seed0;; wide_ppo_lam3) ID=wide_ppo_lam3_seed0;; wide_ppo_knn) ID=wide_ppo_knn_seed0;; side_only) ID=side_only;; esac
            echo "ros2 param set /arm_controller exploration_mode false"
            echo "ros2 param set /arm_controller policy_file $M/$ID.json"
            echo "ros2 param set /arm_controller policy_id $ID"
            echo "ros2 param set /arm_controller policy_confirm_phrase POLICY"
            echo "ros2 param set /arm_controller policy_mode true" ;;
  *) echo "usage: $0 default|bc|ppo_lam0|ppo_lam3|wide_ppo_lam0|wide_ppo_lam3|wide_ppo_knn" >&2; exit 1 ;;
esac
