"""Jaza fields zinazokosekana kwa watumiaji wa zamani.

Inafanya hivi:
  1. Futa subjects za walimu wote wa Msingi (kama clear_msingi_subjects.py)
  2. Jaza salary_grade (random kutoka scheme sahihi) kwa wasio nayo
  3. Jaza education_level (random) kwa wasio nao
  4. Jaza years_of_service (random 1/2/3) kwa wasio nao
  5. Weka has_match = "hajapata" kwa wasio nao

Mtumiaji akiingia ataupdate data yake mwenyewe.

Run:
    docker exec kv_backend python scripts/backfill_missing_fields.py
au:
    python scripts/backfill_missing_fields.py
"""
import os
import random
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin",
)

client = MongoClient(MONGO_URI)
db = client["kubadilishana_vituo"]

# ── Ngazi kwa kila scheme ────────────────────────────────────────────────────
# Chaguo zote — script itachagua kulingana na education_level au random
GRADES: dict[str, list[str]] = {
    "TGTS": [f"TGTS {g}" for g in "ABCDEFGH"],          # Elimu (Msingi/Sekondari)
    "TGHS": [f"TGHS {g}" for g in "ABCDEFGHIJ"],        # Afya
    "TGS":  [f"TGS {g}" for g in "ABCDEFGHIJKLMNOP"],   # Umma / Kilimo / Lab
    "PUTS": [f"PUTS {i}" for i in range(1, 7)],         # TCU
    "PHTS": [f"PHTS {i}" for i in range(1, 4)],         # NACTVET Higher
    "PTSS": [f"PTSS {i}" for i in range(1, 3)],         # NACTVET Principal
    "VTS":  [f"VTS {i}"  for i in range(2, 9)],         # VETA
}

# Ngazi zinazofaa kulingana na elimu — TGTS na TGHS
# (zingine hazina kizuizi madhubuti, random tu)
def grade_opts(scheme: str, edu: str | None) -> list[str]:
    grades = GRADES.get(scheme, GRADES["TGS"])
    if scheme not in ("TGTS", "TGHS"):
        return grades
    # Elimu inazuia ngazi za chini
    cuts = {"certificate": 0, "diploma": 2, "degree": 3, "masters": 4, "phd": 4}
    start = cuts.get(edu or "", 0)
    return grades[start:] or grades


# ── Elimu inayofaa kwa scheme ────────────────────────────────────────────────
EDU_BY_SCHEME: dict[str, list[str]] = {
    "TGTS": ["certificate", "diploma", "degree", "masters"],
    "TGHS": ["certificate", "diploma", "degree", "masters"],
    "TGS":  ["certificate", "diploma", "degree", "masters"],
    "PUTS": ["degree", "masters", "phd"],
    "PHTS": ["diploma", "degree"],
    "PTSS": ["diploma", "degree"],
    "VTS":  ["certificate", "diploma"],
}


def scheme_for(user: dict, cadres_map: dict) -> str:
    """Pata salary_scheme ya mtumiaji — kwanza DB, kisha category."""
    code = user.get("salary_scheme") or user.get("cadre_code", "")
    if user.get("salary_scheme"):
        return user["salary_scheme"]
    cadre = cadres_map.get(code)
    if cadre and cadre.get("salary_scheme"):
        return cadre["salary_scheme"]
    # Fallback kwa category
    cat = user.get("category", "")
    return {"health": "TGHS", "education": "TGTS", "tcu": "PUTS",
            "nactvet": "PHTS", "veta": "VTS"}.get(cat, "TGS")


# ── Pakia cadres kwenye map ──────────────────────────────────────────────────
cadres_map: dict = {c["code"]: c for c in db.cadres.find({}, {"_id": 0})}
print(f"Cadres zilizopatikana: {len(cadres_map)}")


# ── 1. Futa subjects za Msingi ───────────────────────────────────────────────
msingi_q = {
    "category": "education",
    "$or": [
        {"cadre_code": "TEACHER_PRIMARY"},
        {"cadre_display": {"$regex": "msingi", "$options": "i"}},
    ],
    "subjects": {"$exists": True, "$ne": []},
}
r1 = db.users.update_many(msingi_q, {"$set": {"subjects": []}})
print(f"[1] Msingi subjects zimefutwa: {r1.modified_count} watu")


# ── 2-5. Jaza fields zinazokosekana ──────────────────────────────────────────
users = list(db.users.find(
    {"$or": [
        {"salary_grade": {"$in": [None, ""]}},
        {"education_level": {"$in": [None, ""]}},
        {"years_of_service": None},
        {"has_match": {"$in": [None, ""]}},
    ]},
    {"_id": 1, "category": 1, "cadre_code": 1, "salary_scheme": 1,
     "salary_grade": 1, "education_level": 1, "years_of_service": 1, "has_match": 1}
))
print(f"Watumiaji wanaohitaji update: {len(users)}")

updated = 0
for u in users:
    patch: dict = {}

    scheme = scheme_for(u, cadres_map)
    edu = u.get("education_level") or ""

    # education_level
    if not u.get("education_level"):
        edu = random.choice(EDU_BY_SCHEME.get(scheme, ["diploma"]))
        patch["education_level"] = edu

    # salary_grade
    if not u.get("salary_grade"):
        opts = grade_opts(scheme, edu)
        patch["salary_grade"] = random.choice(opts)

    # years_of_service
    if u.get("years_of_service") is None:
        patch["years_of_service"] = random.choice([1, 2, 3])

    # has_match
    if not u.get("has_match"):
        patch["has_match"] = "hajapata"

    if patch:
        db.users.update_one({"_id": u["_id"]}, {"$set": patch})
        updated += 1

print(f"[2-5] Watu {updated} wamesasishwa kwa data mpya.")
print("Imekamilika.")
client.close()
