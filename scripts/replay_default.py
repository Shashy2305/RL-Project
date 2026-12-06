#!/usr/bin/env python3
"""Counterfactual replay of the default controller's logged picks.

Every default-mode pick (a real outcome with the controller's own parameters) is replayed: what would each learned policy,
trained without that scene, have chosen at the same state, and how well does it do there?
The policy's success at a state is estimated from the randomized exploration picks near that state (same object type, Gaussian
kernel on table position, bandwidth BW) with the doubly robust estimator of ope.py; no outcome of the replayed pick is used.
To avoid selecting on outcome noise, default picks are grouped by the model's predicted default success (held-out model),
not by whether the default happened to fail.
Reads analysis/compare/raw.pkl (compare_algorithms.py).
usage: ../.venv/bin/python replay_default.py     -> analysis/replay/{results.csv,report.md}, report/figures/fig17_replay.png
"""
import os
import pickle
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
OUT = f'{ROOT}/analysis/replay'
BW = 0.08
BLUE, ORANGE, AQUA, GREY, INK, MUTED = '#2a78d6', '#eb6834', '#1baf7a', '#9a9a96', '#0b0b0b', '#52514e'
METHODS = ['const_top', 'bc', 'ppo', 'ppo_knn']
NAME = {'const_top': 'fixed top grasp', 'bc': 'BC', 'ppo': 'PPO', 'ppo_knn': 'PPO + data distance'}


def local_dr(S_dv, label_dv, qpi_dv, S_ev, label_ev, w, r, qlog):
    """Per default row: kernel-local doubly robust value of the policy near that state, and the local effective sample size."""
    val, ess = np.zeros(len(S_dv)), np.zeros(len(S_dv))
    for i in range(len(S_dv)):
        k = np.exp(-((S_ev[:, 1] - S_dv[i, 1]) ** 2 + (S_ev[:, 2] - S_dv[i, 2]) ** 2) / (2 * BW ** 2)) * (label_ev == label_dv[i])
        ks = k.sum()
        if ks < 1e-9:
            val[i], ess[i] = qpi_dv[i], 0.0
            continue
        val[i] = qpi_dv[i] + (k * w * (r - qlog)).sum() / ks
        kw = k * w
        ess[i] = kw.sum() ** 2 / max((kw ** 2).sum(), 1e-12)
    return val, ess


def day_lookup():
    d = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    d = d[(d['mode'] == 'default') & d.method.isin(['top', 'side'])]
    return {(round(r.x, 5), round(r.y, 5), r.label): r.iso[:10] for r in d.itertuples()}


