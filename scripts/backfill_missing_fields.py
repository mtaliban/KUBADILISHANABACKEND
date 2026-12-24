"""Jaza fields zinazokosekana kwa watumiaji wa zamani.

Inafanya hivi kwa kila idara:

  ELIMU (Msingi/Sekondari/Lab Tech):
    - Msingi + Sekondari → TGTS A–H (inategemea elimu)
    - Lab Tech → TGS B–G (precise: cert→B-C, dip→C-D, deg→D-F, mast→F-G)
    Elimu: certificate / diploma / degree / masters

  AFYA (TAMISEMI + Wizara ya Afya):
    - TGHS A–P (inategemea elimu)
    Elimu: certificate / diploma / degree / masters / phd

  TCU:
    - PUTS 1–6 (kutoka cadre_code moja kwa moja: PUTS_3 → PUTS 3)
    Elimu: degree / masters / phd

  NACTVET:
    - PHTS (Higher Technical): PHTS_1→PHTS 1, PHTS_2→PHTS 2, PHTS_3→PHTS 3
    - PTSS: PTSS_1→PTSS 1, PTSS_2→PTSS 2
    - TGTS_TTC (TTC — TTC ni chini ya NACTVET): TGTS D–H
    Elimu: diploma / degree / masters

  VETA:
    - VTS_2→VTS 2 ... VTS_8→VTS 8 (kutoka cadre_code moja kwa moja)
    Elimu: certificate / diploma

  UTAWALA (Watumishi wa Umma):
    - VEO/MEO: TGS B–E
    - WEO:     TGS C–F
    - HRO/AO:  TGS D–G
    - Nyingine: TGS B–G
    Elimu: certificate / diploma / degree / masters

  KILIMO na MIFUGO na UVUVI:
    - MHANDISI_KILIMO: TGS E–H
    - Nyingine (AFISA_*): TGS B–H (inategemea elimu)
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
    "PHTS": [f"PHTS {i}" for i in range(1, 4)],          # 1–3
    # NACTVET Health/Agric/Ministry
    "PTSS": [f"PTSS {i}" for i in range(1, 3)],          # 1–2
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

# ── Cadre code → grade iliyowekwa moja kwa moja (PUTS/PHTS/PTSS/VTS) ─────────
_CODE_TO_GRADE: dict[str, str] = {
    # TCU (cadre code inabeba nambari ya PUTS)
    "PUTS_1": "PUTS 1", "PUTS_2": "PUTS 2", "PUTS_3": "PUTS 3",
    "PUTS_4": "PUTS 4", "PUTS_5": "PUTS 5", "PUTS_6": "PUTS 6",
    # NACTVET Higher Technical
    "PHTS_1": "PHTS 1", "PHTS_2": "PHTS 2", "PHTS_3": "PHTS 3",
    # NACTVET PTSS
    "PTSS_1": "PTSS 1", "PTSS_2": "PTSS 2",
    # VETA (cadre code inabeba nambari ya VTS)
    "VTS_2": "VTS 2", "VTS_3": "VTS 3", "VTS_4": "VTS 4",
    "VTS_5": "VTS 5", "VTS_6": "VTS 6", "VTS_7": "VTS 7", "VTS_8": "VTS 8",
}

# ── Cadre code → grade options kwa kila kiwango cha elimu ─────────────────────
_CADRE_GRADE_OPTS: dict[str, dict[str, list[str]]] = {
    # Lab Tech (Shule ya Sekondari) — TGS lakini range maalum
    "LAB_TECH_SCHOOL": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS F", "TGS G"],
    },
    # NACTVET TTC — TGTS lakini D-H tu (sio A-H nzima)
    "TGTS_TTC_A": {
        "certificate": ["TGTS D", "TGTS E"],
        "diploma":     ["TGTS D", "TGTS E", "TGTS F"],
        "degree":      ["TGTS E", "TGTS F", "TGTS G"],
        "masters":     ["TGTS F", "TGTS G", "TGTS H"],
    },
    "TGTS_TTC_B": {
        "certificate": ["TGTS D", "TGTS E"],
        "diploma":     ["TGTS D", "TGTS E", "TGTS F"],
        "degree":      ["TGTS E", "TGTS F", "TGTS G"],
        "masters":     ["TGTS F", "TGTS G", "TGTS H"],
    },
    # Watumishi wa Umma — kila kada ina range yake
    "VEO": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D", "TGS E"],
        "degree":      ["TGS D", "TGS E"],
        "masters":     ["TGS E"],
    },
    "MEO": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D", "TGS E"],
        "degree":      ["TGS D", "TGS E"],
        "masters":     ["TGS E"],
    },
    "WEO": {
        "certificate": ["TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F"],
    },
    "HRO": {
        "certificate": ["TGS C", "TGS D"],
        "diploma":     ["TGS D", "TGS E"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "AO": {
        "certificate": ["TGS C", "TGS D"],
        "diploma":     ["TGS D", "TGS E"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "RECORDS_OFF": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E"],
        "masters":     ["TGS E", "TGS F"],
    },
    "PERS_SEC": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E"],
        "masters":     ["TGS E", "TGS F"],
    },
    "ACCOUNTS_OFF": {
        "certificate": ["TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "PROC_OFF": {
        "certificate": ["TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "LEGAL_OFF": {
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "INFO_COMM": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "PLANNING_OFF": {
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    # Kilimo — Mhandisi (ngazi za juu)
    "MHANDISI_KILIMO": {
        "degree":  ["TGS E", "TGS F", "TGS G", "TGS H"],
        "masters": ["TGS F", "TGS G", "TGS H"],
    },
    # Kilimo — Maafisa (ngazi za kawaida, inategemea elimu)
    "AFISA_KILIMO": {
        "certificate": ["TGS B"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F", "TGS G"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "AFISA_MIFUGO": {
        "certificate": ["TGS B"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F", "TGS G"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "BVM": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "AFISA_UVUVI": {
        "certificate": ["TGS B"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F", "TGS G"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "AFISA_USHIRIKA": {
        "certificate": ["TGS B"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
    "AFISA_MAZINGIRA": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F", "TGS G"],
        "masters":     ["TGS E", "TGS F", "TGS G", "TGS H"],
    },
    "MTAALAMU_MBEGU": {
        "certificate": ["TGS B", "TGS C"],
        "diploma":     ["TGS C", "TGS D"],
        "degree":      ["TGS D", "TGS E", "TGS F"],
        "masters":     ["TGS E", "TGS F", "TGS G"],
    },
}


def grade_opts(cadre_code: str, scheme: str, edu: str) -> list[str]:
    """Pata ngazi zinazoruhusiwa kulingana na kada na elimu."""
    # 1. Kada zenye grade iliyowekwa moja kwa moja (PUTS_3 → ["PUTS 3"])
    if cadre_code in _CODE_TO_GRADE:
        return [_CODE_TO_GRADE[cadre_code]]

    # 2. Kada maalum zenye range iliyowekwa kwa kila elimu
    if cadre_code in _CADRE_GRADE_OPTS:
        opts_map = _CADRE_GRADE_OPTS[cadre_code]
        opts = opts_map.get(edu) or opts_map.get("degree") or list(opts_map.values())[-1]
        return opts

    # 3. Scheme-based fallback
    grades = ALL_GRADES.get(scheme, ALL_GRADES["TGS_KILIMO"])
    if scheme == "TGTS":
        starts = {"certificate": 0, "diploma": 2, "degree": 3, "masters": 4}
        s = starts.get(edu, 0)
        return grades[s:] or grades
    if scheme == "TGHS":
        starts = {"certificate": 0, "diploma": 2, "degree": 3, "masters": 5, "phd": 7}
        s = starts.get(edu, 0)
        return grades[s:] or grades
    if scheme.startswith("TGS"):
        starts = {"certificate": 0, "diploma": 1, "degree": 2, "masters": 3}
        s = starts.get(edu, 0)
        return grades[s:] or grades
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

    # Lab Tech — TGS lakini range maalum (sub-scheme yake mwenyewe)
    if code == "LAB_TECH_SCHOOL":
        return "TGS_LAB"

    # PUTS/PHTS/PTSS/VTS — scheme ipo kwenye cadres_map moja kwa moja
    if db_scheme in ALL_GRADES:
        return db_scheme

    # Kilimo — cadres zote za kilimo zina salary_scheme="TGS"
    if cadre.get("category") == "kilimo" or user.get("category") in (
        "kilimo", "kilimo_na_mifugo", "kilimo_na_ufugaji",
        "kilimo_mifugo_na_uvuvi", "agriculture",
    ):
        return "TGS_KILIMO"

    # Watumishi wa Umma — scheme "TGS" inaanguka hapa
    if db_scheme == "TGS" or cadre.get("category") == "watumishi_wa_umma":
        return "TGS_UMMA"

    # Fallback kwa category
    cat = user.get("category") or ""
    fallback = {
        "health":              "TGHS",
        "education":           "TGTS",
        "tcu":                 "PUTS",
        "nactvet":             "PHTS",
        "veta":                "VTS",
        "watumishi_wa_umma":   "TGS_UMMA",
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

KILIMO_CADRES = [
    "AFISA_KILIMO", "AFISA_MIFUGO", "BVM", "AFISA_UVUVI",
    "AFISA_USHIRIKA", "MHANDISI_KILIMO", "AFISA_MAZINGIRA", "MTAALAMU_MBEGU",
]

for u in users:
    patch: dict = {}
    cadre_code = u.get("cadre_code") or ""

    # Kilimo bila cadre_code — weka moja kwa random
    cat = u.get("category") or ""
    if not cadre_code and (
        cat == "kilimo" or "kilimo" in cat.lower() or "agri" in cat.lower()
    ):
        cadre_code = random.choice(KILIMO_CADRES)
        patch["cadre_code"] = cadre_code

    scheme = scheme_for(u, cadres_map)
    scheme_counts[scheme] = scheme_counts.get(scheme, 0) + 1

    # education_level
    edu = u.get("education_level") or ""
    if not edu:
        # Kama cadre code inabeba elimu (PUTS_3 → degree), tumia hiyo
        if cadre_code in _CODE_TO_GRADE:
            # TCU/PUTS → degree, PHTS → degree, PTSS → diploma, VTS → certificate
            if scheme == "PUTS":
                edu = random.choice(["degree", "masters", "phd"])
            elif scheme == "PHTS":
                edu = random.choice(["diploma", "degree", "masters"])
            elif scheme == "PTSS":
                edu = random.choice(["diploma", "degree", "masters"])
            elif scheme == "VTS":
                edu = random.choice(["certificate", "diploma"])
            else:
                edu = random.choice(EDU_BY_SCHEME.get(scheme, ["diploma"]))
        else:
            edu = random.choice(EDU_BY_SCHEME.get(scheme, ["diploma"]))
        patch["education_level"] = edu

    # salary_grade
    if not u.get("salary_grade"):
        opts = grade_opts(cadre_code, scheme, edu)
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
