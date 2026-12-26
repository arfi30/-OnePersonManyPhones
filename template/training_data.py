#!/usr/bin/env python3
"""PS-02 training-data generator: synthetic loan applications with hidden fraud rings, in the
starter-kit schema. This makes the files train.py learns from. The submitted test set is made
separately by generate_dataset.py.

    python training_data.py --seed 42 --out some_folder
    python training_data.py --seed 7 --families shared_account,slow_chain --fraud-rate 0.04 --out d

Writes applications.csv and labels.csv in the kit format, plus families.csv (ring_id ->
attack family, for the results table). train.py imports generate() and random_settings().

Entities first, rows second: people, phones, SIMs and accounts are created, honest sharing
is added, rings are injected from eight attack-family templates, and everything is placed
on one 90-day timeline. Ring rows draw amount, channel, pin code and bank from the same
distributions as honest rows, so only structure and timing give a ring away.

Every rate below marked ASSUMPTION needs a public source in the assumptions document.
"""
import argparse
import csv
import random
import re
from datetime import date, datetime, timedelta
from pathlib import Path

FIRST = ("Rupali Suresh Sanjay Kavya Aarav Vikram Meena Ajay Fatima Nisha Anjali Rahul Gaurav "
         "Lakshmi Rohit Arjun Deepa Imran Manoj Pooja Rekha Priya Sneha Bikash Ramesh Sunita "
         "Amit Neha Kiran Vijay Asha Dinesh Geeta Harish Jyoti Mahesh Nikhil Pallavi Tarun Usha").split()
LAST = ("Das Sharma Nair Baruah Yadav Ghosh Khan Kalita Patel Mishra Saikia Kumar Bora Reddy "
        "Singh Gogoi Verma Iyer Pillai Chauhan Joshi Mehta Naidu Pandey Rao Sinha Thakur Bhat").split()
PINS = ("781039 851101 302012 226010 788001 784001 845401 781001 786001 785001 452001 800001 "
        "440010 641002 360001 492001 751001 834001 506001 522001 580020 691001 243001 823001").split()
BANKS = "SBIN PUNB BARB CNRB UBIN IDIB UCBA CBIN HDFC ICIC".split()
AMOUNTS = [1000, 2000, 3000, 5000, 8000, 10000, 15000, 20000, 30000, 50000]   # ASSUMPTION
CHANNELS = (['android', 'ios', 'web'], [80, 8, 12])                           # ASSUMPTION
COLUMNS = ['application_id', 'ts', 'name', 'dob', 'pin_code', 'device_id', 'sim_hash',
           'payout_account_hash', 'ifsc', 'amount', 'channel']
FAMILIES = ['shared_account', 'device_farm', 'one_phone_many_people', 'rotate_everything',
            'slow_chain', 'account_pairs', 'sim_swap', 'mixed_network',
            'account_and_device', 'pair_chain', 'variants_one_account', 'timing_burst']
FAMILY_NOTES = {
    'shared_account': 'different people and phones, one payout account, applied within hours',
    'device_farm': 'one or two phones, fresh SIM and account each time, one identity with small name and date-of-birth changes',
    'one_phone_many_people': 'one phone, unrelated names, fresh SIMs and accounts, applied within hours',
    'rotate_everything': 'new phone, SIM and account every time; only a slightly changed identity repeats',
    'slow_chain': 'each phone and each account used exactly twice, linked in a chain over weeks',
    'account_pairs': 'payout accounts each used by exactly two people, so no group of three shares anything',
    'sim_swap': 'one SIM moved between phones, with different names and accounts',
    'mixed_network': 'a few phones and a few accounts used in every combination over one to three days',
    'account_and_device': 'one payout account and one phone shared by people with unrelated names',
    'pair_chain': 'payout accounts used in pairs, with neighbouring pairs joined by a shared phone or SIM',
    'variants_one_account': 'one payout account, a different phone and SIM each time, one identity with small changes',
    'timing_burst': 'unrelated names, phones, SIMs and accounts, all applying within the same hour',
}

