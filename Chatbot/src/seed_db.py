"""
SYNTHETIC/DEMO data seeder for data/structured/hotspots.db.

Every value below is generated from a seeded RNG (random.seed(42)) - ward names, zones,
localities, larval indices, and case counts are invented for demonstration and are
plausible-looking, NOT real. This is NOT authoritative Nashik Municipal Corporation
surveillance data: no NMC figures, records, or coordinates are used anywhere in this file.

Official NMC ward-level surveillance data has not been acquired
(see dataset/metadata/missing_data.md). Do not present output of this seeder, or anything
derived from it, as official surveillance. Covers 2024-2026 for 31 demo wards.
"""

import sys
from pathlib import Path
import random
from datetime import datetime, timedelta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.db import init_db, execute_non_query, query_db

NASHIK_ZONES_WARDS = {
    "Panchavati": ["Ward 1 (Panchavati Karanja)", "Ward 2 (Ramkund)", "Ward 3 (Nimani)", "Ward 4 (Kalaram Temple)", "Ward 5 (Makhmalabad)"],
    "Nashik East": ["Ward 6 (Dwarka)", "Ward 7 (Bhadrakali)", "Ward 8 (Old Nashik)", "Ward 9 (Shalimar)", "Ward 10 (Ganjamal)"],
    "Nashik West": ["Ward 11 (College Road)", "Ward 12 (Gangapur Road)", "Ward 13 (Mahatma Nagar)", "Ward 14 (Canada Corner)", "Ward 15 (Sharanpur)"],
    "Cidco": ["Ward 16 (Cidco Uttam Nagar)", "Ward 17 (Pawan Nagar)", "Ward 18 (Trimurti Chowk)", "Ward 19 (Ambad)", "Ward 20 (Kamgar Nagar)"],
    "Satpur": ["Ward 21 (Satpur MIDC)", "Ward 22 (Ashok Nagar)", "Ward 23 (Trimbak Road)", "Ward 24 (Radhakrishna Nagar)", "Ward 25 (Papurwadi)"],
    "Nashik Road": ["Ward 26 (Nashik Road Station)", "Ward 27 (Jail Road)", "Ward 28 (Upnagar)", "Ward 29 (Deolali Gaon)", "Ward 30 (Bytco Chowk)", "Ward 31 (Bodhle Nagar)"],
}

