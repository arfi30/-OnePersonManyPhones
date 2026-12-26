# Held-out report

## Setup

For each of the 12 attack templates in `training_data.py`, the model was trained on 24 synthetic files containing every other family and evaluated on 6 files (5,000 rows each) containing only the held-out family. The final model was trained on 60 files and evaluated on 10 fresh files. On 2026-12-26, `train.py` regenerated `report/results_table.md`, `train_config.json`, and `models/model.txt` after the PIN pool and pair-ring rule changed. This report adds the submitted-set and second-seed checks.

This is a synthetic family holdout, not an independent real-world evaluation. The training and submitted generators are separate, but training scenarios were designed after inspecting submitted scenarios. Recall is measured at 2% FPR; ring precision and recall use Jaccard overlap of at least 0.5. Metrics are averaged over generated files using the local interpretation in `score.py`.

## Results by held-out family

| Held-out family | Recall, rules | Recall, final | Ring precision, rules | Ring precision, final | Ring recall, rules | Ring recall, final | Score, rules | Score, final |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| shared account | 0.999 | 0.999 | 0.770 | 0.789 | 0.933 | 0.931 | 92.5 | 93.0 |
| device farm | 0.994 | 0.995 | 0.919 | 0.987 | 0.895 | 0.895 | 95.1 | 96.8 |
| one phone many people | 0.940 | 0.913 | 0.771 | 0.814 | 0.795 | 0.795 | 86.1 | 85.9 |
| rotate everything | 0.981 | 0.981 | 0.814 | 0.858 | 0.881 | 0.881 | 91.5 | 92.6 |
| slow chain | 0.956 | 0.976 | 0.899 | 0.984 | 0.910 | 0.910 | 93.0 | 96.1 |
| account pairs | 0.636 | 0.656 | 0.000 | 0.000 | 0.000 | 0.000 | 31.8 | 32.8 |
| sim swap | 0.999 | 0.999 | 0.760 | 0.791 | 0.900 | 0.795 | 91.5 | 89.6 |
| mixed network | 0.956 | 0.967 | 0.947 | 0.968 | 0.914 | 0.914 | 94.3 | 95.4 |
| account and device | 1.000 | 1.000 | 0.929 | 0.981 | 1.000 | 1.000 | 98.2 | 99.5 |
| pair chain | 0.982 | 0.998 | 0.900 | 0.981 | 0.918 | 0.918 | 94.5 | 97.4 |
| variants one account | 0.998 | 1.000 | 0.931 | 0.993 | 0.935 | 0.935 | 96.6 | 98.2 |
| timing burst | 0.477 | 0.466 | 0.589 | 0.777 | 0.408 | 0.408 | 48.8 | 52.9 |

## Fresh-file average

| Scoring | Recall | Ring precision | Ring recall | Score |
|---|---:|---:|---:|---:|
| Rules | 0.873 | 0.806 | 0.799 | 83.8 |
| Rules + model | 0.971 | 0.921 | 0.798 | 91.5 |

## Submitted test set

The current 5,000-row test set contains 300 labelled applications in 20 rings across 8 attack families. `score.py` reports 98.8/100 for the final detector (1.000 row recall, 1.000 ring precision, 0.950 ring recall). Rules alone score 95.0/100 (0.993, 0.864, and 0.950 respectively). This is a result on the generator used to build the test set, not a held-out real-world result.

An additional generator run with seed `20261218`, excluded from model-training seeds, scored 97.2/100 (0.993 row recall, 0.950 ring precision, 0.950 ring recall). It tests a new random draw from the same eight-family generator, so it is useful for seed stability but is not an independent attack-design test.

## What the detector misses

- A two-person ring sharing only a payout account remains ambiguous with an honest joint account. The pair rule requires payout plus device or SIM corroboration and rejects same-person and same-surname/same-PIN pairs. On the submitted set, it now catches one of the two size-two rings; the payout-only pair remains unassigned.
- Rings whose payout accounts are used in isolated pairs and have no connecting device, SIM, or identity evidence remain split. In the account-pairs family, held-out ring recall is 0 and final row recall at 2% FPR is 0.656.
- Small timing-only rings are hard to separate from normal bursts. In the held-out timing-burst family, final row recall is 0.466 and ring recall is 0.408.
- Legitimate unrelated people sharing both a payout account and a device or SIM can still resemble a ring if they do not match the simple household explanation.
- A single ring split across unrelated payout accounts and with no device/SIM/identity overlap can be missed or split into separate clusters.

## Limits

- All training and test records are synthetic. The generated base rate and sharing rates are test-design choices, not estimates of Indian lending or fraud prevalence.
- The detector scores a whole file in one batch, like the starter baseline. It does not score each application using only earlier applications.
- `score.py` implements the published metric locally; organiser tie handling may differ.
