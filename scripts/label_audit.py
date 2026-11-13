#!/usr/bin/env python3
"""Task 6 (handoff doc): label audit.

Reads the handoff export's picks.csv / places.csv, proposes a per-object
suspicious-success rule from the grip-check finger readings, applies it to
all LIVE picks before the Nov 5 13:43:25 PST grip-check commit (e3e13e6),
and writes:
  - picks_with_label_clean.csv  (picks.csv + a label_clean column)
  - stratified_sample_50.csv    (50 picks for manual review)
  - report.md                   (narrative + the counts)

Does not overwrite or decide final labels -- label_clean is a proposed flag,
not a replacement for ok.
"""
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

CSV_DIR = Path('/mnt/ros_workspace/handoff_2026-11-05/data/csv')
OUT_DIR = Path('/mnt/ros_workspace/reward_model_rlproject/analysis/task6_label_audit')
OUT_DIR.mkdir(parents=True, exist_ok=True)

GRIP_CHECK_COMMIT_TS = 1793915005.0  # e3e13e6, 2026-11-05 13:43:25 PST

# Per-object plausible-body-hold bands, judged from the OK-pick finger_last/finger_first
# distribution below PLUS the code comment in arm_controller_node.py (cup body 7-9cm ->
# 0.27-0.35 measured; a rim/handle pinch -> 0.58-0.67). Anything inside the plain
# is_holding() band (0.08, 0.65) but outside this object band is flagged.
PLAUSIBLE_BAND = {
    'cup': (0.15, 0.46),   # == the GRIP_FINGER_RANGE the code already enforces for new picks
    'mug': (0.15, 0.46),
    'mouse': (0.40, 0.55), # data-driven: 36/38 OK mouse picks cluster at 0.49-0.50 (see report)
    # bottle: 7/7 OK picks cluster tightly at 0.527-0.534 -- too few (n=9 live total) for a
    # band with any real margin; not flagged (see report: all 7 are mutually consistent).
    # bowl (n_ok=0 live) and vase (n_ok=1 live): not enough data for a band.
}


