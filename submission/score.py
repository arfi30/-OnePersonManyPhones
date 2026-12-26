#!/usr/bin/env python3
"""Local scorer for PS-02, written from the formula in the starter-kit README.

    python score.py --applications applications.csv --labels labels.csv --scores scores.csv

    score = 50 x recall at a 2% false-positive rate
          + 25 x ring precision + 25 x ring recall
    A predicted cluster matches a true ring when their Jaccard overlap is 0.5 or more.

This is our own reading of the formula, not the organisers' scorer. Details they have not
published (how ties at the threshold are broken, for example) may differ slightly.
"""
import argparse
import csv
from collections import defaultdict


def read(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def evaluate(app_ids, labels, scores):
    true_ring = {r['application_id']: r['ring_id'] for r in labels}
    score = {r['application_id']: float(r['fraud_score']) for r in scores}
    assert set(score) == set(app_ids), 'scores.csv must have exactly one row per application'

    honest = sorted((score[i] for i in app_ids if i not in true_ring), reverse=True)
    allowed = int(0.02 * len(honest))                 # honest rows we may flag
    threshold = honest[allowed] if allowed < len(honest) else -1.0
    caught = [i for i in true_ring if score[i] > threshold]
    recall = len(caught) / len(true_ring)

    truth, pred = defaultdict(set), defaultdict(set)
    for i, r in true_ring.items():
        truth[r].add(i)
    for r in scores:
        if r.get('ring_id'):
            pred[r['ring_id']].add(r['application_id'])

    def jaccard(a, b):
        return len(a & b) / len(a | b)

    matched_pred = sum(1 for p in pred.values() if any(jaccard(p, t) >= 0.5 for t in truth.values()))
    matched_true = {r for r, t in truth.items() if any(jaccard(p, t) >= 0.5 for p in pred.values())}
    ring_precision = matched_pred / len(pred) if pred else 0.0
    ring_recall = len(matched_true) / len(truth)
    return {'recall_at_2pct_fpr': recall, 'ring_precision': ring_precision,
            'ring_recall': ring_recall,
            'score': 50 * recall + 25 * ring_precision + 25 * ring_recall,
            'caught': set(caught), 'matched_rings': matched_true,
            'predicted_clusters': len(pred), 'true_rings': len(truth)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--applications', required=True)
    ap.add_argument('--labels', required=True)
    ap.add_argument('--scores', required=True)
    a = ap.parse_args()
    apps = [r['application_id'] for r in read(a.applications)]
    res = evaluate(apps, read(a.labels), read(a.scores))
    print('recall at 2%% FPR : %.3f' % res['recall_at_2pct_fpr'])
    print('ring precision   : %.3f  (%d predicted clusters)' % (res['ring_precision'], res['predicted_clusters']))
    print('ring recall      : %.3f  (%d of %d true rings)' % (res['ring_recall'], len(res['matched_rings']), res['true_rings']))
    print('score            : %.1f / 100' % res['score'])


if __name__ == '__main__':
    main()
