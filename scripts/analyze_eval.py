#!/usr/bin/env python3
"""Analyse the real-arm evaluation: success per condition (Wilson 95% CI), paired comparison against the default
controller, and predicted vs measured success per condition. Reads analysis/eval/progress_*.jsonl (written by
policy_eval_runner.py) and the raw outcome log (read-only). Writes analysis/eval/report.md.

Scored outcome = the FIRST pick attempt of each scored cycle (label_clean: ok AND finger reading inside the object's
grip band), so retries do not inflate a policy. Predicted success = the full train-pool ensemble (models/ensemble.pt)
evaluated on the state and action that pick actually used (policy choice, or the default controller's method with
offsets 0 / 0.12).
usage: ../.venv/bin/python analyze_eval.py [--outcomes-dir DIR] [--eval-dir DIR]
"""
import argparse
import glob
import json
import math
import os
from collections import defaultdict

import numpy as np
import torch

import train_ensemble as te

ROOT = te.ROOT
BAND = {'cup': (0.15, 0.46), 'mouse': (0.40, 0.55)}
CONDS = ['default', 'bc', 'ppo_lam0', 'ppo_lam3', 'wide_ppo_lam0', 'wide_ppo_lam3', 'wide_ppo_knn', 'side_only']


def wilson(k, n, z=1.96):
    if n == 0:
        return (float('nan'),) * 2
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def load_picks(outdir):
    rows = []
    for f in sorted(glob.glob(os.path.join(outdir, 'outcomes-*.jsonl'))):
        for line in open(f):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get('kind') == 'pick' and r.get('live'):
                rows.append(r)
    return sorted(rows, key=lambda r: float(r['ts']))