DEFAULTS = {
    'n': 5000, 'fraud_rate': 0.05, 'families': FAMILIES, 'days': 90, 'start': '2026-09-01',
    'share': 1.0,             # multiplier on every honest-sharing rate below
    'names': 'pool',          # 'pool' (the lists above) or 'faker' (Faker en_IN, many more names)
    'pool': (40, 28),         # how many first names and surnames to use from the lists
    'pins': 24,               # how many pin codes to use
    'family_surname': 0.8,    # ASSUMPTION: share of family phones where members share a surname
    'ring_size': (4, 14),     # applications per ring
    'pace': 1.0,              # multiplier on the time between a ring's applications
    'loose_ifsc': 0.5,        # chance that a shared-account ring types a different IFSC each time
    'clock': 'rhythm',        # honest times: 'rhythm' (busier evenings) or 'flat' (any hour equally)
    'branches': 0,            # 0 = every account gets its own IFSC; N = accounts drawn from N branches
}
# Honest sharing, as a share of honest "households". ASSUMPTION: replace with sourced rates.
HONEST = {'family_phone': 0.05, 'shared_phone': 0.02, 'shared_sim': 0.01, 'joint_account': 0.03,
          'joint_account_other_surname': 0.01, 'repeat': 0.03, 'repeat_new_sim': 0.01,
          'repeat_new_phone': 0.01}
FAMILY_REPEAT = 0.25      # ASSUMPTION: share of family phones where one member applies again


def random_settings(seed, families=None):
    """A varied set of settings for one training file, fixed by its seed."""
    r = random.Random(seed * 7919 + 13)
    use_faker = r.random() < 0.35
    return {
        'seed': seed, 'n': 5000, 'fraud_rate': round(r.uniform(0.02, 0.10), 3),
        'families': list(families or FAMILIES),
        'share': round(r.choice([0.0, 0.5, 1.0, 1.0, 1.5, 2.0, 2.5]), 2),
        'names': 'faker' if use_faker else 'pool',
        'pool': (r.choice([8, 16, 24, 40]), r.choice([8, 16, 28])),
        'pins': r.choice([8, 14, 24]),
        'family_surname': r.choice([0.3, 0.8, 1.0]),
        'ring_size': r.choice([(2, 5), (3, 6), (4, 14), (5, 25), (3, 40)]),
        'pace': r.choice([0.5, 1.0, 1.0, 2.0, 4.0, 12.0, 40.0]),
        'loose_ifsc': r.choice([0.0, 0.5, 1.0]),
        'clock': r.choice(['rhythm', 'rhythm', 'flat']),
        'branches': r.choice([0, 0, 60]),
    }


