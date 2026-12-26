# Assumptions and sources

This repository contains two distinct synthetic generators. `generate_dataset.py` creates the submitted 5,000-row dataset. `training_data.py` creates synthetic training and held-out evaluation files. Their attack-family names and scenario designs differ; the 12 rows in `report/held_out_report.md` are the 12 families in `training_data.py`, while the submitted dataset has 8 families. Neither generator uses customer data or copies records from public datasets.

## Public constraints and formats

| Design choice | Basis and scope |
|---|---|
| Disbursement account is the key ring link | The challenge brief asks us to model reuse of the borrower's payout account. RBI's Digital Lending Directions, 2025 say loan disbursement is to the borrower's bank account, with specified exceptions. This supports the challenge premise; it does not establish how often real fraud rings reuse accounts. [RBI Digital Lending Directions, 2025](https://www.rbi.org.in/scripts/FS_Notification.aspx?Id=12848) |
| No contacts, call logs, or SMS | These fields are absent from both generators. RBI says digital lending apps should desist from accessing phone resources including contacts and call logs; Google Play restricts personal-loan apps' access to sensitive data and tightly restricts SMS/call-log permissions. We use no such data. [RBI directions](https://www.rbi.org.in/scripts/FS_Notification.aspx?Id=12848), [Google Play financial-services policy](https://support.google.com/googleplay/android-developer/answer/9876821?hl=en-IN), [Google Play SMS and Call Log policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en) |
| Indian postal-code shape and centre tiers | The generator now uses 40 named towns in Assam, Meghalaya, Tripura, Nagaland, Mizoram, Bihar, and Jharkhand. Each selected PIN maps to its named postal centre; the centre is assigned RBI Tier 2, 3, or 4 from Census 2011 population bands. The precise mapping is in `pin_code_reference.csv`. PINs are six digits. [India Post PIN definition](https://www.indiapost.gov.in/VAS/DOP_PDFFiles/IP_19122024_Regulations.pdf), [India Post PIN directory](https://data.gov.in/resource/all-india-pincode-directory-till-last-month), [Census Population Finder](https://www.censusindia.gov.in/census.website/data/population-finder), [RBI tier population bands](https://www.rbi.org.in/Scripts/PublicationsView.aspx?id=22350) |
| IFSC shape | The submitted generator makes 11-character branch-shaped codes using a four-letter bank prefix, zero in position five, and six numeric branch characters. They are synthetic and not validated against live branches. [RBI NEFT FAQ, IFSC definition](https://www.rbi.org.in/scripts/FS_FAQs.aspx?Id=60&fn=9) |
| Application columns | The checked-in challenge schema is `application_id, ts, name, dob, pin_code, device_id, sim_hash, payout_account_hash, ifsc, amount, channel`. It has no UPI-ID column, so we keep the published schema and model the payout account using its opaque hash. |
| Loan ticket limits | ₹1,000–₹50,000 is the range specified in the challenge brief. Values are synthetic; they are not intended to represent a lender's product or observed loan distribution. |

## Synthetic stress-test choices

The numerical rates below are generator settings, not estimates of Indian lending or fraud prevalence. No reliable public source provides the exact rates for these synthetic scenarios. The source for the allowed ring-member range is the challenge brief; the selected values inside that range are our test-design choices.

| Setting | Submitted test set (`generate_dataset.py`) | Training/held-out generator (`training_data.py`) | Why this value is used |
|---|---|---|---|
| Applications | 5,000 | 5,000 per generated file | Required evaluation size for the submitted set; fixed training-file size for comparable experiments. |
| Ring prevalence | 300 / 5,000 = 6% | Seeded uniformly from 2% to 10% | Submitted 6% is within the brief's 2%–10% label rule. Training varies prevalence to reduce reliance on one rate. Neither is a real-world base rate. |
| Ring count and size | 20 rings; sizes 2–28, totaling 300 members | Seeded variable ring sizes, including small rings | Stress small and large connected structures; not a claim about real ring sizes. |
| Attack designs | 8 families listed in `testcases/README.md` | 12 families listed in `training_data.py` | Exercise shared-account, device, SIM, identity, timing, and chain patterns. All rings in the submitted set reuse a payout account as required by the challenge premise. |
| Timeline | 90 days from 2026-10-01 | Seeded 90-day windows | A bounded synthetic observation period that makes time-distance and burst features testable. |
| Hour and channel mix | Evening activity pattern; android/iOS/web weights 55%/25%/20% | Several seeded channel and clock mixes | Scenario variation only; these weights are not usage estimates. |
| Loan amount distribution | Bounded, right-skewed, rounded to ₹500; approximate median ₹11,500 | A small bounded amount pool | Keeps amounts within the brief's range while making amount alone a weak clue. No public product distribution was used. |
| Applicant ages | 21–65 | Seeded synthetic ages | A convenient adult range for test records, not a legal eligibility rule or population estimate. |
| Location pool | 40 PINs mapped to Tier 2–4 centres | Seeded random subset of the same 40 centres | Geographic variety for synthetic rows, with the centre-tier definition and mapping explicit and reproducible. Tier is a centre population band, not a claim that a PIN alone has a tier. |
| Bank/account identifiers | 12 bank prefixes and 5 synthetic branch-shaped IFSCs per prefix; opaque payout hashes | Seeded bank prefixes and account/branch sharing settings | Provides repeated and distinct entities for graph tests. The branch-shaped codes are not real or verified IFSCs. |
| Honest sharing | 70 family-like device groups, 45 shared-SIM groups, 40 shared-account groups; 100 repeat applicants, some changing device or SIM | Several seeded family-phone, shared-phone, shared-SIM, joint-account, and repeat rates | Creates hard negative cases so ordinary sharing is not automatically treated as fraud. These counts are stress choices, not prevalence estimates. |
| Ring timing | One coordinated-burst family; other attacks are spread over the generated window | Seeded pace and timing patterns, including a timing-burst family | Tests close and slow links. Timing is not used as the only ring connection in the submitted test-set generator. |

## Limitations

- The dataset is synthetic. Strong results here do not establish production performance or a real-world fraud base rate.
- The submitted test set has opaque payout-account hashes, not raw account numbers or UPI IDs. The identifier is intentionally stable within the synthetic file so entity reuse can be tested without exposing real financial identifiers.
- Device, SIM, and payout-account entity resolution is exact equality after trimming and lower-casing opaque IDs. Person resolution is the name/DOB rule documented in `run.py`.
- Attack-family holdout results come from the separate training generator and its 12 templates. They are not an independent test of the submitted generator, and the model/training design was informed by the submitted scenario patterns.
- Public dataset names in the README are not sources for synthetic records. No PaySim, AMLSim, Sparkov, or Elliptic records are used in this repository.