def features(r):
    pol = r.get('policy') or {}
    nb = r.get('neighbours') or []
    others = [n['dist_m'] for n in nb if n['label'] != 'coffee machine']
    mach = [n['dist_m'] for n in nb if n['label'] == 'coffee machine']
    method = pol.get('method') or r.get('method') or (r.get('explore') or {}).get('method') or 'top'
    return [1.0 if r['label'] == 'mouse' else 0.0, r['xy'][0], r['xy'][1], r.get('z') or 0.0, float(len(others)),
            min(min(others), 1.0) if others else 1.0, min(min(mach), 1.0) if mach else 1.0,
            1.0 if method == 'top' else 0.0, pol.get('grasp_z_offset', 0.0), pol.get('hover_above_m', 0.12)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--outcomes-dir', default=os.path.expanduser('~/.ros/outcomes'))
    ap.add_argument('--eval-dir', default=f'{ROOT}/analysis/eval')
    ap.add_argument('--round', type=int, default=None, help='only this round (e.g. 3 = the side-zone layout); default all')
    ap.add_argument('--out', default='report.md')
    a = ap.parse_args()
    picks = load_picks(a.outcomes_dir)
    ck = torch.load(f'{ROOT}/models/ensemble.pt', weights_only=False)
    nets = []
    for sd in ck['nets']:
        n = te.make_net(len(ck['feats']))
        n.load_state_dict(sd)
        nets.append(n)
    cycles = []
    for f in sorted(glob.glob(f'{a.eval_dir}/progress_*.jsonl')):
        cycles += [json.loads(l) for l in open(f) if l.strip()]
    if a.round is not None:
        cycles = [c for c in cycles if c['round'] == a.round]
    cycles.sort(key=lambda c: c['ts'])
    if not cycles:
        print('no evaluation progress files yet')
        return
    by_scene = defaultdict(list)
    for c in cycles:
        by_scene[c['scene_id']].append(c)
    res = []   # one row per scored cycle
    for scene, cs in by_scene.items():
        for i, c in enumerate(cs):
            if not c['scored']:
                continue
            end = cs[i + 1]['ts'] if i + 1 < len(cs) else c['ts'] + 400
            window = [p for p in picks if c['ts'] - 0.5 <= float(p['ts']) < end and p.get('label') == c['label']]
            if not window:
                continue
            p = window[0]
            fl = [g['finger'] for g in (p.get('grip') or []) if g.get('finger') is not None]
            lo, hi = BAND[c['label']]
            clean = bool(p.get('ok')) and (not fl or lo <= fl[-1] <= hi)
            x = np.array([features(p)], float)
            Xt = torch.tensor((x - ck['mu']) / ck['sd'], dtype=torch.float32)
            with torch.no_grad():
                pred = float(np.mean([torch.sigmoid(n(Xt)).item() for n in nets]))
            res.append({'condition': c['condition'], 'label': c['label'], 'round': c['round'], 'idx': c['cycle'],
                        'zone': (c.get('pick_zone') or (cs[i - 1]['zone'] if i > 0 else c['zone'])), 'ok': clean, 'pred': pred, 'seconds': p.get('seconds'), 'method': (p.get('policy') or {}).get('method') or p.get('method') or '',
                        'category': p.get('failure_category') or ('' if clean else 'fail')})
    out = ['# Real-arm evaluation', '', f'{len(res)} scored first-attempt picks from {len(by_scene)} runs', '']
    for label in ('cup', 'mouse', 'all'):
        sub = [r for r in res if label == 'all' or r['label'] == label]
        if not sub:
            continue
        out += [f'## {label}', '', '| condition | n | success | 95% CI | predicted | measured - predicted | mean s/pick |', '|---|---|---|---|---|---|---|']
        for c in CONDS:
            s = [r for r in sub if r['condition'] == c]
            if not s:
                continue
            k = sum(r['ok'] for r in s)
            lo, hi = wilson(k, len(s))
            secs = [float(r['seconds']) for r in s if r['seconds']]
            out.append(f'| {c} | {len(s)} | {k / len(s):.2f} | {lo:.2f}-{hi:.2f} | {np.mean([r["pred"] for r in s]):.2f} | '
                       f'{k / len(s) - np.mean([r["pred"] for r in s]):+.2f} | {np.mean(secs) if secs else float("nan"):.0f} |')
        out.append('')
        out += ['Paired against default (same label, round and position index; b = only the policy succeeded, c = only default):', '']
        d = {(r['label'], r['round'], r['idx']): r['ok'] for r in sub if r['condition'] == 'default'}
        for c in CONDS[1:]:
            b = cc = both = 0
            for r in sub:
                if r['condition'] != c or (r['label'], r['round'], r['idx']) not in d:
                    continue
                o = d[(r['label'], r['round'], r['idx'])]
                b += int(r['ok'] and not o)
                cc += int(o and not r['ok'])
                both += int(r['ok'] and o)
            if b + cc + both:
                out.append(f'- {c}: both ok {both}, b {b}, c {cc}' + (f', exact sign-test p = {sign_p(b, cc):.2f}' if b + cc else ''))
        out.append('')
    # per-zone paired comparison with the default (weak = picks from the targeted region)
    for zn in sorted({r['zone'] for r in res}):
        zs = [r for r in res if r['zone'] == zn]
        dz = {(r['label'], r['round'], r['idx']): r for r in zs if r['condition'] == 'default'}
        lines = []
        for c in CONDS[1:]:
            both = b = cc = 0
            for r in zs:
                if r['condition'] != c or (r['label'], r['round'], r['idx']) not in dz:
                    continue
                o = dz[(r['label'], r['round'], r['idx'])]['ok']
                b += int(r['ok'] and not o)
                cc += int(o and not r['ok'])
                both += int(r['ok'] and o)
            if both + b + cc:
                lines.append(f'- {c}: both ok {both}, only {c} {b}, only default {cc}' + (f', sign-test p = {sign_p(b, cc):.2f}' if b + cc else ''))
        if lines:
            out += [f'## Paired against default, picks from zone "{zn}"', ''] + lines + ['']
    zones = defaultdict(lambda: defaultdict(list))
    for r in res:
        zones[r['zone']][r['condition']].append(r['ok'])
    out += ['## By zone (success / n)', '', '| zone | ' + ' | '.join(CONDS) + ' |', '|---|' + '---|' * len(CONDS)]
    for z, cd in zones.items():
        out.append(f'| {z} | ' + ' | '.join(f'{sum(cd[c])}/{len(cd[c])}' if cd.get(c) else '-' for c in CONDS) + ' |')
    import csv as _csv
    with open(f'{a.eval_dir}/' + a.out.replace('.md', '_picks.csv'), 'w', newline='') as _f:
        _w = _csv.DictWriter(_f, fieldnames=list(res[0].keys()))
        _w.writeheader()
        _w.writerows(res)
    open(f'{a.eval_dir}/{a.out}', 'w').write('\n'.join(out) + '\n')
    print('\n'.join(out))


def sign_p(b, c):
    n = b + c
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


if __name__ == '__main__':
    main()
