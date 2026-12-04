#!/usr/bin/env python3
"""Real-arm policy evaluation driver (CS258): one RUN = one condition x one round, 1 setup + 12 scored pick/place cycles.

Same plan-publishing mechanism as exploration_batch_runner.py ({"pick","place"} to /action_plan, model='manual').
The positions come from the fixed layout (analysis/eval/layout_<label>.json, scripts/make_eval_layout.py), the SAME
list for every condition, so conditions are compared pick-for-pick: scored cycle i picks the object where cycle i-1
put it (positions[i-1]) and places it at positions[i]. Cycle 0 is an unscored setup move to positions[0].

THIS SCRIPT NEVER CHANGES HOW THE CONTROLLER BEHAVES. The operator (with a hand on the e-stop, arm in LIVE) sets the
condition BEFORE each run with `scripts/eval_condition.sh <condition>` (prints the ros2 param commands to paste), and
this runner VERIFIES from the first pick record that the controller really ran that condition (mode / policy_id),
stopping at once if not. It sets only `scene_id` (eval_<label>_<condition>_r<round>) so the records are attributable.

  condition  controller state
  default    policy_mode:=false, exploration_mode:=false             (mode 'default', the existing heuristic)
  bc         policy_mode:=true policy_file:=<bc json> policy_id:=bc_v2_seed0 policy_confirm_phrase:=POLICY
  ppo_lam0   ... ppo_lam0_v2_seed0.json  /  ppo_lam3 ... ppo_lam3_v2_seed0.json

Stops (never retries past): object missing too long, two command timeouts, two consecutive failures with the object
still at the same spot, condition mismatch, Ctrl-C. Usage (source scripts/ros_env.sh in the main repo first):
    python3 policy_eval_runner.py --label cup --condition bc --round 1 [--seed-object-id cup_01]
"""
import argparse
import glob
import json
import math
import os
import signal
import subprocess
import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

import exploration_batch_runner as ebr

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
EXPECTED_POLICY = {'default': None, 'bc': 'bc_v2_seed0', 'ppo_lam0': 'ppo_lam0_v2_seed0', 'ppo_lam3': 'ppo_lam3_v2_seed0',
                   'wide_ppo_lam0': 'wide_ppo_lam0_seed0', 'wide_ppo_lam3': 'wide_ppo_lam3_seed0', 'wide_ppo_knn': 'wide_ppo_knn_seed0', 'side_only': 'side_only'}
_stop = False


def _on_sigint(signum, frame):
    global _stop
    print('\n[eval] stopping after this cycle (Ctrl-C) ...', flush=True)
    _stop = True


def first_pick_record_after(ts, timeout_s=10.0):
    """The first pick record logged at or after ts (to verify which condition the controller really ran)."""
    files = sorted(glob.glob(os.path.join(ebr.OUTCOMES_DIR, 'outcomes-*.jsonl')))
    t0 = time.monotonic()
    while files and time.monotonic() - t0 < timeout_s:
        with open(files[-1], 'rb') as f:
            f.seek(max(0, os.path.getsize(files[-1]) - 40000))
            lines = f.read().decode('utf-8', errors='ignore').splitlines()
        hits = []
        for line in lines:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get('kind') == 'pick' and float(r.get('ts', 0)) >= ts - 0.5:
                hits.append(r)
        if hits:
            return hits[0]
        time.sleep(0.5)
    return None


