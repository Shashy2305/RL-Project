#!/usr/bin/env python3
"""Offline sweep for the report: 10 seeds x {narrow, wide} action range x penalty type and strength.

Per (seed, range) task everything is re-drawn: the scene split into reward-model half (A) and independent-judge half (B),
the ensembles, BC and PPO. Rows go to analysis/sweep/results.csv.
  ensemble-disagreement penalty : std-penalty lambda in STD_L          (8-member heterogeneous ensemble A)
  data-distance penalty         : kNN mu in KNN_MU                     (same ensemble A for the reward mean)
  bigger ensemble               : std-penalty lambda in BIG_L          (20-member heterogeneous ensemble A)
usage: ../.venv/bin/python sweep_offline.py [--procs 8] [--seeds 10] [--steps 60000] [--smoke]
Run it at low priority (nice -n 19), and not while the arm is moving.
"""
import argparse
import os
import shutil
import tempfile
from multiprocessing import Pool

import numpy as np
import pandas as pd
import torch

import train_ensemble as te
import policies as P
import policies_v2 as V

ROOT = te.ROOT
OUT = f'{ROOT}/analysis/sweep'
RANGES = {'narrow': ((-0.015, 0.08), (0.015, 0.16)), 'wide': ((-0.03, 0.04), (0.03, 0.20))}
STD_L, KNN_MU, BIG_L = [0.0, 1.0, 3.0, 10.0, 30.0], [0.25, 0.5, 1.0, 2.0, 4.0], [0.0, 3.0, 10.0]


def task(arg):
    seed, rname, steps, smoke = arg
    torch.set_num_threads(1)
    d = te.load()
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    lo, hi = RANGES[rname]
    tr, tst = d[d.pool == 'train_pool'], d[d.pool == 'test_pool']
    scenes = tr.scene_id.unique()
    np.random.default_rng(1000 + seed).shuffle(scenes)
    half = len(scenes) // 2
    ens_a = V.fit_diverse(d, list(scenes[:half]), seed * 10 + 1, members=8)
    ens_big = V.fit_diverse(d, list(scenes[:half]), seed * 10 + 3, members=20)
    ens_b = P.fit_ensemble(d, list(scenes[half:]), seed * 10 + 2)
    S_tr, S_te = tr[P.STATE].values.astype(float), tst[P.STATE].values.astype(float)
    knn = V.KnnPenalty(tr[te.FEATS].values.astype(float))
    mk = lambda ens, lam, mu=0.0: V.PenalisedEnv(S_tr, ens, lam, lo, hi, None, knn=knn, mu_knn=mu)  # noqa: E731
    env_eval = mk(ens_a, 0.0)
    suc = tr[tr.label_clean == 1]
    A = np.array([[0.8 if r.is_top else -0.8, 2 * (r.goff - lo[0]) / (hi[0] - lo[0]) - 1,
                   2 * (r.hab - lo[1]) / (hi[1] - lo[1]) - 1] for r in suc.itertuples()])
    O = np.stack([env_eval.norm(s) for s in suc[P.STATE].values.astype(float)])
    tmp = tempfile.mkdtemp()
    torch.manual_seed(seed)
    base = P.PPO('MlpPolicy', mk(ens_a, 0.0), seed=seed, policy_kwargs=dict(net_arch=[64, 64]), verbose=0, device='cpu',
                 n_steps=512, batch_size=128)
    P.bc_train(base, O, A, epochs=40 if smoke else 300)
    path = f'{tmp}/bc'
    base.save(path)
    rows = []

    def add(kind, strength, ens_train, act):
        r = P.evaluate(kind, act, S_te, ens_train, ens_b, env_eval)
        rows.append({'seed': seed, 'range': rname, 'penalty': kind, 'strength': strength, **{k: v for k, v in r.items() if k != 'policy'}})

    add('bc', 0.0, ens_a, lambda o: base.predict(o, deterministic=True)[0])
    cfgs = [('std', l, ens_a, l, 0.0) for l in STD_L] + [('knn', m, ens_a, 0.0, m) for m in KNN_MU] + [('std_big', l, ens_big, l, 0.0) for l in BIG_L]
    if smoke:
        cfgs = [cfgs[0], cfgs[7]]
    for kind, strength, ens_train, lam, mu in cfgs:
        m = P.PPO.load(path, env=mk(ens_train, lam, mu), seed=seed, device='cpu')
        m.learn(steps)
        add(kind, strength, ens_train, lambda o, mm=m: mm.predict(o, deterministic=True)[0])
    shutil.rmtree(tmp, ignore_errors=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--procs', type=int, default=8)
    ap.add_argument('--seeds', type=int, default=10)
    ap.add_argument('--steps', type=int, default=60_000)
    ap.add_argument('--start', type=int, default=0, help='first seed (seeds start..seeds-1); output goes to results_s<start>.csv when start>0')
    ap.add_argument('--smoke', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    out = f'{OUT}/results{"_smoke" if a.smoke else ("_s%d" % a.start if a.start else "")}.csv'
    jobs = [(s, r, 2000 if a.smoke else a.steps, a.smoke) for s in range(a.start, 1 if a.smoke else a.seeds) for r in (['narrow'] if a.smoke else RANGES)]
    rows = []
    with Pool(a.procs) as pool:
        for i, res in enumerate(pool.imap_unordered(task, jobs), 1):
            rows += res
            pd.DataFrame(rows).to_csv(out, index=False)   # incremental: a stopped sweep keeps what finished
            print(f'{i}/{len(jobs)} tasks done', flush=True)
    print(pd.DataFrame(rows).groupby(['range', 'penalty', 'strength'])[['predA', 'predB', 'gap']].mean().round(3).to_string())


if __name__ == '__main__':
    main()
