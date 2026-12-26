#!/usr/bin/env python3
"""
PS-02: One Person, Many Phones
Reproducible synthetic dataset generator.

Install:
    pip install Faker

Run:
    python generate_dataset.py

Outputs:
    testcases/applications.csv
    testcases/labels.csv
    testcases/README.md
    generator/generation_truth_PRIVATE.csv

IMPORTANT:
    Only applications.csv is detector input.
    Never pass labels.csv or generation_truth_PRIVATE.csv to run.py.
"""

import csv
import argparse
import hashlib
import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from faker import Faker


# ---------------------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------------------

SEED = 20261217

N_APPLICATIONS = 5000
N_FRAUD_MEMBERS = 300
N_GENUINE_APPLICATIONS = N_APPLICATIONS - N_FRAUD_MEMBERS
N_FRAUD_RINGS = 20

START_DATE = datetime(2026, 10, 1)
WINDOW_DAYS = 90

# A fixed reference date makes DOB generation reproducible across days.
DOB_REFERENCE_DATE = datetime(2026, 12, 17)

PUBLIC_DIR = Path("testcases")
PRIVATE_DIR = Path("generator")

rng = random.Random(SEED)
fake = Faker("en_IN")
fake.seed_instance(SEED)


# ---------------------------------------------------------------------
# 2. SYNTHETIC DATA POOLS
# ---------------------------------------------------------------------

# Postcodes for towns whose Census 2011 populations fall in RBI centre tiers 2-4.
# The RBI tier is a property of the town/centre, not of a PIN by itself.
PIN_CENTRES = [
    ("783301", "Dhubri", "Assam", 2),
    ("783101", "Goalpara", "Assam", 2),
    ("781301", "Barpeta", "Assam", 3),
    ("783370", "Kokrajhar", "Assam", 3),
    ("781335", "Nalbari", "Assam", 3),
    ("784125", "Mangaldoi", "Assam", 3),
    ("787001", "North Lakhimpur", "Assam", 2),
    ("785621", "Golaghat", "Assam", 3),
    ("794001", "Tura", "Meghalaya", 2),
    ("793150", "Jowai", "Meghalaya", 3),
    ("794111", "Williamnagar", "Meghalaya", 3),
    ("793119", "Nongstoin", "Meghalaya", 3),
    ("799120", "Udaipur", "Tripura", 3),
    ("799250", "Dharmanagar", "Tripura", 3),
    ("799277", "Kailashahar", "Tripura", 3),
    ("799155", "Belonia", "Tripura", 4),
    ("799201", "Khowai", "Tripura", 3),
    ("797001", "Kohima", "Nagaland", 2),
    ("798621", "Mokokchung", "Nagaland", 3),
    ("798620", "Zunheboto", "Nagaland", 3),
    ("797108", "Phek", "Nagaland", 4),
    ("798612", "Tuensang", "Nagaland", 3),
    ("796701", "Lunglei", "Mizoram", 2),
    ("796321", "Champhai", "Mizoram", 3),
    ("796181", "Serchhip", "Mizoram", 3),
    ("796081", "Kolasib", "Mizoram", 3),
    ("796891", "Lawngtlai", "Mizoram", 3),
    ("852131", "Supaul", "Bihar", 2),
    ("847211", "Madhubani", "Bihar", 2),
    ("854318", "Forbesganj", "Bihar", 2),
    ("811307", "Jamui", "Bihar", 2),
    ("811311", "Lakhisarai", "Bihar", 2),
    ("843329", "Sheohar", "Bihar", 3),
    ("804401", "Arwal", "Bihar", 2),
    ("814101", "Dumka", "Jharkhand", 3),
    ("815351", "Jamtara", "Jharkhand", 3),
    ("816107", "Pakur", "Jharkhand", 3),
    ("835207", "Gumla", "Jharkhand", 2),
    ("835223", "Simdega", "Jharkhand", 3),
    ("816109", "Sahibganj", "Jharkhand", 2),
]
PIN_CODES = [row[0] for row in PIN_CENTRES]
assert len(PIN_CENTRES) == 40 and len(PIN_CODES) == len(set(PIN_CODES))
assert all(tier in (2, 3, 4) for _, _, _, tier in PIN_CENTRES)

BANK_CODES = [
    "SBIN", "HDFC", "ICIC", "UTIB", "PUNB", "BARB",
    "CNRB", "IDIB", "YESB", "KKBK", "FDRL", "INDB",
]