class World:
    def __init__(self, s):
        self.s = dict(DEFAULTS, **s)
        self.r = random.Random(self.s['seed'])
        self.start = datetime.fromisoformat(self.s['start'])
        self.first, self.last = FIRST[:self.s['pool'][0]], LAST[:self.s['pool'][1]]
        self.pins = PINS[:self.s['pins']]
        self.fake = None
        if self.s['names'] == 'faker':
            from faker import Faker
            self.fake = Faker('en_IN')
            self.fake.seed_instance(self.s['seed'])
        self.rows, self.family_of, self.ring_count = [], {}, 0
        self.branches = [self.new_ifsc() for _ in range(self.s['branches'])]

    # ------------------------------------------------------------ small pieces
    def hx(self, n=16):
        return ''.join(self.r.choice('0123456789abcdef') for _ in range(n))

    def device(self):
        return 'd_' + self.hx()

    def account(self):
        return {'hash': self.hx(), 'ifsc': self.ifsc()}

    def new_ifsc(self):
        return self.r.choice(BANKS) + '0' + ''.join(self.r.choice('0123456789') for _ in range(6))

    def ifsc(self):
        return self.r.choice(self.branches) if self.branches else self.new_ifsc()

    def person(self, surname=None, pin=None):
        if self.fake:
            first = re.sub(r'[^A-Za-z]', '', self.fake.first_name()) or 'Asha'
            last = surname or re.sub(r'[^A-Za-z]', '', self.fake.last_name()) or 'Rao'
        else:
            first, last = self.r.choice(self.first), surname or self.r.choice(self.last)
        return {'first': first, 'last': last,
                'dob': date(1970, 1, 1) + timedelta(days=self.r.randrange(13000)),   # ages 21 to 56
                'pin': pin or self.r.choice(self.pins)}

    def surname(self):
        return self.person()['last']

    def variant(self, p):
        """The same person with a small change to name, date of birth or pin code."""
        r, first, last = self.r, p['first'], p['last']
        op = r.randrange(8)
        if op == 0:
            first = first[0] + '.'
        elif op == 1:
            last = last[0]
        elif op == 2 and len(first) > 3:                    # drop a letter
            i = r.randrange(1, len(first) - 1)
            first = first[:i] + first[i + 1:]
        elif op == 3:                                       # double the last letter
            last = last + last[-1]
        elif op == 4 and len(first) > 3:                    # swap two letters
            i = r.randrange(2, len(first))
            first = first[:i - 1] + first[i] + first[i - 1] + first[i + 1:]
        elif op == 5:                                       # middle initial
            first = '%s %s' % (first, r.choice('ABKMRS'))
        elif op == 6:                                       # surname first
            first, last = last, first
        q = dict(p, first=first, last=last, pin=r.choice(self.pins))
        d = p['dob']
        if r.random() < 0.1 and d.day <= 12 and d.day != d.month:
            q['dob'] = d.replace(day=d.month, month=d.day)  # day and month swapped
        else:
            q['dob'] = d + timedelta(days=r.choice([-2, -1, 0, 0, 0, 1, 2]))
        return q

    def when(self):
        """An honest application time: any day, more often in the evening. ASSUMPTION"""
        day = self.r.randrange(self.s['days'])
        weights = [1] * 24 if self.s['clock'] == 'flat' else \
            [1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 5, 5, 5, 5, 5, 5, 6, 6, 7, 8, 8, 7, 5, 3]
        hour = self.r.choices(range(24), weights)[0]
        return self.start + timedelta(days=day, hours=hour, minutes=self.r.randrange(60),
                                      seconds=self.r.randrange(60))

    def ring_start(self, span_days=3):
        return self.start + timedelta(days=self.r.uniform(0, max(1, self.s['days'] - span_days - 1)),
                                      minutes=self.r.randrange(1440))

    def add(self, p, device, sim, acct, ts, ring=None, ifsc=None):
        self.rows.append({'ts': ts, 'name': '%s %s' % (p['first'], p['last']),
                          'dob': p['dob'].isoformat(), 'pin_code': p['pin'], 'device_id': device,
                          'sim_hash': sim, 'payout_account_hash': acct['hash'],
                          'ifsc': ifsc or acct['ifsc'], 'amount': self.r.choice(AMOUNTS),
                          'channel': self.r.choices(*CHANNELS)[0], 'ring': ring})

    # ------------------------------------------------------------ attack families
    def shared_account(self, ring, k):
        r, pace = self.r, self.s['pace']
        accts = [self.account() for _ in range(1 if k < 12 else 2)]
        loose = r.random() < self.s['loose_ifsc']
        t = self.ring_start()
        for _ in range(k):
            t += timedelta(minutes=r.uniform(5, 45) * pace)
            a = r.choice(accts)
            self.add(self.person(), self.device(), self.hx(), a, t, ring, self.ifsc() if loose else None)

    def device_farm(self, ring, k):
        r, pace = self.r, self.s['pace']
        devices = [self.device() for _ in range(1 if k < 10 else 2)]
        bases = [self.person() for _ in range(1 if k < 8 else 2)]
        t = self.ring_start()
        for i in range(k):
            t += timedelta(hours=r.uniform(0.3, 3) * pace)
            self.add(self.variant(bases[i % len(bases)]), r.choice(devices), self.hx(), self.account(), t, ring)

    def one_phone_many_people(self, ring, k):
        r, pace = self.r, self.s['pace']
        devices = [self.device() for _ in range(1 if k < 12 else 2)]
        t = self.ring_start()
        for _ in range(k):
            t += timedelta(minutes=r.uniform(8, 40) * pace)
            self.add(self.person(), r.choice(devices), self.hx(), self.account(), t, ring)

    def rotate_everything(self, ring, k):
        r, pace = self.r, self.s['pace']
        bases = [self.person() for _ in range(1 if k < 8 else 2)]
        t = self.ring_start(10)
        for i in range(k):
            t += timedelta(hours=r.uniform(1, 20) * pace)
            self.add(self.variant(bases[i % len(bases)]), self.device(), self.hx(), self.account(), t, ring)

    def slow_chain(self, ring, k):
        r, pace = self.r, self.s['pace']
        bases = [self.person() for _ in range(3)]
        reuse_identity = r.random() < 0.6
        devices = [self.device() for _ in range(k // 2 + 1)]
        accts = [self.account() for _ in range(k // 2 + 2)]
        t = self.ring_start(30)
        for i in range(k):
            t += timedelta(days=r.uniform(0.3, 2.0) * pace)
            p = self.variant(bases[i % 3]) if reuse_identity else self.person()
            self.add(p, devices[i // 2], self.hx(), accts[(i + 1) // 2], t, ring)

    def account_pairs(self, ring, k):
        r, pace = self.r, self.s['pace']
        t = self.ring_start()
        for _ in range(max(2, k // 2)):
            a = self.account()
            for _ in range(2):
                self.add(self.person(), self.device(), self.hx(), a,
                         t + timedelta(hours=r.uniform(0, 36) * pace), ring)

    def sim_swap(self, ring, k):
        r, pace = self.r, self.s['pace']
        sims = [self.hx() for _ in range(1 if k < 10 else 2)]
        t = self.ring_start()
        for _ in range(k):
            t += timedelta(hours=r.uniform(0.2, 4) * pace)
            self.add(self.person(), self.device(), r.choice(sims), self.account(), t, ring)

    def mixed_network(self, ring, k):
        r, pace = self.r, self.s['pace']
        devices = [self.device() for _ in range(r.randint(2, 4))]
        accts = [self.account() for _ in range(max(2, k // 4))]
        t0 = self.ring_start()
        for _ in range(k):
            self.add(self.person(), r.choice(devices), self.hx(), r.choice(accts),
                     t0 + timedelta(hours=r.uniform(0, 24 * r.randint(1, 3)) * pace), ring)

    def account_and_device(self, ring, k):
        r, pace = self.r, self.s['pace']
        a, device, t = self.account(), self.device(), self.ring_start(6)
        for _ in range(k):
            self.add(self.person(), device, self.hx(), a,
                     t + timedelta(hours=r.uniform(0, 120) * pace / 2), ring)

    def pair_chain(self, ring, k):
        """Members 0-1 share an account, 1-2 share a phone and/or SIM, 2-3 an account, ..."""
        r, pace = self.r, self.s['pace']
        link = r.choice(['device', 'sim', 'both'])
        t0 = self.ring_start(6)
        acct, device, sim = None, self.device(), self.hx()
        for i in range(k):
            if i % 2 == 0:
                acct = self.account()
            else:                       # the second member of a pair starts the link to the next pair
                device = self.device() if link in ('device', 'both') else None
                sim = self.hx() if link in ('sim', 'both') else None
            d = device if (i > 0 and device) else self.device()
            m = sim if (i > 0 and sim) else self.hx()
            self.add(self.person(), d, m, acct, t0 + timedelta(hours=r.uniform(0, 120) * pace / 2), ring)
            if i % 2 == 0 and i > 0:    # the link has now been used twice; the next member is fresh
                device, sim = None, None

    def variants_one_account(self, ring, k):
        r, pace = self.r, self.s['pace']
        a, base, t = self.account(), self.person(), self.ring_start(6)
        for _ in range(k):
            self.add(self.variant(base), self.device(), self.hx(), a,
                     t + timedelta(hours=r.uniform(0, 120) * pace / 2), ring)

    def timing_burst(self, ring, k):
        r = self.r
        k = max(k, 8)                   # a timing-only ring smaller than this is not detectable
        t = self.ring_start()
        for _ in range(k):
            self.add(self.person(), self.device(), self.hx(), self.account(),
                     t + timedelta(minutes=r.uniform(0, 30)), ring)

    def fit_in_window(self, rows, longest_days=30):
        """Squeeze a slow ring so it lasts at most 30 days and ends inside the 90-day window."""
        end = self.start + timedelta(days=self.s['days']) - timedelta(hours=1)
        first, last = min(x['ts'] for x in rows), max(x['ts'] for x in rows)
        if first > end - timedelta(hours=2):
            first_new = end - timedelta(days=self.r.uniform(1, 6))
        else:
            first_new = first
        limit = min(timedelta(days=longest_days), end - first_new) * self.r.uniform(0.6, 1.0)
        span = last - first
        scale = min(1.0, limit / span) if span > timedelta(0) else 1.0
        for x in rows:
            x['ts'] = first_new + (x['ts'] - first) * scale

    def rings(self, target):
        r = self.r
        order = list(self.s['families'])
        r.shuffle(order)
        lo, hi = self.s['ring_size']
        made, i = 0, 0
        while made < target - 2 or self.ring_count < 3:
            family = order[i % len(order)]
            k = max(2, min(r.randint(lo, hi), max(2, target - made)))
            if family == 'account_pairs':
                k = max(4, k + k % 2)
            self.ring_count += 1
            ring, before = 'R%d' % self.ring_count, len(self.rows)
            getattr(self, family)(ring, k)
            self.fit_in_window(self.rows[before:])
            self.family_of[ring] = family
            made += len(self.rows) - before
            i += 1

    # ------------------------------------------------------------ honest population
    def honest(self, n):
        r, s = self.r, self.s['share']
        edges, total = [], 0.0
        for kind, rate in HONEST.items():
            total += rate * s
            edges.append((total, kind))
        made = 0
        while made < n:
            left, x = n - made, r.random()
            kind = next((k for edge, k in edges if x < edge), 'alone')
            if left < 7:
                kind = 'alone'
            if kind in ('family_phone', 'shared_phone'):
                k, device = r.choice([2, 2, 3, 4] if kind == 'family_phone' else [2, 2, 3]), self.device()
                k = min(k, left - 2)
                related = kind == 'family_phone' and r.random() < self.s['family_surname']
                surname, pin = self.surname(), r.choice(self.pins)
                for m in range(k):
                    p = self.person(surname, pin) if related else \
                        self.person(pin=pin if kind == 'family_phone' else None)
                    sim, acct = self.hx(), self.account()
                    self.add(p, device, sim, acct, self.when())
                    made += 1
                    if m == 0 and kind == 'family_phone' and r.random() < FAMILY_REPEAT:
                        change = r.choice(['none', 'phone', 'sim'])     # the same person applies again
                        d2 = self.device() if change == 'phone' else device
                        s2 = self.hx() if change == 'sim' else sim
                        for _ in range(r.choice([1, 2])):
                            self.add(p, d2, s2, acct, self.when())
                            made += 1
            elif kind == 'shared_sim':
                k, sim = r.choice([2, 2, 3]), self.hx()
                for _ in range(k):
                    self.add(self.person(), self.device(), sim, self.account(), self.when())
                made += k
            elif kind in ('joint_account', 'joint_account_other_surname'):
                acct, pin = self.account(), r.choice(self.pins)
                surname = self.surname() if kind == 'joint_account' else None
                k = 2 if kind == 'joint_account' else r.choice([2, 2, 3])
                for _ in range(k):
                    p = self.person(surname, pin) if surname else self.person()
                    self.add(p, self.device(), self.hx(), acct, self.when())
                made += k
            elif kind.startswith('repeat'):
                p, device, sim, acct = self.person(), self.device(), self.hx(), self.account()
                self.add(p, device, sim, acct, self.when())
                if kind == 'repeat_new_sim':
                    sim = self.hx()
                if kind == 'repeat_new_phone':
                    device = self.device()
                again = r.choice([1, 1, 2])                 # two or three applications in all
                for _ in range(again):
                    self.add(p, device, sim, acct, self.when())
                made += 1 + again
            else:
                p = self.person()
                self.add(p, self.device(), self.hx(), self.account(), self.when())
                made += 1


def generate(settings):
    """Returns (applications, labels, family_of). applications are dicts in COLUMNS order."""
    w = World(settings)
    n = w.s['n']
    w.rings(round(n * w.s['fraud_rate']))
    w.honest(n - len(w.rows))
    end = w.start + timedelta(days=w.s['days']) - timedelta(minutes=1)
    w.r.shuffle(w.rows)
    ids = w.r.sample(range(100000, 1000000), len(w.rows))       # random ids leak nothing
    apps, labels = [], []
    for i, row in zip(ids, w.rows):
        row['application_id'] = 'A%d' % i
        row['ts'] = min(max(row['ts'], w.start), end).strftime('%Y-%m-%dT%H:%M:%S')
        apps.append({c: row[c] for c in COLUMNS})
        if row['ring']:
            labels.append({'application_id': row['application_id'], 'ring_id': row['ring']})
    return apps, labels, w.family_of


def validate(apps, labels, family_of, test_set=True):
    """The starter-kit README's validity rules. Returns a list of problems (empty = valid)."""
    bad = []
    ids = [a['application_id'] for a in apps]
    if len(set(ids)) != len(ids):
        bad.append('application ids are not unique')
    if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', i) for i in ids):
        bad.append('an application id has a bad format')
    times = [datetime.fromisoformat(a['ts']) for a in apps]
    if max(times) - min(times) > timedelta(days=90):
        bad.append('timestamps span more than 90 days')
    for a in apps:
        if not re.fullmatch(r'[1-9][0-9]{5}', str(a['pin_code'])):
            bad.append('bad pin code %s' % a['pin_code'])
        if not re.fullmatch(r'[A-Z]{4}0[A-Z0-9]{6}', a['ifsc']):
            bad.append('bad IFSC %s' % a['ifsc'])
        if not 1000 <= int(a['amount']) <= 50000:
            bad.append('bad amount %s' % a['amount'])
        if a['channel'] not in ('android', 'ios', 'web'):
            bad.append('bad channel %s' % a['channel'])
        if not (a['device_id'] and a['sim_hash'] and a['payout_account_hash']):
            bad.append('empty identifier in %s' % a['application_id'])
        date.fromisoformat(a['dob'])
    if not {r['application_id'] for r in labels} <= set(ids):
        bad.append('a labelled id is not in applications.csv')
    if test_set:
        share = len(labels) / max(1, len(apps))
        if len(apps) != 5000:
            bad.append('%d rows, need exactly 5,000' % len(apps))
        if not 0.02 <= share <= 0.10:
            bad.append('ring members are %.1f%% of rows, need 2%% to 10%%' % (100 * share))
        if len({r['ring_id'] for r in labels}) < 3:
            bad.append('fewer than 3 rings')
        if len(set(family_of.values())) < 2:
            bad.append('fewer than 2 attack families')
    return sorted(set(bad))


def write(out, apps, labels, family_of):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'applications.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(apps)
    with open(out / 'labels.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['application_id', 'ring_id'])
        w.writeheader()
        w.writerows(labels)
    with open(out / 'families.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['ring_id', 'family'])
        w.writerows(sorted(family_of.items(), key=lambda kv: int(kv[0][1:])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--n', type=int, default=5000)
    ap.add_argument('--fraud-rate', type=float, default=0.05)
    ap.add_argument('--families', default=','.join(FAMILIES), help='comma-separated attack families')
    ap.add_argument('--share', type=float, default=1.0, help='multiplier on honest sharing')
    ap.add_argument('--names', choices=['pool', 'faker'], default='pool')
    ap.add_argument('--out', default='testcases')
    a = ap.parse_args()
    families = [f for f in a.families.split(',') if f]
    unknown = set(families) - set(FAMILIES)
    if unknown:
        ap.error('unknown families: %s' % ', '.join(sorted(unknown)))
    apps, labels, family_of = generate({'seed': a.seed, 'n': a.n, 'fraud_rate': a.fraud_rate,
                                        'families': families, 'share': a.share, 'names': a.names})
    write(a.out, apps, labels, family_of)
    problems = validate(apps, labels, family_of, test_set=a.n == 5000)
    print('%d applications, %d in %d rings (%.1f%%)' % (
        len(apps), len(labels), len(family_of), 100 * len(labels) / len(apps)))
    for fam in sorted(set(family_of.values())):
        print('Attack family: %s (%s)' % (fam.replace('_', ' '), FAMILY_NOTES[fam]))
    print('valid test set' if not problems else 'NOT VALID: ' + '; '.join(problems[:5]))


if __name__ == '__main__':
    main()