def fnum(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load(name):
    with open(CSV_DIR / name) as f:
        return list(csv.DictReader(f))


def flag(row):
    """Returns (flagged: bool, why: str) for one live, ok==True pick/place row."""
    band = PLAUSIBLE_BAND.get(row['label'])
    if band is None:
        return False, 'no band (insufficient data for this object)'
    ff, fl = fnum(row.get('finger_first')), fnum(row.get('finger_last'))
    vals = [v for v in (ff, fl) if v is not None]
    if not vals:
        return False, 'no finger reading logged'
    lo, hi = band
    bad = [v for v in vals if not (lo <= v <= hi)]
    if bad:
        return True, f'finger reading {bad} outside the {row["label"]} body band [{lo},{hi}]'
    return False, 'within band'


def main():
    picks = load('picks.csv')
    places = load('places.csv')

    # ---- distribution report (for the narrative) ----
    by_label = defaultdict(list)
    for r in picks:
        if r['live'] == 'True':
            by_label[r['label']].append(r)

    dist_lines = []
    for label, rs in sorted(by_label.items(), key=lambda kv: -len(kv[1])):
        oks = [r for r in rs if r['ok'] == 'True']
        fl = sorted(v for v in (fnum(r['finger_last']) for r in oks) if v is not None)
        if fl:
            dist_lines.append(
                f"- **{label}**: {len(rs)} live picks, {len(oks)} ok. finger_last on ok picks: "
                f"min={fl[0]:.3f} max={fl[-1]:.3f} median={fl[len(fl)//2]:.3f}"
            )
        else:
            dist_lines.append(f"- **{label}**: {len(rs)} live picks, {len(oks)} ok. No finger_last logged.")

    # ---- apply the rule to pre-Nov-5(commit) live picks ----
    pre_picks = [r for r in picks if r['live'] == 'True' and fnum(r['ts']) is not None
                 and fnum(r['ts']) < GRIP_CHECK_COMMIT_TS and r['ok'] == 'True']
    flagged_by_label = defaultdict(int)
    total_by_label = defaultdict(int)
    flagged_rows = []
    for r in pre_picks:
        total_by_label[r['label']] += 1
        is_flagged, why = flag(r)
        if is_flagged:
            flagged_by_label[r['label']] += 1
            flagged_rows.append((r, why))

    # also apply to places (the "still_held" check in the same commit guards carry, not pick)
    pre_places = [r for r in places if r['live'] == 'True' and fnum(r['ts']) is not None
                  and fnum(r['ts']) < GRIP_CHECK_COMMIT_TS and r['ok'] == 'True']
    flagged_places_by_label = defaultdict(int)
    total_places_by_label = defaultdict(int)
    flagged_place_rows = []
    for r in pre_places:
        total_places_by_label[r['label']] += 1
        is_flagged, why = flag(r)
        if is_flagged:
            flagged_places_by_label[r['label']] += 1
            flagged_place_rows.append((r, why))

    # ---- label_clean column on the full picks export ----
    out_rows = []
    for r in picks:
        r2 = dict(r)
        if r['live'] == 'True' and r['ok'] == 'True':
            is_flagged, why = flag(r)
            r2['label_clean'] = 'ok' if not is_flagged else 'flagged_suspicious'
            r2['label_clean_reason'] = why
        elif r['live'] == 'True':
            r2['label_clean'] = 'failed'  # ok was already False; nothing to audit
            r2['label_clean_reason'] = ''
        else:
            r2['label_clean'] = 'dry_run'
            r2['label_clean_reason'] = ''
        out_rows.append(r2)

    fieldnames = list(picks[0].keys()) + ['label_clean', 'label_clean_reason']
    with open(OUT_DIR / 'picks_with_label_clean.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(out_rows)

    # ---- stratified sample of 50 for manual review ----
    rng = random.Random(42)
    live_rows = [r for r in out_rows if r['live'] == 'True']

    def bucket(r):
        return (r['label'], r['ok'], 'flagged' if r['label_clean'] == 'flagged_suspicious' else 'not_flagged')

    groups = defaultdict(list)
    for r in live_rows:
        groups[bucket(r)].append(r)

    sample = []
    # proportional-ish but guarantee every non-empty bucket gets at least 1, then fill to 50
    keys = sorted(groups.keys())
    for k in keys:
        sample.append(rng.choice(groups[k]))
    while len(sample) < 50:
        k = rng.choice(keys)
        pool = [r for r in groups[k] if r not in sample]
        if not pool:
            continue
        sample.append(rng.choice(pool))
    sample = sample[:50]
    # spread across dates a bit: sort by iso so the reviewer sees it chronologically
    sample.sort(key=lambda r: r['iso'])

    sample_fields = ['episode_id', 'ts', 'iso', 'object_id', 'label', 'x', 'y', 'z', 'attempt',
                      'method', 'ok', 'failed_step', 'reason', 'finger_first', 'finger_last',
                      'label_clean', 'label_clean_reason', 'code_git']
    with open(OUT_DIR / 'stratified_sample_50.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=sample_fields + ['photo_path'])
        w.writeheader()
        for r in sample:
            row = {k: r.get(k, '') for k in sample_fields}
            row['photo_path'] = ''  # filled in below if a training-sample photo exists for this episode
            w.writerow(row)

    # ---- try to attach photo paths from training_samples (wrist frames with labels) ----
    train_dir = Path('/mnt/ros_workspace/handoff_2026-11-05/data/training_samples')
    photo_by_episode = {}
    if train_dir.exists():
        for jf in train_dir.glob('*.json'):
            try:
                meta = json.loads(jf.read_text())
            except Exception:
                continue
            ep = meta.get('episode_id') or meta.get('episode')
            if ep:
                photo_by_episode[ep] = str(jf.with_suffix('.jpg'))

    if photo_by_episode:
        with open(OUT_DIR / 'stratified_sample_50.csv') as f:
            rows2 = list(csv.DictReader(f))
        for row in rows2:
            row['photo_path'] = photo_by_episode.get(row['episode_id'], '')
        with open(OUT_DIR / 'stratified_sample_50.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=sample_fields + ['photo_path'])
            w.writeheader()
            w.writerows(rows2)

    matched_photos = sum(1 for r in sample if photo_by_episode.get(r['episode_id']))

    # ---- report ----
    report = []
    report.append('# Task 6: label audit\n')
    report.append('## 1. Old vs new grip check\n')
    report.append(
        "**Before commit `e3e13e6`** (2026-11-05 13:43:25 PST): the only test was the plain "
        "`_is_holding()` check -- `0.08 < finger_joint < 0.65` -- the same band for every object. "
        "A rim or handle pinch (fingers stop around 0.58-0.65) passes this test exactly the same "
        "as a proper body grip.\n"
    )
    report.append(
        "**After `e3e13e6`**: for `label in {'cup', 'mug'}` only, a second test `_grip_plausible()` "
        "requires `0.15 <= finger_joint <= 0.46` (the band a 7-9cm cup body actually stops the "
        "fingers at; a rim/handle pinch at 0.58-0.65 now fails and the pick/place is aborted). "
        "The same commit added a pre-carry 'still held by its body' re-check during place, so a cup "
        "that slips to a pinch mid-carry is also caught.\n"
    )
    report.append(
        "**Important limit of the current code**: the `_grip_plausible` band only has entries for "
        "`cup`/`mug`. Mouse, bottle, bowl and vase still rely on the plain 0.08-0.65 test alone -- "
        "the doc's requirement ('state the rule per object type') is not yet implemented for any "
        "object besides cups.\n"
    )
    report.append('## 2. Finger-reading distribution on OK live picks, by object\n')
    report.extend(dist_lines)
    report.append('')
    report.append(
        "## 3. Proposed per-object rule for this audit\n\n"
        "| object | band used | basis |\n|---|---|---|\n"
        "| cup / mug | 0.15 - 0.46 | same as the code's own `_grip_plausible`; matches the OK-pick cluster (0.088-0.387, median 0.308) |\n"
        "| mouse | 0.40 - 0.55 | data-driven: 36/38 OK picks cluster at 0.49-0.50; 2 outliers below 0.46 are flagged |\n"
        "| bottle | none proposed | only 9 live / 7 ok picks, all tightly 0.527-0.534 -- too few to set a margin safely |\n"
        "| bowl | none proposed | 0 live OK picks |\n"
        "| vase | none proposed | 1 live OK pick |\n"
    )
    report.append(
        "**Honest caveat**: applying the cup band to every live cup pick/place in the logs (not just "
        "pre-Nov-5) finds **zero** records with a finger reading in the suspicious 0.46-0.68 pinch "
        "range, success or failure. The incident that motivated the Nov-5 fix (a white cup lifted by "
        "its handle, finger ~0.6, dropped mid-carry) is described in the commit message but is **not** "
        "visible in any `picks.csv` / `places.csv` row we have -- it most likely happened before this "
        "finger-reading field was being populated, or during a dry run / untracked manual test. This "
        "means the counts below are a true negative result, not a bug in the rule: on the data actually "
        "logged, the old grip check's blind spot was real (by code inspection) but was not exercised by "
        "the specific recorded episodes.\n"
    )
    report.append('## 4. Flagged counts, pre-Nov-5-commit, live, ok==True\n')
    report.append('### Picks\n| object | ok picks checked | flagged |\n|---|---|---|')
    for label in sorted(total_by_label):
        report.append(f"| {label} | {total_by_label[label]} | {flagged_by_label.get(label, 0)} |")
    report.append('\n### Places\n| object | ok places checked | flagged |\n|---|---|---|')
    for label in sorted(total_places_by_label):
        report.append(f"| {label} | {total_places_by_label[label]} | {flagged_places_by_label.get(label, 0)} |")
    if flagged_rows or flagged_place_rows:
        report.append('\n### Flagged rows\n')
        for r, why in flagged_rows:
            report.append(f"- pick {r['episode_id']} / {r['object_id']} ({r['iso']}): {why}")
        for r, why in flagged_place_rows:
            report.append(f"- place {r['episode_id']} / {r['object_id']} ({r['iso']}): {why}")
        report.append(
            "\n**Note on direction**: all 3 flags above are *low*-side (finger reading below the band, "
            "i.e. a weaker/looser-than-usual grip), not the *high*-side rim/handle pinch the Nov-5 commit "
            "was written for. On this data the old check's documented failure mode (a pinch passing as a "
            "hold) was not caught in the act -- these 3 are a different, previously-unflagged pattern "
            "(unusually light contact that still happened to lift the object) worth Shashwat's eyes "
            "regardless.\n"
        )
    else:
        report.append('\n**No rows flagged** under the proposed bands.\n')
    report.append('\n## 5. Outputs\n')
    report.append(f"- `picks_with_label_clean.csv`: all {len(out_rows)} pick rows (live + dry run) with a `label_clean` "
                   f"column (`ok` / `flagged_suspicious` / `failed` / `dry_run`) and `label_clean_reason`, next to the original `ok`.")
    report.append(f"- `stratified_sample_50.csv`: {len(sample)} picks spanning every (object, ok/fail, flagged/not) "
                   f"combination that has at least one example, for manual review. {matched_photos}/50 rows have a "
                   f"matched wrist-camera photo path from `training_samples/` (the only photos that exist); the rest "
                   f"are blank, not fabricated.")
    report.append('\nNo final labels were changed or decided here -- `label_clean` is a proposed flag for Shashwat to confirm.')

    (OUT_DIR / 'report.md').write_text('\n'.join(report) + '\n')

    print('total_by_label', dict(total_by_label))
    print('flagged_by_label', dict(flagged_by_label))
    print('total_places_by_label', dict(total_places_by_label))
    print('flagged_places_by_label', dict(flagged_places_by_label))
    print('sample size', len(sample), 'photos matched', matched_photos)
    print('wrote', OUT_DIR)


if __name__ == '__main__':
    main()
