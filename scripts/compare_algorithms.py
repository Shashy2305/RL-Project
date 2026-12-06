#!/usr/bin/env python3
"""Algorithm comparison with off-policy evaluation, 5-fold scene-grouped cross-validation x seeds x {narrow, wide}.

Every method is trained on 4/5 of the scenes and acted on the held-out 1/5, so each exploration pick is evaluated by
a policy that never saw its scene. Methods:
  const_top      top grasp, centre of the range (no learning)
  bc             behaviour cloning on successful picks
  ppo            BC + PPO against the reward model                          (RL)
  ppo_std        ... with ensemble-disagreement penalty (lambda 10)         (RL)
  ppo_knn        ... with data-distance penalty (mu 2)                      (RL)
  argmax         pick the action with the highest predicted success         (model-based, no RL)
  argmax_lcb     highest (mean - 3 std)                                     (pessimistic, no RL)
  argmax_knn     highest (mean - 2 * data distance)                         (support-constrained, no RL)
  cql            model-free conservative Q-learning for the one-step problem (no reward model)
Scores per method: reward-model prediction (A), independent judge (B), exploitation gap A-B, and kernel doubly-robust
off-policy value from the logged outcomes (ope.py). The OPE is only identified for actions inside the logged box.
usage: ../.venv/bin/python compare_algorithms.py [--procs 8] [--seeds 3] [--steps 60000] [--smoke]
Run at low priority (nice -n 19) and not while the arm moves.
"""
import argparse
import os
import pickle
import shutil
import tempfile
from multiprocessing import Pool

import numpy as np
import pandas as pd
import torch
import torch.nn as nn

import train_ensemble as te
import policies as P
import policies_v2 as V
import ope

ROOT = te.ROOT
OUT = f'{ROOT}/analysis/compare'
RANGES = {'narrow': ((-0.015, 0.08), (0.015, 0.16)), 'wide': ((-0.03, 0.04), (0.03, 0.20))}
FOLDS, NCAND = 5, 2000
RM = os.environ.get('REWARD_MODEL', 'mlp')      # 'gb' = bagged gradient-boosting reward model (robustness check)


def fit_gb_ensemble(d, scenes, seed0, members=8):
    """Scene-bootstrap bagged gradient-boosting success model -> predict(X)->(members, n)."""
    from sklearn.ensemble import GradientBoostingClassifier
    sub = d[d['scene_id'].isin(scenes)]
    X, y, sc = sub[te.FEATS].values.astype(float), sub['label_clean'].values.astype(int), sub['scene_id'].values
    rng, ms = np.random.default_rng(seed0), []
    for m in range(members):
        pick = rng.choice(scenes, size=len(scenes), replace=True)
        idx = np.concatenate([np.where(sc == s)[0] for s in pick])
        ms.append(GradientBoostingClassifier(n_estimators=100, max_depth=2, learning_rate=0.08, subsample=0.8, random_state=seed0 * 100 + m).fit(X[idx], y[idx]))
    return lambda Z: np.stack([mm.predict_proba(np.atleast_2d(Z))[:, 1] for mm in ms])


def candidates(lo, hi, rng, n=NCAND):
    top = (rng.random(n) < 0.5).astype(float)
    g = lo[0] + rng.random(n) * (hi[0] - lo[0])
    h = lo[1] + rng.random(n) * (hi[1] - lo[1])
    return top, g, h


def knn_excess_batch(knn, X):
    """Vectorised KnnPenalty.excess over many candidate rows."""
    from scipy.spatial.distance import cdist
    D = cdist((X - knn.mu) / knn.sd, knn.Z)
    dist = np.partition(D, knn.k - 1, axis=1)[:, :knn.k].mean(1)
    return np.maximum(0.0, dist / knn.d90 - 1.0)


def argmax_policy(S, score_fn, lo, hi, seed):
    """Per state: best of NCAND random candidate actions under score_fn(X)->(n,). Returns (cont (n,2), top (n,))."""
    rng = np.random.default_rng(seed)
    top, g, h = candidates(lo, hi, rng)
    out_c, out_t = [], []
    for s in S:
        X = np.column_stack([np.tile(s, (len(top), 1)), top, g, h])
        i = int(np.argmax(score_fn(X)))
        out_c.append([g[i], h[i]])
        out_t.append(top[i])
    return np.array(out_c), np.array(out_t)


