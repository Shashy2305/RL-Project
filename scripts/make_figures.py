#!/usr/bin/env python3
"""Report/presentation figures -> report/figures/*.png (IEEE-friendly widths, 300 dpi, light surface).
Palette: validated categorical slots 1-3 (blue, orange, aqua) + neutral grey; value labels on every chart because aqua is < 3:1 on white.
usage: ../.venv/bin/python make_figures.py"""
import math
import numpy as np
import pandas as pd
import torch
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

import train_ensemble as te

ROOT = '/mnt/ros_workspace/reward_model_rlproject'
OUT = f'{ROOT}/report/figures'
BLUE, ORANGE, AQUA, GREY, INK, MUTED = '#2a78d6', '#eb6834', '#1baf7a', '#9a9a96', '#0b0b0b', '#52514e'
plt.rcParams.update({'font.size': 8, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': MUTED, 'axes.labelcolor': INK,
                     'text.color': INK, 'xtick.color': MUTED, 'ytick.color': MUTED, 'axes.grid': True, 'grid.color': '#e6e6e3',
                     'grid.linewidth': 0.6, 'axes.axisbelow': True, 'figure.dpi': 120, 'savefig.dpi': 300, 'font.family': 'DejaVu Sans'})
W1, W2 = 3.5, 7.16   # IEEE column / page width in inches


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def save(fig, name):
    fig.tight_layout()
    fig.savefig(f'{OUT}/{name}.png')
    plt.close(fig)
    print('wrote', name)


# ---- F1 method pipeline -------------------------------------------------------------------------
def fig_pipeline():
    fig, ax = plt.subplots(figsize=(W2, 2.5))
    ax.axis('off')
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 36)
    def box(x, y, w, h, text, colour, tc=INK, fs=7.2):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.4,rounding_size=1.2', fc='white', ec=colour, lw=1.4))
        ax.text(x + w / 2, y + h / 2, text, ha='center', va='center', fontsize=fs, color=tc)
    def arrow(x1, y1, x2, y2, c=MUTED, style='-|>'):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=9, color=c, lw=1.1))
    box(1, 22, 17, 10, 'Real arm logs\n~990 live picks\n(default +\nrandomized)', GREY)
    box(24, 22, 17, 10, 'Pre-pick state\nposition, neighbours\n+ action (method,\ngrasp / hover)', BLUE)
    box(47, 22, 18, 10, 'Reward model\nensemble of success\npredictors', ORANGE)
    box(71, 22, 18, 10, 'Behavior cloning\nthen PPO fine-tuning\nin the learned model', BLUE)
    box(71, 4, 18, 10, 'Penalty on model\nuncertainty:\ndisagreement or\ndata distance', ORANGE)
    box(47, 4, 18, 10, 'Real-arm test\nheuristic, BC, PPO,\nPPO + penalty', AQUA)
    box(24, 4, 17, 10, 'Compare predicted\nvs measured success', GREY)
    arrow(18, 27, 24, 27); arrow(41, 27, 47, 27); arrow(65, 27, 71, 27)
    arrow(80, 14, 80, 22, ORANGE)
    arrow(71, 9, 65, 9); arrow(47, 9, 41, 9)
    ax.text(50, 34.2, 'One-step grasp selection: does a gain predicted by the learned model transfer to the real robot?', ha='center', fontsize=8, color=INK, weight='bold')
    save(fig, 'fig1_pipeline')


# ---- F2 data overview ---------------------------------------------------------------------------
def fig_data():
    d = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9), gridspec_kw={'width_ratios': [1.15, 1]})
    ax = axes[0]
    ok, bad = d[d.label_clean == 1], d[d.label_clean == 0]
    ax.scatter(bad.y, bad.x, s=9, c=ORANGE, marker='x', linewidths=0.8, label=f'failure (n={len(bad)})', zorder=3)
    ax.scatter(ok.y, ok.x, s=7, c=BLUE, alpha=0.45, linewidths=0, label=f'success (n={len(ok)})', zorder=2)
    ax.set_xlabel('y (m, robot frame)')
    ax.set_ylabel('x (m, away from robot)')
    ax.set_title('(a) Where the 750 live picks happened', fontsize=8)
    ax.invert_xaxis()
    ax.legend(fontsize=7, frameon=True, facecolor='white', edgecolor='none', framealpha=0.95, loc='lower left')
    ax = axes[1]
    d['method'] = d['method'].fillna('?')
    rows = [('cup', 'top'), ('cup', 'side'), ('mouse', 'top'), ('mouse', 'side')]
    vals = []
    for lab, m in rows:
        s = d[(d.label == lab) & (d.method == m)]
        vals.append((len(s), s.label_clean.mean() if len(s) else float('nan')))
    names = [f'{l}\n{m}' for l, m in rows]
    cols = [BLUE, ORANGE, BLUE, ORANGE]
    bars = ax.bar(range(4), [v[1] for v in vals], color=cols, width=0.62)
    for i, (n, p) in enumerate(vals):
        ax.text(i, p + 0.02, f'{p:.0%}\nn={n}', ha='center', va='bottom', fontsize=7, color=INK)
    ax.set_xticks(range(4))
    ax.set_xticklabels(names, fontsize=7)
    ax.set_ylim(0, 1.2)
    ax.set_ylabel('pick success (grip-verified)')
    ax.set_title('(b) Success by object and grasp method\n(blue = top grasp, orange = side grasp)', fontsize=8)
    save(fig, 'fig2_data_overview')


