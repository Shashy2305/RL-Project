#!/usr/bin/env python3
"""Drives one object's randomized pick/place-elsewhere batch for the data-collection campaign
(2026-11-15). Publishes a direct {"pick", "place"} plan to /action_plan each cycle (model='manual',
same mechanism the historical manual-script records used) -- no NL parsing, so the target position is
exact, not guessed by an LLM. Grasp method/height/hover come from exploration mode, which must already
be on (this script never touches exploration_mode/exploration_confirm_phrase/go_live -- those are the
operator's own, explicit, one-time steps).

Safety: never moves anything itself besides publishing the plan message; the arm only moves because
arm_controller is already in LIVE + exploration-confirmed, which the operator set up beforehand. Stops
(does not guess/retry past the obvious) when: the target object is missing from the scene for too long,
a command times out twice in a row, or Ctrl-C. Writes progress to a local file every cycle so a stop
mid-run loses nothing.

Usage (source scripts/ros_env.sh first, in main repo):
    python3 exploration_batch_runner.py --label cup --color blue --count 250 --scene-base blue_cup_2026-11-15

scene_id (revised twice on review, 2026-11-15):
  v1: one static id for the whole batch -> every record hashed to the SAME pool_for_scene() bucket,
      no split at all.
  v2: a fresh id every single cycle -> technically split, but most "scenes" had exactly one pick (no
      averaging value) and the hash-luck split dumped a disproportionate share of the hard edge-case
      cycles into test_pool (64% test success vs 84% train on the same data).
  v3 (this version): a scene is a batch of SCENE_BATCH_SIZE cycles, and which pool a batch lands in is
      chosen by an explicit round-robin counter (1 in POOL_EVERY_N batches -> test_pool), not left to
      pool_for_scene()'s hash -- scene_id_for_pool() brute-forces a suffix until the existing
      pool_for_scene() (unchanged, still used everywhere else) actually agrees, so the assignment is
      deterministic and even, not luck-of-the-hash.
"""
import argparse
import glob
import json
import math
import os
import random
import re
import signal
import subprocess
import sys
import time
import urllib.request

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from thesis_robot import outcome_log as ol  # reuse the real pool_for_scene(), not a copy (needs scripts/ros_env.sh sourced first)

OUTCOMES_DIR = os.path.expanduser('~/.ros/outcomes')

API = 'http://localhost:8000/api'
# Tightened 2026-11-15: a place landed at (0.555,-0.47), inside the old (0.15,0.55)x(-0.45,0.45) bounds
# but a dead zone for the hover approach itself (every pick attempt there failed at 'hover', a
# planning/kinematics refusal -- scene detection said "reachable: True", real IK disagreed). Pulling
# the sampled range in from the edges rather than trusting "reachable" alone.
X_RANGE = (0.18, 0.52)
Y_RANGE = (-0.40, 0.40)
# The side-grasp zone (from the main-project review, 2026-11-15): deliberately alternate targets
# inside vs. outside it rather than leaving the split to incidental uniform sampling, so both regions
# get even coverage for comparing side-grasp-zone vs. non-zone success rates.
SIDE_ZONE_X = (0.30, 0.52)
SIDE_ZONE_Y = (-0.22, 0.22)
COFFEE_MACHINE_XY = (0.485, 0.305)
COFFEE_MACHINE_CLEAR_M = 0.24
OTHER_OBJECT_CLEAR_M = 0.15
MIN_MOVE_M = 0.08
ARM_POLL_S = 2.0
COMMAND_TIMEOUT_S = 180.0  # was 120: a real successful cycle (20:16:35) took 131.7s total -- the
# script gave up 11s early, then searched for the object at its stale pre-move position and reported
# it "missing" even though the command had actually succeeded and moved it. Not a robot problem.
MISSING_OBJECT_RETRIES = 5
SAME_SPOT_FAILURE_LIMIT = 1  # ANY failure with the object in ~the same place (not "missing") -> stop
# Exception (2026-11-16, agreed with the operator after the mouse kept refusing side grasps): a refusal
# that says "side grasp only, and none fits" is a property of the DRAWN method at that spot, not a dead
# zone -- every command draws a fresh top/side, so one retry is a real second sample, not a duplicate of
# an impossible position. Allow that many consecutive failures when ALL of them were such refusals.
SAME_SPOT_METHOD_REFUSAL_LIMIT = 2
# (tightened 3 -> 2 -> 1 across two rounds of review, 2026-11-15: the main-project chat's own count --
# 11 consecutive duplicate hover refusals at (0.55,-0.47) -- confirmed even a single retry at a
# deterministic IK/planning dead zone just writes another duplicate failure record. Skip after one.)
SCENE_BATCH_SIZE = 5   # cycles per scene_id -- "about 5 picks" per the main-project chat's own number
POOL_EVERY_N = 5        # 1 scene batch in this many -> test_pool (an explicit, even 1-in-5, not hash-luck)

