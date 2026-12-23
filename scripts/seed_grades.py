"""Ongeza salary_grades collection + fix LAB_TECH_SCHOOL cadre.

Script ndogo — HAIGUSI regions, districts, schools, facilities, wala watumiaji.
Inafanya mambo mawili tu:
  1. Ongeza/sasisha salary_grades collection (ngazi zote za mishahara)
  2. Fix LAB_TECH_SCHOOL: salary_scheme TGTS → TGS

Run:
    docker exec kv_backend python scripts/seed_grades.py
"""
import os
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin",
)

_PUTS_LABELS = {
    1: "Tutorial Assistant", 2: "Assistant Lecturer", 3: "Lecturer",
    4: "Senior Lecturer", 5: "Associate Professor", 6: "Professor",
}

SALARY_GRADES = (
    [{"scheme": "TGTS", "code": f"TGTS {g}", "label": f"TGTS {g}"} for g in ["A", "B", "C", "D", "E", "F", "G", "H"]]
    + [{"scheme": "TGHS", "code": f"TGHS {g}", "label": f"TGHS {g}"} for g in ["A","B","C","D","E","F","G","H","I","J"]]
    + [{"scheme": "TGS",  "code": f"TGS {g}",  "label": f"TGS {g}"}  for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    + [{"scheme": "PUTS", "code": f"PUTS {n}", "label": f"PUTS {n} — {_PUTS_LABELS[n]}"} for n in range(1, 7)]
    + [{"scheme": "PHTS", "code": f"PHTS {n}", "label": f"PHTS {n}"} for n in range(1, 4)]
    + [{"scheme": "PTSS", "code": f"PTSS {n}", "label": f"PTSS {n}"} for n in range(1, 3)]
    + [{"scheme": "VTS",  "code": f"VTS {n}",  "label": f"VTS {n}"}  for n in range(2, 9)]
)


def main():
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()
    print(f"Connected: {db.name}")

    # 1 — Salary grades
    db.salary_grades.delete_many({})
    db.salary_grades.insert_many(SALARY_GRADES)
    print(f"salary_grades: {db.salary_grades.count_documents({})} entries")

    # 2 — Fix LAB_TECH_SCHOOL
    result = db.cadres.update_one(
        {"code": "LAB_TECH_SCHOOL"},
        {"$set": {"salary_scheme": "TGS"}},
    )
    if result.modified_count:
        print("LAB_TECH_SCHOOL: salary_scheme → TGS (imefanyika)")
    else:
        print("LAB_TECH_SCHOOL: hakuna badiliko (tayari sawa au haipo)")

    print("Done.")


if __name__ == "__main__":
    main()
