"""Migrate cadres + fix salary grades — bila kugusa regions/districts/schools/facilities.

Inafanya mambo matatu tu:
  1. Sasisha cadres: category 'utawala' → 'watumishi_wa_umma' (zote)
  2. Re-seed cadres zote (replace complete) — data sahihi za 2025
  3. Re-seed salary_grades — TGTS A-H (ilikuwa A-D tu)

Run:
    docker exec kv_backend python scripts/migrate_cadres.py
au:
    python scripts/migrate_cadres.py
"""
import os
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin",
)

CADRES = [
    # Afya — Wizara ya Afya
    {"code": "MED_SPECIALIST",   "category": "health", "display_name": "Medical Specialist",             "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    {"code": "DENTAL_SPECIALIST","category": "health", "display_name": "Dental Specialist",              "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    {"code": "BIOMED_ENG_2",     "category": "health", "display_name": "Biomedical Engineer II",         "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    {"code": "CHEM_2",           "category": "health", "display_name": "Chemist II",                     "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    {"code": "HEALTH_RECORDER_2","category": "health", "display_name": "Health Recorder II",             "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    {"code": "OPHTHALMIC",       "category": "health", "display_name": "Ophthalmic Optician II",         "requires_subjects": False, "sector": "wizara_afya", "salary_scheme": "TGHS"},
    # Afya — Wote (TAMISEMI + Wizara ya Afya)
    {"code": "CO",          "category": "health", "display_name": "Clinical Officer",                       "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "ACO",         "category": "health", "display_name": "Assistant Clinical Officer",             "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "CA",          "category": "health", "display_name": "Clinical Assistant",                     "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "AMO",         "category": "health", "display_name": "Assistant Medical Officer",              "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "MD",          "category": "health", "display_name": "Medical Doctor (MD)",                    "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "ANO",         "category": "health", "display_name": "Assistant Nursing Officer (ANO)",        "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "NO",          "category": "health", "display_name": "Nursing Officer (NO)",                   "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "EN",          "category": "health", "display_name": "Enrolled Nurse (EN)",                    "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "RN",          "category": "health", "display_name": "Registered Nurse (RN)",                  "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "LAB_TECH_1",  "category": "health", "display_name": "Laboratory Technologist I",             "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "LAB_TECH_2",  "category": "health", "display_name": "Laboratory Technologist II",            "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "LAB_SCI_2",   "category": "health", "display_name": "Laboratory Scientist II",               "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "LAB_ASST",    "category": "health", "display_name": "Laboratory Assistant",                  "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "SR_LAB_ASST", "category": "health", "display_name": "Senior Laboratory Assistant I",        "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "MALT",        "category": "health", "display_name": "Medical Laboratory Technologist",       "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "PHARM_2",     "category": "health", "display_name": "Pharmacist II",                         "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "HA",          "category": "health", "display_name": "Health Assistant (HA)",                 "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},
    {"code": "MA",          "category": "health", "display_name": "Medical Attendant (MA)",                "requires_subjects": False, "sector": "all", "salary_scheme": "TGHS"},

    # Elimu — Msingi / Sekondari / Special
    {"code": "TEACHER_PRIMARY",   "category": "education", "display_name": "Mwalimu wa Elimu ya Msingi",               "requires_subjects": False, "level": "Primary",   "sector": "tamisemi", "salary_scheme": "TGTS"},
    {"code": "TEACHER_SECONDARY", "category": "education", "display_name": "Mwalimu wa Elimu ya Sekondari",            "requires_subjects": True,  "level": "Secondary", "sector": "tamisemi", "salary_scheme": "TGTS"},
    {"code": "TEACHER_SPECIAL",   "category": "education", "display_name": "Mwalimu wa Elimu ya Pekee (Special Needs)","requires_subjects": False, "level": "Primary",   "sector": "tamisemi", "salary_scheme": "TGTS"},
    {"code": "LAB_TECH_SCHOOL",   "category": "education", "display_name": "Lab Technician (Shule ya Sekondari)",       "requires_subjects": False, "level": "Secondary", "sector": "tamisemi", "salary_scheme": "TGS"},

    # Elimu ya Juu — TCU
    {"code": "PUTS_1", "category": "tcu", "display_name": "Tutorial Assistant",   "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},
    {"code": "PUTS_2", "category": "tcu", "display_name": "Assistant Lecturer",   "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},
    {"code": "PUTS_3", "category": "tcu", "display_name": "Lecturer",             "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},
    {"code": "PUTS_4", "category": "tcu", "display_name": "Senior Lecturer",      "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},
    {"code": "PUTS_5", "category": "tcu", "display_name": "Associate Professor",  "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},
    {"code": "PUTS_6", "category": "tcu", "display_name": "Professor",            "requires_subjects": False, "level": "University", "sector": "tcu", "salary_scheme": "PUTS"},

    # Elimu ya Juu — NACTVET
    {"code": "PHTS_1",    "category": "nactvet", "display_name": "Higher Technical Teacher I",             "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "PHTS"},
    {"code": "PHTS_2",    "category": "nactvet", "display_name": "Higher Technical Teacher II",            "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "PHTS"},
    {"code": "PHTS_3",    "category": "nactvet", "display_name": "Senior Higher Technical Teacher",        "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "PHTS"},
    {"code": "TGTS_TTC_A","category": "nactvet", "display_name": "Grade A Teacher (TTC)",                  "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "TGTS"},
    {"code": "TGTS_TTC_B","category": "nactvet", "display_name": "Grade B Teacher (TTC)",                  "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "TGTS"},
    {"code": "PTSS_1",    "category": "nactvet", "display_name": "Principal Technical Officer I (NACTVET)", "requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "PTSS"},
    {"code": "PTSS_2",    "category": "nactvet", "display_name": "Principal Technical Officer II (NACTVET)","requires_subjects": False, "level": "NACTVET", "sector": "nactvet", "salary_scheme": "PTSS"},

    # Elimu ya Juu — VETA
    {"code": "VTS_2", "category": "veta", "display_name": "Vocational Teacher II",           "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_3", "category": "veta", "display_name": "Vocational Teacher III",          "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_4", "category": "veta", "display_name": "Senior Vocational Teacher I",     "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_5", "category": "veta", "display_name": "Senior Vocational Teacher II",    "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_6", "category": "veta", "display_name": "Principal Vocational Teacher I",  "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_7", "category": "veta", "display_name": "Principal Vocational Teacher II", "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},
    {"code": "VTS_8", "category": "veta", "display_name": "Chief Vocational Teacher",        "requires_subjects": False, "level": "VETA", "sector": "veta", "salary_scheme": "VTS"},

    # Watumishi wa Umma (TGS)
    {"code": "VEO",          "category": "watumishi_wa_umma", "display_name": "Village Executive Officer (VEO)",     "requires_subjects": False, "sector": "tamisemi", "salary_scheme": "TGS", "sort_order": 1},
    {"code": "MEO",          "category": "watumishi_wa_umma", "display_name": "Mtaa Executive Officer (MEO)",        "requires_subjects": False, "sector": "tamisemi", "salary_scheme": "TGS", "sort_order": 2},
    {"code": "WEO",          "category": "watumishi_wa_umma", "display_name": "Ward Executive Officer (WEO)",        "requires_subjects": False, "sector": "tamisemi", "salary_scheme": "TGS", "sort_order": 3},
    {"code": "HRO",          "category": "watumishi_wa_umma", "display_name": "Human Resources Officer (HRO)",       "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "AO",           "category": "watumishi_wa_umma", "display_name": "Administrative Officer (AO)",         "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "RECORDS_OFF",  "category": "watumishi_wa_umma", "display_name": "Records Management Officer",          "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "PERS_SEC",     "category": "watumishi_wa_umma", "display_name": "Personal Secretary",                  "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "ACCOUNTS_OFF", "category": "watumishi_wa_umma", "display_name": "Accountant / Finance Officer",        "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "PROC_OFF",     "category": "watumishi_wa_umma", "display_name": "Procurement Officer",                 "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "LEGAL_OFF",    "category": "watumishi_wa_umma", "display_name": "Legal Officer",                       "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "INFO_COMM",    "category": "watumishi_wa_umma", "display_name": "Information & Communication Officer", "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},
    {"code": "PLANNING_OFF", "category": "watumishi_wa_umma", "display_name": "Planning Officer",                    "requires_subjects": False, "sector": "all",      "salary_scheme": "TGS"},

    # Kilimo, Mifugo, Uvuvi, Ushirika (TGS)
    {"code": "AFISA_KILIMO",    "category": "kilimo", "display_name": "Afisa Kilimo",               "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "AFISA_MIFUGO",    "category": "kilimo", "display_name": "Afisa Mifugo",               "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "BVM",             "category": "kilimo", "display_name": "Bwana Mifugo (BVM)",         "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "AFISA_UVUVI",     "category": "kilimo", "display_name": "Afisa Uvuvi",                "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "AFISA_USHIRIKA",  "category": "kilimo", "display_name": "Afisa Ushirika",             "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "MHANDISI_KILIMO", "category": "kilimo", "display_name": "Mhandisi wa Kilimo",         "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "AFISA_MAZINGIRA", "category": "kilimo", "display_name": "Afisa Mazingira / Misitu",   "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "MTAALAMU_MBEGU",  "category": "kilimo", "display_name": "Mtaalamu wa Mbegu na Udongo","requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
    {"code": "DAKTARI_MIFUGO",  "category": "kilimo", "display_name": "Daktari wa Mifugo (BVM+)",  "requires_subjects": False, "sector": "all", "salary_scheme": "TGS"},
]

_PUTS_LABELS = {
    1: "Tutorial Assistant", 2: "Assistant Lecturer", 3: "Lecturer",
    4: "Senior Lecturer",    5: "Associate Professor", 6: "Professor",
}

SALARY_GRADES = (
    # TGTS — A..H
    [{"scheme": "TGTS", "code": f"TGTS {g}", "label": f"TGTS {g}"} for g in ["A","B","C","D","E","F","G","H"]]
    # TGHS — A..J
    + [{"scheme": "TGHS", "code": f"TGHS {g}", "label": f"TGHS {g}"} for g in ["A","B","C","D","E","F","G","H","I","J"]]
    # TGS — A..P
    + [{"scheme": "TGS", "code": f"TGS {g}", "label": f"TGS {g}"} for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    # PUTS — 1..6
    + [{"scheme": "PUTS", "code": f"PUTS {n}", "label": f"PUTS {n} — {_PUTS_LABELS[n]}"} for n in range(1, 7)]
    # PHTS — 1..3
    + [{"scheme": "PHTS", "code": f"PHTS {n}", "label": f"PHTS {n}"} for n in range(1, 4)]
    # PTSS — 1..2
    + [{"scheme": "PTSS", "code": f"PTSS {n}", "label": f"PTSS {n}"} for n in range(1, 3)]
    # VTS — 2..8
    + [{"scheme": "VTS", "code": f"VTS {n}", "label": f"VTS {n}"} for n in range(2, 9)]
)


def main():
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()
    print(f"Connected: {db.name}")

    # 1. Migrate legacy categories
    legacy = {"utawala": "watumishi_wa_umma", "waumma": "watumishi_wa_umma", "service": "watumishi_wa_umma"}
    for old, new in legacy.items():
        r = db.cadres.update_many({"category": old}, {"$set": {"category": new}})
        if r.modified_count:
            print(f"  Migrated {r.modified_count} cadres: '{old}' → '{new}'")

    # 2. Re-seed all cadres (upsert by code)
    db.cadres.delete_many({})
    db.cadres.insert_many(CADRES)
    print(f"cadres: {db.cadres.count_documents({})} entries")

    # 3. Re-seed salary_grades
    db.salary_grades.delete_many({})
    db.salary_grades.insert_many(SALARY_GRADES)
    print(f"salary_grades: {db.salary_grades.count_documents({})} entries")

    # 4. Futa masomo ya Primary
    r = db.subjects.delete_many({"level": "Primary"})
    if r.deleted_count:
        print(f"  Deleted {r.deleted_count} Primary subjects")
    print(f"subjects (remaining): {db.subjects.count_documents({})}")

    # 5. Ensure departments (idempotent)
    depts = [
        {"code": "health",            "name": "Afya",                      "status": "active", "icon": None},
        {"code": "education",         "name": "Elimu",                     "status": "active", "icon": None},
        {"code": "kilimo",            "name": "Kilimo na Ufugaji na Uvuvi", "status": "active", "icon": None},
        {"code": "watumishi_wa_umma", "name": "Watumishi wa Umma",          "status": "active", "icon": None},
    ]
    for d in depts:
        existing = db.departments.find_one({"code": d["code"]})
        if not existing:
            db.departments.insert_one(d)
            print(f"  Added dept: {d['code']}")
        else:
            db.departments.update_one({"code": d["code"]}, {"$set": {"name": d["name"], "status": "active"}})
    print(f"departments: {db.departments.count_documents({})} total")

    print("\nDone.")
    print(f"  cadres:        {db.cadres.count_documents({})}")
    print(f"  salary_grades: {db.salary_grades.count_documents({})}")
    print(f"  departments:   {db.departments.count_documents({})}")
    print()
    print("Cadres kwa idara:")
    for cat in ["health", "education", "tcu", "nactvet", "veta", "watumishi_wa_umma", "kilimo"]:
        n = db.cadres.count_documents({"category": cat})
        print(f"  {cat}: {n}")


if __name__ == "__main__":
    main()