_stop = False


def _on_sigint(signum, frame):
    global _stop
    print('\n[runner] stopping after this cycle (Ctrl-C) ...', flush=True)
    _stop = True


def api_get(path):
    with urllib.request.urlopen(f'{API}{path}', timeout=10) as r:
        return json.loads(r.read())


def find_object(scene, label, color):
    """Only used for the very first cycle (no 'last known position' yet). Color detection is known to
    misread objects under some lighting (2026-11-15: the blue cup read as 'black'), so this is a
    best-effort first pick, not trusted for every cycle after -- find_object_near() takes over once
    there is a real position to track."""
    best = None
    for oid, o in scene.items():
        if not isinstance(o, dict) or o.get('label') != label or o.get('stale') or not o.get('reachable'):
            continue
        if color and o.get('color') != color:
            continue
        best = (oid, o)
    return best


def find_object_near(scene, label, near_xy, max_dist_m=0.18):
    """The object of this label closest to near_xy (ignoring color entirely -- the only thing that
    moved it since the last cycle was this script's own last 'place', so position is a more reliable
    tracker than a color label that can be misread)."""
    best = None
    for oid, o in scene.items():
        if not isinstance(o, dict) or o.get('label') != label or o.get('stale') or not o.get('reachable'):
            continue
        if o.get('x') is None or o.get('y') is None:
            continue
        d = math.hypot(float(o['x']) - near_xy[0], float(o['y']) - near_xy[1])
        if d <= max_dist_m and (best is None or d < best[2]):
            best = (oid, o, d)
    return None if best is None else (best[0], best[1])


def _in_side_zone(x, y):
    return SIDE_ZONE_X[0] <= x <= SIDE_ZONE_X[1] and SIDE_ZONE_Y[0] <= y <= SIDE_ZONE_Y[1]


def scene_id_for_pool(base, batch_index, desired_pool):
    """A scene_id for this batch that the real ol.pool_for_scene() actually assigns to desired_pool --
    tries a few suffixes rather than trusting the hash to agree with `batch_index`'s round-robin slot
    on the first try. Deterministic (same base/batch_index/desired_pool always returns the same id)."""
    for suffix in range(200):
        candidate = f'{base}_{batch_index:04d}' if suffix == 0 else f'{base}_{batch_index:04d}x{suffix}'
        if ol.pool_for_scene(candidate) == desired_pool:
            return candidate
    raise RuntimeError(f'could not find a scene_id hashing to {desired_pool} after 200 tries -- check pool_for_scene()')


def random_target(current_xy, others_xy, want_in_zone):
    """want_in_zone=True draws only from inside the side-grasp zone; False draws from the full range
    but rejects anything that lands inside it -- so the caller can alternate and get even coverage of
    both regions, rather than leaving it to chance."""
    for _ in range(300):
        if want_in_zone:
            x, y = random.uniform(*SIDE_ZONE_X), random.uniform(*SIDE_ZONE_Y)
        else:
            x, y = random.uniform(*X_RANGE), random.uniform(*Y_RANGE)
            if _in_side_zone(x, y):
                continue
        if math.hypot(x - COFFEE_MACHINE_XY[0], y - COFFEE_MACHINE_XY[1]) < COFFEE_MACHINE_CLEAR_M:
            continue
        if math.hypot(x - current_xy[0], y - current_xy[1]) < MIN_MOVE_M:
            continue
        if any(math.hypot(x - ox, y - oy) < OTHER_OBJECT_CLEAR_M for ox, oy in others_xy):
            continue
        return round(x, 3), round(y, 3)
    return None


def next_batch_index(scene_base):
    """First unused scene batch index for this scene_base, read from the outcome log. Without this the
    counter restarted at 0 on every launch, and batch 0 is always test_pool (1-in-POOL_EVERY_N
    round-robin), so every stop-nudge-relaunch added a test_pool batch: test_pool was over-represented
    (2026-11-16 review of the cup runs). Continuing from the log keeps the round-robin even across runs."""
    pat = re.compile(re.escape(scene_base) + r'_(\d{4})')
    highest = -1
    for path in glob.glob(os.path.join(OUTCOMES_DIR, 'outcomes-*.jsonl')):
        try:
            with open(path) as f:
                for line in f:
                    if scene_base not in line:
                        continue
                    try:
                        m = pat.match(str(json.loads(line).get('scene_id', '')))
                    except json.JSONDecodeError:
                        continue
                    if m:
                        highest = max(highest, int(m.group(1)))
        except OSError:
            continue
    return highest + 1


