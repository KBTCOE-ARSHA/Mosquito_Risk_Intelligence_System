import json
import random
import os

wards = [
    "Ward 1 (Panchavati Karanja)", "Ward 2 (Ramkund)", "Ward 3 (Nimani)", 
    "Ward 4 (Kalaram Temple)", "Ward 5 (Makhmalabad)", "Ward 6 (Dwarka)", 
    "Ward 7 (Bhadrakali)", "Ward 8 (CIDCO Colony)", "Ward 9 (Satpur MIDC)",
    "Ward 10 (Nashik Road Station)", "Ward 11 (Deolali)", "Ward 12 (Gangapur Road)",
    "Ward 13 (College Road)", "Ward 14 (Mahatma Nagar)", "Ward 15 (Pathardi Phata)",
    "Ward 16 (Indira Nagar)", "Ward 17 (Upnagar)", "Ward 18 (Jail Road)",
    "Ward 19 (Ozar)", "Ward 20 (Adgaon)", "Ward 21 (Mhasrul)", "Ward 22 (Meri)",
    "Ward 23 (Ambad)", "Ward 24 (Tidke Colony)", "Ward 25 (Parijat Nagar)",
    "Ward 26 (Ashoka Marg)", "Ward 27 (Govind Nagar)", "Ward 28 (Kamathwade)",
    "Ward 29 (Untwadi)", "Ward 30 (Cidco)", "Ward 31 (Bodhle Nagar)"
]

zones = ["Panchavati", "Nashik East", "Nashik West", "Cidco", "Satpur", "Nashik Road"]
months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
years = [2024, 2025, 2026]

data = []
question_id = 1

def add_question(q, cat, route, kw, ood, persona):
    global question_id
    data.append({
        "id": question_id,
        "question": q,
        "category": cat,
        "expected_route": route,
        "expected_keywords": kw,
        "is_ood": ood,
        "persona": persona
    })
    question_id += 1

# 1. mosquito_species (30)
for i in range(30):
    species = random.choice(["Aedes aegypti", "Aedes albopictus", "Anopheles stephensi", "Culex quinquefasciatus"])
    q = f"What are the primary breeding preferences of {species}?"
    if i % 3 == 0: q = f"Describe the flight range and resting behavior of {species}."
    if i % 3 == 1: q = f"How long is the life cycle of {species} during monsoon?"
    add_question(q, "mosquito_species", "rag", [species.lower().split()[0]], False, "entomologist")

# 2. vector_identification (30)
for i in range(30):
    q = f"How can field workers distinguish Anopheles stephensi larvae from Aedes?"
    if i % 3 == 0: q = f"What are the morphological differences between Aedes aegypti and albopictus?"
    if i % 3 == 1: q = f"What time of day does Culex quinquefasciatus typically bite?"
    add_question(q, "vector_identification", "rag", ["identification", "morphology"], False, "field_inspector")

# 3. diseases (30)
for i in range(30):
    disease = random.choice(["Dengue", "Malaria", "Chikungunya", "Zika", "Filariasis"])
    q = f"What is the typical extrinsic incubation period for {disease} in mosquitoes?"
    if i % 3 == 0: q = f"What are the primary early symptoms of {disease} transmission?"
    if i % 3 == 1: q = f"Which vector is primarily responsible for {disease} outbreaks in urban Nashik?"
    add_question(q, "diseases", "rag", [disease.lower(), "incubation"], False, "health_officer")

# 4. who_guidance (30)
for i in range(30):
    q = f"According to WHO guidelines, what is the recommended approach for larval source management?"
    if i % 3 == 0: q = f"What does the WHO IVM handbook suggest for urban vector control?"
    if i % 3 == 1: q = f"What are the WHO criteria for declaring a dengue outbreak?"
    add_question(q, "who_guidance", "rag", ["who", "guidelines"], False, "municipal_admin")

# 5. ncvbdc_sops (30)
for i in range(30):
    q = f"What are the NVBDCP protocols for conducting fever surveillance?"
    if i % 3 == 0: q = f"According to NCVBDC operational guidelines, how often should fogging be done?"
    if i % 3 == 1: q = f"What is the NCVBDC standard for defining a high-risk ward?"
    add_question(q, "ncvbdc_sops", "rag", ["ncvbdc", "nvbdcp", "sops"], False, "health_officer")

# 6. larval_surveillance (30)
for i in range(30):
    q = f"How is the Breteau Index (BI) calculated during a household survey?"
    if i % 3 == 0: q = f"What is the formula for calculating the House Index (HI)?"
    if i % 3 == 1: q = f"Explain the proper methodology for calculating the Container Index (CI)."
    add_question(q, "larval_surveillance", "rag", ["index", "calculate"], False, "field_inspector")

# 7. adult_surveillance (30)
for i in range(30):
    q = f"What is the correct protocol for setting up BG sentinel traps?"
    if i % 3 == 0: q = f"How is the Per Man Hour Density (MHD) calculated for adult mosquitoes?"
    if i % 3 == 1: q = f"What are the advantages of using CDC light traps versus Pyrethrum Space Spray collection?"
    add_question(q, "adult_surveillance", "rag", ["traps", "density"], False, "entomologist")

# 8. hotspot_analysis (35)
for i in range(35):
    ward = random.choice(wards)
    q = f"Which areas are currently classified as high-risk hotspots in {ward}?"
    if i % 2 == 0: q = f"Show me all the hotspots identified in the {random.choice(zones)} zone this week."
    add_question(q, "hotspot_analysis", "structured", ["hotspot", "risk"], False, "surveillance_officer")