def train_cql(Xtr, ytr, S_tr, lo, hi, seed, alpha=1.0, epochs=300):
    """Model-free conservative Q for a one-step problem: BCE on the data + alpha * (logsumexp_a Q(s,a) - Q(s,a_data))."""
    torch.manual_seed(seed)
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    Xt, yt = torch.tensor((Xtr - mu) / sd, dtype=torch.float32), torch.tensor(ytr, dtype=torch.float32)
    net = te.make_net(Xtr.shape[1])
    opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-4)
    rng = np.random.default_rng(seed)
    nr = 10
    for _ in range(epochs):
        opt.zero_grad()
        q = net(Xt).squeeze(1)
        bce = nn.functional.binary_cross_entropy_with_logits(q, yt)
        top, g, h = candidates(lo, hi, rng, n=len(S_tr) * nr)
        idx = rng.integers(len(S_tr), size=len(S_tr) * nr)
        Xr = np.column_stack([S_tr[idx], top, g, h])
        qr = net(torch.tensor((Xr - mu) / sd, dtype=torch.float32)).squeeze(1)
        lse = torch.logsumexp(qr.reshape(len(S_tr), nr), dim=1) - np.log(nr)
        loss = bce + alpha * (lse.mean() - q.mean())
        loss.backward()
        opt.step()

    def score(X):
        with torch.no_grad():
            return net(torch.tensor((X - mu) / sd, dtype=torch.float32)).squeeze(1).numpy()
    return score


