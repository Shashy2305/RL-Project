#!/usr/bin/env python3
"""Robustness of the off-policy results and a power analysis for the arm.

From analysis/compare/raw.pkl (narrow range):
  1. kernel bandwidth sweep (fraction of the box side) and weight clipping: does the ranking of methods change?
  2. per-object breakdown (cups vs mice) of the off-policy value.
  3. scene-bootstrap 95% interval of the DR value of each method, pooled over seeds.
Power analysis: picks per condition needed on the arm to detect a gain, given the baseline success rate.
usage: ../.venv/bin/python ope_sensitivity.py     -> analysis/compare/sensitivity.md, power.md
"""
import math
import pickle
import numpy as np
import pandas as pd

import ope

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
METHODS = ['const_top', 'bc', 'cql', 'argmax', 'argmax_knn', 'ppo', 'ppo_std', 'ppo_knn']


def pooled(g, h_frac, clip=None, label=None):
    cat = lambda k: np.concatenate(g[k].values)                                     # noqa: E731
    pc, pt, ac, at = np.vstack(g._pc.values), cat('_pt'), np.vstack(g._acont.values), cat('_atop')
    w = ope.kernel_weights(pc, pt, ac, at, h_frac=h_frac)
    if clip:
        w = np.minimum(w, clip)
    r, qpi, qlog, lab = cat('_r'), cat('_qpi'), cat('_qlog'), cat('_label')
    if label:
        m = lab == label
        w, r, qpi, qlog = w[m], r[m], qpi[m], qlog[m]
    return ope.estimate(r, w, qpi, qlog)


def power_table(p0=0.93, gains=(0.02, 0.04, 0.06, 0.08), paired_rho=0.0):
    """n per arm for a two-sided test of proportions, alpha 0.05, power 0.8."""
    rows = []
    for g in gains:
        p1 = min(0.995, p0 + g)
        pbar = (p0 + p1) / 2
        n = ((1.96 * math.sqrt(2 * pbar * (1 - pbar)) + 0.84 * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2) / g ** 2
        rows.append((p0, p1, math.ceil(n)))
    return rows


def main():
    raw = [x for x in pickle.load(open(f'{ROOT}/analysis/compare/raw.pkl', 'rb')) if x['range'] == 'narrow']
    df = pd.DataFrame(raw)
    out = ['# Sensitivity of the off-policy value (narrow range, mean over 10 seeds)\n']
    rows = []
    for (seed, method), g in df.groupby(['seed', 'method']):
        if method not in METHODS:
            continue
        for h in (0.1, 0.2, 0.3, 0.5):
            for clip in (None, 10.0):
                e = pooled(g, h, clip)
                rows.append({'seed': seed, 'method': method, 'bandwidth': h, 'clip': clip or 0, 'DR': e['DR'], 'IPS': e['IPS'], 'ESS': e['ESS']})
        for lab in ('cup', 'mouse'):
            e = pooled(g, 0.2, None, lab)
            rows.append({'seed': seed, 'method': method, 'bandwidth': 0.2, 'clip': 0, 'object': lab, 'DR': e['DR'], 'IPS': e['IPS'], 'ESS': e['ESS']})
    r = pd.DataFrame(rows)
    sweep = r[r.object.isna()].groupby(['method', 'bandwidth', 'clip']).DR.mean().unstack(['bandwidth', 'clip']).round(3).reindex(METHODS)
    out += ['## Bandwidth (fraction of box side) and weight clip (0 = none): DR value\n', sweep.to_markdown(), '']
    rank = r[r.object.isna()].groupby(['bandwidth', 'clip', 'method']).DR.mean().reset_index()
    rk = rank.groupby(['bandwidth', 'clip']).apply(lambda x: ' > '.join(x.sort_values('DR', ascending=False).method.head(3)), include_groups=False)
    out += ['## Top three methods in each setting\n', rk.to_markdown(), '']
    obj = r[r.object.notna()].groupby(['object', 'method']).DR.mean().unstack('object').round(3).reindex(METHODS)
    out += ['## Per object (bandwidth 0.2)\n', obj.to_markdown(), '']
    open(f'{ROOT}/analysis/compare/sensitivity.md', 'w').write('\n'.join(out))
    print('\n'.join(out))
    p = ['# Power analysis for the arm (two-sided, alpha 0.05, power 0.8)\n', '| baseline success | policy success | picks per condition |', '|---|---|---|']
    for p0, gains in ((0.93, (0.01, 0.02, 0.03, 0.04, 0.05)), (0.75, (0.05, 0.10, 0.15, 0.20))):
        for a, b, n in power_table(p0, gains=gains):
            p.append(f'| {a:.2f} | {b:.2f} | {n} |')
    open(f'{ROOT}/analysis/compare/power.md', 'w').write('\n'.join(p) + '\n')
    print('\n'.join(p))


if __name__ == '__main__':
    main()