SPECIES = ["Aedes aegypti", "Aedes albopictus", "Anopheles stephensi", "Culex quinquefasciatus"]
DISEASES = ["Dengue", "Malaria", "Chikungunya", "Zika"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
YEARS = [2024, 2025, 2026]


def create_tables(conn):
    cursor = conn.cursor()
    cursor.execute("DROP TABLE IF EXISTS hotspots;")
    cursor.execute("DROP TABLE IF EXISTS disease_cases;")
    cursor.execute("DROP TABLE IF EXISTS surveillance_surveys;")

    cursor.execute("""
    CREATE TABLE hotspots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ward_id INTEGER NOT NULL,
        ward_name TEXT NOT NULL,
        zone TEXT NOT NULL,
        locality TEXT NOT NULL,
        risk_level TEXT NOT NULL,
        house_index REAL NOT NULL,
        breteau_index REAL NOT NULL,
        container_index REAL NOT NULL,
        pupal_index REAL NOT NULL,
        primary_species TEXT NOT NULL,
        dengue_cases INTEGER NOT NULL,
        malaria_cases INTEGER NOT NULL,
        chikungunya_cases INTEGER NOT NULL,
        survey_date TEXT NOT NULL,
        month TEXT NOT NULL,
        year INTEGER NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE disease_cases (
        case_id INTEGER PRIMARY KEY AUTOINCREMENT,
        ward_name TEXT NOT NULL,
        zone TEXT NOT NULL,
        disease TEXT NOT NULL,
        case_count INTEGER NOT NULL,
        month TEXT NOT NULL,
        year INTEGER NOT NULL,
        report_date TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE surveillance_surveys (
        survey_id INTEGER PRIMARY KEY AUTOINCREMENT,
        ward_name TEXT NOT NULL,
        zone TEXT NOT NULL,
        houses_inspected INTEGER NOT NULL,
        houses_positive INTEGER NOT NULL,
        containers_inspected INTEGER NOT NULL,
        containers_positive INTEGER NOT NULL,
        species_found TEXT NOT NULL,
        survey_date TEXT NOT NULL,
        month TEXT NOT NULL,
        year INTEGER NOT NULL
    );
    """)
    conn.commit()


def seed_database():
    conn = init_db()
    create_tables(conn)
    cursor = conn.cursor()

    random.seed(42)  # Deterministic seed

    hotspot_records = []
    disease_records = []
    surveillance_records = []

    ward_counter = 1
    for zone, ward_list in NASHIK_ZONES_WARDS.items():
        for ward_name in ward_list:
            ward_id = ward_counter
            ward_counter += 1

            for year in YEARS:
                for month_idx, month in enumerate(MONTHS, 1):
                    # Skip future months in 2026 beyond August
                    if year == 2026 and month_idx > 8:
                        continue

                    day = random.randint(1, 28)
                    date_str = f"{year}-{month_idx:02d}-{day:02d}"

                    # Base risk characteristics
                    if ward_id in [4, 7, 10, 16, 19, 21, 26]:  # High risk wards
                        risk_level = "High"
                        hi = round(random.uniform(12.0, 28.5), 2)
                        bi = round(random.uniform(25.0, 65.0), 2)
                        ci = round(random.uniform(15.0, 35.0), 2)
                        pi = round(random.uniform(5.0, 18.0), 2)
                        dengue = random.randint(15, 60)
                        malaria = random.randint(5, 25)
                        chikungunya = random.randint(2, 12)
                    elif ward_id in [2, 6, 12, 17, 22, 28]:  # Medium risk wards
                        risk_level = "Medium"
                        hi = round(random.uniform(5.0, 11.9), 2)
                        bi = round(random.uniform(10.0, 24.9), 2)
                        ci = round(random.uniform(6.0, 14.9), 2)
                        pi = round(random.uniform(2.0, 4.9), 2)
                        dengue = random.randint(4, 14)
                        malaria = random.randint(1, 8)
                        chikungunya = random.randint(0, 4)
                    else:  # Low risk wards
                        risk_level = "Low"
                        hi = round(random.uniform(0.5, 4.9), 2)
                        bi = round(random.uniform(1.0, 9.9), 2)
                        ci = round(random.uniform(1.0, 5.9), 2)
                        pi = round(random.uniform(0.1, 1.9), 2)
                        dengue = random.randint(0, 3)
                        malaria = random.randint(0, 2)
                        chikungunya = 0

                    locality = f"{ward_name.split('(')[-1].replace(')', '')} Area"
                    primary_species = random.choice(SPECIES)

                    hotspot_records.append((
                        ward_id, ward_name, zone, locality, risk_level,
                        hi, bi, ci, pi, primary_species,
                        dengue, malaria, chikungunya, date_str, month, year
                    ))

                    # Individual Disease Case Table Records
                    disease_records.append((ward_name, zone, "Dengue", dengue, month, year, date_str))
                    disease_records.append((ward_name, zone, "Malaria", malaria, month, year, date_str))
                    disease_records.append((ward_name, zone, "Chikungunya", chikungunya, month, year, date_str))

                    # Surveillance Survey Records
                    houses_inspected = random.randint(150, 300)
                    houses_pos = int(houses_inspected * (hi / 100.0))
                    containers_inspected = random.randint(400, 800)
                    containers_pos = int(containers_inspected * (ci / 100.0))
                    surveillance_records.append((
                        ward_name, zone, houses_inspected, houses_pos,
                        containers_inspected, containers_pos, primary_species,
                        date_str, month, year
                    ))

    cursor.executemany("""
    INSERT INTO hotspots (
        ward_id, ward_name, zone, locality, risk_level,
        house_index, breteau_index, container_index, pupal_index, primary_species,
        dengue_cases, malaria_cases, chikungunya_cases, survey_date, month, year
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, hotspot_records)

    cursor.executemany("""
    INSERT INTO disease_cases (ward_name, zone, disease, case_count, month, year, report_date)
    VALUES (?, ?, ?, ?, ?, ?, ?);
    """, disease_records)

    cursor.executemany("""
    INSERT INTO surveillance_surveys (
        ward_name, zone, houses_inspected, houses_positive,
        containers_inspected, containers_positive, species_found, survey_date, month, year
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, surveillance_records)

    conn.commit()
    conn.close()

    print(f"Successfully seeded database:")
    print(f"  - Hotspot Records: {len(hotspot_records)}")
    print(f"  - Disease Case Records: {len(disease_records)}")
    print(f"  - Surveillance Survey Records: {len(surveillance_records)}")


if __name__ == "__main__":
    seed_database()