# Five synthetic branches per bank; IFSCs are shared by customers
# assigned to the same branch. These are not verified real IFSCs.
BRANCH_IFSCS = [
    bank + "0" + "".join(
        rng.choice("0123456789")
        for _ in range(6)
    )
    for bank in BANK_CODES
    for _ in range(5)
]

CHANNELS = ["android", "ios", "web"]

LOAN_AMOUNTS = [
    1000, 1500, 2000, 2500, 3000, 5000, 7500, 10000,
    12000, 15000, 18000, 20000, 25000, 30000, 40000, 50000,
]

# Every fraud ring reuses at least one payout account.
# Some families reuse one account across the ring; others reuse accounts
# in pairs and connect those pairs through device/SIM overlaps.
ATTACK_FAMILIES = [
    "shared_payout_only",
    "shared_payout_device",
    "shared_payout_sim",
    "shared_payout_coordinated_burst",
    "paired_payout_accounts_device_chain",
    "paired_payout_accounts_sim_chain",
    "multi_account_overlap_chain",
    "shared_payout_identity_variants",
]


# ---------------------------------------------------------------------
# 3. HELPER FUNCTIONS
# ---------------------------------------------------------------------

def opaque_id(prefix, raw_value):
    """Return a stable opaque ID using the complete SHA-256 digest."""
    digest = hashlib.sha256(
        str(raw_value).encode("utf-8")
    ).hexdigest()
    return f"{prefix}_{digest}"


def make_ifsc():
    """Select one IFSC from the fixed synthetic branch pool."""
    return rng.choice(BRANCH_IFSCS)


def make_loan_amount(fraud=False, coordinated=False):
    """Draw a loan amount from a skewed, bounded distribution.

    Most requests are modest; larger requests are less common. Fraud rings
    use the same broad distribution so amount alone is not a giveaway.
    Coordinated bursts may show mild amount similarity, with noise.
    """
    if coordinated:
        # A shared ring-level target with member-level variation is applied
        # by the caller; this branch is retained for standalone use.
        raw = rng.lognormvariate(9.45, 0.45)
    else:
        raw = rng.lognormvariate(9.35, 0.72)

    amount = int(round(raw / 500) * 500)
    return max(1000, min(50000, amount))


def make_activity_timestamp():
    """Sample a timestamp with a mild daytime/evening activity pattern."""
    hour_weights = [
        0.25, 0.15, 0.10, 0.08, 0.08, 0.12,
        0.25, 0.55, 0.90, 1.10, 1.15, 1.10,
        1.00, 0.95, 0.95, 1.00, 1.10, 1.25,
        1.35, 1.30, 1.10, 0.80, 0.55, 0.35,
    ]
    hour = rng.choices(range(24), weights=hour_weights, k=1)[0]
    day = rng.randrange(WINDOW_DAYS)
    return START_DATE + timedelta(
        days=day,
        hours=hour,
        minutes=rng.randrange(60),
        seconds=rng.randrange(60),
    )


def make_dob():
    """
    Generate an age between 21 and 65 using a fixed reference date.
    This does not depend on the computer's current date.
    """
    age_days = rng.randint(21 * 365, 65 * 365)
    return (DOB_REFERENCE_DATE - timedelta(days=age_days)).date().isoformat()


def make_name_variant(first_name, surname):
    """
    Return the base name with at most one small spelling change.

    The variant keeps the ordinary "First Last" shape, so it cannot be
    spotted by formatting alone (no initials, dots or extra words).
    """
    def tweak(word):
        if len(word) < 4:
            return word + word[-1]
        position = rng.randrange(1, len(word) - 1)
        change = rng.choice(["drop", "double", "swap"])
        if change == "drop":
            return word[:position] + word[position + 1:]
        if change == "double":
            return word[:position] + word[position] + word[position:]
        return (
            word[:position] + word[position + 1] + word[position]
            + word[position + 2:]
        )

    part = rng.choice(["first", "last", "none"])
    if part == "first":
        first_name = tweak(first_name)
    elif part == "last":
        surname = tweak(surname)
    return f"{first_name} {surname}"


def make_unique_identity(used_identity_pairs):
    """Generate a unique (name, DOB) pair."""
    for _ in range(10000):
        first_name = fake.first_name()
        surname = fake.last_name()
        name = f"{first_name} {surname}"
        dob = make_dob()
        identity_pair = (name.casefold(), dob)

        if identity_pair not in used_identity_pairs:
            used_identity_pairs.add(identity_pair)
            return first_name, surname, name, dob

    raise RuntimeError("Could not generate a unique name and DOB pair.")


