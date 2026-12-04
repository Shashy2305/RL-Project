#!/usr/bin/env python3
"""Cluttered-scene evaluation with MANUAL cup placement (2026-12-02).

Why manual: carrying the cup to a spot 6-9 cm from the mouse would be refused by the controller's place check and leave the cup in the gripper. So the operator puts the cup by hand at the position this script prints (a set distance and direction from the fixed mouse); this script waits until the cameras see the cup there and still for STABLE_S seconds, then publishes ONE plan [pick the cup, place it at a SAFE spot far from the mouse]. First-attempt pick success is the measurement (same analysis as the other runs; zone = distance bin d06/d09/d12/d16).
THE ARM MOVES BY ITSELF AFTER STABLE_S SECONDS OF STILLNESS: step back from the table and keep a hand on the e-stop.
The condition (default / side_only / ppo_lam3 ...) is set beforehand by the operator, exactly as for policy_eval_runner.py, and verified from the first pick record.
usage: python3 policy_eval_manual.py --condition default --round 6 [--stable-s 8]
"""
import argparse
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
import policy_eval_runner as per

ROOT = per.ROOT
SAFE_CANDIDATES = [(0.25, -0.33), (0.45, -0.33), (0.22, 0.15), (0.30, 0.22)]
X_RANGE, Y_RANGE, MACHINE, MACHINE_CLEAR = (0.18, 0.52), (-0.40, 0.40), (0.485, 0.305), 0.24
_stop = False


def _on_sigint(signum, frame):
    global _stop
    _stop = True
    print('\n[manual] stopping after this trial (Ctrl-C) ...', flush=True)


def scene():
    return ebr.api_get('/status')['ros'].get('scene_snapshot', {})


