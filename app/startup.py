"""Startup seeding — runs at every backend boot (upsert, idempotent).

Hutachukua muda mrefu (upsert by code, MongoDB indexed).
Haitafuta data yoyote ya admin — inaongeza tu vipande vinavyokosekana.
"""
import logging
from .db import get_db

logger = logging.getLogger(__name__)

_PUTS_LABELS = {1:"Tutorial Assistant",2:"Assistant Lecturer",3:"Lecturer",4:"Senior Lecturer",5:"Associate Professor",6:"Professor"}

SEED_CADRES = [
    # Afya
    {"code":"MED_SPECIALIST",    "category":"health","display_name":"Medical Specialist",             "requires_subjects":False,"sector":"wizara_afya","salary_scheme":"TGHS"},
    {"code":"DENTAL_SPECIALIST", "category":"health","display_name":"Dental Specialist",              "requires_subjects":False,"sector":"wizara_afya","salary_scheme":"TGHS"},
    {"code":"CO",    "category":"health","display_name":"Clinical Officer",             "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"ACO",   "category":"health","display_name":"Assistant Clinical Officer",   "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"CA",    "category":"health","display_name":"Clinical Assistant",           "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"AMO",   "category":"health","display_name":"Assistant Medical Officer",    "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"MD",    "category":"health","display_name":"Medical Doctor (MD)",          "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"ANO",   "category":"health","display_name":"Assistant Nursing Officer",    "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"NO",    "category":"health","display_name":"Nursing Officer (NO)",         "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"EN",    "category":"health","display_name":"Enrolled Nurse (EN)",          "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"RN",    "category":"health","display_name":"Registered Nurse (RN)",        "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"LAB_TECH_1", "category":"health","display_name":"Laboratory Technologist I",  "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"LAB_TECH_2", "category":"health","display_name":"Laboratory Technologist II", "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"PHARM_2",    "category":"health","display_name":"Pharmacist II",               "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"HA",    "category":"health","display_name":"Health Assistant (HA)",        "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    {"code":"MA",    "category":"health","display_name":"Medical Attendant (MA)",       "requires_subjects":False,"sector":"all","salary_scheme":"TGHS"},
    # Elimu — Msingi / Sekondari / Lab Tech
    {"code":"TEACHER_PRIMARY",   "category":"education","display_name":"Mwalimu wa Elimu ya Msingi",               "requires_subjects":False,"level":"Primary",   "sector":"tamisemi","salary_scheme":"TGTS"},
    {"code":"TEACHER_SECONDARY", "category":"education","display_name":"Mwalimu wa Elimu ya Sekondari",            "requires_subjects":True, "level":"Secondary", "sector":"tamisemi","salary_scheme":"TGTS"},
    {"code":"TEACHER_SPECIAL",   "category":"education","display_name":"Mwalimu wa Elimu ya Pekee (Special Needs)","requires_subjects":False,"level":"Primary",   "sector":"tamisemi","salary_scheme":"TGTS"},
    {"code":"LAB_TECH_SCHOOL",   "category":"education","display_name":"Lab Technician (Shule ya Sekondari)",       "requires_subjects":False,"level":"Secondary", "sector":"tamisemi","salary_scheme":"TGS"},
    # TCU
    {"code":"PUTS_1","category":"tcu","display_name":"Tutorial Assistant",  "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    {"code":"PUTS_2","category":"tcu","display_name":"Assistant Lecturer",  "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    {"code":"PUTS_3","category":"tcu","display_name":"Lecturer",            "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    {"code":"PUTS_4","category":"tcu","display_name":"Senior Lecturer",     "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    {"code":"PUTS_5","category":"tcu","display_name":"Associate Professor", "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    {"code":"PUTS_6","category":"tcu","display_name":"Professor",           "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS"},
    # NACTVET
    {"code":"PHTS_1",    "category":"nactvet","display_name":"Higher Technical Teacher I",              "requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS"},
    {"code":"PHTS_2",    "category":"nactvet","display_name":"Higher Technical Teacher II",             "requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS"},
    {"code":"PHTS_3",    "category":"nactvet","display_name":"Senior Higher Technical Teacher",         "requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS"},
    {"code":"TGTS_TTC_A","category":"nactvet","display_name":"Grade A Teacher (TTC)",                   "requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS"},
    {"code":"TGTS_TTC_B","category":"nactvet","display_name":"Grade B Teacher (TTC)",                   "requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS"},
    {"code":"PTSS_1",    "category":"nactvet","display_name":"Principal Technical Officer I (NACTVET)", "requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS"},
    {"code":"PTSS_2",    "category":"nactvet","display_name":"Principal Technical Officer II (NACTVET)","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS"},
    # VETA
    {"code":"VTS_2","category":"veta","display_name":"Vocational Teacher II",           "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_3","category":"veta","display_name":"Vocational Teacher III",          "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_4","category":"veta","display_name":"Senior Vocational Teacher I",     "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_5","category":"veta","display_name":"Senior Vocational Teacher II",    "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_6","category":"veta","display_name":"Principal Vocational Teacher I",  "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_7","category":"veta","display_name":"Principal Vocational Teacher II", "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    {"code":"VTS_8","category":"veta","display_name":"Chief Vocational Teacher",        "requires_subjects":False,"sector":"veta","salary_scheme":"VTS"},
    # Watumishi wa Umma
    {"code":"VEO",         "category":"watumishi_wa_umma","display_name":"Village Executive Officer (VEO)",     "requires_subjects":False,"sector":"tamisemi","salary_scheme":"TGS"},
    {"code":"MEO",         "category":"watumishi_wa_umma","display_name":"Mtaa Executive Officer (MEO)",        "requires_subjects":False,"sector":"tamisemi","salary_scheme":"TGS"},
    {"code":"WEO",         "category":"watumishi_wa_umma","display_name":"Ward Executive Officer (WEO)",        "requires_subjects":False,"sector":"tamisemi","salary_scheme":"TGS"},
    {"code":"HRO",         "category":"watumishi_wa_umma","display_name":"Human Resources Officer (HRO)",       "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"AO",          "category":"watumishi_wa_umma","display_name":"Administrative Officer (AO)",         "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"RECORDS_OFF", "category":"watumishi_wa_umma","display_name":"Records Management Officer",          "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"PERS_SEC",    "category":"watumishi_wa_umma","display_name":"Personal Secretary",                  "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"ACCOUNTS_OFF","category":"watumishi_wa_umma","display_name":"Accountant / Finance Officer",        "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"PROC_OFF",    "category":"watumishi_wa_umma","display_name":"Procurement Officer",                 "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"LEGAL_OFF",   "category":"watumishi_wa_umma","display_name":"Legal Officer",                       "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"INFO_COMM",   "category":"watumishi_wa_umma","display_name":"Information & Communication Officer", "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"PLANNING_OFF","category":"watumishi_wa_umma","display_name":"Planning Officer",                    "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    # Kilimo
    {"code":"AFISA_KILIMO",   "category":"kilimo","display_name":"Afisa Kilimo",               "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"AFISA_MIFUGO",   "category":"kilimo","display_name":"Afisa Mifugo",               "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"BVM",            "category":"kilimo","display_name":"Bwana Mifugo (BVM)",         "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"AFISA_UVUVI",    "category":"kilimo","display_name":"Afisa Uvuvi",                "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"AFISA_USHIRIKA", "category":"kilimo","display_name":"Afisa Ushirika",             "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"MHANDISI_KILIMO","category":"kilimo","display_name":"Mhandisi wa Kilimo",         "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"AFISA_MAZINGIRA","category":"kilimo","display_name":"Afisa Mazingira / Misitu",   "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"MTAALAMU_MBEGU", "category":"kilimo","display_name":"Mtaalamu wa Mbegu na Udongo","requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
    {"code":"DAKTARI_MIFUGO", "category":"kilimo","display_name":"Daktari wa Mifugo (BVM+)",  "requires_subjects":False,"sector":"all","salary_scheme":"TGS"},
]

_PUTS_LABELS = {1:"Tutorial Assistant",2:"Assistant Lecturer",3:"Lecturer",4:"Senior Lecturer",5:"Associate Professor",6:"Professor"}

SEED_GRADES = (
    [{"scheme":"TGTS","code":f"TGTS {g}","label":f"TGTS {g}"} for g in ["A","B","C","D","E","F","G","H"]]
    + [{"scheme":"TGHS","code":f"TGHS {g}","label":f"TGHS {g}"} for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    + [{"scheme":"TGS", "code":f"TGS {g}", "label":f"TGS {g}"}  for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    + [{"scheme":"PUTS","code":f"PUTS {n}","label":f"PUTS {n} — {_PUTS_LABELS[n]}"} for n in range(1,7)]
    + [{"scheme":"PHTS","code":f"PHTS {n}","label":f"PHTS {n}"} for n in range(1,4)]
    + [{"scheme":"PTSS","code":f"PTSS {n}","label":f"PTSS {n}"} for n in range(1,3)]
    + [{"scheme":"VTS", "code":f"VTS {n}", "label":f"VTS {n}"}  for n in range(2,9)]
)

SEED_DEPARTMENTS = [
    {"code":"health",            "name":"Afya",                      "status":"active","icon":None},
    {"code":"education",         "name":"Elimu",                     "status":"active","icon":None},
    {"code":"kilimo",            "name":"Kilimo na Ufugaji na Uvuvi","status":"active","icon":None},
    {"code":"watumishi_wa_umma", "name":"Watumishi wa Umma",         "status":"active","icon":None},
]

# Masomo ya Sekondari tu — Msingi hawana masomo (requires_subjects=False)
SEED_SUBJECTS = [
    {"code":"MATH",   "name":"Mathematics",                   "level":"Secondary"},
    {"code":"PHYS",   "name":"Physics",                       "level":"Secondary"},
    {"code":"CHEM",   "name":"Chemistry",                     "level":"Secondary"},
    {"code":"BIO",    "name":"Biology",                       "level":"Secondary"},
    {"code":"ENG",    "name":"English",                       "level":"Secondary"},
    {"code":"KISW",   "name":"Kiswahili",                     "level":"Secondary"},
    {"code":"HIST",   "name":"History",                       "level":"Secondary"},
    {"code":"GEO",    "name":"Geography",                     "level":"Secondary"},
    {"code":"IT",     "name":"Information & Computer Studies","level":"Secondary"},
    {"code":"SPORTS", "name":"Sports / Physical Education",   "level":"Secondary"},
    {"code":"CIVICS", "name":"Civics",                        "level":"Secondary"},
    {"code":"COMM",   "name":"Commerce",                      "level":"Secondary"},
    {"code":"BOOK",   "name":"Book Keeping",                  "level":"Secondary"},
    {"code":"AGRIC",  "name":"Agriculture",                   "level":"Secondary"},
]


async def run_startup_seed() -> None:
    """Idempotent upsert — inafanywa kila boots, haraka (indexed by code)."""
    db = get_db()
    try:
        # 1. Migrate legacy categories
        legacy = {"utawala":"watumishi_wa_umma","waumma":"watumishi_wa_umma","service":"watumishi_wa_umma"}
        for old, new in legacy.items():
            r = await db.cadres.update_many({"category":old},{"$set":{"category":new}})
            if r.modified_count:
                logger.info(f"startup_seed: migrated {r.modified_count} cadres '{old}' → '{new}'")

        # 2. Upsert cadres (by code — haifuti za admin)
        for c in SEED_CADRES:
            await db.cadres.update_one(
                {"code": c["code"]},
                {"$setOnInsert": c},
                upsert=True,
            )

        # 3. Upsert salary grades
        for g in SEED_GRADES:
            await db.salary_grades.update_one(
                {"code": g["code"]},
                {"$setOnInsert": g},
                upsert=True,
            )

        # 4. Ensure departments
        for d in SEED_DEPARTMENTS:
            await db.departments.update_one(
                {"code": d["code"]},
                {"$setOnInsert": d},
                upsert=True,
            )

        # 5. Subjects — futa Primary, upsert Secondary tu
        await db.subjects.delete_many({"level": "Primary"})
        for s in SEED_SUBJECTS:
            await db.subjects.update_one(
                {"code": s["code"]},
                {"$set": s},
                upsert=True,
            )

        counts = {
            "cadres":        await db.cadres.count_documents({}),
            "salary_grades": await db.salary_grades.count_documents({}),
            "departments":   await db.departments.count_documents({}),
            "subjects":      await db.subjects.count_documents({}),
        }
        logger.info(f"startup_seed: done — {counts}")
    except Exception as exc:
        logger.warning(f"startup_seed: failed (non-fatal) — {exc}")
