# Demo video script (about 3 minutes 40 seconds)

## 0:00–0:25 — The problem

**Show:** Title card, then `testcases/applications.csv` header.

**Say:** “This project looks for coordinated loan applications before disbursal. The detector only uses fields in the published schema: application time, applicant details, an opaque device ID, an opaque SIM ID, an opaque payout-account hash, IFSC, amount, and channel. It does not use contacts, call logs, or SMS. The schema has no UPI-ID column, so payout-account hashes are the account-link signal.”

## 0:25–1:05 — Generate and score

**Show:** Terminal. Run the submitted detector command:

```text
python run.py --input testcases/applications.csv --output scores.csv --rings rings.json
```

**Say:** “The graph connects applications that reuse a device, SIM, payout account, or resolved identity. Common household and repeat-borrower patterns reduce evidence. A two-application cluster needs payout reuse plus device or SIM corroboration, and a same-person or same-surname/same-PIN pair is suppressed. The model adds a score to the graph rules. Labels are not passed to the detector.”

## 1:05–2:05 — Ring view

**Show:** Open `ringview/ring_view.html` generated with:

```text
python ringview/make_ring_view.py --applications testcases/applications.csv --rings rings.json --scores scores.csv --output ringview/ring_view.html
```

Select one ring with a shared payout account and device. Point out the reason, score, shared-entity graph, timeline, and member rows.

**Say:** “An analyst can see why these rows were grouped and which entities connect them. Values are masked in the graph view to make the relationship visible without displaying the full opaque identifier.”

## 2:05–2:45 — Evaluation

**Show:** `report/results_table.md`, then terminal output from `score.py`.

**Say:** “On the submitted synthetic file, the local scorer reports 98.8 out of 100. One of the two payout-only pairs remains unflagged because an honest joint account has the same visible pattern. A second random seed from this same generator scored 97.2. The leave-one-family-out average on ten fresh synthetic files is 91.5.”

## 2:45–3:40 — Misses and limits

**Show:** The account-pairs and timing-burst rows in `report/held_out_report.md`; finish on `ASSUMPTIONS.md`.

**Say:** “The hard misses are rings connected only by isolated account pairs, and small bursts with no shared entity. In the held-out account-pairs family, ring recall is zero; in the timing-burst family, final row recall is 0.466. These figures are generated-data results, not production performance. Fraud prevalence and honest sharing rates are stress-test choices. The centre PIN mappings and public sources are documented, and IFSC-shaped values are synthetic.”