# ---- F3 calibration + failure taxonomy ----------------------------------------------------------
def fig_model():
    ck = torch.load(f'{ROOT}/models/ensemble.pt', weights_only=False)
    nets = []
    for sd in ck['nets']:
        n = te.make_net(len(ck['feats']))
        n.load_state_dict(sd)
        nets.append(n)
    d = te.load()
    te_ = d[d.pool == 'test_pool']
    X = te_[te.FEATS].values.astype(float)
    y = te_.label_clean.values.astype(float)
    Xt = torch.tensor((X - ck['mu']) / ck['sd'], dtype=torch.float32)
    with torch.no_grad():
        p = torch.stack([torch.sigmoid(n(Xt)).squeeze(1) for n in nets]).numpy().mean(0)
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9))
    ax = axes[0]
    edges = [0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0001]
    xs, ys, ns = [], [], []
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi)
        if m.sum():
            xs.append(p[m].mean()); ys.append(y[m].mean()); ns.append(int(m.sum()))
    ax.plot([0, 1], [0, 1], color=GREY, lw=1, ls='--', label='perfect calibration')
    ax.plot(xs, ys, color=BLUE, marker='o', ms=5, lw=1.4, label='ensemble (held-out scenes)')
    for x_, y_, n_ in zip(xs, ys, ns):
        ax.text(x_ + 0.02, y_ - 0.06, f'n={n_}', fontsize=6.5, color=MUTED)
    ax.set_xlabel('predicted success probability')
    ax.set_ylabel('observed success rate')
    ax.set_title('(a) Reward-model calibration (test pool, n=%d)' % len(y), fontsize=8)
    ax.legend(fontsize=7, frameon=True, facecolor='white', edgecolor='none', framealpha=0.95, loc='lower right')
    ax.set_xlim(0, 1.02); ax.set_ylim(0, 1.05)
    ax = axes[1]
    pk = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    fc = pk[pk.label_clean == 0].failure_category.fillna('unclassified').value_counts()
    fc = fc.sort_values()
    labels = {'method-infeasible': 'method infeasible\n(side grasp refused)', 'planning-or-kinematics': 'planning / kinematics', 'parameter-related': 'parameter-related',
              'unclassified': 'unclassified', 'perception-related': 'perception'}
    ax.barh([labels.get(i, i) for i in fc.index], fc.values, color=[ORANGE if i == 'method-infeasible' else GREY for i in fc.index], height=0.6)
    for i, v in enumerate(fc.values):
        ax.text(v + 2, i, str(v), va='center', fontsize=7)
    ax.set_xlabel('failed picks (n=%d)' % fc.sum())
    ax.set_title('(b) Why picks failed', fontsize=8)
    ax.grid(axis='y', visible=False)
    save(fig, 'fig3_model_and_failures')


# ---- F5/F6 real-arm results ---------------------------------------------------------------------
ORDER = ['default', 'bc', 'ppo_lam0', 'ppo_lam3', 'wide_ppo_lam0', 'wide_ppo_lam3', 'wide_ppo_knn']
NAMES = {'default': 'default\nheuristic', 'bc': 'BC', 'ppo_lam0': 'PPO', 'ppo_lam3': 'PPO +\ndisagreement', 'wide_ppo_lam0': 'wide PPO',
         'wide_ppo_lam3': 'wide PPO +\ndisagreement', 'wide_ppo_knn': 'wide PPO +\ndata distance'}