def read_command_record_after(after_ts, timeout_s=10.0):
    """The real 'command' record logged after after_ts (the actual ok/failed_step/reason from the
    outcome log -- never guessed from a transient status string, which is how the previous version of
    this script mistook a real failure for a success on 2026-11-15, cycle 9). Reads only the tail of
    the current month's file (outcome records are sequential, append-only), not the whole log."""
    path = sorted(glob.glob(os.path.join(OUTCOMES_DIR, 'outcomes-*.jsonl')))
    if not path:
        return None
    path = path[-1]
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            with open(path, 'rb') as f:
                f.seek(max(0, os.path.getsize(path) - 20000))
                tail = f.read().decode('utf-8', errors='ignore').splitlines()
        except OSError:
            tail = []
        for line in reversed(tail):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if r.get('kind') == 'command' and r.get('ts', 0) >= after_ts - 0.5:
                return r
        time.sleep(0.5)
    return None


def wait_until_ready(timeout_s):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        try:
            status = api_get('/status')['ros'].get('arm_status', '')
        except Exception as e:
            print(f'[runner] status check failed ({e}), retrying', flush=True)
            time.sleep(ARM_POLL_S)
            continue
        if 'READY' in status:
            return True
        time.sleep(ARM_POLL_S)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', required=True)
    ap.add_argument('--color', default=None, help='best-effort for cycle 1 only; ignored after that in favor of position tracking')
    ap.add_argument('--count', type=int, required=True)
    ap.add_argument('--scene-base', required=True, help='scene_id is set to "{scene-base}_{cycle:04d}" fresh each cycle, via ros2 param set -- so pool_for_scene() actually splits within this batch')
    ap.add_argument('--seed-object-id', default=None, help='the scene object_id to start from (bypasses --color entirely, e.g. when color detection is misreading it)')
    args = ap.parse_args()

    signal.signal(signal.SIGINT, _on_sigint)

    rclpy.init()
    node = Node('exploration_batch_runner')
    pub = node.create_publisher(String, '/action_plan', 10)
    time.sleep(1.0)  # let the publisher be discovered before the first message

    progress_path = f'/mnt/ros_workspace/reward_model_rlproject/analysis/batch_progress_{args.label}_{args.color or "any"}.jsonl'
    done, ok_count, missing_streak, timeout_streak = 0, 0, 0, 0
    batch_offset = next_batch_index(args.scene_base)  # continue the round-robin across launches
    last_xy = None  # once set (cycle 1), every later cycle tracks by position, not color
    stuck_streak, stuck_xy = 0, None  # consecutive failures with the object still at ~the same spot
    stuck_only_method_refusals = False  # True while every failure in the current streak was a side-method refusal
    cycle_scene_id, current_batch_index = None, None  # recomputed only every SCENE_BATCH_SIZE cycles

    print(f'[runner] target: {args.count} cycles, label={args.label} color={args.color} seed_object_id={args.seed_object_id} scene_base={args.scene_base}', flush=True)

    while done < args.count and not _stop:
        if not wait_until_ready(COMMAND_TIMEOUT_S):
            timeout_streak += 1
            print(f'[runner] arm never went READY within {COMMAND_TIMEOUT_S}s (streak {timeout_streak})', flush=True)
            if timeout_streak >= 2:
                print('[runner] stopping: two timeouts in a row, something is wrong -- check the dashboard', flush=True)
                break
            continue
        timeout_streak = 0

        try:
            scene = api_get('/status')['ros'].get('scene_snapshot', {})
        except Exception as e:
            print(f'[runner] could not read scene ({e}), retrying in 5s', flush=True)
            time.sleep(5)
            continue

        if last_xy is not None:
            found = find_object_near(scene, args.label, last_xy)
        elif args.seed_object_id:
            entry = scene.get(args.seed_object_id)
            found = (args.seed_object_id, entry) if isinstance(entry, dict) and entry.get('x') is not None else None
        else:
            found = find_object(scene, args.label, args.color)
        if found is None:
            missing_streak += 1
            where = f'near {last_xy}' if last_xy is not None else (f'as {args.seed_object_id}' if args.seed_object_id else f'color={args.color}')
            print(f'[runner] no fresh {args.label} found ({where}) (streak {missing_streak}/{MISSING_OBJECT_RETRIES})', flush=True)
            if missing_streak >= MISSING_OBJECT_RETRIES:
                print('[runner] stopping: the target object has been missing too long -- check it is on the table and visible', flush=True)
                break
            time.sleep(5)
            continue
        missing_streak = 0

        oid, entry = found
        cur_xy = (float(entry['x']), float(entry['y']))
        others_xy = [(float(o['x']), float(o['y'])) for k, o in scene.items()
                     if k != oid and isinstance(o, dict) and o.get('x') is not None and o.get('y') is not None]
        want_in_zone = (done % 2 == 0)  # alternate: even done-count so far -> aim inside the side-grasp zone next
        target = random_target(cur_xy, others_xy, want_in_zone)
        if target is None:
            print(f'[runner] could not find a free random spot {"inside" if want_in_zone else "outside"} '
                  'the side-grasp zone after 300 tries -- skipping this cycle', flush=True)
            time.sleep(2)
            continue

        batch_index = batch_offset + done // SCENE_BATCH_SIZE
        if batch_index != current_batch_index:
            desired_pool = 'test_pool' if (batch_index % POOL_EVERY_N == 0) else 'train_pool'
            try:
                cycle_scene_id = scene_id_for_pool(args.scene_base, batch_index, desired_pool)
                subprocess.run(['ros2', 'param', 'set', '/arm_controller', 'scene_id', cycle_scene_id],
                                capture_output=True, timeout=10, check=True)
            except Exception as e:
                print(f'[runner] could not set scene_id for this batch ({e}) -- stopping rather than log it under the wrong scene', flush=True)
                break
            current_batch_index = batch_index
            print(f'[runner] new scene {cycle_scene_id} ({desired_pool}, {SCENE_BATCH_SIZE} picks)', flush=True)

        plan = {
            'command': f'[batch] move the {args.color or ""} {args.label} to ({target[0]:.2f},{target[1]:+.2f})'.replace('  ', ' '),
            'model': 'manual',
            'plan': [
                {'action': 'pick', 'object_id': oid},
                {'action': 'place', 'x': target[0], 'y': target[1]},
            ],
        }
        msg = String()
        msg.data = json.dumps(plan)
        pub.publish(msg)
        t_sent = time.time()
        print(f'[runner] cycle {done + 1}/{args.count} (scene_id={cycle_scene_id}): {oid} at ({cur_xy[0]:.2f},{cur_xy[1]:+.2f}) -> ({target[0]:.2f},{target[1]:+.2f})', flush=True)

        if not wait_until_ready(COMMAND_TIMEOUT_S):
            timeout_streak += 1
            print(f'[runner] command did not finish within {COMMAND_TIMEOUT_S}s (streak {timeout_streak})', flush=True)
            if timeout_streak >= 2:
                print('[runner] stopping: two command timeouts in a row', flush=True)
                break
            continue
        timeout_streak = 0

        cmd_rec = read_command_record_after(t_sent)
        ok = bool(cmd_rec['ok']) if cmd_rec else None
        if cmd_rec is None:
            print('[runner] WARNING: no matching outcome-log command record found -- cannot confirm success, treating as failed for safety', flush=True)
            ok = False
        elif not ok:
            print(f"[runner] cycle {done + 1} FAILED: step {cmd_rec.get('failed_step')} -- {cmd_rec.get('reason')}", flush=True)
        ok_count += int(bool(ok))
        done += 1
        last_xy = target if ok else cur_xy  # next cycle's search anchor; a failed place might not have
        # actually moved it, so look where it started -- if it's neither (dropped mid-carry), the next
        # find_object_near() comes up empty and the existing missing-object stop handles it safely.

        is_method_refusal = (not ok) and 'side grasp only' in str((cmd_rec or {}).get('reason') or '')
        if not ok and stuck_xy is not None and math.hypot(cur_xy[0] - stuck_xy[0], cur_xy[1] - stuck_xy[1]) < 0.03:
            stuck_streak += 1
            stuck_only_method_refusals = stuck_only_method_refusals and is_method_refusal
        else:
            stuck_streak, stuck_xy = (1, cur_xy) if not ok else (0, None)
            stuck_only_method_refusals = is_method_refusal
        stuck_limit = SAME_SPOT_METHOD_REFUSAL_LIMIT if stuck_only_method_refusals else SAME_SPOT_FAILURE_LIMIT

        with open(progress_path, 'a') as f:
            f.write(json.dumps({'ts': t_sent, 'cycle': done, 'object_id': oid, 'from': cur_xy, 'to': target,
                                 'in_side_zone': _in_side_zone(*target), 'ok': ok,
                                 'failed_step': (cmd_rec or {}).get('failed_step'),
                                 'reason': (cmd_rec or {}).get('reason'), 'scene_id': cycle_scene_id}) + '\n')

        if stuck_streak >= stuck_limit:
            print(f'[runner] stopping: {stuck_streak} consecutive failures with the object still at '
                  f'~{cur_xy} -- that spot is likely a dead zone (e.g. a hover-approach failure), not '
                  'something retrying will fix. Move the object by hand before resuming.', flush=True)
            break
        print(f'[runner] {done}/{args.count} done, {ok_count} real successes so far', flush=True)
        time.sleep(1.0)

    print(f'[runner] stopped: {done}/{args.count} cycles done, {ok_count} real successes (confirmed from ~/.ros/outcomes/, not guessed). Progress: {progress_path}', flush=True)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