def make_person(person_key, used_identity_pairs):
    """Create one synthetic person and their initial identifiers."""
    first_name, surname, name, dob = make_unique_identity(
        used_identity_pairs
    )

    return {
        "person_key": person_key,
        "first_name": first_name,
        "surname": surname,
        "name": name,
        "dob": dob,
        "pin_code": rng.choice(PIN_CODES),
        "device_id": opaque_id("d", f"device:{person_key}"),
        "sim_hash": opaque_id("s", f"sim:{person_key}"),
        "payout_account_hash": opaque_id("p", f"account:{person_key}"),
        "ifsc": make_ifsc(),
    }


def make_application(application_number, person, timestamp,
                     amount=None, channel=None):
    """Create one application row using the official input schema."""
    if amount is None:
        amount = make_loan_amount()
    if channel is None:
        channel = rng.choices(CHANNELS, weights=[0.55, 0.25, 0.20], k=1)[0]

    return {
        # Temporary ID; final public IDs are assigned in timestamp order.
        "application_id": f"T{application_number:06d}",
        "ts": timestamp.isoformat(timespec="seconds"),
        "name": person["name"],
        "dob": person["dob"],
        "pin_code": person["pin_code"],
        "device_id": person["device_id"],
        "sim_hash": person["sim_hash"],
        "payout_account_hash": person["payout_account_hash"],
        "ifsc": person["ifsc"],
        "amount": amount,
        "channel": channel,
    }


def make_genuine_timestamp_schedule(number_of_applications):
    """Generate naturally uneven timestamps across the full 90-day window."""
    timestamps = []
    used_timestamps = set()
    while len(timestamps) < number_of_applications:
        timestamp = make_activity_timestamp()
        if timestamp not in used_timestamps:
            used_timestamps.add(timestamp)
            timestamps.append(timestamp)
    rng.shuffle(timestamps)
    return timestamps


def make_balanced_channel_schedule(number_of_applications):
    """Create an almost exactly one-third split across the three channels."""
    base_count, remainder = divmod(number_of_applications, len(CHANNELS))
    schedule = []

    for channel_index, channel in enumerate(CHANNELS):
        count = base_count + (1 if channel_index < remainder else 0)
        schedule.extend([channel] * count)

    rng.shuffle(schedule)
    return schedule


def assign_random_shared_groups(
    people,
    number_of_groups,
    min_group_size,
    max_group_size,
    field_name,
    identifier_prefix,
    group_prefix,
    excluded_people=None,
    family_traits=False,
    share_ifsc=False,
):
    """
    Randomly select non-overlapping people for each group.

    Selected people are removed from available_people, so they cannot
    accidentally be selected twice for the same type of sharing.
    """
    excluded_people = excluded_people or set()
    available_people = [
        person for person in people if person["person_key"] not in excluded_people
    ]
    selected_people = set()

    for group_number in range(number_of_groups):
        if len(available_people) < min_group_size:
            raise ValueError("Not enough people left to create sharing groups.")

        group_size = rng.randint(min_group_size, max_group_size)
        group_size = min(group_size, len(available_people))
        members = rng.sample(available_people, group_size)

        shared_value = opaque_id(
            identifier_prefix,
            f"{group_prefix}_{group_number}"
        )

        shared_ifsc = rng.choice(BRANCH_IFSCS) if share_ifsc else None

        # Family-like device-sharing groups also share a PIN and surname.
        shared_pin = rng.choice(PIN_CODES) if family_traits else None
        shared_surname = fake.last_name() if family_traits else None

        for person in members:
            person[field_name] = shared_value

            if family_traits:
                person["pin_code"] = shared_pin
                person["surname"] = shared_surname
                person["name"] = f"{person['first_name']} {shared_surname}"

            if share_ifsc:
                person["ifsc"] = shared_ifsc

            selected_people.add(person["person_key"])
            available_people.remove(person)

    return selected_people


# ---------------------------------------------------------------------
# 4. GENUINE APPLICATION GENERATION
# ---------------------------------------------------------------------