def task(arg):
    seed, fold, rname, steps, smoke = arg
    torch.set_num_threads(1)
    d = te.load()
    d['goff'], d['hab'] = d['g_off'], d['h_above']
    lo, hi = RANGES[rname]
    scenes = np.array(sorted(d.scene_id.unique()))
    np.random.default_rng(500 + seed).shuffle(scenes)
    held = set(scenes[fold::FOLDS])
    tr = d[~d.scene_id.isin(held)]
    ev = d[(d['mode'] == 'exploration') & d.scene_id.isin(held)].reset_index(drop=True)
    tr_scenes = np.array(sorted(tr.scene_id.unique()))
    np.random.default_rng(900 + seed).shuffle(tr_scenes)
    half = len(tr_scenes) // 2
    if RM == 'gb':
        ens_a = fit_gb_ensemble(d, list(tr_scenes[:half]), seed * 10 + 1, members=8)
        ens_b = fit_gb_ensemble(d, list(tr_scenes[half:]), seed * 10 + 2, members=5)
    else:
        ens_a = V.fit_diverse(d, list(tr_scenes[:half]), seed * 10 + 1, members=8)
        ens_b = P.fit_ensemble(d, list(tr_scenes[half:]), seed * 10 + 2)
    S_tr, S_ev = tr[P.STATE].values.astype(float), ev[P.STATE].values.astype(float)
    Xtr, ytr = tr[te.FEATS].values.astype(float), tr.label_clean.values.astype(float)
    knn = V.KnnPenalty(Xtr)
    mk = lambda lam, mu=0.0: V.PenalisedEnv(S_tr, ens_a, lam, lo, hi, None, knn=knn, mu_knn=mu)  # noqa: E731
    env_eval = mk(0.0)
    suc = tr[tr.label_clean == 1]
    A = np.array([[0.8 if r.is_top else -0.8, 2 * (r.goff - lo[0]) / (hi[0] - lo[0]) - 1,
                   2 * (r.hab - lo[1]) / (hi[1] - lo[1]) - 1] for r in suc.itertuples()])
    O = np.stack([env_eval.norm(s) for s in suc[P.STATE].values.astype(float)])
    tmp = tempfile.mkdtemp()
    torch.manual_seed(seed)
    base = P.PPO('MlpPolicy', mk(0.0), seed=seed, policy_kwargs=dict(net_arch=[64, 64]), verbose=0, device='cpu',
                 n_steps=512, batch_size=128)
    P.bc_train(base, O, A, epochs=40 if smoke else 300)
    base.save(f'{tmp}/bc')

    def from_ppo(model, S=None):
        S = S_ev if S is None else S
        Aout = np.stack([model.predict(env_eval.norm(s), deterministic=True)[0] for s in S])
        Aout = np.clip(Aout, -1, 1).astype(np.float64)
        top = (Aout[:, 0] > 0).astype(float)
        g = lo[0] + (Aout[:, 1] + 1) / 2 * (hi[0] - lo[0])
        h = lo[1] + (Aout[:, 2] + 1) / 2 * (hi[1] - lo[1])
        return np.column_stack([g, h]), top

    dv = d[(d['mode'] == 'default') & d.scene_id.isin(held)].reset_index(drop=True)      # logged default-controller picks, held out
    S_dv = dv[P.STATE].values.astype(float)
    sa = lambda X: ens_a(X).mean(0)                                            # noqa: E731
    lcb = lambda X: ens_a(X).mean(0) - 3 * ens_a(X).std(0)                      # noqa: E731
    knn_s = lambda X: ens_a(X).mean(0) - 2.0 * knn_excess_batch(knn, X)  # noqa: E731
    pol = {'const_top': lambda S: (np.tile([0.0, 0.12], (len(S), 1)), np.ones(len(S))), 'bc': lambda S, m=base: from_ppo(m, S)}
    for name, lam, mu in (('ppo', 0.0, 0.0), ('ppo_std', 10.0, 0.0), ('ppo_knn', 0.0, 2.0)):
        m = P.PPO.load(f'{tmp}/bc', env=mk(lam, mu), seed=seed, device='cpu')
        m.learn(steps)
        pol[name] = lambda S, m=m: from_ppo(m, S)
    pol['argmax'] = lambda S: argmax_policy(S, sa, lo, hi, seed)
    pol['argmax_lcb'] = lambda S: argmax_policy(S, lcb, lo, hi, seed)
    if not smoke:
        pol['argmax_knn'] = lambda S: argmax_policy(S, knn_s, lo, hi, seed)
    cql_score = train_cql(Xtr, ytr, S_tr, lo, hi, seed, epochs=60 if smoke else 300)
    pol['cql'] = lambda S: argmax_policy(S, cql_score, lo, hi, seed)
    r = ev.label_clean.values.astype(float)
    a_cont, a_top = ev[['g_off', 'h_above']].values, (ev.method == 'top').astype(float).values
    q_log = ens_a(ev[te.FEATS].values.astype(float)).mean(0)
    X_def = dv[te.FEATS].values.astype(float)
    q_def = ens_a(X_def).mean(0) if len(dv) else np.zeros(0)
    out = []
    for name, f in pol.items():
        pc, pt = f(S_ev)
        X = np.column_stack([S_ev, pt, pc])
        pa, pb = ens_a(X), ens_b(X)
        w = ope.kernel_weights(pc, pt, a_cont, a_top)
        row = {'seed': seed, 'fold': fold, 'range': rname, 'method': name,
               'predA': pa.mean(), 'predB': pb.mean(), 'top_share': pt.mean(),
               'in_box': float(np.mean(np.all((pc >= ope.LO - 1e-6) & (pc <= ope.HI + 1e-6), axis=1))),
               'n': len(S_ev), '_pc': pc, '_pt': pt, '_r': r, '_w': w, '_qpi': pa.mean(0), '_qlog': q_log, '_scene': ev.scene_id.values,
               '_acont': a_cont, '_atop': a_top, '_S': S_ev, '_label': ev.label.values}
        if len(dv):                                   # counterfactual replay of the default controller's logged picks
            dpc, dpt = f(S_dv)
            row.update({'_dv_S': S_dv, '_dv_r': dv.label_clean.values.astype(float), '_dv_qdef': q_def, '_dv_pc': dpc, '_dv_pt': dpt,
                        '_dv_qpi': ens_a(np.column_stack([S_dv, dpt, dpc])).mean(0), '_dv_method': dv.method.values,
                        '_dv_label': dv.label.values, '_dv_scene': dv.scene_id.values})
        out.append(row)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def summarise(res):
    rows = []
    for (seed, rname, method), g in pd.DataFrame(res).groupby(['seed', 'range', 'method']):
        r, w = np.concatenate(g._r.values), np.concatenate(g._w.values)
        qpi, qlog = np.concatenate(g._qpi.values), np.concatenate(g._qlog.values)
        est = ope.estimate(r, w, qpi, qlog)
        n = g.n.values
        rows.append({'seed': seed, 'range': rname, 'method': method,
                     'predA': np.average(g.predA, weights=n), 'predB': np.average(g.predB, weights=n),
                     'top_share': np.average(g.top_share, weights=n), 'in_box': np.average(g.in_box, weights=n),
                     'DR': est['DR'], 'IPS': est['IPS'], 'ESS': est['ESS'], 'n': int(n.sum())})
    df = pd.DataFrame(rows)
    df['gap'] = df.predA - df.predB
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--procs', type=int, default=8)
    ap.add_argument('--seeds', type=int, default=3)
    ap.add_argument('--steps', type=int, default=60_000)
    ap.add_argument('--smoke', action='store_true')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    tag = '_smoke' if a.smoke else ('_gb' if RM == 'gb' else '')
    jobs = [(s, f, r, 2000 if a.smoke else a.steps, a.smoke) for s in range(1 if a.smoke else a.seeds)
            for f in range(2 if a.smoke else FOLDS) for r in (['narrow'] if a.smoke else RANGES)]
    res = []
    with Pool(a.procs) as pool:
        for i, out in enumerate(pool.imap_unordered(task, jobs), 1):
            res += out
            print(f'{i}/{len(jobs)} tasks done', flush=True)
            pickle.dump(res, open(f'{OUT}/raw{tag}.pkl', 'wb'))
    df = summarise(res)
    df.to_csv(f'{OUT}/results{tag}.csv', index=False)
    print(df.groupby(['range', 'method'])[['predA', 'predB', 'gap', 'DR', 'IPS', 'ESS', 'in_box', 'top_share']].mean().round(3).to_string())


if __name__ == '__main__':
    main()
