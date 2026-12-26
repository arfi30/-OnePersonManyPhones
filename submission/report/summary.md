# PS-02 One Person, Many Phones

This project detects coordinated synthetic loan applications by linking shared devices, SIMs, payout accounts, and resolved identities. It combines graph rules, timing signals, and a LightGBM score, and includes an analyst ring view.

The submitted set has 5,000 applications, 300 labelled ring members, 20 rings, and 8 attack families. Its local score is 98.8/100: 1.000 recall at 2% FPR, 1.000 ring precision, and 0.950 ring recall. A second generator seed scores 97.2/100. A separate leave-one-family-out test averages 91.5/100 across 10 fresh synthetic files. Account-pair-only and timing-only rings remain difficult.

All records are synthetic. Tier 2-4 PIN centre mappings and sources are documented in `ASSUMPTIONS.md` and `pin_code_reference.csv`. The fixed schema has no UPI-ID field, so payout accounts use opaque hashes.
