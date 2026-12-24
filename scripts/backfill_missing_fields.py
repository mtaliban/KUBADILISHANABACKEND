"""Jaza fields zinazokosekana kwa watumiaji wa zamani.

Inafanya hivi kwa kila idara:

  ELIMU (Msingi/Sekondari/Lab Tech):
    - Msingi + Sekondari → TGTS A–H (inategemea elimu)
    - Lab Tech → TGS B–G (inategemea elimu)
    Elimu: certificate / diploma / degree / masters

  AFYA (TAMISEMI + Wizara ya Afya):
    - TGHS A–P (inategemea elimu)
    Elimu: certificate / diploma / degree / masters / phd

  TCU:
    - PUTS 1–6 (kutoka cheo — ikiwa haijawekwa, random)
    Elimu: degree / masters / phd

  NACTVET:
    - PHTS (Higher Technical): PHTS 1–3
    - PTSS (Health/Agric/Ministry): PTSS 1–2
    - TGTS (TTC — TTC ni chini ya NACTVET): TGTS D–G
    Elimu: diploma / degree / masters

  VETA:
    - VTS 2–8 (inategemea cheo)
    Elimu: certificate / diploma

  UTAWALA (Watumishi wa Umma):
    - TGS B–G (sio nzima A–P — ngazi halisi za Utawala)
    Elimu: certificate / diploma / degree / masters

  KILIMO na MIFUGO na UVUVI:
    - TGS B–H (inategemea elimu)
    Elimu: certificate / diploma / degree / masters

  Pia:
    1. Futa subjects za Msingi
    2. Jaza years_of_service (1/2/3) kwa wasio nao
    3. Weka has_match = "hajapata" kwa wasio nao

  is_verified (amelipa/hajalipa) HAIJAZWI — admin ndiye anayeamua.

Run:
    docker exec kv_backend python scripts/backfill_missing_fields.py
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

# ── Ngazi kamili kwa kila scheme ─────────────────────────────────────────────
ALL_GRADES: dict[str, list[str]] = {
    # Elimu (Msingi / Sekondari)
    "TGTS": [f"TGTS {g}" for g in "ABCDEFGH"],           # A–H
    # Afya (TAMISEMI + Wizara ya Afya) — A hadi P (16 ngazi)
    "TGHS": [f"TGHS {g}" for g in "ABCDEFGHIJKLMNOP"],   # A–P
    # Lab Tech + Utawala + Kilimo → TGS (sehemu ndogo tu)
    "TGS_LAB":    [f"TGS {g}" for g in "BCDEFG"],        # B–G (Lab Tech)
    "TGS_UMMA":   [f"TGS {g}" for g in "BCDEFG"],        # B–G (Utawala)
    "TGS_KILIMO": [f"TGS {g}" for g in "BCDEFGH"],       # B–H (Kilimo)
    # TCU
    "PUTS": [f"PUTS {i}" for i in range(1, 7)],          # 1–6
    # NACTVET Higher Technical
    "PHTS": [f"PHTS {i}" for i in range(1, 5)],          # 1–4
    # NACTVET Health/Agric/Ministry
    "PTSS": [f"PTSS {i}" for i in range(1, 8)],          # 1–7
    # VETA
    "VTS":  [f"VTS {i}"  for i in range(2, 9)],          # 2–8
}

# ── Elimu inayofaa kwa kila scheme ───────────────────────────────────────────
EDU_BY_SCHEME: dict[str, list[str]] = {
    "TGTS":       ["certificate", "diploma", "degree", "masters"],
    "TGHS":       ["certificate", "diploma", "degree", "masters", "phd"],
    "TGS_LAB":    ["certificate", "diploma", "degree", "masters"],
    "TGS_UMMA":   ["certificate", "diploma", "degree", "masters"],
    "TGS_KILIMO": ["certificate", "diploma", "degree", "masters"],
    "PUTS":       ["degree", "masters", "phd"],
    "PHTS":       ["diploma", "degree", "masters"],
    "PTSS":       ["diploma", "degree", "masters"],
    "VTS":        ["certificate", "diploma"],
}

# ── Ngazi zinazolingana na elimu (TGTS na TGHS) ───────────────────────────────
def grade_opts(scheme: str, edu: str) -> list[str]:
    """Pata ngazi zinazoruhusiwa kulingana na elimu."""
    grades = ALL_GRADES.get(scheme, ALL_GRADES["TGS_KILIMO"])
    # TGTS: ngazi zinaanza baada ya elimu
    if scheme == "TGTS":
        starts = {"certificate": 0, "diploma": 2, "degree": 3, "masters": 4}
        s = starts.get(edu, 0)
        return grades[s:] or grades
    # TGHS: ngazi zinaanza baada ya elimu (A-P, certificate → A-J, degree → D-P)
    if scheme == "TGHS":
        starts = {"certificate": 0, "diploma": 2, "degree": 3, "masters": 5, "phd": 7}
        s = starts.get(edu, 0)
        return grades[s:] or grades
    # TGS (sub-scheme zote): inategemea elimu
    if scheme.startswith("TGS"):
        starts = {"certificate": 0, "diploma": 1, "degree": 2, "masters": 3}
        s = starts.get(edu, 0)
        return grades[s:] or grades
    # Nyingine (PUTS, PHTS, PTSS, VTS): zote zinafaa
    return grades


def scheme_for(user: dict, cadres_map: dict) -> str:
    """Pata scheme ya mtumiaji kwa usahihi."""
    # Scheme iliyohifadhiwa wakati wa usajili
    if user.get("salary_scheme"):
        return user["salary_scheme"]

    # Pata kutoka cadre kwenye DB
    code = user.get("cadre_code", "")
    cadre = cadres_map.get(code, {})
    db_scheme = cadre.get("salary_scheme", "")

    # Lab Tech — TGS lakini range maalum
    if code == "LAB_TECH_SCHOOL":
        return "TGS_LAB"

    if db_scheme in ALL_GRADES:
        return db_scheme

    # Fallback kwa category
    cat = user.get("category", "")
    fallback = {
        "health":              "TGHS",
        "education":           "TGTS",
        "tcu":                 "PUTS",
        "nactvet":             "PHTS",
        "veta":                "VTS",
        "watumishi_wa_umma":   "TGS_UMMA",
        # Kilimo na aina zake zote
        "kilimo_na_ufugaji":           "TGS_KILIMO",
        "kilimo":                      "TGS_KILIMO",
        "kilimo_na_mifugo":            "TGS_KILIMO",
        "kilimo_mifugo_na_uvuvi":      "TGS_KILIMO",
        "agriculture":                 "TGS_KILIMO",
    }.get(cat)

    if fallback:
        return fallback

    # Kama category ina "kilimo" popote
    if "kilimo" in cat.lower() or "agri" in cat.lower():
        return "TGS_KILIMO"

    return "TGS_KILIMO"  # default kwa kitu kisichojulikana


# ── Pakia cadres kwenye map ───────────────────────────────────────────────────
cadres_map: dict = {c["code"]: c for c in db.cadres.find({}, {"_id": 0})}
print(f"Cadres: {len(cadres_map)}")


# ── 1. Futa subjects za Msingi ────────────────────────────────────────────────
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


# ── 2–5. Jaza fields zinazokosekana ──────────────────────────────────────────
users = list(db.users.find(
    {"$or": [
        {"salary_grade":    {"$in": [None, ""]}},
        {"education_level": {"$in": [None, ""]}},
        {"years_of_service": None},
        {"has_match":       {"$in": [None, ""]}},
    ]},
    {"_id": 1, "category": 1, "cadre_code": 1, "salary_scheme": 1,
     "salary_grade": 1, "education_level": 1, "years_of_service": 1, "has_match": 1}
))
print(f"Watumiaji wanaohitaji update: {len(users)}")

# Kumbuka idadi ya kila scheme (kwa ripoti)
scheme_counts: dict[str, int] = {}
updated = 0

for u in users:
    patch: dict = {}
    scheme = scheme_for(u, cadres_map)
    scheme_counts[scheme] = scheme_counts.get(scheme, 0) + 1

    # education_level
    edu = u.get("education_level") or ""
    if not edu:
        edu = random.choice(EDU_BY_SCHEME.get(scheme, ["diploma"]))
        patch["education_level"] = edu

    # salary_grade
    if not u.get("salary_grade"):
        opts = grade_opts(scheme, edu)
        patch["salary_grade"] = random.choice(opts)

    # years_of_service
    if u.get("years_of_service") is None:
        patch["years_of_service"] = random.choice([1, 2, 3])

    # has_match — hajapata kwa default
    if not u.get("has_match"):
        patch["has_match"] = "hajapata"

    if patch:
        db.users.update_one({"_id": u["_id"]}, {"$set": patch})
        updated += 1

print(f"[2-5] Watu {updated} wamesasishwa.")
print("Schemes zilizotumika:", scheme_counts)
print("Imekamilika.")
client.close()