def fresh(scene_, label):
    return {k: (float(v['x']), float(v['y'])) for k, v in scene_.items()
            if isinstance(v, dict) and v.get('label') == label and not v.get('stale') and v.get('reachable') and v.get('x') is not None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--condition', required=True, choices=list(per.EXPECTED_POLICY))
    ap.add_argument('--round', type=int, required=True)
    ap.add_argument('--stable-s', type=float, default=8.0)
    ap.add_argument('--tol', type=float, default=0.035, help='how close (m) the detected cup must be to the printed spot')
    ap.add_argument('--layout', default='cup_clutter')
    args = ap.parse_args()
    signal.signal(signal.SIGINT, _on_sigint)
    layout = json.load(open(f'{ROOT}/analysis/eval/layout_{args.layout}.json'))['positions']
    scene_id = f'eval_cup_{args.condition}_r{args.round}'
    progress = f'{ROOT}/analysis/eval/progress_cup_{args.condition}_r{args.round}.jsonl'
    if os.path.exists(progress):
        raise SystemExit(f'{progress} exists -- use a new --round')
    mice = fresh(scene(), 'mouse')
    if len(mice) != 1:
        raise SystemExit(f'need exactly ONE fresh mouse on the table, the scene has {len(mice)}: {mice}')
    (mid, (mx, my)), = mice.items()
    targets = [(p, mx + p['dx'], my + p['dy']) for p in layout]
    bad = [(p['index'], round(x, 2), round(y, 2)) for p, x, y in targets
           if not (X_RANGE[0] <= x <= X_RANGE[1] and Y_RANGE[0] <= y <= Y_RANGE[1]) or math.hypot(x - MACHINE[0], y - MACHINE[1]) < MACHINE_CLEAR]
    if bad:
        raise SystemExit(f'with the mouse at ({mx:.2f},{my:.2f}) these cup spots fall outside the workspace or too close to the coffee machine: {bad}. Move the mouse towards (0.35,-0.10).')
    safe = max(SAFE_CANDIDATES, key=lambda s: math.hypot(s[0] - mx, s[1] - my))
    if math.hypot(safe[0] - mx, safe[1] - my) < 0.22:
        raise SystemExit('no safe drop spot at least 22 cm from the mouse; move the mouse')
    last_err = None
    for _ in range(4):
        try:
            subprocess.run(['ros2', 'param', 'set', '/arm_controller', 'scene_id', scene_id], capture_output=True, timeout=40, check=True)
            last_err = None
            break
        except Exception as e:
            last_err = e
            time.sleep(3)
    if last_err is not None:
        raise SystemExit(f'could not set scene_id after 4 tries ({last_err})')
    rclpy.init()
    node = Node('policy_eval_manual')
    pub = node.create_publisher(String, '/action_plan', 10)
    t0 = time.monotonic()
    while not any(i.node_name == 'arm_controller' for i in node.get_subscriptions_info_by_topic('/action_plan')) and time.monotonic() - t0 < 30:
        time.sleep(0.5)
    if not any(i.node_name == 'arm_controller' for i in node.get_subscriptions_info_by_topic('/action_plan')):
        raise SystemExit('arm_controller is not subscribed to /action_plan; nothing was sent')
    time.sleep(2.0)
    print(f'[manual] mouse {mid} at ({mx:.2f},{my:.2f}); safe drop spot ({safe[0]:.2f},{safe[1]:.2f}); {len(targets)} trials; the arm moves {args.stable_s:.0f} s after the cup is still at the printed spot', flush=True)
    verified = False
    for p, tx, ty in targets:
        if _stop:
            break
        if not ebr.wait_until_ready(ebr.COMMAND_TIMEOUT_S):
            print('[manual] arm not READY, stopping', flush=True)
            break
        print(f'[manual] TRIAL {p["index"]}/{len(targets)}: put the CUP {p["dist_m"] * 100:.0f} cm from the mouse, direction {p["direction"]} (target about ({tx:.2f},{ty:+.2f})). Then step back.', flush=True)
        t_wait, still_since, ref, oid = time.monotonic(), None, None, None
        while not _stop and time.monotonic() - t_wait < 900:
            cups = fresh(scene(), 'cup')
            near = [(k, xy) for k, xy in cups.items() if math.hypot(xy[0] - tx, xy[1] - ty) <= args.tol + 0.02]
            if len(near) == 1 and math.hypot(near[0][1][0] - tx, near[0][1][1] - ty) <= args.tol:
                k, xy = near[0]
                if ref is None or math.hypot(xy[0] - ref[0], xy[1] - ref[1]) > 0.015:
                    ref, still_since = xy, time.monotonic()
                elif time.monotonic() - still_since >= args.stable_s:
                    oid = k
                    break
            else:
                ref, still_since = None, None
            time.sleep(1.0)
        if oid is None:
            print('[manual] STOPPING: no cup seen at the printed spot (or Ctrl-C)', flush=True)
            break
        cx, cy = ref
        dist_actual = math.hypot(cx - mx, cy - my)
        plan = {'command': f'[eval {args.condition}] pick the cup near the mouse and put it at the safe spot', 'model': 'manual',
                'plan': [{'action': 'pick', 'object_id': oid}, {'action': 'place', 'x': safe[0], 'y': safe[1]}]}
        msg = String()
        msg.data = json.dumps(plan)
        pub.publish(msg)
        t_sent = time.time()
        if not per.wait_started():
            print('[manual] STOPPING: the arm never started the plan', flush=True)
            break
        print(f'[manual] trial {p["index"]}: picking {oid} at ({cx:.2f},{cy:+.2f}), measured {dist_actual * 100:.0f} cm from the mouse', flush=True)
        if not ebr.wait_until_ready(ebr.COMMAND_TIMEOUT_S):
            print('[manual] command did not finish in time, stopping', flush=True)
            break
        if not verified:
            rec = per.first_pick_record_after(t_sent)
            if rec is None or not per.condition_matches(rec, args.condition):
                print(f'[manual] STOPPING: the controller did not run condition "{args.condition}" (first pick record mode={None if rec is None else rec.get("mode")}, policy_id={None if rec is None else rec.get("policy_id")})', flush=True)
                break
            verified = True
            print(f'[manual] condition verified from the first pick record ({rec.get("mode")}, policy_id={rec.get("policy_id") or "-"})', flush=True)
        cmd = ebr.read_command_record_after(t_sent)
        ok = bool(cmd and cmd.get('ok'))
        with open(progress, 'a') as f:
            f.write(json.dumps({'ts': t_sent, 'cycle': p['index'], 'scored': True, 'object_id': oid, 'from': [cx, cy], 'to': list(safe),
                                'zone': p['zone'], 'pick_zone': p['zone'], 'dist_measured_m': round(dist_actual, 3), 'ok': ok, 'failed_step': (cmd or {}).get('failed_step'),
                                'reason': (cmd or {}).get('reason'), 'scene_id': scene_id, 'condition': args.condition, 'label': 'cup', 'round': args.round}) + '\n')
        if not ok:
            print(f'[manual] trial {p["index"]} FAILED: step {(cmd or {}).get("failed_step")} -- {(cmd or {}).get("reason")}', flush=True)
        time.sleep(1.0)
    print(f'[manual] stopped. Progress: {progress}', flush=True)
    node.destroy_node()
    try:
        rclpy.shutdown()
    except Exception:
        pass


if __name__ == '__main__':
    main()