def main():
    os.makedirs(OUT, exist_ok=True)
    days = day_lookup()
    raw = [x for x in pickle.load(open(f'{ROOT}/analysis/compare/raw.pkl', 'rb')) if x['range'] == 'narrow']
    df = pd.DataFrame(raw)
    rows = []
    for (seed, method), g in df.groupby(['seed', 'method']):
        if method not in METHODS:
            continue
        cat = lambda k: np.concatenate(g[k].values)           # noqa: E731
        S_dv, r_dv, qdef = np.vstack(g._dv_S.values), cat('_dv_r'), cat('_dv_qdef')
        qpi_dv, lab_dv, dm = cat('_dv_qpi'), cat('_dv_label'), cat('_dv_method')
        S_ev, lab_ev, w, r, qlog = np.vstack(g._S.values), cat('_label'), cat('_w'), cat('_r'), cat('_qlog')
        day = np.array([days.get((round(s_[1], 5), round(s_[2], 5), l), '') for s_, l in zip(S_dv, lab_dv)])
        val, ess = local_dr(S_dv, lab_dv, qpi_dv, S_ev, lab_ev, w, r, qlog)
        terc = pd.qcut(qdef, 3, labels=['weakest third', 'middle third', 'strongest third'])
        same = np.isin(day, ['2026-11-15', '2026-11-16'])
        groups = {'default, same days as the exploration data (15-16 Nov)': same, 'default, later days (17-20 Nov; hardware faults)': ~same,
                  'all default picks (time-confounded)': np.ones(len(r_dv), bool), 'default cup side grasps': (lab_dv == 'cup') & (dm == 'side'),
                  'default cup top grasps': (lab_dv == 'cup') & (dm == 'top'), 'default mouse picks': lab_dv == 'mouse'}
        groups['same-days cup side grasps'] = same & (lab_dv == 'cup') & (dm == 'side')
        groups['same-days top grasps'] = same & (dm == 'top')
        for gname, m in groups.items():
            rows.append({'seed': seed, 'method': method, 'group': gname, 'n': int(m.sum()), 'default_measured': r_dv[m].mean(),
                         'default_predicted': qdef[m].mean(), 'policy_dm': qpi_dv[m].mean(), 'policy_ope': val[m].mean(), 'ess': ess[m].mean()})
    res = pd.DataFrame(rows)
    res['gain_ope'] = res.policy_ope - res.default_measured
    res.to_csv(f'{OUT}/results.csv', index=False)
    agg = res.groupby(['group', 'method'])[['n', 'default_measured', 'default_predicted', 'policy_dm', 'policy_ope', 'gain_ope', 'ess']].mean().round(3)
    open(f'{OUT}/report.md', 'w').write('# Replay of logged default picks (narrow range, 10 seeds)\n\n' + agg.to_markdown() + '\n')
    print(agg.to_string())

    # figure: default measured vs policy off-policy value, by predicted-strength third and for cup side grasps
    order = ['default, same days as the exploration data (15-16 Nov)', 'same-days top grasps', 'same-days cup side grasps', 'default, later days (17-20 Nov; hardware faults)']
    lab = ['same days as\nexploration data', 'same days,\ndefault top grasps', 'same days,\ndefault cup side grasps', 'later days\n(hardware faults)']
    plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': MUTED, 'axes.grid': True,
                         'grid.color': '#e6e6e3', 'grid.linewidth': 0.6, 'axes.axisbelow': True, 'savefig.dpi': 300, 'font.family': 'DejaVu Sans'})
    fig, ax = plt.subplots(figsize=(7.16, 2.9))
    x = np.arange(len(order))
    ax.bar(x - 0.3, [res[(res.group == g) & (res.method == 'ppo')].default_measured.mean() for g in order], width=0.14, color=GREY, label='default controller (measured)')
    for off, m, c in ((-0.15, 'const_top', ORANGE), (0.0, 'bc', '#c9a227'), (0.15, 'ppo', BLUE), (0.3, 'ppo_knn', AQUA)):
        vals = [res[(res.group == g) & (res.method == m)].policy_ope for g in order]
        ax.bar(x + off, [v.mean() for v in vals], width=0.14, color=c, label=f'{NAME[m]} (estimated from logs)')
        ax.errorbar(x + off, [v.mean() for v in vals], yerr=[1.96 * v.std(ddof=1) / np.sqrt(len(v)) for v in vals], fmt='none', ecolor=INK, lw=0.8, capsize=1.5)
    ax.set_xticks(x)
    ax.set_xticklabels([f'{l}\nn={int(res[(res.group == g) & (res.method == "ppo")].n.mean())}' for l, g in zip(lab, order)], fontsize=7)
    ax.set_ylim(0.4, 1.05)
    ax.set_ylabel('success rate')
    ax.legend(fontsize=6.3, frameon=False, ncol=3, loc='upper center', bbox_to_anchor=(0.5, -0.25))
    ax.set_title('Replay of the default controller\'s logged picks: measured vs estimated for each policy', fontsize=7.6)
    fig.tight_layout()
    fig.savefig(f'{ROOT}/report/figures/fig17_replay.png')
    print('wrote fig17_replay')


if __name__ == '__main__':
    main()
