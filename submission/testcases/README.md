# PS-02 Synthetic Dataset

Generator seed: 20261217.

## Attack families
Attack family: shared_payout_only
A payout account is shared; devices and SIMs differ.
Attack family: shared_payout_device
A payout account and device are shared.
Attack family: shared_payout_sim
A payout account and SIM are shared.
Attack family: shared_payout_coordinated_burst
A payout account is reused in a short application burst.
Attack family: paired_payout_accounts_device_chain
Accounts are shared in pairs; devices link adjacent pairs.
Attack family: paired_payout_accounts_sim_chain
Accounts are shared in pairs; SIMs link adjacent pairs.
Attack family: multi_account_overlap_chain
Multiple pair-shared accounts are linked by devices and SIMs.
Attack family: shared_payout_identity_variants
A payout account is reused with small name/DOB variations.

## Generation details
- 5000 applications: 4700 genuine and 300 fraud members.
- 20 rings; sizes: [2, 2, 3, 3, 12, 14, 15, 15, 15, 16, 16, 16, 18, 19, 20, 20, 21, 23, 24, 26].
- Genuine device, SIM and payout sharing groups are randomly selected.
- Some genuine applicants repeat and may change devices or SIMs.
- Genuine activity has uneven hourly and channel distributions.
- Loan amounts are bounded and right-skewed; fraud amounts overlap genuine amounts.
- Fraud timelines include bursts, short clusters and multi-week activity.
- Every ring reuses at least one payout account; timing is not its only link.
- IFSC-shaped values are synthetic, not verified branches.
- PINs map to named RBI Tier 2-4 centres using Census 2011 bands; see `../pin_code_reference.csv`.
- The published schema has no UPI-ID field; payout accounts use opaque hashes.
- Synthetic patterns are stress-test choices, not prevalence estimates.

## File handling
- applications.csv is detector input; labels.csv is evaluation-only.
- Private generation truth must never be given to run.py.

Synthetic challenge data only; not a production fraud model.