def make_genuine_applications(start_application_number,
                              used_identity_pairs):
    """
    Generate 4,700 genuine applications:
    - 4,500 people; 100 apply three times and 4,400 apply once.
    - 70 random family-like groups share devices, PINs and surnames.
    - 45 other groups share SIMs while retaining different devices.
    - 40 other groups share payout accounts and their IFSC.
    - Some repeat applicants change devices or SIMs.
    """
    number_of_people = N_GENUINE_APPLICATIONS - 200

    people = [
        make_person(
            f"genuine_person_{i + 1}",
            used_identity_pairs
        )
        for i in range(number_of_people)
    ]

    # Randomly selected family-like groups share a device, PIN and surname.
    device_group_people = assign_random_shared_groups(
        people=people,
        number_of_groups=70,
        min_group_size=2,
        max_group_size=4,
        field_name="device_id",
        identifier_prefix="d",
        group_prefix="genuine_family_device",
        family_traits=True,
    )

    # Separate random groups share one SIM across different devices.
    sim_group_people = assign_random_shared_groups(
        people=people,
        number_of_groups=45,
        min_group_size=2,
        max_group_size=3,
        field_name="sim_hash",
        identifier_prefix="s",
        group_prefix="genuine_family_sim",
        excluded_people=device_group_people,
    )

    # Other random family-like groups share a payout account and IFSC.
    payout_group_people = assign_random_shared_groups(
        people=people,
        number_of_groups=40,
        min_group_size=2,
        max_group_size=3,
        field_name="payout_account_hash",
        identifier_prefix="p",
        group_prefix="genuine_family_account",
        excluded_people=device_group_people | sim_group_people,
        share_ifsc=True,
    )

    # Exactly 100 people submit three applications each.
    repeat_people = set(rng.sample(range(number_of_people), 100))
    repeat_list = list(repeat_people)

    device_change_people = set(rng.sample(repeat_list, 35))
    remaining_repeat_people = list(repeat_people - device_change_people)
    sim_change_people = set(rng.sample(remaining_repeat_people, 35))

    # Allocate timestamps across the 90-day period. The distribution is
    # intentionally uneven by hour, rather than artificially balanced.
    timestamp_schedule = make_genuine_timestamp_schedule(
        N_GENUINE_APPLICATIONS
    )

    applications = []
    private_truth = []
    application_number = start_application_number
    schedule_position = 0

    for person_index, person in enumerate(people):
        repetitions = 3 if person_index in repeat_people else 1

        # Take distinct timestamps from the global 90-day schedule.
        person_timestamps = sorted(
            timestamp_schedule[
                schedule_position:schedule_position + repetitions
            ]
        )

        schedule_position += repetitions

        for repetition in range(repetitions):
            # Copy the person so a changed phone/SIM affects only this
            # application and does not overwrite the base person record.
            application_person = dict(person)

            if repetition > 0 and person_index in device_change_people:
                application_person["device_id"] = opaque_id(
                    "d",
                    f"genuine_changed_device:{person['person_key']}"
                )

            if repetition > 0 and person_index in sim_change_people:
                application_person["sim_hash"] = opaque_id(
                    "s",
                    f"genuine_changed_sim:{person['person_key']}"
                )

            application = make_application(
                application_number,
                application_person,
                person_timestamps[repetition],
            )
            applications.append(application)

            private_truth.append({
                "application_id": application["application_id"],
                "person_key": person["person_key"],
                "is_ring_member": 0,
                "ring_id": "",
                "attack_family": "",
                "population_type": (
                    "genuine_repeat_applicant"
                    if repetitions == 3
                    else "genuine_single_applicant"
                ),
            })

            application_number += 1

    assert len(applications) == N_GENUINE_APPLICATIONS
    assert schedule_position == N_GENUINE_APPLICATIONS

    return applications, private_truth, application_number


# ---------------------------------------------------------------------
# 5. FRAUD RING SIZE GENERATION
# ---------------------------------------------------------------------

def make_ring_sizes(total_members, number_of_rings):
    """Create variable ring sizes, including two-member rings."""
    if number_of_rings < 5:
        raise ValueError("This ring-size design requires at least 5 rings.")

    sizes = [2, 2, 3, 3] + [2] * (number_of_rings - 4)
    remaining = total_members - sum(sizes)

    while remaining > 0:
        eligible = [
            i for i in range(4, number_of_rings)
            if sizes[i] < 30
        ]
        if not eligible:
            raise ValueError("Not enough ring capacity for requested members.")

        selected_ring = rng.choice(eligible)
        sizes[selected_ring] += 1
        remaining -= 1

    if sum(sizes) != total_members:
        raise AssertionError("Ring sizes do not sum to total members.")

    return sizes


# ---------------------------------------------------------------------
# 6. FRAUD APPLICATION GENERATION
# ---------------------------------------------------------------------

