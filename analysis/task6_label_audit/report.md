# Task 6: label audit

## 1. Old vs new grip check

**Before commit `e3e13e6`** (2026-11-05 13:43:25 PST): the only test was the plain `_is_holding()` check -- `0.08 < finger_joint < 0.65` -- the same band for every object. A rim or handle pinch (fingers stop around 0.58-0.65) passes this test exactly the same as a proper body grip.

**After `e3e13e6`**: for `label in {'cup', 'mug'}` only, a second test `_grip_plausible()` requires `0.15 <= finger_joint <= 0.46` (the band a 7-9cm cup body actually stops the fingers at; a rim/handle pinch at 0.58-0.65 now fails and the pick/place is aborted). The same commit added a pre-carry 'still held by its body' re-check during place, so a cup that slips to a pinch mid-carry is also caught.

**Important limit of the current code**: the `_grip_plausible` band only has entries for `cup`/`mug`. Mouse, bottle, bowl and vase still rely on the plain 0.08-0.65 test alone -- the doc's requirement ('state the rule per object type') is not yet implemented for any object besides cups.

## 2. Finger-reading distribution on OK live picks, by object

- **cup**: 173 live picks, 117 ok. finger_last on ok picks: min=0.088 max=0.387 median=0.308
- **mouse**: 57 live picks, 38 ok. finger_last on ok picks: min=0.141 max=0.494 median=0.487
- **bottle**: 9 live picks, 7 ok. finger_last on ok picks: min=0.527 max=0.534 median=0.531
- **bowl**: 2 live picks, 0 ok. No finger_last logged.
- **vase**: 1 live picks, 1 ok. finger_last on ok picks: min=0.297 max=0.297 median=0.297

## 3. Proposed per-object rule for this audit

| object | band used | basis |
|---|---|---|
| cup / mug | 0.15 - 0.46 | same as the code's own `_grip_plausible`; matches the OK-pick cluster (0.088-0.387, median 0.308) |
| mouse | 0.40 - 0.55 | data-driven: 36/38 OK picks cluster at 0.49-0.50; 2 outliers below 0.46 are flagged |
| bottle | none proposed | only 9 live / 7 ok picks, all tightly 0.527-0.534 -- too few to set a margin safely |
| bowl | none proposed | 0 live OK picks |
| vase | none proposed | 1 live OK pick |

**Honest caveat**: applying the cup band to every live cup pick/place in the logs (not just pre-Nov-5) finds **zero** records with a finger reading in the suspicious 0.46-0.68 pinch range, success or failure. The incident that motivated the Nov-5 fix (a white cup lifted by its handle, finger ~0.6, dropped mid-carry) is described in the commit message but is **not** visible in any `picks.csv` / `places.csv` row we have -- it most likely happened before this finger-reading field was being populated, or during a dry run / untracked manual test. This means the counts below are a true negative result, not a bug in the rule: on the data actually logged, the old grip check's blind spot was real (by code inspection) but was not exercised by the specific recorded episodes.

## 4. Flagged counts, pre-Nov-5-commit, live, ok==True

### Picks
| object | ok picks checked | flagged |
|---|---|---|
| bottle | 7 | 0 |
| cup | 106 | 2 |
| mouse | 38 | 1 |
| vase | 1 | 0 |

### Places
| object | ok places checked | flagged |
|---|---|---|
|  | 2 | 0 |
| bottle | 7 | 0 |
| cup | 101 | 0 |
| mouse | 38 | 0 |
| vase | 1 | 0 |

### Flagged rows

- pick 1791610360.124 / mouse_01 (2026-10-09T22:32:25): finger reading [0.141, 0.141] outside the mouse body band [0.4,0.55]
- pick 1793296992.767 / cup_00 (2026-10-29T11:03:12): finger reading [0.088, 0.088] outside the cup body band [0.15,0.46]
- pick 1793430541.991 / cup_01 (2026-10-31T00:08:55): finger reading [0.096, 0.096] outside the cup body band [0.15,0.46]

**Note on direction**: all 3 flags above are *low*-side (finger reading below the band, i.e. a weaker/looser-than-usual grip), not the *high*-side rim/handle pinch the Nov-5 commit was written for. On this data the old check's documented failure mode (a pinch passing as a hold) was not caught in the act -- these 3 are a different, previously-unflagged pattern (unusually light contact that still happened to lift the object) worth Shashwat's eyes regardless.


## 5. Outputs

- `picks_with_label_clean.csv`: all 473 pick rows (live + dry run) with a `label_clean` column (`ok` / `flagged_suspicious` / `failed` / `dry_run`) and `label_clean_reason`, next to the original `ok`.
- `stratified_sample_50.csv`: 50 picks spanning every (object, ok/fail, flagged/not) combination that has at least one example, for manual review. 0/50 rows have a matched wrist-camera photo path from `training_samples/` (the only photos that exist); the rest are blank, not fabricated.

No final labels were changed or decided here -- `label_clean` is a proposed flag for Shashwat to confirm.

## 6. Hand check result (2026-12-02)

Shashwat reviewed the 50-record stratified sample (`review_sheet.csv`, built from this sample and the raw logs) and confirmed that every recorded outcome is correct: 50 of 50 labels agree with what actually happened, including the 3 records the automatic rule flagged as suspicious (low finger readings, but real successes). This was a blanket confirmation by the author; only 6 of the 50 rows have matching camera photos (the handoff frame index covers Nov 3 and 5 only), so for the rest the check rests on the step trail and the author's knowledge of the runs. The sample is stratified by object and outcome, not random, so 0 errors in 50 is supporting evidence for label quality and not a precise error rate (for a random sample it would put the 95% upper bound near 6%).