def fig_real():
    r = pd.read_csv(f'{ROOT}/analysis/eval/report_round1_picks.csv')
    LONG = {'default': 'default heuristic', 'bc': 'BC', 'ppo_lam0': 'PPO', 'ppo_lam3': 'PPO + disagreement penalty',
            'wide_ppo_lam0': 'wide-range PPO', 'wide_ppo_lam3': 'wide PPO + disagreement penalty', 'wide_ppo_knn': 'wide PPO + data-distance penalty'}
    ys = np.arange(len(ORDER))[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9), sharey=True)
    for ax, lab, title, col in zip(axes, ('cup', 'mouse'), ('Cups', 'Mice'), (BLUE, AQUA)):
        for y, c in zip(ys, ORDER):
            s_ = r[(r.label == lab) & (r.condition == c)]
            k, n = int(s_.ok.sum()), len(s_)
            lo, hi = wilson(k, n)
            ax.plot([lo, hi], [y, y], color=GREY, lw=2.4, solid_capstyle='round', zorder=2)
            ax.scatter([k / n], [y], s=34, color=col, edgecolor='white', linewidth=1.0, zorder=3)
            ax.text(1.065, y, f'{k}/{n}', va='center', fontsize=7)
        ax.set_yticks(ys)
        ax.set_yticklabels([LONG[c] for c in ORDER], fontsize=7)
        ax.set_xlim(0.5, 1.15)
        ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        ax.set_xlabel('first-attempt pick success')
        ax.set_title(f'{title} (12 paired picks per condition)', fontsize=8)
        ax.grid(axis='y', visible=False)
    fig.text(0.5, 0.005, 'dot = observed rate, bar = 95% Wilson interval; identical positions for every condition', ha='center', fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(f'{OUT}/fig5_real_arm_success.png')
    plt.close(fig)
    print('wrote fig5_real_arm_success')
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9), sharey=True, sharex=True)
    for ax, lab, title, col in zip(axes, ('cup', 'mouse'), ('Cups', 'Mice'), (BLUE, AQUA)):
        vals = [r[(r.label == lab) & (r.condition == c)].seconds.astype(float).mean() for c in ORDER]
        ax.barh(ys, vals, color=[ORANGE if c == 'default' else col for c in ORDER], height=0.62)
        for y, v in zip(ys, vals):
            ax.text(v + 0.5, y, f'{v:.0f} s', va='center', fontsize=7)
        ax.set_yticks(ys)
        ax.set_yticklabels([LONG[c] for c in ORDER], fontsize=7)
        ax.set_xlim(0, 38)
        ax.set_xlabel('mean seconds per pick')
        ax.set_title(f'{title}: time per pick', fontsize=8)
        ax.grid(axis='y', visible=False)
    fig.text(0.5, 0.005, 'orange = default heuristic. On top-grasp cup picks it spends 7 s more turning the fingers and\n3 s more on the hover than the learned policies (27.6 s vs 17.0 s)', ha='center', fontsize=6.3, color=MUTED)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(f'{OUT}/fig6_time_per_pick.png')
    plt.close(fig)
    print('wrote fig6_time_per_pick')


