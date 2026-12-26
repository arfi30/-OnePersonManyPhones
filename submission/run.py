#!/usr/bin/env python3
"""PS-02 One Person, Many Phones: bipartite-graph ring detector.

    python run.py --input applications.csv --output scores.csv [--rings rings.json] [--no-model]

Reads applications.csv (no labels) and writes scores.csv with one row per application:
application_id, fraud_score (0 to 1), ring_id (cluster label or blank). The optional
--rings file lists every flagged cluster with its score, members, shared entities and a
plain-language reason; the ring view reads it.

HOW IT WORKS
  1. Entity resolution gives every application a device, SIM, account and person.
  2. A bipartite graph links applications (left) to those entities (right).
  3. Each pair of applications that shares an entity gets an evidence weight. The weight
     looks at what is shared, how unusual that much sharing is in THIS file, how close
     in time the two applications are, and whether an honest explanation fits.
  4. Pairs with strong evidence are joined into clusters (connected components; a very
     large one is split with Louvain community detection on the bipartite graph).
  5. Each cluster is scored and confident clusters get a ring_id. Pairs need corroborating
     shared payout + device/SIM evidence and must not look like one borrower or a same-surname,
     same-PIN household.
     Separately, a tight crowd of applications (far more in a few minutes than the
     file's usual rate for that hour and day) that nothing else explains becomes a
     timing-only ring, and crowded applications score a little higher.
  6. Each application gets a rule score from its links, its cluster and its timing, and
     a fraud probability from the LightGBM model in models/model.txt, which reads 47 graph features.
     The final fraud_score is 30% rule score and 70% model probability. A small cluster
     (five identities or fewer) whose members the model rates as honest loses its ring_id.

ENTITY RESOLUTION RULE
  Device, SIM, account: the identifiers are opaque hashes, so two are the same only
    when they are identical after trimming spaces and lower-casing.
  Person: two applications are the same person when BOTH hold:
    a) dates of birth are within 3 days, or have day and month swapped; and
    b) names match at 0.85 or more, comparing word by word in any order, where an
       initial matches a word with the same first letter ("R. Kalita" = "Ramesh
       Kalita"), misspelt words must keep their first letter ("Rmesh" = "Ramesh",
       but "Ajay" is not "Sanjay"), and at least one full word must match closely.
    The rule is transitive: if A = B and B = C then A, B and C are one person.

HONEST EXPLANATIONS THAT LOWER THE EVIDENCE
  Repeat borrower: the same name and date of birth paying out to the same account.
    A new phone or SIM adds only a little.
  Family or joint account: different people with the same surname and pin code,
    sharing something that at most 4 people use. Sharing is counted in people, so one
    person applying three times does not make a phone look busy.
  Sharing that is common in the file, or spread over weeks, also counts for less.
  Chance look-alikes: a similar identity with nothing else in common only counts when
    the two applications are closer in time than chance would explain; the window is
    at most 14 days and shrinks when the name is common in the file.

LATENCY BUDGET
  5,000 applications in under 10 seconds on one CPU core, no GPU, no network,
  including loading the model. The measured time is printed to stderr on every run.

THE MODEL
  models/model.txt is a LightGBM model trained by train.py on files from training_data.py. Its
  features describe sharing and timing only (how many applications use this phone, how
  unusual that is in this file, hours to the nearest linked application, and so on).
  It never sees names, amounts, pin codes, channels or raw identifiers. If the model file or
  LightGBM is missing, run.py still works and writes the rule scores (--no-model forces
  that). ring_id always starts from the graph clusters; the model can only remove one.

SCORING MODE
  The whole file is scored in one batch, as the baseline does. No labels are used.
"""
import argparse
import csv
import json
import math
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from bisect import bisect_left, bisect_right
from itertools import combinations
from pathlib import Path

import networkx as nx