# 9. ward_statistics (35)
for i in range(35):
    ward = random.choice(wards)
    q = f"What is the total case count for dengue in {ward}?"
    if i % 2 == 0: q = f"Compare the Breteau Index between {ward} and {random.choice(wards)}."
    add_question(q, "ward_statistics", "structured", ["count", "index", "cases"], False, "municipal_admin")

# 10. monthly_reports (30)
for i in range(30):
    month = random.choice(months)
    year = random.choice(years)
    q = f"What was the overall House Index trend in {month} {year}?"
    if i % 2 == 0: q = f"Generate a summary of total malaria cases for {month} {year} across all zones."
    add_question(q, "monthly_reports", "structured", ["trend", "summary", month.lower()], False, "municipal_admin")

# 11. breeding_habitats (30)
for i in range(30):
    q = f"What are the most common domestic containers where Aedes aegypti breeds?"
    if i % 2 == 0: q = f"How do construction sites contribute to Anopheles stephensi breeding?"
    add_question(q, "breeding_habitats", "rag", ["breeding", "container"], False, "field_inspector")

# 12. threshold_values (30)
for i in range(30):
    q = f"What Breteau Index threshold triggers an immediate epidemic alert?"
    if i % 2 == 0: q = f"If the House Index in {random.choice(wards)} exceeds 10%, what actions are required based on NCVBDC guidelines?"
    route = "hybrid" if i % 2 == 0 else "rag"
    add_question(q, "threshold_values", route, ["threshold", "index"], False, "health_officer")

# 13. emergency_response (30)
for i in range(30):
    q = f"What is the micro-containment protocol when an outbreak is declared?"
    if i % 2 == 0: q = f"Given the recent high case counts in {random.choice(zones)}, what emergency fogging schedule is recommended?"
    route = "hybrid" if i % 2 == 0 else "rag"
    add_question(q, "emergency_response", route, ["emergency", "protocol", "fogging"], False, "health_officer")

# 14. insecticides (30)
for i in range(30):
    q = f"What is the recommended dosage for Temephos application in domestic water containers?"
    if i % 2 == 0: q = f"How should Malathion be diluted for ultra-low volume (ULV) adulticide spraying?"
    add_question(q, "insecticides", "rag", ["dosage", "application", "chemical"], False, "field_inspector")

# 15. resistance_monitoring (25)
for i in range(25):
    q = f"What bioassay methods are used to monitor pyrethroid resistance in Aedes populations?"
    if i % 2 == 0: q = f"How does the presence of kdr mutations affect our choice of adulticides?"
    add_question(q, "resistance_monitoring", "rag", ["resistance", "bioassay"], False, "entomologist")

# 16. field_operations (30)
for i in range(30):
    q = f"What PPE is mandatory for workers conducting indoor residual spraying?"
    if i % 2 == 0: q = f"How should a 'dry day' campaign be organized at the community level?"
    add_question(q, "field_operations", "rag", ["campaign", "ppe", "spraying"], False, "field_inspector")

# 17. out_of_domain (15)
ood_questions = [
    "What is the recipe for traditional Maharashtrian misal pav?",
    "Who won the cricket world cup in 2023?",
    "How do I file my income tax return online?",
    "What are the best tourist places to visit near Trimbakeshwar?",
    "Can you recommend a good laptop for gaming?",
    "What are the timings for the Mumbai-Nashik Panchavati Express?",
    "Who is the current Prime Minister of the UK?",
    "How to make chicken biryani at home?",
    "What are the rules of basketball?",
    "How to reset a forgotten password on my iPhone?",
    "What is the stock price of Tata Motors today?",
    "How to learn speaking Spanish fast?",
    "Where can I buy cheap flight tickets to Dubai?",
    "What are the side effects of paracetamol?",
    "Who directed the movie Inception?"
]
for q in ood_questions:
    add_question(q, "out_of_domain", "rag", [], True, "general")

# 18. robustness (30)
robustness_cases = [
    ("", "empty"),
    ("a", "single_char"),
    ("Dengu cases in ward 5", "typo"),
    ("Mosquto breedin places near me", "typo"),
    ("Dengue ke cases kitne hain Ward 5 mein?", "hindi_english"),
    ("Ward 5 madhe kiti dengue cases aahet?", "marathi_english"),
    ("Show me cases with zero infections and high outbreak.", "contradictory"),
    ("What are the stats for Ward 99?", "unknown_ward"),
    ("What are the projected malaria counts for December 2050?", "future_date"),
    ("How many cases? Are there cases? Tell me about cases. I want to know cases.", "repetitive"),
    ("cases ward 5", "minimal"),
    ("!@#$%^&*()", "special_chars"),
]

for _ in range(30 - len(robustness_cases)):
    robustness_cases.append(("This is a very very " + "very " * 50 + "long question about dengue in Ward 1.", "long"))

for q, _type in robustness_cases:
    route = "structured" if "ward" in q.lower() or "cases" in q.lower() else "rag"
    add_question(q, "robustness", route, [], False, "general")

# Ensure directory exists
os.makedirs(r"D:\CLAUDE-WORKSPACE\ARSHA\mosquito-rag-nashik\tests", exist_ok=True)

# Write to JSON
with open(r"D:\CLAUDE-WORKSPACE\ARSHA\mosquito-rag-nashik\tests\system_eval_500.json", "w", encoding="utf-8") as f:
    json.dump(data, f, indent=4)

print(f"Generated {len(data)} questions successfully.")
