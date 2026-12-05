#!/usr/bin/env python3
"""Off-policy evaluation (OPE) of grasp policies from the randomized exploration picks.

The 549 exploration picks chose the method (top/side) with probability 1/2 and the grasp-height offset and hover height
uniformly in a box, so the behaviour density is KNOWN (checked in check_behaviour()). That lets us estimate the value
(= first-attempt success probability) of any policy that acts inside the box from the logged outcomes alone, without
trusting the reward model. A deterministic policy needs a kernel: the weight of a logged pick is the Gaussian kernel
density of its action around the policy's action, divided by the behaviour density, with the method required to match.

  DM   direct method          mean q(s, pi(s))                           (what the reward model predicts)
  IPS  kernel IPS, self-norm. sum w r / sum w
  DR   kernel doubly robust   mean[ q(s,pi(s)) + w (r - q(s,a_logged)) ]

Policies that act outside the box have no logged support: their weight is ~0, the effective sample size (ESS) says so,
and DR falls back to DM. That is a finding, not a bug.
usage: ../.venv/bin/python ope.py [validate|exported]
"""
import json
import sys
import numpy as np
import pandas as pd
from scipy.stats import norm, kstest

import train_ensemble as te
import policies as P

ROOT = te.ROOT
LO, HI = np.array([-0.015, 0.08]), np.array([0.015, 0.16])
P_METHOD = 0.5
P_BOX = 1.0 / np.prod(HI - LO)              # uniform density over (g_off, h_above)
H_FRAC = 0.20                               # kernel bandwidth as a fraction of the box side


def check_behaviour(d):
    e = d[d['mode'] == 'exploration']
    out = {'n': len(e), 'top_share': float((e.method == 'top').mean()),
           'ks_g_off_p': float(kstest((e.g_off - LO[0]) / (HI[0] - LO[0]), 'uniform').pvalue),
           'ks_h_above_p': float(kstest((e.h_above - LO[1]) / (HI[1] - LO[1]), 'uniform').pvalue)}
    return out


def kernel_weights(pi_cont, pi_top, a_cont, a_top, h_frac=H_FRAC):
    """Importance weights of logged actions under a deterministic policy (kernel-smoothed). Arrays are per logged row."""
    pi_cont = np.asarray(pi_cont, dtype=float)
    inside = np.all((pi_cont >= LO - 1e-6) & (pi_cont <= HI + 1e-6), axis=1)   # decided before any clipping
    pi_cont = np.clip(pi_cont, LO, HI)
    h = h_frac * (HI - LO)
    z = (a_cont - pi_cont) / h
    dens = np.prod(norm.pdf(z), axis=1) / np.prod(h)
    # the kernel is cut at the box edge: renormalise so a policy at the corner is not under-weighted
    mass = np.prod(norm.cdf((HI - pi_cont) / h) - norm.cdf((LO - pi_cont) / h), axis=1)
    w = np.where((pi_top == a_top) & inside, dens / np.maximum(mass, 1e-12) / (P_METHOD * P_BOX), 0.0)
    return w


def estimate(r, w, q_pi, q_log):
    """DM / self-normalised IPS / DR plus effective sample size."""
    sw = w.sum()
    ips = float((w * r).sum() / sw) if sw > 1e-9 else float('nan')
    dr = float(np.mean(q_pi + w * (r - q_log)))
    return {'DM': float(np.mean(q_pi)), 'IPS': ips, 'DR': dr,
            'ESS': float(sw ** 2 / (w ** 2).sum()) if sw > 1e-9 else 0.0, 'n': len(r)}


def scene_bootstrap(rows, fn, scenes, n=500, seed=0):
    """95% CI of fn(row_index_array) resampling whole scenes."""
    rng = np.random.default_rng(seed)
    idx_by = {s: np.where(scenes == s)[0] for s in np.unique(scenes)}
    keys = list(idx_by)
    vals = []
    for _ in range(n):
        pick = rng.choice(keys, size=len(keys), replace=True)
        vals.append(fn(np.concatenate([idx_by[k] for k in pick])))
    return np.nanpercentile(vals, [2.5, 97.5])


# -------- exported policies (the ones that ran on the arm) --------
def load_policy(path):
    spec = json.load(open(path))
    if 'layers' not in spec:
        return spec, None
    Wb = [(np.array(w), np.array(b)) for w, b in spec['layers']]
    mu, sd = np.array(spec['obs_mean']), np.array(spec['obs_std'])

    def act(s):
        h = (s - mu) / sd
        for i, (w, b) in enumerate(Wb):
            h = w @ h + b
            if i < len(Wb) - 1:
                h = np.tanh(h)
        return np.clip(h, -1, 1)
    return spec, act