# ---------------------------------------------------------------- settings
DOB_WINDOW_DAYS = 3        # person rule: dates of birth this close can be one person
NAME_MATCH = 0.85          # person rule: minimum name similarity
BASE = {'account': 0.60, 'device': 0.45, 'sim': 0.45}   # evidence for sharing each entity
STRONG = 0.35              # pairs at or above this weight are joined into clusters
FAMILY_MAX = 4             # the family explanation only fits this many people or fewer
FAMILY_DISCOUNT = 0.5
RING_MIN_SIZE = 3          # ordinary ring clusters need at least three identities
RING_MIN_SCORE = 0.30
PAIR_RING_MIN_SCORE = 0.16 # corroborated two-person rings need less aggregate evidence
HUB_CAP = 80               # entities bigger than this are linked in time order, not all pairs
COMMON_SHARE = 0.20        # an entity used by this share of the file tells us nothing
CHANCE_BUDGET = 0.003      # chance look-alike links we accept, per application
CHAIN_BOOST = 1.6          # links of a chain are multiplied by this ...
CHAIN_FLOOR = 0.40          # ... and never fall below this
BURST_WINDOWS_H = (0.25, 1.0)   # half-widths of the time windows checked for crowding
BURST_MIN = 5.0            # surprise (-log10 chance) for an application to count as crowded
BURST_RING_SIZE = 6        # a timing-only ring needs at least this many applications
MODEL_WEIGHT = 0.7         # share of the final fraud_score that comes from the model
MODEL_VETO = 0.3           # small clusters whose members average below this lose their ring_id
MODEL_VETO_MAX = 5          # the model can only veto clusters of this many identities or fewer
ENTITY_TYPES = ('device', 'sim', 'account', 'person')
MODEL_FILE = Path(__file__).with_name('models') / 'model.txt'  # written by train.py


# ---------------------------------------------------------------- loading and cleaning
def clean_id(v):
    return (v or '').strip().lower()


def name_tokens(v):
    letters = ''.join(ch if ch.isalpha() else ' ' for ch in (v or '').casefold())
    return tuple(letters.split())


def parse_ts(v):
    try:
        t = datetime.fromisoformat((v or '').strip().replace('Z', '+00:00'))
        if t.tzinfo is not None:
            t = t.astimezone(timezone.utc).replace(tzinfo=None)
        return t
    except ValueError:
        return None


def parse_dob(v):
    try:
        return date.fromisoformat((v or '').strip()[:10])
    except ValueError:
        return None


