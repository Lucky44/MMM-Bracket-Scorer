"""
Seed script for MMM Bracket Scorer 2026.
Run from project root: python scripts/seed.py
"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app, db
from app.models import Animal, Matchup, DIVISIONS

# ---------------------------------------------------------------------------
# TOURNAMENT DATA
# Each entry: (seed1, name1, seed2, name2)
# ---------------------------------------------------------------------------

BRACKET_DATA = {
    "Library Legends": [
        ("1",  "Nile Crocodile",           "16", "Papyrus"),
        ("8",  "European Rabbit",          "9",  "Mouse"),
        ("5",  "Grey Fox",                 "12", "Book Scorpion"),
        ("4",  "Eurasian Eagle Owl",       "13", "Silverfish"),
        ("6",  "Domestic Cat",             "11", "Common Pipistrelle Bat"),
        ("3",  "Domestic Dog",             "14", "Book Louse"),
        ("7",  "White Stork",              "10", "Mesopotamian Himri"),
        ("2",  "Lions",                    "15", "Mold"),
    ],
    "That's So Metal": [
        ("1",  "Honey Badger",             "WC", None),   # slot 1: WC winner placeholder
        ("8",  "Least Shrew",              "9",  "Long-tailed Planigale"),
        ("5",  "Common Chuckwalla",        "12", "Fringe-lipped Bat"),
        ("4",  "Pacific Lamprey",          "13", "Boneworm"),
        ("6",  "Southern Grasshopper Mouse", "11", "Uropygid"),
        ("3",  "Gila Monster",             "14", "Siberian Salamander"),
        ("7",  "Bloodworm",                "10", "Shrike"),
        ("2",  "Ossifrage",                "15", "Cicada Killer Wasp"),
    ],
    "Money Mammals": [
        ("1",  "Humpback Whale",           "16", "Red Squirrel"),
        ("8",  "Spectacled Bear",          "9",  "Eastern Gorilla"),
        ("5",  "Giraffe",                  "12", "Giant Anteater"),
        ("4",  "Indian Rhinoceros",        "13", "Chital"),
        ("6",  "Roan Antelope",            "11", "Bornean Orangutan"),
        ("3",  "Hippopotamus",             "14", "Brown-throated Sloth"),
        ("7",  "Arabian Oryx",             "10", "Eurasian Lynx"),
        ("2",  "Asian Elephant",           "15", "Beech Marten"),
    ],
    "Extinction Is Forever": [
        ("1",  "Steller's Sea Cow",        "16", "St. Kilda House Mouse"),
        ("8",  "Saudi Gazelle",            "9",  "Japanese Otter"),
        ("5",  "Baiji",                    "12", "Martinique Giant Rice Rat"),
        ("4",  "Caribbean Monk Seal",      "13", "Vallara"),
        ("6",  "Thylacine",                "11", "Little Swan Island Hutia"),
        ("3",  "Aurochs",                  "14", "Bramble Cay Melomys"),
        ("7",  "Falklands Wolf",           "10", "Sea Mink"),
        ("2",  "Wild Dromedary Camel",     "15", "NZ Greater Short-tailed Bat"),
    ],
}

METAL_WC = ("WC", "Bone Collector Caterpillar", "WC", "Assassin Bug")


def create_animals():
    """Create all Animal records and return name→Animal mapping."""
    animal_map = {}  # name → Animal

    for div, matchups in BRACKET_DATA.items():
        for seed1, name1, seed2, name2 in matchups:
            if name1 and name1 not in animal_map:
                a = Animal(name=name1, seed=seed1, division=div)
                db.session.add(a)
                animal_map[name1] = a
            if name2 and name2 not in animal_map:
                a = Animal(name=name2, seed=seed2, division=div)
                db.session.add(a)
                animal_map[name2] = a

    # Wild Card animals for Metal
    wc1_seed, wc1_name, wc2_seed, wc2_name = METAL_WC
    if wc1_name not in animal_map:
        a = Animal(name=wc1_name, seed=wc1_seed, division="That's So Metal")
        db.session.add(a)
        animal_map[wc1_name] = a
    if wc2_name not in animal_map:
        a = Animal(name=wc2_name, seed=wc2_seed, division="That's So Metal")
        db.session.add(a)
        animal_map[wc2_name] = a

    db.session.flush()  # assign IDs
    return animal_map


def get_all_division_animal_ids(animal_map, division):
    """Return list of all Animal IDs in a division."""
    return [a.id for a in animal_map.values() if a.division == division]


def create_matchups(animal_map):
    """Create all Matchup records with correct eligible_ids."""

    matchups_created = 0

    for div in DIVISIONS:
        r1_data = BRACKET_DATA[div]
        # All animal IDs in this division
        div_ids = get_all_division_animal_ids(animal_map, div)

        # ---------------------------------------------------------------
        # Wild Card (round 0) — only That's So Metal
        # ---------------------------------------------------------------
        if div == "That's So Metal":
            wc1_name = METAL_WC[1]
            wc2_name = METAL_WC[3]
            wc_a1 = animal_map[wc1_name]
            wc_a2 = animal_map[wc2_name]
            wc_matchup = Matchup(
                division=div,
                round_num=0,
                slot_num=1,
                animal1_id=wc_a1.id,
                animal2_id=wc_a2.id,
                winner_id=None,
                eligible_ids=json.dumps([wc_a1.id, wc_a2.id]),
            )
            db.session.add(wc_matchup)
            matchups_created += 1

        # ---------------------------------------------------------------
        # Round 1 — 8 matchups per division
        # ---------------------------------------------------------------
        r1_matchup_objs = []
        for slot_idx, (seed1, name1, seed2, name2) in enumerate(r1_data, start=1):
            if div == "That's So Metal" and slot_idx == 1:
                # Slot 1: Honey Badger vs WC Winner
                hb = animal_map["Honey Badger"]
                wc1 = animal_map[METAL_WC[1]]
                wc2 = animal_map[METAL_WC[3]]
                m = Matchup(
                    division=div,
                    round_num=1,
                    slot_num=slot_idx,
                    animal1_id=hb.id,
                    animal2_id=None,  # WC winner TBD
                    winner_id=None,
                    eligible_ids=json.dumps([hb.id, wc1.id, wc2.id]),
                )
            else:
                a1 = animal_map[name1]
                a2 = animal_map[name2]
                m = Matchup(
                    division=div,
                    round_num=1,
                    slot_num=slot_idx,
                    animal1_id=a1.id,
                    animal2_id=a2.id,
                    winner_id=None,
                    eligible_ids=json.dumps([a1.id, a2.id]),
                )
            db.session.add(m)
            r1_matchup_objs.append(m)
            matchups_created += 1

        db.session.flush()  # need IDs for eligible computation

        # Gather all animals per R1 slot for propagating eligibility
        # r1_slot_eligible[slot_idx] = list of animal IDs that can win from that slot
        r1_slot_eligible = {}
        for slot_idx, m in enumerate(r1_matchup_objs, start=1):
            r1_slot_eligible[slot_idx] = json.loads(m.eligible_ids)

        # ---------------------------------------------------------------
        # Round 2 — 4 matchups per division
        # slot 1: R1 slots 1+2 | slot 2: R1 slots 3+4 | slot 3: 5+6 | slot 4: 7+8
        # ---------------------------------------------------------------
        r2_matchup_objs = []
        for slot_num in range(1, 5):
            s1 = (slot_num - 1) * 2 + 1
            s2 = s1 + 1
            eligible = r1_slot_eligible[s1] + r1_slot_eligible[s2]
            m = Matchup(
                division=div,
                round_num=2,
                slot_num=slot_num,
                animal1_id=None,
                animal2_id=None,
                winner_id=None,
                eligible_ids=json.dumps(eligible),
            )
            db.session.add(m)
            r2_matchup_objs.append(m)
            matchups_created += 1

        # ---------------------------------------------------------------
        # Round 3 — 2 matchups per division
        # slot 1: R1 slots 1-4 animals | slot 2: R1 slots 5-8 animals
        # ---------------------------------------------------------------
        r3_matchup_objs = []
        for slot_num in range(1, 3):
            s1 = (slot_num - 1) * 4 + 1
            eligible = []
            for rs in range(s1, s1 + 4):
                eligible += r1_slot_eligible[rs]
            m = Matchup(
                division=div,
                round_num=3,
                slot_num=slot_num,
                animal1_id=None,
                animal2_id=None,
                winner_id=None,
                eligible_ids=json.dumps(eligible),
            )
            db.session.add(m)
            r3_matchup_objs.append(m)
            matchups_created += 1

        # ---------------------------------------------------------------
        # Round 4 (Division Final) — 1 matchup per division
        # eligible: all 16 division animals
        # ---------------------------------------------------------------
        m = Matchup(
            division=div,
            round_num=4,
            slot_num=1,
            animal1_id=None,
            animal2_id=None,
            winner_id=None,
            eligible_ids=json.dumps(div_ids),
        )
        db.session.add(m)
        matchups_created += 1

    # -------------------------------------------------------------------
    # Round 5 — Semifinals (division='Cross'), 2 matchups
    # Slot 1: Library Legends + That's So Metal
    # Slot 2: Money Mammals + Extinction Is Forever
    # -------------------------------------------------------------------
    semi_pairs = [
        (1, ["Library Legends", "That's So Metal"]),
        (2, ["Money Mammals",   "Extinction Is Forever"]),
    ]
    for slot_num, divs in semi_pairs:
        eligible = []
        for d in divs:
            eligible += get_all_division_animal_ids(animal_map, d)
        m = Matchup(
            division='Cross',
            round_num=5,
            slot_num=slot_num,
            animal1_id=None,
            animal2_id=None,
            winner_id=None,
            eligible_ids=json.dumps(eligible),
        )
        db.session.add(m)
        matchups_created += 1

    # -------------------------------------------------------------------
    # Round 6 — Championship (division='Cross'), 1 matchup
    # eligible: all animals from all divisions
    # -------------------------------------------------------------------
    all_ids = [a.id for a in animal_map.values()]
    m = Matchup(
        division='Cross',
        round_num=6,
        slot_num=1,
        animal1_id=None,
        animal2_id=None,
        winner_id=None,
        eligible_ids=json.dumps(all_ids),
    )
    db.session.add(m)
    matchups_created += 1

    db.session.commit()
    return matchups_created


def main():
    app = create_app()
    with app.app_context():
        print("Dropping and recreating all tables...")
        db.drop_all()
        db.create_all()

        print("Creating animals...")
        animal_map = create_animals()
        print(f"  Created {len(animal_map)} animals.")

        print("Creating matchups...")
        n_matchups = create_matchups(animal_map)
        print(f"  Created {n_matchups} matchups.")

        # Summary
        print("\n--- Summary ---")
        for div in DIVISIONS + ['Cross']:
            count = Matchup.query.filter_by(division=div).count()
            print(f"  {div}: {count} matchups")

        total_animals = Animal.query.count()
        total_matchups = Matchup.query.count()
        print(f"\n  Total animals:  {total_animals}")
        print(f"  Total matchups: {total_matchups}")
        print("\nDone! Database seeded successfully.")


if __name__ == '__main__':
    main()