def policy_actions(spec, act, S):
    lo_g, hi_g = spec['grasp_offset_range']
    lo_h, hi_h = spec['hover_above_range']
    A = np.stack([act(s) for s in S])
    top = (A[:, 0] > 0).astype(float)
    g = lo_g + (A[:, 1] + 1) / 2 * (hi_g - lo_g)
    h = lo_h + (A[:, 2] + 1) / 2 * (hi_h - lo_h)
    return np.stack([g, h], axis=1), top


def exported():
    import glob
    d = te.load()
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    tr = d[d.pool == 'train_pool']
    ens = P.fit_ensemble(d, list(tr.scene_id.unique()), 0)      # reward model trained on train scenes only
    e = d[(d['mode'] == 'exploration') & (d.pool == 'test_pool')].reset_index(drop=True)
    S = e[P.STATE].values.astype(float)
    a_cont, a_top = e[['g_off', 'h_above']].values, (e.method == 'top').astype(float).values
    r = e.label_clean.values.astype(float)
    q_log = ens(e[te.FEATS].values.astype(float)).mean(0)
    rows = []
    for f in sorted(glob.glob(f'{ROOT}/models/exported/*.json')):
        spec, act = load_policy(f)
        if act is None:
            continue
        pc, pt = policy_actions(spec, act, S)
        X = np.column_stack([S, pt, pc])
        q_pi = ens(X).mean(0)
        w = kernel_weights(pc, pt, a_cont, a_top)
        est = estimate(r, w, q_pi, q_log)
        ci = scene_bootstrap(e, lambda i: estimate(r[i], w[i], q_pi[i], q_log[i])['DR'], e.scene_id.values)
        rows.append({'policy': spec['policy_id'], **est, 'DR_lo': ci[0], 'DR_hi': ci[1],
                     'in_box': float(np.mean(np.all((pc >= LO - 1e-9) & (pc <= HI + 1e-9), axis=1)))})
    out = pd.DataFrame(rows).round(3)
    out.to_csv(f'{ROOT}/analysis/ope/exported_policies.csv', index=False)
    print(out.to_string())


# -------- synthetic validation: does the estimator recover the truth when the truth is known? --------
def validate():
    """Treat the fitted reward model as the true success probability, draw fresh uniform-random picks, and check that
    DR and IPS recover the true value of fixed policies, while DM with a deliberately biased model does not."""
    d = te.load()
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    ens = P.fit_ensemble(d, list(d.scene_id.unique()), 0)
    rng = np.random.default_rng(0)
    S_all = d[P.STATE].values.astype(float)
    rows = []
    for n in (200, 549, 2000):
        for rep in range(200):
            S = S_all[rng.integers(len(S_all), size=n)]
            a_top = (rng.random(n) < P_METHOD).astype(float)
            a_cont = LO + rng.random((n, 2)) * (HI - LO)
            r = (rng.random(n) < ens(np.column_stack([S, a_top, a_cont])).mean(0)).astype(float)
            q_log_bias = np.clip(ens(np.column_stack([S, a_top, a_cont])).mean(0) - 0.15, 0, 1)   # a wrong model
            for name, (pt, pc) in {'top_centre': (1.0, np.array([0.0, 0.12])), 'top_low_hover': (1.0, np.array([0.0, 0.09])),
                                   'side_centre': (0.0, np.array([0.0, 0.12]))}.items():
                PC, PT = np.tile(pc, (n, 1)), np.full(n, pt)
                truth = float(ens(np.column_stack([S, PT, PC])).mean(0).mean())
                q_pi = np.clip(ens(np.column_stack([S, PT, PC])).mean(0) - 0.15, 0, 1)
                est = estimate(r, kernel_weights(PC, PT, a_cont, a_top), q_pi, q_log_bias)
                rows.append({'n': n, 'policy': name, 'truth': truth, **{k: est[k] for k in ('DM', 'IPS', 'DR')}})
    df = pd.DataFrame(rows)
    g = df.groupby(['n', 'policy'])
    res = pd.DataFrame({'truth': g.truth.mean(), 'DM_bias': g.DM.mean() - g.truth.mean(), 'IPS_bias': g.IPS.mean() - g.truth.mean(),
                        'DR_bias': g.DR.mean() - g.truth.mean(), 'IPS_rmse': g.apply(lambda x: np.sqrt(((x.IPS - x.truth) ** 2).mean())),
                        'DR_rmse': g.apply(lambda x: np.sqrt(((x.DR - x.truth) ** 2).mean()))}).round(3)
    res.to_csv(f'{ROOT}/analysis/ope/validation.csv')
    print(res.to_string())


if __name__ == '__main__':
    import os
    os.makedirs(f'{ROOT}/analysis/ope', exist_ok=True)
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'validate'
    if cmd == 'validate':
        print(check_behaviour(te.load()))
        validate()
    else:
        exported()