def load(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return prepare(list(csv.DictReader(f)))


def prepare(rows):
    """Clean raw rows (dicts in the kit schema) into the fields the detector uses."""
    apps = []
    for r in rows:
        tokens = name_tokens(r.get('name'))
        apps.append({
            'id': r['application_id'],
            'ts': parse_ts(str(r.get('ts') or '')),
            'tokens': tokens,
            'name': ' '.join(tokens),
            'surname': tokens[-1] if len(tokens) > 1 and len(tokens[-1]) > 1 else None,
            'dob': parse_dob(str(r.get('dob') or '')),
            'pin': clean_id(str(r.get('pin_code') or '')),
            'device': clean_id(r.get('device_id')),
            'sim': clean_id(r.get('sim_hash')),
            'account': clean_id(r.get('payout_account_hash')),
            'ifsc': clean_id(r.get('ifsc')).replace(' ', ''),
        })
    return apps


# ---------------------------------------------------------------- entity resolution: person
def token_sim(x, y):
    """Similarity of two name words, and whether both are full words (not initials)."""
    if len(x) == 1 or len(y) == 1:
        return (0.85 if x[0] == y[0] else 0.0), False
    if x == y:
        return 1.0, True
    if x[0] != y[0]:
        return 0.0, True
    return SequenceMatcher(None, x, y).ratio(), True


def name_sim(ta, tb, cache={}):
    """0 to 1. Word order is ignored; an initial can stand for a word."""
    if not ta or not tb:
        return 0.0
    key = (ta, tb) if ta <= tb else (tb, ta)
    if key in cache:
        return cache[key]
    short, long_ = sorted((ta, tb), key=len)
    used, total, full_match = set(), 0.0, False
    for x in short:
        best, best_j, best_full = 0.0, None, False
        for j, y in enumerate(long_):
            if j not in used:
                s, full = token_sim(x, y)
                if s > best:
                    best, best_j, best_full = s, j, full
        if best_j is not None:
            used.add(best_j)
        total += best
        full_match = full_match or (best_full and best >= 0.8)
    sim = total / len(short) - 0.03 * (len(long_) - len(short))
    cache[key] = sim if full_match else 0.0
    return cache[key]


def candidate_dobs(d):
    """Every date of birth that the person rule treats as compatible with d."""
    out = {d + timedelta(days=k) for k in range(-DOB_WINDOW_DAYS, DOB_WINDOW_DAYS + 1)}
    try:
        out.add(date(d.year, d.day, d.month))       # day and month swapped
    except ValueError:
        pass
    return out


def resolve_persons(apps):
    """Union-find over the person rule. Sets app['person'] to a shared person id."""
    parent = list(range(len(apps)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    by_dob = defaultdict(list)
    for i, a in enumerate(apps):
        if a['dob'] and a['tokens']:
            by_dob[a['dob']].append(i)
    for i, a in enumerate(apps):
        if not (a['dob'] and a['tokens']):
            continue
        initials = {t[0] for t in a['tokens']}
        for d in candidate_dobs(a['dob']):
            bucket = by_dob.get(d, ())
            crowded = len(bucket) > 300            # guard against one dob used everywhere
            for j in bucket:
                if j <= i:
                    continue
                b = apps[j]
                if crowded and b['name'] != a['name']:
                    continue
                if initials.isdisjoint(t[0] for t in b['tokens']):
                    continue
                if name_sim(a['tokens'], b['tokens']) >= NAME_MATCH:
                    parent[find(i)] = find(j)
    for i, a in enumerate(apps):
        a['person'] = 'p%d' % find(i)


def set_lookalike_windows(apps):
    """Two strangers can share a common name and nearly the same date of birth. For each
    application, work out how many such chance look-alikes this file should contain, and
    from that the time window (app['window_h'], in hours) inside which a similar identity
    with nothing else in common still counts as evidence. Common names get a short window.
    """
    dobs = [a['dob'] for a in apps if a['dob']]
    times = [a['ts'] for a in apps if a['ts']]
    dob_days = max(365, (max(dobs) - min(dobs)).days + 1) if dobs else 365
    span_h = max(24.0, (max(times) - min(times)).total_seconds() / 3600) if len(times) > 1 else 2160.0
    same_name = Counter(tuple(sorted(a['tokens'])) for a in apps)
    by_initials = defaultdict(list)
    for a in apps:
        by_initials[tuple(sorted(t[0] for t in a['tokens']))].append(
            {t for t in a['tokens'] if len(t) > 1})
    for a in apps:
        full = {t for t in a['tokens'] if len(t) > 1}
        if len(full) == len(a['tokens']):
            n = same_name[tuple(sorted(a['tokens']))]
        else:                                       # "A. Sharma" can be any A... Sharma
            n = sum(1 for other in by_initials[tuple(sorted(t[0] for t in a['tokens']))]
                    if full <= other)
        lookalikes = (n - 1) * (2 * DOB_WINDOW_DAYS + 1) / dob_days
        a['window_h'] = 336.0 if lookalikes <= 0 else \
            min(336.0, max(6.0, CHANCE_BUDGET * span_h / (2 * lookalikes)))


# ---------------------------------------------------------------- bipartite graph
def build_bipartite(apps):
    """Applications on one side, entities (device, SIM, account, person) on the other."""
    B = nx.Graph()
    for i, a in enumerate(apps):
        B.add_node(('app', i), bipartite=0)
        for t in ENTITY_TYPES:
            if a[t]:
                B.add_node((t, a[t]), bipartite=1)
                B.add_edge(('app', i), (t, a[t]))
    return B


def users(B, node, apps):
    """How many different identities (name and date of birth) use this phone, SIM or account.
    One person applying three times counts once. For a person node: its applications."""
    members = [m[1] for m in B.neighbors(node)]
    if node[0] == 'person':
        return len(members)
    return len({(apps[i]['name'], apps[i]['dob']) for i in members})


def degree_surprise(B, apps):
    """How unusual is an entity with k users, for its type, in this file?
    Returns surprise(type, k) = log10(1 / share of that type's entities with k or more users).
    """
    tails = {}
    for t in ENTITY_TYPES:
        degs = sorted(users(B, n, apps) for n in B if n[0] == t)
        total = len(degs)
        counts = Counter(degs)
        at_least, running = {}, total
        for k in sorted(counts):
            at_least[k] = running
            running -= counts[k]
        tails[t] = {k: math.log10(total / v) for k, v in at_least.items()}
    return lambda t, k: tails[t].get(k, 0.0)


def shared_pairs(B, apps, surprise):
    """For every pair of applications that shares an entity: {type: (users, surprise)}."""
    n = len(apps)
    pairs = defaultdict(dict)
    for node in B:
        t = node[0]
        if t == 'app':
            continue
        k = B.degree(node)
        if k < 2 or (n >= 50 and k > COMMON_SHARE * n):
            continue
        members = sorted(m[1] for m in B.neighbors(node))
        if k <= HUB_CAP:
            todo = combinations(members, 2)
        else:                                       # huge hub: link neighbours in time
            members.sort(key=lambda i: (apps[i]['ts'] or datetime.min, i))
            todo = ((min(a, b), max(a, b)) for x, a in enumerate(members)
                    for b in members[x + 1:x + 9])
        k_users = users(B, node, apps)
        info = (k_users, surprise(t, k_users))
        for pair in todo:
            pairs[pair][t] = info
    return pairs


# ---------------------------------------------------------------- pair evidence
def hours_apart(a, b):
    if a['ts'] is None or b['ts'] is None:
        return None
    return abs((a['ts'] - b['ts']).total_seconds()) / 3600


def pair_weight(a, b, shared):
    """Evidence (0 to 1.5) that applications a and b belong to the same ring, and the kind
    of link: 'repeat' (repeat borrower), 'person' (similar identity), 'family', or 'shared'."""
    gap = hours_apart(a, b)
    same = {t: t in shared for t in ('device', 'sim', 'account')}

    if 'person' in shared:
        # One person applying more than once. A consistent identity is honest;
        # a changed name spelling or a fresh device, SIM or account is not.
        exact = a['name'] == b['name'] and a['dob'] == b['dob']
        changed = sum(1 for v in same.values() if not v)
        if repeat_borrower(a, b, shared):
            return 0.05 + 0.10 * changed, 'repeat'      # perhaps with a new phone or SIM
        w = 0.30 * changed + (0.0 if exact else 0.40)
        if changed == 3:      # nothing shared but a similar identity: needs to be close in time
            window = min(a['window_h'], b['window_h'])
            if gap is not None and gap > window:
                return min(0.30, w * 0.25), 'person'            # may be two real people
            f = 1.0 if gap is None or gap <= 0.2 * window else 0.7
        else:
            f = 1.0 if gap is None else 1.2 if gap <= 24 else 1.0 if gap <= 168 else 0.8
        k_person = shared['person'][0]
        return min(1.5, w * f * min(1.5, 1 + 0.25 * (k_person - 2))), 'person'

    # Different people sharing a device, SIM or account.
    w = 0.0
    for t in ('account', 'device', 'sim'):
        if same[t]:
            w += BASE[t] * min(1.5, shared[t][1] / 2)           # rarer sharing counts more
    kind = 'shared'
    if same['account'] and a['ifsc'] and b['ifsc'] and a['ifsc'] != b['ifsc']:
        w += 0.15                                               # one account, two branches
    elif (a['surname'] and a['surname'] == b['surname'] and a['pin'] == b['pin']
          and max(v[0] for v in shared.values()) <= FAMILY_MAX):
        w *= FAMILY_DISCOUNT                                    # family or joint account
        kind = 'family'
    f = 1.0 if gap is None else 1.3 if gap <= 24 else 1.0 if gap <= 168 else 0.6 if gap <= 504 else 0.4
    return min(1.5, w * f), kind


def repeat_borrower(a, b, shared):
    """The same name and date of birth paying out to the same account."""
    return ('person' in shared and 'account' in shared
            and a['name'] == b['name'] and a['dob'] == b['dob'])


def boost_chains(pairs, weights, kinds):
    """A chain is a ring where each phone or account is used only twice: A shares a phone
    with B, B shares an account with C. Each link alone looks like honest sharing, but an
    application linked to two partners in two different ways is unusual, so its links
    are strengthened, however far apart in time they are (chains are often slow).
    A repeat borrower's own applications and family links never count as a chain."""
    ways = defaultdict(set)
    hard = {}                       # the device, SIM or account types each pair shares
    for pair, kind in kinds.items():
        signature = tuple(sorted(t for t in pairs[pair] if t != 'person'))
        if signature and kind not in ('repeat', 'family'):
            hard[pair] = signature
            ways[pair[0]].add(signature)
            ways[pair[1]].add(signature)
    bridges = {i for i, s in ways.items() if len(s) >= 2}
    for (i, j) in hard:
        if i in bridges or j in bridges:
            weights[(i, j)] = min(1.5, max(weights[(i, j)] * CHAIN_BOOST, CHAIN_FLOOR))
    return bridges


# ---------------------------------------------------------------- timing bursts
def poisson_tail(c, lam):
    """P(X >= c) for a Poisson count with mean lam, summed directly so tiny tails stay exact."""
    if c <= 0:
        return 1.0
    if lam <= 0:
        return 0.0
    term = math.exp(-lam + c * math.log(lam) - math.lgamma(c + 1))
    total, k = 0.0, c
    while term > total * 1e-12 and k < c + 500:
        total += term
        k += 1
        term *= lam / k
    return min(1.0, total)


def burst_surprise(apps):
    """How crowded is the time around each application, compared with this file's usual
    rate for that hour of day and that day? Returns one surprise value per application:
    -log10 of the chance of seeing that many applications so close together.

    Applications stamped with the identical second are counted once, so a pile of rows
    sharing one timestamp (a data artefact) is not treated as a burst."""
    stamps = sorted({a['ts'] for a in apps if a['ts']})
    if len(stamps) < 20:
        return [0.0] * len(apps)
    first = stamps[0]
    secs = [(t - first).total_seconds() for t in stamps]
    n_days = max(1.0, secs[-1] / 86400)
    by_hour, by_day = Counter(t.hour for t in stamps), Counter((t - first).days for t in stamps)
    mean_day = len(stamps) / (max(by_day) + 1)
    out = []
    for a in apps:
        if not a['ts']:
            out.append(0.0)
            continue
        t, h = (a['ts'] - first).total_seconds(), a['ts'].hour
        per_hour = (by_hour[(h - 1) % 24] + by_hour[h] + by_hour[(h + 1) % 24]) / 3 / n_days
        busy_day = max(1.0, by_day[(a['ts'] - first).days] / mean_day)
        best = 0.0
        for half in BURST_WINDOWS_H:
            c = bisect_right(secs, t + half * 3600) - bisect_left(secs, t - half * 3600) - 1
            p = poisson_tail(c, per_hour * 2 * half * busy_day)
            best = max(best, -math.log10(max(p, 1e-300)))
        out.append(best)
    return out


def burst_groups(apps, surprise):
    """Runs of very crowded applications, each within 30 minutes of the next."""
    hot = sorted((apps[i]['ts'], i) for i, s in enumerate(surprise) if s >= BURST_MIN and apps[i]['ts'])
    groups, current = [], []
    for ts, i in hot:
        if current and (ts - apps[current[-1]]['ts']).total_seconds() > 1800:
            groups.append(current)
            current = []
        current.append(i)
    if current:
        groups.append(current)
    return groups


# ---------------------------------------------------------------- clusters
def split_large(members, apps):
    """Split one very large component with Louvain community detection, run on the
    bipartite graph of its applications and the entities they share. A ring built around
    one account stays whole (it is a star around that account); two rings joined by a
    single shared phone come apart."""
    H = nx.Graph()
    for i in members:
        H.add_node(('app', i))
        for t in ENTITY_TYPES:
            if apps[i][t]:
                H.add_edge(('app', i), (t, apps[i][t]))
    H.remove_nodes_from([n for n in H if n[0] != 'app' and H.degree(n) < 2])
    parts = nx.community.louvain_communities(H, seed=0)
    return [c for c in ({n[1] for n in p if n[0] == 'app'} for p in parts) if c]


def find_clusters(apps, weights):
    """Connected components over strong pairs; very large components are split."""
    G = nx.Graph()
    G.add_weighted_edges_from((i, j, w) for (i, j), w in weights.items() if w >= STRONG)
    clusters = []
    split_above = max(60, int(0.03 * len(apps)))
    for comp in nx.connected_components(G):
        if len(comp) > split_above:
            clusters.extend(split_large(comp, apps))
        else:
            clusters.append(set(comp))
    return G, clusters


def describe(members, apps):
    """Shared entities and a one-sentence reason, for the ring view."""
    shared = []
    for t in ENTITY_TYPES:
        for value, c in Counter(apps[i][t] for i in members).most_common():
            if c >= 2:
                shared.append({'type': t, 'id': value, 'applications': c,
                               'application_ids': [apps[i]['id'] for i in sorted(members)
                                                   if apps[i][t] == value]})
    times = sorted(apps[i]['ts'] for i in members if apps[i]['ts'])
    span_h = (times[-1] - times[0]).total_seconds() / 3600 if len(times) > 1 else 0
    span = '%.0f minutes' % (span_h * 60) if span_h < 2 else \
        '%.0f hours' % span_h if span_h < 48 else '%.0f days' % (span_h / 24)
    parts = ['%d applications' % len(members),
             '%d different names' % len({apps[i]['name'] for i in members})]
    for t, label in (('account', 'payout account'), ('device', 'phone'), ('sim', 'SIM')):
        c = sum(1 for s in shared if s['type'] == t)
        if c:
            parts.append('%d shared %s%s' % (c, label, 's' if c > 1 else ''))
    reused = sum(c for c in Counter(apps[i]['person'] for i in members).values() if c >= 2)
    if reused:
        parts.append('%d reuse an identity with small changes' % reused)
    return shared, ', '.join(parts) + ', within ' + span


def pair_ring_eligible(members, apps):
    """Allow a two-person ring only with payout plus device/SIM corroboration.

    Shared payout alone is too ambiguous for couples and joint accounts. We also
    suppress a pair that resolves to the same person or matches the detector's
    simple household explanation (same surname and PIN).
    """
    if len(members) != 2:
        return False
    i, j = sorted(members)
    a, b = apps[i], apps[j]
    if not a['account'] or a['account'] != b['account']:
        return False
    if a['person'] == b['person']:
        return False
    corroborated = ((a['device'] and a['device'] == b['device']) or
                    (a['sim'] and a['sim'] == b['sim']))
    if not corroborated:
        return False
    same_household = bool(a['surname'] and a['surname'] == b['surname'] and
                          a['pin'] and a['pin'] == b['pin'])
    return not same_household


# ---------------------------------------------------------------- features for the model
NAN = float('nan')
ENTITY_STATS = ('k', 'surprise', 'persons', 'surnames', 'pins', 'span_h', 'gap_h')
FEATURES = (['rule_score', 'best_link', 'all_links', 'partners', 'strong_partners',
             'cluster_size', 'cluster_score', 'cluster_span_h', 'cluster_name_ratio',
             'nearest_partner_h', 'chain_bridge', 'lookalike_window_h',
             'burst_surprise', 'burst_group_size']
            + ['%s_%s' % (t, f) for t in ENTITY_TYPES for f in ENTITY_STATS]
            + ['account_ifscs', 'person_names', 'person_devices', 'person_accounts', 'person_sims'])


def span_hours(times):
    return (max(times) - min(times)).total_seconds() / 3600 if len(times) > 1 else 0.0


def entity_features(B, apps, surprise):
    """Per application and entity type: how the entity it uses is shared in this file.
    Counts are small whole numbers or file-relative, never raw identifiers or amounts."""
    out = [dict() for _ in apps]
    for node in B:
        t = node[0]
        if t == 'app':
            continue
        members = [m[1] for m in B.neighbors(node)]
        k = len(members)
        group = [apps[i] for i in members]
        base = {'k': k, 'surprise': surprise(t, k), 'gap_h': NAN, 'span_h': 0.0,
                'persons': len({a['person'] for a in group}),
                'surnames': len({a['surname'] for a in group}),
                'pins': len({a['pin'] for a in group})}
        extra = {}
        if t == 'account':
            extra['account_ifscs'] = len({a['ifsc'] for a in group})
        if t == 'person':
            base['persons'] = extra['person_names'] = len({a['name'] for a in group})
            for other in ('device', 'account', 'sim'):
                extra['person_%ss' % other] = len({a[other] for a in group})
        timed = sorted((apps[i]['ts'], i) for i in members if apps[i]['ts'])
        if len(timed) > 1:
            base['span_h'] = span_hours([x[0] for x in timed])
        gaps = {}
        for x, (ts, i) in enumerate(timed):         # hours to the nearest other use of the entity
            near = [abs((ts - timed[y][0]).total_seconds()) / 3600
                    for y in (x - 1, x + 1) if 0 <= y < len(timed)]
            gaps[i] = min(near) if near else NAN
        for i in members:
            out[i][t] = dict(base, gap_h=gaps.get(i, NAN))
            out[i].update(extra)
    return out


def feature_rows(apps, B, surprise, weights, bridges, rule, best, total, cluster_of, burst, burst_size):
    ent = entity_features(B, apps, surprise)
    partners, strong, nearest = Counter(), Counter(), {}
    for (i, j), w in weights.items():
        gap = hours_apart(apps[i], apps[j])
        for x in (i, j):
            partners[x] += 1
            strong[x] += w >= STRONG
            if gap is not None:
                nearest[x] = min(nearest.get(x, gap), gap)
    rows = []
    for i, a in enumerate(apps):
        c = cluster_of.get(i)
        row = [rule[i], best[i], total[i], partners[i], strong[i],
               c['size'] if c else 1, c['score'] if c else 0.0,
               c['span_h'] if c else NAN, c['name_ratio'] if c else NAN,
               nearest.get(i, NAN), float(i in bridges), a['window_h'],
               burst[i], burst_size.get(i, 0)]
        for t in ENTITY_TYPES:
            e = ent[i].get(t)
            row += [e[f] for f in ENTITY_STATS] if e else [NAN] * len(ENTITY_STATS)
        row += [ent[i].get(f, NAN) for f in FEATURES[-5:]]
        rows.append(row)
    return rows


# ---------------------------------------------------------------- the model
def model_scores(rows, path=MODEL_FILE):
    """Fraud probability per application from the trained LightGBM model, or None when the
    model or its libraries are unavailable (run.py then falls back to the rule score)."""
    if not rows:
        return None
    if not Path(path).exists():
        print('no models/model.txt; falling back to rule scores', file=sys.stderr)
        return None
    try:
        import lightgbm
        import numpy
        booster = lightgbm.Booster(model_file=str(path))
        if booster.feature_name() != FEATURES:
            raise ValueError('models/model.txt was trained on a different feature list; rerun train.py')
        return [float(p) for p in booster.predict(numpy.array(rows, dtype=float), num_threads=1)]
    except Exception as e:                           # never fail the run because of the model
        print('model not used (%s: %s); falling back to rule scores' % (type(e).__name__, e),
              file=sys.stderr)
        return None


def combine(rule, model, ring_of, rings, pairs=(), pair_min=None):
    """Final answer from the rule scores, the model and the graph clusters.
    fraud_score = 30% rule score + 70% model probability.
    A small cluster (MODEL_VETO_MAX identities or fewer) found through shared phones, SIMs,
    accounts or identities loses its ring_id when the model rates its members as honest on
    average (below MODEL_VETO). Larger clusters and timing-only rings are always kept."""
    score = [(1 - MODEL_WEIGHT) * r + MODEL_WEIGHT * m for r, m in zip(rule, model)]
    index = defaultdict(list)
    for i, r in enumerate(ring_of):
        if r:
            index[r].append(i)
    timing_only = {r['ring_id'] for r in rings if not r['shared_entities']}
    small = {r['ring_id'] for r in rings if r['identities'] <= MODEL_VETO_MAX}
    dropped = {r for r, members in index.items() if r in small and r not in timing_only
               and sum(model[i] for i in members) / len(members) < MODEL_VETO}
    ring_of = ['' if r in dropped else r for r in ring_of]
    rings = [r for r in rings if r['ring_id'] not in dropped]
    return score, ring_of, rings


# ---------------------------------------------------------------- main
def detect(apps):
    """Returns rule scores, ring ids, ring details and the model's feature rows."""
    resolve_persons(apps)
    set_lookalike_windows(apps)
    B = build_bipartite(apps)
    surprise = degree_surprise(B, apps)
    pairs = shared_pairs(B, apps, surprise)
    weights, kinds = {}, {}
    for p, shared in pairs.items():
        weights[p], kinds[p] = pair_weight(apps[p[0]], apps[p[1]], shared)
    bridges = boost_chains(pairs, weights, kinds)

    G, clusters = find_clusters(apps, weights)
    total, best = defaultdict(float), defaultdict(float)   # evidence touching each application
    for (i, j), w in weights.items():
        for x in (i, j):
            total[x] += w
            best[x] = max(best[x], w)

    # An application's own score: its strongest link counts in full, the rest at 30%.
    score = [1 - math.exp(-(best[i] + 0.3 * (total[i] - best[i])) / 2) for i in range(len(apps))]
    ring_of = [''] * len(apps)
    rings, cluster_of = [], {}
    clusters.sort(key=lambda c: min(c))
    for members in clusters:
        strongest = [max((d['weight'] for _, v, d in G.edges(i, data=True) if v in members),
                         default=0.0) for i in members]
        # Cluster size counts identities, so a repeat borrower's applications count once.
        size = len({(apps[i]['name'], apps[i]['dob']) for i in members})
        c_score = 1 - math.exp(-(size - 1) * (sum(strongest) / len(members)) / 2.5)
        info = {'size': size, 'score': c_score,
                'span_h': span_hours([apps[i]['ts'] for i in members if apps[i]['ts']]),
                'name_ratio': len({apps[i]['name'] for i in members}) / len(members)}
        for i in members:
            score[i] = 1 - (1 - c_score) * (1 - score[i])
            cluster_of[i] = info
        eligible_pair = size == 2 and pair_ring_eligible(members, apps)
        score_floor = PAIR_RING_MIN_SCORE if eligible_pair else RING_MIN_SCORE
        enough_members = size >= RING_MIN_SIZE or eligible_pair
        if enough_members and c_score >= score_floor:
            ring_id = 'G%05d' % (len(rings) + 1)
            shared, reason = describe(members, apps)
            for i in members:
                ring_of[i] = ring_id
            rings.append({'ring_id': ring_id, 'cluster_score': round(c_score, 4),
                          'size': len(members), 'identities': size, 'reason': reason,
                          'shared_entities': shared,
                          'application_ids': [apps[i]['id'] for i in sorted(members)]})
    # Timing: crowded applications score a little higher, and a tight crowd of applications
    # that no shared phone, SIM, account or identity explains becomes a timing-only ring.
    burst = burst_surprise(apps)
    burst_size = {}
    for i, b in enumerate(burst):
        score[i] = 1 - (1 - score[i]) * (1 - min(0.8, max(0.0, b - 3) / 12))
    for group in burst_groups(apps, burst):
        for i in group:
            burst_size[i] = len(group)
        free = [i for i in group if not ring_of[i]]
        if len({(apps[i]['name'], apps[i]['dob']) for i in free}) >= BURST_RING_SIZE:
            ring_id = 'G%05d' % (len(rings) + 1)
            c_score = min(0.9, sorted(burst[i] for i in free)[len(free) // 2] / 12)
            minutes = span_hours([apps[i]['ts'] for i in free]) * 60
            for i in free:
                ring_of[i] = ring_id
                score[i] = 1 - (1 - score[i]) * (1 - c_score)
            rings.append({'ring_id': ring_id, 'cluster_score': round(c_score, 4), 'size': len(free),
                          'identities': len(free),
                          'reason': '%d applications within %.0f minutes, far more than this file\'s '
                                    'usual rate, with nothing else in common' % (len(free), minutes),
                          'shared_entities': [],
                          'application_ids': [apps[i]['id'] for i in sorted(free)]})
    rows = feature_rows(apps, B, surprise, weights, bridges, score, best, total, cluster_of,
                        burst, burst_size)
    return score, ring_of, rings, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--rings', help='optional JSON file of flagged clusters, for the ring view')
    ap.add_argument('--no-model', action='store_true', help='score with the rules only')
    a = ap.parse_args()

    started = time.perf_counter()
    apps = load(a.input)
    rule, ring_of, rings, rows = detect(apps)
    model = None if a.no_model else model_scores(rows)
    score = rule
    if model:
        score, ring_of, rings = combine(rule, model, ring_of, rings)

    with open(a.output, 'w', newline='', encoding='utf-8') as out:
        w = csv.writer(out)
        w.writerow(['application_id', 'fraud_score', 'ring_id'])
        for app, s, r in zip(apps, score, ring_of):
            w.writerow([app['id'], '%.4f' % min(1.0, max(0.0, s)), r])
    if a.rings:
        with open(a.rings, 'w', encoding='utf-8') as f:
            json.dump(sorted(rings, key=lambda r: -r['cluster_score']), f, indent=1)

    elapsed = time.perf_counter() - started
    print('%d applications, %d rings flagged, scored by %s, %.2f s (%.2f ms per application)'
          % (len(apps), len(rings), 'rules + model' if model else 'rules only', elapsed,
             1000 * elapsed / max(1, len(apps))), file=sys.stderr)


if __name__ == '__main__':
    main()