def wait_started(timeout_s=25.0):
    """After publishing a plan: True once the arm leaves READY (it is executing). Without this, wait_until_ready() can return at once, before the status flips, and the run goes on as if the command had finished."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            if 'READY' not in ebr.api_get('/status')['ros'].get('arm_status', ''):
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def condition_matches(rec, condition):
    if condition == 'default':
        return rec.get('mode') == 'default' and rec.get('params_source') == 'heuristic'
    return rec.get('mode') == 'policy' and rec.get('policy_id') == EXPECTED_POLICY[condition]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', required=True, choices=['cup', 'mouse'])
    ap.add_argument('--condition', required=True, choices=list(EXPECTED_POLICY))
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--seed-object-id', default=None)
    ap.add_argument('--scored', type=int, default=12, help='scored cycles after the setup move')
    ap.add_argument('--stuck-limit', type=int, default=2, help='stop after this many consecutive failures at the same spot (forced-side runs refuse often: use 4)')
    ap.add_argument('--layout', default=None, help='layout name, e.g. cup_sidezone (default: the label name); file analysis/eval/layout_<name>.json')
    args = ap.parse_args()
    signal.signal(signal.SIGINT, _on_sigint)
    layout = json.load(open(f'{ROOT}/analysis/eval/layout_{args.layout or args.label}.json'))['positions']
    assert args.scored + 1 <= len(layout)
    scene_id = f'eval_{args.label}_{args.condition}_r{args.round}'
    progress = f'{ROOT}/analysis/eval/progress_{args.label}_{args.condition}_r{args.round}.jsonl'
    if os.path.exists(progress):
        raise SystemExit(f'{progress} exists -- this run was already done (use a new --round), refusing to mix runs')
    last_err = None
    for attempt in range(4):   # 2026-12-01: the ros2 CLI is flaky here (stale daemon / "Node not found" / slow); retry before giving up
        try:
            subprocess.run(['ros2', 'param', 'set', '/arm_controller', 'scene_id', scene_id], capture_output=True, timeout=40, check=True)
            last_err = None
            break
        except Exception as e:
            last_err = e
            time.sleep(3)
    if last_err is not None:
        raise SystemExit(f'could not set scene_id {scene_id} after 4 tries ({last_err}); not starting')
    rclpy.init()
    node = Node('policy_eval_runner')
    pub = node.create_publisher(String, '/action_plan', 10)
    t0 = time.monotonic()
    def controller_matched():
        # 2026-12-01: counting ANY subscriber is not enough -- the bag recorder subscribes /action_plan too, so the count was 1 before arm_controller was matched.
        return any(i.node_name == 'arm_controller' for i in node.get_subscriptions_info_by_topic('/action_plan'))
    while not controller_matched() and time.monotonic() - t0 < 30:
        time.sleep(0.5)
    if not controller_matched():
        raise SystemExit('arm_controller is not subscribed to /action_plan; nothing was sent')
    time.sleep(2.0)   # let discovery finish on the publisher side too
    last_xy, ok_count, verified, missing, timeouts = None, 0, False, 0, 0
    stuck_xy, stuck = None, 0
    cycle = 0
    print(f'[eval] {scene_id}: 1 setup + {args.scored} scored cycles', flush=True)
    while cycle <= args.scored and not _stop:
        if not ebr.wait_until_ready(ebr.COMMAND_TIMEOUT_S):
            timeouts += 1
            if timeouts >= 2:
                print('[eval] stopping: arm never READY twice', flush=True)
                break
            continue
        try:
            scene = ebr.api_get('/status')['ros'].get('scene_snapshot', {})
        except Exception as e:
            print(f'[eval] could not read scene ({e})', flush=True)
            time.sleep(5)
            continue
        if last_xy is not None:
            found = ebr.find_object_near(scene, args.label, last_xy)
        elif args.seed_object_id:
            e = scene.get(args.seed_object_id)
            found = (args.seed_object_id, e) if isinstance(e, dict) and e.get('x') is not None else None
        else:
            found = ebr.find_object(scene, args.label, None)
        if found is None:
            missing += 1
            print(f'[eval] no fresh {args.label} found (streak {missing}/{ebr.MISSING_OBJECT_RETRIES})', flush=True)
            if missing >= ebr.MISSING_OBJECT_RETRIES:
                print('[eval] stopping: object missing too long', flush=True)
                break
            time.sleep(5)
            continue
        missing = 0
        oid, entry = found
        cur = (float(entry['x']), float(entry['y']))
        tgt = layout[cycle]
        plan = {'command': f'[eval {args.condition}] move the {args.label} to ({tgt["x"]:.2f},{tgt["y"]:+.2f})', 'model': 'manual',
                'plan': [{'action': 'pick', 'object_id': oid}, {'action': 'place', 'x': tgt['x'], 'y': tgt['y']}]}
        msg = String()
        msg.data = json.dumps(plan)
        pub.publish(msg)
        t_sent = time.time()
        if not wait_started():
            print('[eval] STOPPING: the arm never started the plan (status stayed READY for 25 s) -- the plan was not received. Check the controller; nothing else was sent.', flush=True)
            break
        print(f'[eval] cycle {cycle} ({"setup" if cycle == 0 else "scored"}) {oid} ({cur[0]:.2f},{cur[1]:+.2f}) -> {tgt["zone"]} ({tgt["x"]:.2f},{tgt["y"]:+.2f})', flush=True)
        if not ebr.wait_until_ready(ebr.COMMAND_TIMEOUT_S):
            timeouts += 1
            print(f'[eval] command did not finish within {ebr.COMMAND_TIMEOUT_S}s', flush=True)
            if timeouts >= 2:
                break
            continue
        timeouts = 0
        if not verified:
            rec = first_pick_record_after(t_sent)
            if rec is None or not condition_matches(rec, args.condition):
                print(f'[eval] STOPPING: the controller did not run condition "{args.condition}" '
                      f'(first pick record: mode={None if rec is None else rec.get("mode")}, '
                      f'policy_id={None if rec is None else rec.get("policy_id")}). Set it with scripts/eval_condition.sh and start a new run.', flush=True)
                break
            verified = True
            print(f'[eval] condition verified from the first pick record ({rec.get("mode")}, policy_id={rec.get("policy_id") or "-"})', flush=True)
        cmd = ebr.read_command_record_after(t_sent)
        ok = bool(cmd and cmd.get('ok'))
        with open(progress, 'a') as f:
            f.write(json.dumps({'ts': t_sent, 'cycle': cycle, 'scored': cycle > 0, 'object_id': oid, 'from': cur, 'to': [tgt['x'], tgt['y']],
                                'zone': tgt['zone'], 'ok': ok, 'failed_step': (cmd or {}).get('failed_step'),
                                'reason': (cmd or {}).get('reason'), 'scene_id': scene_id, 'condition': args.condition,
                                'label': args.label, 'round': args.round}) + '\n')
        ok_count += int(ok and cycle > 0)
        if not ok:
            print(f'[eval] cycle {cycle} FAILED: {(cmd or {}).get("failed_step")} -- {(cmd or {}).get("reason")}', flush=True)
        last_xy = (tgt['x'], tgt['y']) if ok else cur
        if not ok and stuck_xy is not None and math.hypot(cur[0] - stuck_xy[0], cur[1] - stuck_xy[1]) < 0.03:
            stuck += 1
        else:
            stuck, stuck_xy = (1, cur) if not ok else (0, None)
        cycle += 1
        if stuck >= args.stuck_limit:
            print('[eval] stopping: two consecutive failures at the same spot -- move the object by hand, then start a new run', flush=True)
            break
        time.sleep(1.0)
    print(f'[eval] stopped at cycle {cycle}; {ok_count} scored successes so far. Progress: {progress}', flush=True)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