# ---- F8 pick-and-place cycle time (cups), paired against the default ----------------------------
def fig_cycle():
    import json, os, glob
    from scipy import stats
    rows = []
    for f in sorted(glob.glob(os.path.expanduser('~/.ros/outcomes/outcomes-2026-1*.jsonl'))):
        rows += [json.loads(l) for l in open(f) if l.strip()]
    cmds = sorted([r for r in rows if r.get('kind') == 'command' and r.get('live') and r.get('ok') is not None], key=lambda r: float(r['ts']))

    def cycles(cond):
        out = {}
        for c in map(json.loads, open(f'{ROOT}/analysis/eval/progress_cup_{cond}_r1.jsonl')):
            if c['scored']:
                w = [r for r in cmds if float(r['ts']) >= c['ts'] - 0.5]
                if w:
                    out[c['cycle']] = float(w[0]['seconds'])
        return out
    base = cycles('default')
    rng = np.random.default_rng(0)
    table = [('default', np.mean(list(base.values())), np.nan, np.nan, np.nan, np.nan, 12)]
    for c in ORDER[1:]:
        x = cycles(c)
        idx = sorted(set(base) & set(x))
        d = np.array([base[i] - x[i] for i in idx])
        boot = [rng.choice(d, len(d)).mean() for _ in range(5000)]
        lo, hi = np.percentile(boot, [2.5, 97.5])
        table.append((c, np.mean([x[i] for i in idx]), d.mean(), lo, hi, stats.wilcoxon(d).pvalue, int((d > 0).sum())))
    pd.DataFrame(table, columns=['condition', 'cycle_s', 'saving_s', 'ci_lo', 'ci_hi', 'wilcoxon_p', 'positions_faster']).to_csv(f'{ROOT}/analysis/eval/cycle_time_cups.csv', index=False)
    LONG = {'default': 'default heuristic', 'bc': 'BC', 'ppo_lam0': 'PPO', 'ppo_lam3': 'PPO + disagreement penalty', 'wide_ppo_lam0': 'wide-range PPO',
            'wide_ppo_lam3': 'wide PPO + disagreement penalty', 'wide_ppo_knn': 'wide PPO + data-distance penalty'}
    ys = np.arange(len(ORDER))[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9), sharey=True, gridspec_kw={'width_ratios': [1, 1]})
    ax = axes[0]
    vals = [t[1] for t in table]
    ax.barh(ys, vals, color=[ORANGE if c == 'default' else BLUE for c in ORDER], height=0.62)
    for y, v in zip(ys, vals):
        ax.text(v + 1, y, f'{v:.0f} s', va='center', fontsize=7)
    ax.set_yticks(ys)
    ax.set_yticklabels([LONG[c] for c in ORDER], fontsize=7)
    ax.set_xlim(0, 80)
    ax.set_xlabel('mean seconds per pick-and-place cycle')
    ax.set_title('(a) Cups: full cycle time', fontsize=8)
    ax.grid(axis='y', visible=False)
    ax = axes[1]
    for y, t in zip(ys, table):
        if t[0] == 'default':
            continue
        ax.plot([t[3], t[4]], [y, y], color=GREY, lw=2.4, solid_capstyle='round', zorder=2)
        ax.scatter([t[2]], [y], s=34, color=BLUE, edgecolor='white', linewidth=1.0, zorder=3)
        ax.text(31, y, f'{t[2]:.0f} s ({100 * t[2] / table[0][1]:.0f}%)  {t[6]}/12', va='center', fontsize=6.6)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_xlim(-2, 52)
    ax.set_xlabel('time saved vs default, seconds (95% CI)')
    ax.set_title('(b) Paired saving over 12 positions', fontsize=8)
    ax.grid(axis='y', visible=False)
    fig.text(0.5, 0.005, 'saving = default minus policy at the same position; label = mean saving (% of default) and positions where the policy was faster', ha='center', fontsize=6.3, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(f'{OUT}/fig8_cycle_time_cups.png')
    plt.close(fig)
    print('wrote fig8_cycle_time_cups')


# ---- F9 what the reward model believes across the table -----------------------------------------
def fig_maps():
    import math
    ck = torch.load(f'{ROOT}/models/ensemble.pt', weights_only=False)
    nets = []
    for sd in ck['nets']:
        n = te.make_net(len(ck['feats']))
        n.load_state_dict(sd)
        nets.append(n)
    d = te.load()
    objz = float(d[d.is_mouse == 0].obj_z.median())
    xs, ys = np.linspace(0.18, 0.54, 37), np.linspace(-0.42, 0.42, 43)
    M = (0.485, 0.305)

    def field(top):
        P, S = np.zeros((len(xs), len(ys))), np.zeros((len(xs), len(ys)))
        rows = [[0.0, x, y, objz, 1.0, 0.3, min(math.hypot(x - M[0], y - M[1]), 1.0), 1.0 if top else 0.0, 0.0, 0.12] for x in xs for y in ys]
        Xt = torch.tensor((np.array(rows) - ck['mu']) / ck['sd'], dtype=torch.float32)
        with torch.no_grad():
            p = torch.stack([torch.sigmoid(n(Xt)).squeeze(1) for n in nets]).numpy()
        return p.mean(0).reshape(len(xs), len(ys)), p.std(0).reshape(len(xs), len(ys))
    (Pt, St), (Ps, Ss) = field(True), field(False)
    cups = d[d.is_mouse == 0]
    fig, axes = plt.subplots(2, 2, figsize=(W2, 5.2), sharex=True, sharey=True)
    for ax, Z, title, cmap, vmax in ((axes[0][0], Pt, '(a) Predicted success, top grasp', 'Blues', 1.0), (axes[0][1], Ps, '(b) Predicted success, side grasp', 'Blues', 1.0),
                                     (axes[1][0], St, '(c) Ensemble disagreement, top grasp', 'Oranges', 0.4), (axes[1][1], Ss, '(d) Ensemble disagreement, side grasp', 'Oranges', 0.4)):
        im = ax.pcolormesh(ys, xs, Z, cmap=cmap, vmin=0, vmax=vmax, shading='auto')
        ax.scatter(cups.y, cups.x, s=4, c='#14213D', alpha=0.35, linewidths=0, label='logged cup picks')
        ax.plot([M[1]], [M[0]], marker='s', ms=8, color='#9a9a96', mec='#14213D')
        ax.set_title(title, fontsize=8)
        ax.invert_xaxis()
        ax.grid(False)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02).ax.tick_params(labelsize=6)
    axes[0][0].legend(fontsize=6.5, frameon=True, facecolor='white', framealpha=0.9, loc='lower left')
    for ax in axes[1]:
        ax.set_xlabel('y (m, robot frame)')
    for ax in axes[:, 0]:
        ax.set_ylabel('x (m, away from robot)')
    fig.text(0.5, 0.005, 'grey square = coffee machine; dots = logged cup picks. Where there are no dots, the model has no data and its members disagree.', ha='center', fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(f'{OUT}/fig9_model_maps.png')
    plt.close(fig)
    print('wrote fig9_model_maps')


# ---- F10 where each policy acts, relative to the logged data --------------------------------------
def fig_actions():
    import sys
    sys.path.insert(0, '/mnt/ros_workspace/Shashproject/src/thesis_robot')
    from thesis_robot import policy_runner as pr
    d = te.load()
    test = d[d.pool == 'test_pool']

    def decide_all(fname):
        pol = pr.Policy.load(f'{ROOT}/models/exported/{fname}.json')
        pts = []
        for r in test.itertuples():
            nb = [{'label': 'cup', 'dist_m': float(r.nearest_other_m) + 0.05 * i, 'bearing_deg': 0} for i in range(int(r.n_other))]
            if r.machine_m < 1.0:
                nb.append({'label': 'coffee machine', 'dist_m': float(r.machine_m), 'bearing_deg': 0})
            dec = pol.decide('mouse' if r.is_mouse else 'cup', r.x, r.y, r.obj_z, nb)
            if dec:
                pts.append((dec['grasp_z_offset'], dec['hover_above_m']))
        return pts
    sets = {'BC': ('bc_v2_seed0', GREY), 'PPO (narrow)': ('ppo_lam0_v2_seed0', BLUE), 'wide PPO': ('wide_ppo_lam0_seed0', ORANGE),
            'wide PPO + data distance': ('wide_ppo_knn_seed0', AQUA)}
    logged = d[(d['mode'] == 'exploration')]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 3.9), sharey=True)
    for ax, names, title in ((axes[0], ['BC', 'PPO (narrow)'], '(a) Policies trained on the narrow range'), (axes[1], ['wide PPO', 'wide PPO + data distance'], '(b) Policies trained on the wide range')):
        ax.add_patch(plt.Rectangle((-0.015, 0.08), 0.03, 0.08, fc='#E3EEFB', ec=BLUE, lw=1.0, label='range covered by the logged data'))
        ax.add_patch(plt.Rectangle((-0.03, 0.04), 0.06, 0.16, fc='none', ec=MUTED, lw=1.0, ls='--', label='full checked limits'))
        ax.scatter(logged.g_off, logged.h_above, s=5, c='#9a9a96', alpha=0.35, linewidths=0, label='logged exploration picks', zorder=2)
        for nm in names:
            f, col = sets[nm]
            pts = decide_all(f)
            arr = np.round(np.array(pts), 3)
            u, cnt = np.unique(arr, axis=0, return_counts=True)
            ax.scatter(u[:, 0], u[:, 1], s=14 + 5 * cnt, c=col, alpha=0.85, edgecolor='white', linewidth=0.6, label=nm, zorder=3)
        ax.set_xlabel('grasp-height offset (m)')
        ax.set_title(title, fontsize=8)
        ax.set_xlim(-0.036, 0.036)
        ax.set_ylim(0.03, 0.21)
        ax.legend(fontsize=6.4, frameon=False, loc='upper center', bbox_to_anchor=(0.5, -0.20), ncol=2)
    axes[0].set_ylabel('hover height above the object (m)')
    fig.text(0.5, 0.005, 'each coloured dot = an action chosen for the 153 held-out states (bigger = more states with the same action)', ha='center', fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(f'{OUT}/fig10_policy_actions.png')
    plt.close(fig)
    print('wrote fig10_policy_actions')


# ---- F11 where the time goes in a top-grasp cup pick -----------------------------------------------
def fig_steps():
    import json, os, glob
    import collections
    rows = []
    for f in sorted(glob.glob(os.path.expanduser('~/.ros/outcomes/outcomes-2026-1*.jsonl'))):
        rows += [json.loads(l) for l in open(f) if l.strip()]
    picks = [r for r in rows if r.get('kind') == 'pick' and r.get('live')]
    GROUPS = [('Hover and approach', ('open gripper', 'raise', 'hover'), BLUE), ('Turn the fingers', ('turn the fingers away from any handle',), ORANGE),
              ('Centre, choose, descend', ('centre on the object (wrist camera)', 'choose how to grasp it', 'check the open fingers are clear of its neighbours', 'record the grasp direction', 'descend'), AQUA),
              ('Close, lift, verify', ('close gripper', 'check the grip', 'lift 3 cm', 'check the grip (3 cm up)', 'lift', 'check it is still held'), GREY)]
    CONDS = [('default', 'default heuristic'), ('bc', 'BC'), ('ppo_lam3', 'PPO + disagreement'), ('wide_ppo_knn', 'wide PPO + data distance')]
    data = {}
    for c, _ in CONDS:
        cyc = [x for x in map(json.loads, open(f'{ROOT}/analysis/eval/progress_cup_{c}_r1.jsonl')) if x['scored']]
        acc, n = collections.defaultdict(list), 0
        for i, cy in enumerate(cyc):
            end = cyc[i + 1]['ts'] if i + 1 < len(cyc) else cy['ts'] + 300
            w = [p for p in picks if cy['ts'] - 0.5 <= float(p['ts']) < end and p.get('label') == 'cup']
            if not w or w[0].get('method') != 'top':
                continue
            n += 1
            for k, v in (w[0].get('steps') or {}).items():
                for gi, (_, names, _) in enumerate(GROUPS):
                    if k in names:
                        acc[gi].append((n, v))
                        break
        data[c] = ([sum(v for _, v in acc[gi]) / n for gi in range(len(GROUPS))], n)
    fig, ax = plt.subplots(figsize=(W2, 2.9))
    ys = np.arange(len(CONDS))[::-1]
    for y, (c, lab) in zip(ys, CONDS):
        vals, n = data[c]
        left = 0
        for gi, ((gname, _, col), v) in enumerate(zip(GROUPS, vals)):
            ax.barh(y, v, left=left, color=col, height=0.62, edgecolor='white', linewidth=1.2, label=gname if y == ys[0] else None)
            if v >= 1.8:
                ax.text(left + v / 2, y, f'{v:.1f}', ha='center', va='center', fontsize=7, color='white' if col != GREY else INK)
            left += v
        ax.text(left + 0.5, y, f'{left:.1f} s  (n={n} top-grasp picks)', va='center', fontsize=7)
    ax.set_yticks(ys)
    ax.set_yticklabels([lab for _, lab in CONDS], fontsize=7.5)
    ax.set_xlim(0, 38)
    ax.set_xlabel('mean seconds per pick, by phase (cups, top-grasp picks only)')
    ax.grid(axis='y', visible=False)
    ax.legend(fontsize=6.8, frameon=False, ncol=4, loc='upper center', bbox_to_anchor=(0.5, 1.16))
    fig.tight_layout()
    fig.savefig(f'{OUT}/fig11_step_breakdown.png')
    plt.close(fig)
    print('wrote fig11_step_breakdown')


# ---- F13 the data over time ---------------------------------------------------------------------------
def fig_timeline():
    d = pd.read_csv(f'{ROOT}/analysis/dataset/picks_v1.csv')
    d['day'] = pd.to_datetime(d.iso).dt.strftime('%m-%d')
    g = d.groupby(['day', 'mode']).size().unstack(fill_value=0)
    fig, ax = plt.subplots(figsize=(W2, 2.6))
    x = np.arange(len(g))
    b1 = ax.bar(x, g.get('default', 0), color=GREY, width=0.7, label='default controller')
    b2 = ax.bar(x, g.get('exploration', 0), bottom=g.get('default', 0), color=BLUE, width=0.7, label='randomized-parameter exploration')
    for xi, (a, b) in enumerate(zip(g.get('default', 0), g.get('exploration', 0))):
        ax.text(xi, a + b + 6, str(a + b), ha='center', fontsize=6.8)
    ax.set_xticks(x)
    ax.set_xticklabels(g.index, rotation=0, fontsize=6.5)
    ax.set_xlabel('day (November 2026)')
    ax.set_ylabel('live picks per day')
    ax.set_title(f'The data: {len(d)} live cup and mouse picks (grip-verified outcomes)', fontsize=8)
    ax.legend(fontsize=7, frameon=False, loc='upper right')
    fig.text(0.5, 0.005, 'about 240 older live picks (Oct 8 to Nov 5) exist but lack the decision-time fields and are not used for modelling', ha='center', fontsize=6.3, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(f'{OUT}/fig13_data_timeline.png')
    plt.close(fig)
    print('wrote fig13_data_timeline')


# ---- F14 predicted versus measured success ------------------------------------------------------------
def fig_predreal():
    r = pd.read_csv(f'{ROOT}/analysis/eval/report_round1_picks.csv')
    LONG = {'default': 'default heuristic', 'bc': 'BC', 'ppo_lam0': 'PPO', 'ppo_lam3': 'PPO + disagreement', 'wide_ppo_lam0': 'wide PPO',
            'wide_ppo_lam3': 'wide PPO + disagreement', 'wide_ppo_knn': 'wide PPO + data distance'}
    ys = np.arange(len(ORDER))[::-1]
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.9), sharey=True, sharex=True)
    for ax, lab, title, col in zip(axes, ('cup', 'mouse'), ('Cups', 'Mice'), (BLUE, AQUA)):
        for y, c in zip(ys, ORDER):
            s_ = r[(r.label == lab) & (r.condition == c)]
            pred, meas = s_.pred.mean(), s_.ok.mean()
            ax.plot([pred, meas], [y, y], color=GREY, lw=1.6, zorder=1)
            ax.scatter([pred], [y], s=30, facecolor='white', edgecolor=MUTED, linewidth=1.2, zorder=2)
            ax.scatter([meas], [y], s=34, color=col, edgecolor='white', linewidth=0.8, zorder=3)
            ax.text(1.012, y, f'{pred:.2f} → {meas:.2f}', va='center', fontsize=6.6)
        ax.set_yticks(ys)
        ax.set_yticklabels([LONG[c] for c in ORDER], fontsize=7)
        ax.set_xlim(0.65, 1.12)
        ax.set_xticks([0.7, 0.8, 0.9, 1.0])
        ax.set_xlabel('success rate')
        ax.set_title(f'{title}: model prediction (open) vs measured (filled)', fontsize=7.6)
        ax.grid(axis='y', visible=False)
    save(fig, 'fig14_predicted_vs_measured')