def make_fraud_rings(start_application_number,
                     ring_sizes,
                     used_identity_pairs):
    """
    Generate fraud rings with payout-account reuse in every ring.

    Some rings share one payout account across all members. Other rings
    use payout accounts in pairs and connect those pairs with device/SIM
    overlaps. No ring relies on timing alone as its only connection.
    """
    applications = []
    labels = []
    private_truth = []
    application_number = start_application_number

    for ring_index, ring_size in enumerate(ring_sizes):
        ring_id = f"R{ring_index + 1:02d}"
        attack_family = ATTACK_FAMILIES[
            ring_index % len(ATTACK_FAMILIES)
        ]

        shared_account = opaque_id("p", f"fraud_ring_account_{ring_id}")
        shared_device = opaque_id("d", f"fraud_ring_device_{ring_id}")
        shared_sim = opaque_id("s", f"fraud_ring_sim_{ring_id}")
        ring_shared_ifsc = rng.choice(BRANCH_IFSCS)

        # Start early enough to allow different attack timelines to unfold.
        base_timestamp = START_DATE + timedelta(
            days=rng.randint(0, 55),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )

        # For pair-account families, every complete pair shares an account.
        # An odd final member gets a separate account; the device/SIM chain
        # still connects that member to the ring.
        number_of_pair_accounts = (ring_size + 1) // 2
        pair_account_ids = [
            opaque_id("p", f"fraud_{ring_id}_pair_account_{j}")
            for j in range(number_of_pair_accounts)
        ]
        pair_account_ifscs = {
            account: rng.choice(BRANCH_IFSCS)
            for account in pair_account_ids
        }

        # Multiple-account overlap family uses the same pair-sized account
        # groups, with alternating device and SIM links between groups.
        if attack_family == "shared_payout_identity_variants":
            variant_base_first = fake.first_name()
            variant_base_last = fake.last_name()
            variant_base_dob = DOB_REFERENCE_DATE - timedelta(
                days=rng.randint(30 * 365, 50 * 365)
            )

        for member_index in range(ring_size):
            person_key = f"fraud_{ring_id}_person_{member_index + 1}"
            person = make_person(person_key, used_identity_pairs)

            if attack_family in {
                "shared_payout_only",
                "shared_payout_device",
                "shared_payout_sim",
                "shared_payout_coordinated_burst",
                "shared_payout_identity_variants",
            }:
                person["payout_account_hash"] = shared_account
                person["ifsc"] = ring_shared_ifsc

            if attack_family == "shared_payout_device":
                person["device_id"] = shared_device

            elif attack_family == "shared_payout_sim":
                person["sim_hash"] = shared_sim

            elif attack_family in {
                "paired_payout_accounts_device_chain",
                "paired_payout_accounts_sim_chain",
                "multi_account_overlap_chain",
            }:
                account_index = member_index // 2
                account = pair_account_ids[account_index]
                person["payout_account_hash"] = account
                person["ifsc"] = pair_account_ifscs[account]

                # Link the last member of one account-pair to the first
                # member of the next pair. No device/SIM identifier is
                # intended to be shared by three or more ring members.
                if member_index % 2 == 1 and member_index + 1 < ring_size:
                    link_id = member_index // 2

                    if attack_family in {
                        "paired_payout_accounts_device_chain",
                        "multi_account_overlap_chain",
                    }:
                        link_device = opaque_id(
                            "d", f"fraud_{ring_id}_cross_pair_device_{link_id}"
                        )
                        person["device_id"] = link_device
                    if attack_family in {
                        "paired_payout_accounts_sim_chain",
                        "multi_account_overlap_chain",
                    }:
                        link_sim = opaque_id(
                            "s", f"fraud_{ring_id}_cross_pair_sim_{link_id}"
                        )
                        person["sim_hash"] = link_sim

                elif member_index % 2 == 0 and member_index > 0:
                    # This is the first member of a new pair; match the
                    # preceding pair's outgoing link.
                    link_id = (member_index // 2) - 1

                    if attack_family in {
                        "paired_payout_accounts_device_chain",
                        "multi_account_overlap_chain",
                    }:
                        person["device_id"] = opaque_id(
                            "d", f"fraud_{ring_id}_cross_pair_device_{link_id}"
                        )

                    if attack_family in {
                        "paired_payout_accounts_sim_chain",
                        "multi_account_overlap_chain",
                    }:
                        person["sim_hash"] = opaque_id(
                            "s", f"fraud_{ring_id}_cross_pair_sim_{link_id}"
                        )

            # The identity-variation family resembles one identity being
            # submitted with small name/DOB changes, while reusing the
            # payout account. Each application still has its own device/SIM.
            if attack_family == "shared_payout_identity_variants":
                variant_name = make_name_variant(
                    variant_base_first, variant_base_last
                )
                variant_dob = (
                    variant_base_dob + timedelta(days=(member_index % 7) - 3)
                ).date().isoformat()

                # Guard against an accidental duplicate identity pair.
                while (variant_name.casefold(), variant_dob) in used_identity_pairs:
                    variant_dob = (
                        datetime.fromisoformat(variant_dob) + timedelta(days=1)
                    ).date().isoformat()

                used_identity_pairs.add((variant_name.casefold(), variant_dob))
                person["name"] = variant_name
                person["dob"] = variant_dob

            # Different rings have different temporal signatures: a burst,
            # a short cluster, or activity spread over several weeks.
            if attack_family == "shared_payout_coordinated_burst":
                timestamp = base_timestamp + timedelta(
                    minutes=rng.randint(0, 90),
                    seconds=rng.randint(0, 59),
                )
                # Amounts are related but not identical within a burst.
                amount = make_loan_amount(fraud=True, coordinated=True)
            else:
                spread_days = {
                    "shared_payout_only": 20,
                    "shared_payout_device": 7,
                    "shared_payout_sim": 14,
                    "paired_payout_accounts_device_chain": 30,
                    "paired_payout_accounts_sim_chain": 24,
                    "multi_account_overlap_chain": 18,
                    "shared_payout_identity_variants": 10,
                }.get(attack_family, 15)
                timestamp = base_timestamp + timedelta(
                    days=rng.randint(0, spread_days),
                    hours=rng.randint(0, 23),
                    minutes=rng.randint(0, 59),
                    seconds=rng.randint(0, 59),
                )
                amount = make_loan_amount(fraud=True)

            # base_timestamp is at most day 78 and the offset at most 5 days,
            # so all generated fraud timestamps remain inside the 90-day window.
            if not (START_DATE <= timestamp < START_DATE + timedelta(days=WINDOW_DAYS)):
                raise AssertionError("Fraud timestamp escaped the 90-day window.")

            application = make_application(
                application_number,
                person,
                timestamp,
                amount=amount,
            )
            applications.append(application)

            labels.append({
                "application_id": application["application_id"],
                "ring_id": ring_id,
            })

            private_truth.append({
                "application_id": application["application_id"],
                "person_key": person_key,
                "is_ring_member": 1,
                "ring_id": ring_id,
                "attack_family": attack_family,
                "population_type": "fraud_ring_member",
            })

            application_number += 1

    return applications, labels, private_truth


# ---------------------------------------------------------------------
# 7. APPLICATION ID RANDOMIZATION
# ---------------------------------------------------------------------

def assign_application_ids_by_timestamp(applications, labels, private_truth):
    """
    Sort applications chronologically, then assign public IDs in time order.
    The same old-to-new mapping is applied to labels and private truth.
    """
    # Sorting is stable: if two applications have the same timestamp,
    # their pre-sort shuffled order determines their tie order.
    applications.sort(key=lambda row: datetime.fromisoformat(row["ts"]))

    old_to_new = {
        row["application_id"]: f"A{index:05d}"
        for index, row in enumerate(applications, start=1)
    }

    for row in applications:
        row["application_id"] = old_to_new[row["application_id"]]

    for row in labels:
        row["application_id"] = old_to_new[row["application_id"]]

    for row in private_truth:
        row["application_id"] = old_to_new[row["application_id"]]


# ---------------------------------------------------------------------
# 8. VALIDATION
# ---------------------------------------------------------------------

def validate_dataset(applications, labels, private_truth):
    """Validate format, counts, time/channel balance and ring relationships."""
    application_ids = [row["application_id"] for row in applications]

    # Public IDs must increase in chronological application order.
    timestamps = [datetime.fromisoformat(row["ts"]) for row in applications]
    assert timestamps == sorted(timestamps)
    assert application_ids == [
        f"A{index:05d}" for index in range(1, len(applications) + 1)
    ]

    assert len(applications) == N_APPLICATIONS
    assert len(set(application_ids)) == N_APPLICATIONS
    assert len(labels) == N_FRAUD_MEMBERS
    assert 0.02 <= len(labels) / len(applications) <= 0.10

    application_id_set = set(application_ids)
    assert all(row["application_id"] in application_id_set for row in labels)
    assert len({row["application_id"] for row in labels}) == len(labels)

    ring_counts = Counter(row["ring_id"] for row in labels)
    assert len(ring_counts) >= 3
    assert all(size >= 2 for size in ring_counts.values())

    assert all(
        1000 <= int(row["amount"]) <= 50000
        and int(row["amount"]) % 500 == 0
        for row in applications
    )
    assert all(
        len(row["pin_code"]) == 6
        and row["pin_code"].isdigit()
        and row["pin_code"][0] != "0"
        and row["pin_code"] in PIN_CODES
        for row in applications
    )
    assert all(
        len(row["ifsc"]) == 11
        and row["ifsc"][:4].isalpha()
        and row["ifsc"][4] == "0"
        and row["ifsc"][5:].isdigit()
        for row in applications
    )
    assert all(row["channel"] in CHANNELS for row in applications)

    for row in applications:
        timestamp = datetime.fromisoformat(row["ts"])
        assert START_DATE <= timestamp < START_DATE + timedelta(days=WINDOW_DAYS)

    # Same payout account must always map to exactly one IFSC.
    account_to_ifsc = defaultdict(set)
    for row in applications:
        account_to_ifsc[row["payout_account_hash"]].add(row["ifsc"])
    assert all(len(ifscs) == 1 for ifscs in account_to_ifsc.values())

    # Every fraud ring must reuse at least one payout account.
    app_by_id = {row["application_id"]: row for row in applications}
    ring_accounts = defaultdict(Counter)
    for label in labels:
        app = app_by_id[label["application_id"]]
        ring_accounts[label["ring_id"]][app["payout_account_hash"]] += 1
    assert all(
        max(account_counts.values()) >= 2
        for account_counts in ring_accounts.values()
    )

    assert len(private_truth) == N_APPLICATIONS

    truth_by_id = {row["application_id"]: row for row in private_truth}
    genuine_rows = [
        app for app in applications
        if truth_by_id[app["application_id"]]["is_ring_member"] == 0
    ]

    # Do not force exact channel/hour balance: real activity is uneven.
    genuine_channel_counts = Counter(row["channel"] for row in genuine_rows)
    assert set(genuine_channel_counts) == set(CHANNELS)

    genuine_hour_counts = Counter(
        datetime.fromisoformat(row["ts"]).hour for row in genuine_rows
    )

    attack_families = {
        row["attack_family"]
        for row in private_truth
        if row["is_ring_member"] == 1
    }
    assert len(attack_families) >= 2

    return ring_counts, attack_families, genuine_channel_counts, genuine_hour_counts


# ---------------------------------------------------------------------
# 9. CSV WRITING
# ---------------------------------------------------------------------

def write_csv(file_path, rows, fieldnames):
    file_path.parent.mkdir(parents=True, exist_ok=True)

    with open(file_path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# ---------------------------------------------------------------------
# 10. MAIN FUNCTION
# ---------------------------------------------------------------------

def main():
    global rng, fake, BRANCH_IFSCS, PUBLIC_DIR, PRIVATE_DIR, SEED
    parser = argparse.ArgumentParser(description="Generate the PS-02 synthetic dataset.")
    parser.add_argument("--seed", type=int, default=SEED,
                        help="reproducible random seed (default: %(default)s)")
    parser.add_argument("--output-dir", type=Path, default=PUBLIC_DIR,
                        help="directory for applications.csv, labels.csv, and README.md")
    parser.add_argument("--private-dir", type=Path, default=PRIVATE_DIR,
                        help="directory for generation_truth_PRIVATE.csv")
    args = parser.parse_args()
    SEED = args.seed
    PUBLIC_DIR = args.output_dir
    PRIVATE_DIR = args.private_dir
    rng = random.Random(SEED)
    fake = Faker("en_IN")
    fake.seed_instance(SEED)
    BRANCH_IFSCS = [
        bank + "0" + "".join(rng.choice("0123456789") for _ in range(6))
        for bank in BANK_CODES
        for _ in range(5)
    ]

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)

    used_identity_pairs = set()

    genuine_apps, genuine_truth, next_app_number = (
        make_genuine_applications(
            start_application_number=1,
            used_identity_pairs=used_identity_pairs,
        )
    )

    ring_sizes = make_ring_sizes(
        total_members=N_FRAUD_MEMBERS,
        number_of_rings=N_FRAUD_RINGS,
    )

    fraud_apps, labels, fraud_truth = make_fraud_rings(
        start_application_number=next_app_number,
        ring_sizes=ring_sizes,
        used_identity_pairs=used_identity_pairs,
    )

    applications = genuine_apps + fraud_apps
    private_truth = genuine_truth + fraud_truth

    # Shuffle first to randomize ties, then sort chronologically and assign IDs.
    rng.shuffle(applications)
    rng.shuffle(labels)
    rng.shuffle(private_truth)

    assign_application_ids_by_timestamp(
        applications,
        labels,
        private_truth,
    )

    (
        ring_counts,
        attack_families,
        genuine_channel_counts,
        genuine_hour_counts,
    ) = validate_dataset(applications, labels, private_truth)

    application_fields = [
        "application_id", "ts", "name", "dob", "pin_code",
        "device_id", "sim_hash", "payout_account_hash",
        "ifsc", "amount", "channel",
    ]
    label_fields = ["application_id", "ring_id"]
    truth_fields = [
        "application_id", "person_key", "is_ring_member",
        "ring_id", "attack_family", "population_type",
    ]

    write_csv(
        PUBLIC_DIR / "applications.csv",
        applications,
        application_fields,
    )
    write_csv(
        PUBLIC_DIR / "labels.csv",
        labels,
        label_fields,
    )
    write_csv(
        PRIVATE_DIR / "generation_truth_PRIVATE.csv",
        private_truth,
        truth_fields,
    )
    write_csv(
        Path(__file__).with_name("pin_code_reference.csv"),
        [
            {"pin_code": pin, "centre": centre, "state": state,
             "rbi_tier_census_2011": tier}
            for pin, centre, state, tier in PIN_CENTRES
        ],
        ["pin_code", "centre", "state", "rbi_tier_census_2011"],
    )

    # README stays below the challenge's 300-word limit and explains
    # what each attack family does, not just its name.
    readme = [
        "# PS-02 Synthetic Dataset",
        "",
        f"Generator seed: {SEED}.",
        "",
        "## Attack families",
        "Attack family: shared_payout_only",
        "A payout account is shared; devices and SIMs differ.",
        "Attack family: shared_payout_device",
        "A payout account and device are shared.",
        "Attack family: shared_payout_sim",
        "A payout account and SIM are shared.",
        "Attack family: shared_payout_coordinated_burst",
        "A payout account is reused in a short application burst.",
        "Attack family: paired_payout_accounts_device_chain",
        "Accounts are shared in pairs; devices link adjacent pairs.",
        "Attack family: paired_payout_accounts_sim_chain",
        "Accounts are shared in pairs; SIMs link adjacent pairs.",
        "Attack family: multi_account_overlap_chain",
        "Multiple pair-shared accounts are linked by devices and SIMs.",
        "Attack family: shared_payout_identity_variants",
        "A payout account is reused with small name/DOB variations.",
        "",
        "## Generation details",
        f"- {N_APPLICATIONS} applications: {N_GENUINE_APPLICATIONS} genuine and {N_FRAUD_MEMBERS} fraud members.",
        f"- {N_FRAUD_RINGS} rings; sizes: {sorted(ring_counts.values())}.",
        "- Genuine device, SIM and payout sharing groups are randomly selected.",
        "- Some genuine applicants repeat and may change devices or SIMs.",
        "- Genuine activity has uneven hourly and channel distributions.",
        "- Loan amounts are bounded and right-skewed; fraud amounts overlap genuine amounts.",
        "- Fraud timelines include bursts, short clusters and multi-week activity.",
        "- Every ring reuses at least one payout account; timing is not its only link.",
        "- IFSCs are synthetic branch-shaped values, not verified branches.",
        "- PINs map to centres classified Tier 2-4 by the RBI population bands using Census 2011 populations.",
        "- PIN-to-centre mapping and tier are in the repository's pin_code_reference.csv.",
        "- The published challenge schema has no UPI-ID column; payout accounts use opaque hashes.",
        "- Synthetic patterns are stress-test choices, not prevalence estimates.",
        "",
        "## File handling",
        "- applications.csv is detector input; labels.csv is evaluation-only.",
        "- Private generation truth must never be given to run.py.",
        "",
        "Synthetic challenge data only; not a production fraud model.",
    ]

    (PUBLIC_DIR / "README.md").write_text(
        "\n".join(readme) + "\n",
        encoding="utf-8",
    )

    print("\nDATASET GENERATED SUCCESSFULLY")
    print("--------------------------------")
    print(f"Applications:       {len(applications)}")
    print(f"Genuine apps:       {len(genuine_apps)}")
    print(f"Fraud ring members: {len(labels)}")
    print(f"Fraud percentage:   {len(labels) / len(applications) * 100:.2f}%")
    print(f"Number of rings:    {len(ring_counts)}")
    print(f"Ring sizes:         {sorted(ring_counts.values())}")
    print(f"Attack families:    {sorted(attack_families)}")
    print(f"Genuine channels:   {dict(genuine_channel_counts)}")
    print(f"Genuine hour counts: {dict(sorted(genuine_hour_counts.items()))}")
    print(f"Unique identities:  {len(used_identity_pairs)}")
    print("\nPublic files saved in:", PUBLIC_DIR.resolve())
    print("Private truth saved in:", PRIVATE_DIR.resolve())


if __name__ == "__main__":
    main()
