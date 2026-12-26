# PS-02 · One Person, Many Phones

Score each loan application for fraud and group the applications that belong to the same ring.

## Input: `applications.csv` (columns in this order)

```
application_id,ts,name,dob,pin_code,device_id,sim_hash,payout_account_hash,ifsc,amount,channel
A00001,2026-10-01T17:50:00,Rupali Das,1974-11-15,781039,d_a2db2c2268f9b9a3,6ef161779f0fd862,3aa9ac4c580dd89d,IDIB0283478,1000,android
```

| Column | Rule |
| --- | --- |
| `application_id` | 1–40 letters, digits, `-` or `_`; unique |
| `ts` | ISO date-time; all rows within one 90-day window |
| `name` | free text (synthetic) |
| `dob` | ISO date |
| `pin_code` | 6 digits, not starting with 0 |
| `device_id`, `sim_hash`, `payout_account_hash` | opaque identifiers, never empty |
| `ifsc` | 4 letters, `0`, 6 letters or digits (e.g. `SBIN0001234`) |
| `amount` | rupees, 1,000 to 50,000 |
| `channel` | `android`, `ios` or `web` |

Only data a compliant lending app may collect: no contacts, call logs or SMS.

## Labels: `labels.csv` (your test set only; never given to `run.py`)

```
application_id,ring_id
A00011,R1
```

One row per ring member; applications not in a ring are absent.

## Output: `scores.csv`

```
application_id,fraud_score,ring_id
A00011,0.9200,G7
```

One row per application. `fraud_score` from 0 to 1. `ring_id` is your cluster label, or blank.

## Your test set is valid when

Exactly 5,000 rows · ring members are 2% to 10% of rows · at least 3 rings · at least 2 attack families, each
declared in `testcases/README.md` on its own line starting `Attack family:` · ids unique · every labelled id is in
`applications.csv`.

## Score on one dataset (0–100)

* recall at a 2% false-positive rate (the threshold is set on the scored file)
* ring precision and ring recall: a predicted cluster matches a true ring when their Jaccard overlap is 0.5 or more

`score = 50 × recall + 25 × ring precision + 25 × ring recall`

## Public data and methods to study (do not copy; generate your own)

* PaySim: https://www.kaggle.com/datasets/ealaxi/paysim1
* IBM AMLSim (money-laundering simulator): https://github.com/IBM/AMLSim
* Sparkov transaction generator: https://github.com/namebrandon/Sparkov_Data_Generation
* Elliptic graph dataset, for graph methods: https://www.kaggle.com/datasets/ellipticco/elliptic-data-set
* Faker (`en_IN`) and indic-faker: https://faker.readthedocs.io/ · https://pypi.org/project/indic-faker/
* The regulator's digital lending directions and the Google Play financial-services policy, for what an app may collect

## In this folder

* `sample/`: 200 invented applications with 3 rings in 2 families (a shared payout account; one phone with fresh SIMs
  and slightly changed names). Format only; your test set needs 5,000 rows.
* `template/`: a repository you can copy, with a baseline `run.py` that links exact matches on device, SIM or account.
  Any ring that changes one identifier escapes it.

## Completed submission

See [submission/README.md](submission/README.md) for the detector, test set, assumptions, and reports.

\n