# ---- F15 algorithm comparison with off-policy evaluation ------------------------------------------
def fig_algos():
    d = pd.read_csv(f'{ROOT}/analysis/compare/results.csv')
    NAME = {'const_top': 'fixed top grasp', 'bc': 'BC', 'cql': 'CQL (model-free)', 'argmax': 'argmax (model)', 'argmax_lcb': 'argmax, pessimistic',
            'argmax_knn': 'argmax + data distance', 'ppo': 'PPO', 'ppo_std': 'PPO + disagreement', 'ppo_knn': 'PPO + data distance'}
    COL = {'ppo': BLUE, 'ppo_std': BLUE, 'ppo_knn': BLUE, 'argmax': ORANGE, 'argmax_lcb': ORANGE, 'argmax_knn': ORANGE}
    order = ['const_top', 'bc', 'cql', 'argmax', 'argmax_lcb', 'argmax_knn', 'ppo', 'ppo_std', 'ppo_knn']
    ys = np.arange(len(order))[::-1]
    rng = np.random.default_rng(0)

    def ci(v):
        b = [rng.choice(v, len(v)).mean() for _ in range(2000)]
        return np.percentile(b, [2.5, 97.5])
    fig, axes = plt.subplots(1, 2, figsize=(W2, 3.1), sharey=True)
    for ax, rname, col, xl, title in ((axes[0], 'narrow', 'DR', 'off-policy value, higher is better', '(a) Narrow range: value from logged outcomes'),
                                      (axes[1], 'wide', 'gap', 'exploitation gap, lower is better', '(b) Wide range: how much the model is fooled')):
        g = d[d['range'] == rname]
        for y, m in zip(ys, order):
            v = g[g.method == m][col].values
            if not len(v):
                continue
            c = COL.get(m, GREY)
            lo, hi = ci(v)
            ax.plot([lo, hi], [y, y], color=c, lw=2.2, zorder=2)
            ax.scatter(v, [y] * len(v), s=7, color=c, alpha=0.35, zorder=1)
            ax.scatter([v.mean()], [y], s=34, color=c, edgecolor='white', linewidth=0.8, zorder=3)
            lab = f'{v.mean():.3f}' if rname == 'narrow' else f'{v.mean():.3f}   {100 * g[g.method == m].in_box.mean():.0f}% in data'
            ax.text(1.005 if rname == 'narrow' else 0.2, y, lab, va='center', fontsize=6.4)
        ax.set_yticks(ys)
        ax.set_yticklabels([NAME[m] for m in order], fontsize=7)
        ax.set_xlabel(xl, fontsize=6.8)
        ax.set_title(title, fontsize=7.6)
        ax.grid(axis='y', visible=False)
    axes[0].set_xlim(0.85, 1.06)
    axes[1].set_xlim(-0.07, 0.34)
    axes[0].axvline(d[(d['range'] == 'narrow') & (d.method == 'const_top')].DR.mean(), color=MUTED, lw=0.8, ls='--')
    axes[1].axvline(0, color=MUTED, lw=0.8)
    from matplotlib.lines import Line2D
    fig.legend([Line2D([], [], marker='o', color=BLUE, lw=0), Line2D([], [], marker='o', color=ORANGE, lw=0), Line2D([], [], marker='o', color=GREY, lw=0)],
               ['reinforcement learning (PPO)', 'model-based, no RL', 'other'], loc='lower center', ncol=3, frameon=False, fontsize=6.8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(f'{OUT}/fig15_algorithms.png')
    plt.close(fig)
    print('wrote fig15_algorithms')


# ---- F4 exploitation gap, 30 seeds ------------------------------------------------------------------
def fig_gap():
    from scipy import stats
    d = pd.read_csv(f'{ROOT}/analysis/sweep/results_30seeds.csv')
    n = d.seed.nunique()

    def stat(g):
        v = g.gap.values
        return v.mean(), stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v))
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.7), sharey=True)
    panels = (('std', 'Ensemble-disagreement penalty (strength $\\lambda$)', [('std', '8 members', ORANGE), ('std_big', '20 members', GREY)]),
              ('knn', 'Data-distance penalty (strength $\\mu$)', [('knn', 'distance to logged data', BLUE)]))
    bc = {r: d[(d['range'] == r) & (d.penalty == 'bc')].gap.mean() for r in ('narrow', 'wide')}
    for ax, (_, title, curves) in zip(axes, panels):
        for key, lab, col in curves:
            for rname, ls, alpha in (('wide', '-', 1.0), ('narrow', '--', 0.55)):
                g = d[(d['range'] == rname) & (d.penalty == key)]
                xs = sorted(g.strength.unique())
                ms = [stat(g[g.strength == x]) for x in xs]
                pos = np.arange(len(xs))
                ax.errorbar(pos, [m[0] for m in ms], yerr=[m[1] for m in ms], color=col, ls=ls, alpha=alpha, marker='o', ms=3.5, lw=1.4, capsize=2,
                            label=f'{lab}, {rname} range')
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.axhline(bc['wide'], color=GREY, lw=0.8, ls=':')
        xs = sorted(d[d.penalty == curves[0][0]].strength.unique())
        ax.set_xticks(np.arange(len(xs)))
        ax.set_xticklabels([f'{x:g}' for x in xs])
        ax.set_title(title, fontsize=7.6)
        ax.set_ylim(-0.04, 0.215)
        ax.legend(fontsize=6.0, frameon=False, loc='upper right', ncol=1)
    axes[0].set_ylabel('exploitation gap (lower is better)')
    fig.text(0.5, 0.005, f'mean and 95% interval over {n} seeds; dotted line = behavior cloning before PPO', ha='center', fontsize=6.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(f'{OUT}/fig4_exploitation_gap.png')
    plt.close(fig)
    print('wrote fig4_exploitation_gap')


if __name__ == '__main__':
    import sys
    which = sys.argv[1:] or ['pipeline', 'data', 'model', 'real', 'cycle', 'maps', 'actions', 'steps', 'timeline', 'predreal', 'algos', 'gap']
    for w in which:
        {'pipeline': fig_pipeline, 'data': fig_data, 'model': fig_model, 'real': fig_real, 'cycle': fig_cycle, 'maps': fig_maps, 'actions': fig_actions, 'steps': fig_steps, 'timeline': fig_timeline, 'predreal': fig_predreal, 'algos': fig_algos, 'gap': fig_gap}[w]()
