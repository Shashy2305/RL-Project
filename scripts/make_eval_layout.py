#!/usr/bin/env python3
"""Fixed, seeded target positions for the real-arm evaluation (same list for every policy -> paired comparison).

One list per object type: 13 positions (index 0 is the unscored setup spot, 1..12 are scored). Mix chosen where the
default controller is weakest or the data is thin: cups far from the base (x>0.42, ~80% ok), mid and near, two on the
+y side (no mouse picks exist there); mice spread over the reachable area incl. +y. Every position keeps the
coffee-machine clearance and consecutive positions are >= 0.20 m apart.
usage: python3 make_eval_layout.py   -> analysis/eval/layout_cup.json, layout_mouse.json
"""
import json
import math
import random

OUT = '/mnt/ros_workspace/reward_model_rlproject/analysis/eval'
MACHINE, MACHINE_CLEAR = (0.485, 0.305), 0.24
PLAN = {
    'cup':   [('far', (0.43, 0.52), (-0.40, 0.10), 5), ('mid', (0.30, 0.42), (-0.30, 0.10), 3),
              ('near', (0.20, 0.30), (-0.30, 0.10), 2), ('plus_y', (0.25, 0.42), (0.14, 0.34), 3)],
    'mouse': [('far', (0.43, 0.52), (-0.40, 0.10), 3), ('mid', (0.30, 0.42), (-0.35, 0.10), 3),
              ('near', (0.20, 0.30), (-0.30, 0.10), 2), ('plus_y', (0.25, 0.45), (0.12, 0.30), 5)],
}


def ok(p, prev):
    return (math.hypot(p[0] - MACHINE[0], p[1] - MACHINE[1]) >= MACHINE_CLEAR
            and (prev is None or math.hypot(p[0] - prev[0], p[1] - prev[1]) >= 0.20))


def build(label, seed):
    rng = random.Random(seed)
    for _ in range(2000):
        pts = []
        for name, xr, yr, n in PLAN[label]:
            for _ in range(n):
                for _ in range(200):
                    p = (round(rng.uniform(*xr), 2), round(rng.uniform(*yr), 2))
                    if math.hypot(p[0] - MACHINE[0], p[1] - MACHINE[1]) >= MACHINE_CLEAR:
                        pts.append((name, p))
                        break
        rng.shuffle(pts)
        if all(ok(pts[i][1], pts[i - 1][1] if i else None) for i in range(len(pts))):
            return [{'index': i, 'zone': n, 'x': p[0], 'y': p[1]} for i, (n, p) in enumerate(pts)]
    raise RuntimeError('no valid layout found')


def build_sidezone(label, seed, n=25):
    """Stress layout 2026-12-02: the default controller picks cups from the SIDE in x 0.30-0.52, |y|<=0.22 and its logged failures cluster at x 0.40-0.50, y -0.05..0.10 ('no side grasp reachable', 'unsafe'). Odd positions are drawn from that weak region (so the pick of the NEXT cycle starts there), even positions elsewhere on the table, so consecutive positions are far apart."""
    rng = random.Random(seed)
    for _ in range(5000):
        pts = []
        for i in range(n):
            weak = i % 2 == 1
            for _ in range(300):
                if weak:
                    p = (round(rng.uniform(0.40, 0.50), 2), round(rng.uniform(-0.05, 0.10), 2))
                else:
                    p = (round(rng.uniform(0.20, 0.50), 2), round(rng.choice([-1, 1]) * rng.uniform(0.15, 0.38), 2))
                far_from_last = not pts or math.hypot(p[0] - pts[-1][1][0], p[1] - pts[-1][1][1]) >= 0.18
                # 2026-12-02: a placed cup leaves a stale detection for a while; the controller then avoids it. Keep every 'away' target >= 0.15 m from the last four 'away' targets (and weak ones >= 0.05 m from the last two weak ones).
                same = [q for z, q in pts if z == ('weak' if weak else 'away')]
                spaced = all(math.hypot(p[0] - q[0], p[1] - q[1]) >= (0.05 if weak else 0.15) for q in (same[-2:] if weak else same[-4:]))
                if math.hypot(p[0] - MACHINE[0], p[1] - MACHINE[1]) >= MACHINE_CLEAR and far_from_last and spaced:
                    pts.append(('weak' if weak else 'away', p))
                    break
            else:
                break
        if len(pts) == n:
            return [{'index': i, 'zone': z, 'x': q[0], 'y': q[1]} for i, (z, q) in enumerate(pts)]
    raise RuntimeError('no valid side-zone layout found')


def build_target(label, seed, n=33):
    """Targeted side-zone layout (2026-12-02): the reward model predicts the largest top-over-side advantage for cups at x 0.44-0.52, y about -0.02..0.06 (side success 0.23-0.53 vs top 0.87-0.96), and the default controller prefers side grasps there. Odd positions are drawn from that box ('weak'), even ones elsewhere ('away'); every away target is >= 0.15 m from the last four away targets, weak ones >= 0.04 m from the last three weak ones, consecutive positions >= 0.18 m apart."""
    rng = random.Random(seed)
    for _ in range(5000):
        pts = []
        for i in range(n):
            weak = i % 2 == 1
            for _ in range(300):
                if weak:
                    p = (round(rng.uniform(0.42, 0.52), 2), round(rng.uniform(-0.04, 0.08), 2))
                else:
                    p = (round(rng.uniform(0.20, 0.50), 2), round(rng.choice([-1, 1]) * rng.uniform(0.15, 0.38), 2))
                if math.hypot(p[0] - MACHINE[0], p[1] - MACHINE[1]) < MACHINE_CLEAR:
                    continue
                if pts and math.hypot(p[0] - pts[-1][1][0], p[1] - pts[-1][1][1]) < 0.18:
                    continue
                same = [q for z, q in pts if z == ('weak' if weak else 'away')]
                if all(math.hypot(p[0] - q[0], p[1] - q[1]) >= (0.04 if weak else 0.15) for q in (same[-3:] if weak else same[-4:])):
                    pts.append(('weak' if weak else 'away', p))
                    break
            else:
                break
        if len(pts) == n:
            return [{'index': i, 'zone': z, 'x': q[0], 'y': q[1]} for i, (z, q) in enumerate(pts)]
    raise RuntimeError('no valid targeted layout found')


if __name__ == '__main__':
    lay = build_target('cup', 4041)
    json.dump({'label': 'cup', 'seed': 4041, 'positions': lay}, open(f'{OUT}/layout_cup_target.json', 'w'), indent=1)
    print('cup_target', len(lay), 'weak:', sum(q['zone'] == 'weak' for q in lay))
    lay = build_sidezone('cup', 3032)
    json.dump({'label': 'cup', 'seed': 3032, 'positions': lay}, open(f'{OUT}/layout_cup_sidezone.json', 'w'), indent=1)
    print('cup_sidezone', len(lay), [(q['zone'], q['x'], q['y']) for q in lay])
    for label, seed in (('cup', 2026), ('mouse', 2027)):
        lay = build(label, seed)
        json.dump({'label': label, 'seed': seed, 'positions': lay}, open(f'{OUT}/layout_{label}.json', 'w'), indent=1)
        print(label, len(lay), [(q['zone'], q['x'], q['y']) for q in lay])
