#!/usr/bin/env python3
"""Build the modelling dataset (one row per live pick attempt) from the raw outcome logs.

Reads ~/.ros/outcomes/*.jsonl read-only (single-copy raw data), writes analysis/dataset/picks_v1.csv
and analysis/dataset/summary.md. Cups and mice only, modes 'default' and 'exploration'.

Columns
  state (known before the pick starts): label, x, y, obj_z, scene_conf, n_other, nearest_other_m,
      nearest_other_label, machine_m, unknown_near
  action (what the controller did): method (top/side), g_off (grasp_z_offset), h_above (hover_above_m)
      -- the two controller parameters themselves (default mode: 0.0 and 0.12); grasp_z/hover_z are kept
      as logged outcomes of those parameters plus the object height
  outcome: ok, label_clean (ok AND finger reading inside the object's body-hold band),
      failure_category (+ 'method-infeasible' for 'no way to grasp ... side grasp only' refusals)
  bookkeeping: mode, ts, iso, orig_scene_id, scene_id (regrouped: 5 consecutive picks of one object
      type in time order), pool (every 5th regrouped scene is test_pool, an even ~20% split)
"""
import csv
import glob
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, '/mnt/ros_workspace/Shashproject/src/thesis_robot')
from thesis_robot.outcome_log import categorize_failure  # noqa: E402

OUT = '/mnt/ros_workspace/reward_model_rlproject/analysis/dataset'
BAND = {'cup': (0.15, 0.46), 'mouse': (0.40, 0.55)}
SCENE_SIZE = 5
TEST_FRACTION = 5  # 1 in 5 scenes -> test, every 5th scene per object type and mode, so the split is an even ~20% (a crc32 hash of 5-pick scenes gave 11-30%)


def load():
    rows = []
    for f in sorted(glob.glob(os.path.expanduser('~/.ros/outcomes/outcomes-*.jsonl'))):
        for line in open(f):
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows


def method_of(r):
    m = (r.get('explore') or {}).get('method') or r.get('method')
    if m:
        return m
    for e in r.get('events') or []:
        if e.get('what') == 'grasp_methods' and e.get('ranked'):
            return e['ranked'][0].get('method')
    return ''


def finger_last(r):
    g = [x.get('finger') for x in (r.get('grip') or []) if x.get('finger') is not None]
    return g[-1] if g else None


def main():
    picks = [r for r in load()
             if r.get('kind') == 'pick' and r.get('live') and r.get('label') in BAND
             and r.get('mode') in ('default', 'exploration') and r.get('xy')]
    picks.sort(key=lambda r: float(r['ts']))
    counters = defaultdict(int)
    out = []
    for r in picks:
        lab, mode = r['label'], r['mode']
        k = (lab, mode)
        scene_idx = counters[k] // SCENE_SIZE
        scene = f'{lab}_{mode}_{scene_idx:04d}'
        counters[k] += 1
        others = [n for n in (r.get('neighbours') or []) if n['label'] != 'coffee machine']
        machine = [n['dist_m'] for n in (r.get('neighbours') or []) if n['label'] == 'coffee machine']
        near = min(others, key=lambda n: n['dist_m']) if others else None
        ok = bool(r.get('ok'))
        fl = finger_last(r)
        lo, hi = BAND[lab]
        label_clean = ok and (fl is None or lo <= fl <= hi)
        cat, reason = '', r.get('reason') or ''
        if not ok:
            if 'no way to grasp' in reason and 'side grasp only' in reason:
                cat = 'method-infeasible'
            else:
                cat = (categorize_failure('pick', r.get('failed_step'), reason) or ('', ''))[0] or 'unclassified'
        out.append({
            'ts': r['ts'], 'iso': r['iso'], 'mode': mode, 'label': lab,
            'x': r['xy'][0], 'y': r['xy'][1], 'obj_z': r.get('z'), 'scene_conf': r.get('scene_conf'),
            'n_other': len(others), 'nearest_other_m': near['dist_m'] if near else '',
            'nearest_other_label': near['label'] if near else '',
            'machine_m': min(machine) if machine else '', 'unknown_near': len(r.get('unknown_near') or []),
            'method': method_of(r), 'grasp_z': r.get('grasp_z'), 'hover_z': r.get('hover_z'),
            'g_off': (r.get('explore') or {}).get('grasp_z_offset', 0.0),
            'h_above': (r.get('explore') or {}).get('hover_above_m', 0.12),
            'ok': int(ok), 'label_clean': int(label_clean), 'finger_last': fl if fl is not None else '',
            'failure_category': cat, 'reason': reason[:90],
            'orig_scene_id': r.get('scene_id') or '', 'scene_id': scene,
            'pool': 'test_pool' if scene_idx % TEST_FRACTION == 0 else 'train_pool',
        })
    os.makedirs(OUT, exist_ok=True)
    with open(f'{OUT}/picks_v1.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    lines = [f'# Dataset picks_v1 ({len(out)} live picks)\n']
    for lab in BAND:
        for mode in ('default', 'exploration'):
            s = [o for o in out if o['label'] == lab and o['mode'] == mode]
            if not s:
                continue
            lines.append(f'- {lab} / {mode}: {len(s)} picks, ok {sum(o["ok"] for o in s)}, '
                         f'label_clean {sum(o["label_clean"] for o in s)}, '
                         f'pools {dict(Counter(o["pool"] for o in s))}, '
                         f'methods {dict(Counter(o["method"] or "?" for o in s))}')
    lines.append('\nFailure categories: ' + str(dict(Counter(o['failure_category'] or '(ok)' for o in out))))
    lines.append('Relabelled (ok but finger outside band): '
                 f'{sum(1 for o in out if o["ok"] and not o["label_clean"])}')
    open(f'{OUT}/summary.md', 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
