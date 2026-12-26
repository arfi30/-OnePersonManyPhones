# Held-out results by attack family

For each family: trained on 24 files containing every other family, tested on 6 files (5,000 rows each) containing only that family. "Rules" is run.py without the model; "final" is rules plus model, as submitted. Recall is at a 2% false-positive rate; ring precision and recall use Jaccard 0.5; score is the kit formula. All data comes from our own generator.

| Held-out family | Recall, rules | Recall, final | Ring precision, rules | Ring precision, final | Ring recall, rules | Ring recall, final | Score, rules | Score, final |
|---|---|---|---|---|---|---|---|---|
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

## Final model on 10 fresh files with all families

| Scoring | Recall | Ring precision | Ring recall | Score |
|---|---|---|---|---|
| rules | 0.873 | 0.806 | 0.799 | 83.8 |
| final | 0.971 | 0.921 | 0.798 | 91.5 |

## Features the final model leans on most

rule_score (67%), best_link (10%), burst_surprise (7%), cluster_score (5%), partners (1%), all_links (1%), device_span_h (1%), account_surnames (1%)
