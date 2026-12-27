"""Startup seeding — runs at every backend boot (upsert, idempotent).

Hutachukua muda mrefu (upsert by code, MongoDB indexed).
Haitafuta data yoyote ya admin — inaongeza tu vipande vinavyokosekana.
"""
import logging
from .db import get_db

logger = logging.getLogger(__name__)

_PUTS_LABELS = {1:"Tutorial Assistant",2:"Assistant Lecturer",3:"Lecturer",4:"Senior Lecturer",5:"Associate Professor",6:"Professor"}
_PHTS_LABELS = {1:"Tutorial Assistant",2:"Assistant Lecturer",3:"Lecturer",4:"Senior Lecturer",5:"Associate Professor",6:"Professor"}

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
    {"code":"LAB_TECH_SCHOOL",   "category":"education","display_name":"Lab Technician",                          "requires_subjects":False,"level":"LabTech",   "sector":"tamisemi","salary_scheme":"TGS"},
    # TCU / NACTVET / VETA — kada moja kwa kila aina ya chuo (ngazi iko kwenye salary_grade)
    {"code":"TCU",    "category":"tcu",    "display_name":"Mwalimu wa Elimu ya Juu (TCU)",    "requires_subjects":False,"sector":"tcu"},
    {"code":"NACTVET","category":"nactvet","display_name":"Mwalimu wa Elimu ya Juu (NACTVET)","requires_subjects":False,"sector":"nactvet"},
    {"code":"VETA",   "category":"veta",   "display_name":"Mwalimu wa Elimu ya Juu (VETA)",   "requires_subjects":False,"sector":"veta"},
    # TCU — PUTS 1-6 (zamani — zinahifadhiwa kwa watumiaji waliokuwepo)
    {"code":"PUTS_1","category":"tcu","display_name":"Tutorial Assistant",  "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 1"},
    {"code":"PUTS_2","category":"tcu","display_name":"Assistant Lecturer",  "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 2"},
    {"code":"PUTS_3","category":"tcu","display_name":"Lecturer",            "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 3"},
    {"code":"PUTS_4","category":"tcu","display_name":"Senior Lecturer",     "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 4"},
    {"code":"PUTS_5","category":"tcu","display_name":"Associate Professor", "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 5"},
    {"code":"PUTS_6","category":"tcu","display_name":"Professor",           "requires_subjects":False,"sector":"tcu","salary_scheme":"PUTS","salary_grade":"PUTS 6"},
    # NACTVET — Higher Technical (DIT/CBE/IFM/TIA/ATC/VITI/SIDO) — PHTS 1-6
    {"code":"PHTS_1","category":"nactvet","display_name":"Tutorial Assistant",  "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 1"},
    {"code":"PHTS_2","category":"nactvet","display_name":"Assistant Lecturer",  "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 2"},
    {"code":"PHTS_3","category":"nactvet","display_name":"Lecturer",            "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 3"},
    {"code":"PHTS_4","category":"nactvet","display_name":"Senior Lecturer",     "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 4"},
    {"code":"PHTS_5","category":"nactvet","display_name":"Associate Professor", "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 5"},
    {"code":"PHTS_6","category":"nactvet","display_name":"Professor",           "nactvet_category":"higher_technical","requires_subjects":False,"sector":"nactvet","salary_scheme":"PHTS","salary_grade":"PHTS 6"},
    # NACTVET — TTC (Vyuo vya Ualimu) — TGTS D-G
    {"code":"NCA_TTC_D","category":"nactvet","display_name":"Tutor II (Daraja II)","nactvet_category":"ttc","requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS","salary_grade":"TGTS D"},
    {"code":"NCA_TTC_E","category":"nactvet","display_name":"Tutor I (Daraja I)", "nactvet_category":"ttc","requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS","salary_grade":"TGTS E"},
    {"code":"NCA_TTC_F","category":"nactvet","display_name":"Senior Tutor",       "nactvet_category":"ttc","requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS","salary_grade":"TGTS F"},
    {"code":"NCA_TTC_G","category":"nactvet","display_name":"Principal Tutor",    "nactvet_category":"ttc","requires_subjects":False,"sector":"nactvet","salary_scheme":"TGTS","salary_grade":"TGTS G"},
    # NACTVET — Health/Agriculture (MUHAS_INST/MATI/LITI/TENGERU) — PTSS 3-7
    {"code":"PTSS_3","category":"nactvet","display_name":"Tutor II",           "nactvet_category":"health_agric","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 3"},
    {"code":"PTSS_4","category":"nactvet","display_name":"Tutor I",            "nactvet_category":"health_agric","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 4"},
    {"code":"PTSS_5","category":"nactvet","display_name":"Senior Tutor",       "nactvet_category":"health_agric","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 5"},
    {"code":"PTSS_6","category":"nactvet","display_name":"Principal Tutor II", "nactvet_category":"health_agric","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 6"},
    {"code":"PTSS_7","category":"nactvet","display_name":"Principal Tutor I",  "nactvet_category":"health_agric","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 7"},
    # NACTVET — Misc (PTSS 1-2 — lower grades, non-academic / auxiliary)
    {"code":"PTSS_1","category":"nactvet","display_name":"Instructor Grade I",  "nactvet_category":"other","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 1"},
    {"code":"PTSS_2","category":"nactvet","display_name":"Instructor Grade II", "nactvet_category":"other","requires_subjects":False,"sector":"nactvet","salary_scheme":"PTSS","salary_grade":"PTSS 2"},
    # VETA — VTS 2-8
    {"code":"VTS_2","category":"veta","display_name":"Assistant Vocational Teacher II","requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 2"},
    {"code":"VTS_3","category":"veta","display_name":"Assistant Vocational Teacher I", "requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 3"},
    {"code":"VTS_4","category":"veta","display_name":"Vocational Teacher II",          "requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 4"},
    {"code":"VTS_5","category":"veta","display_name":"Vocational Teacher I",           "requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 5"},
    {"code":"VTS_6","category":"veta","display_name":"Senior Vocational Teacher",      "requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 6"},
    {"code":"VTS_7","category":"veta","display_name":"Principal Vocational Teacher II","requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 7"},
    {"code":"VTS_8","category":"veta","display_name":"Principal Vocational Teacher I", "requires_subjects":False,"sector":"veta","salary_scheme":"VTS","salary_grade":"VTS 8"},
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

SEED_GRADES = (
    [{"scheme":"TGTS","code":f"TGTS {g}","label":f"TGTS {g}"} for g in ["A","B","C","D","E","F","G","H"]]
    + [{"scheme":"TGHS","code":f"TGHS {g}","label":f"TGHS {g}"} for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    + [{"scheme":"TGS", "code":f"TGS {g}", "label":f"TGS {g}"}  for g in ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P"]]
    + [{"scheme":"PUTS","code":f"PUTS {n}","label":f"PUTS {n} — {_PUTS_LABELS[n]}"} for n in range(1,7)]
    + [{"scheme":"PHTS","code":f"PHTS {n}","label":f"PHTS {n} — {_PHTS_LABELS[n]}"} for n in range(1,7)]
    + [{"scheme":"PTSS","code":f"PTSS {n}","label":f"PTSS {n}"} for n in range(1,8)]
    + [{"scheme":"VTS", "code":f"VTS {n}", "label":f"VTS {n}"}  for n in range(2,9)]
)

# Taasisi za Elimu ya Juu — TCU, NACTVET, VETA
# region_id: 1=Arusha 2=Pwani 3=Dar 4=Dodoma 6=Iringa 10=Kilimanjaro
#            13=Mara 14=Mbeya 15=Morogoro 16=Mtwara 17=Mwanza 25=Tabora 26=Tanga
SEED_HIGHER_ED = [
    # TCU — Vyuo Vikuu
    {"code":"UDSM",    "name":"Chuo Kikuu cha Dar es Salaam (UDSM)",           "type":"tcu","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"MUHAS",   "name":"Chuo Kikuu cha Afya na Sayansi (MUHAS)",         "type":"tcu","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"ARU",     "name":"Chuo Kikuu cha Ardhi (ARU)",                     "type":"tcu","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"OUT",     "name":"Chuo Kikuu Huria cha Tanzania (OUT)",            "type":"tcu","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"SUA",     "name":"Chuo Kikuu cha Kilimo Sokoine (SUA)",            "type":"tcu","region_id":15,"region_name":"Morogoro",    "status":"active","nactvet_category":None},
    {"code":"MZUMBE",  "name":"Chuo Kikuu Mzumbe",                              "type":"tcu","region_id":15,"region_name":"Morogoro",    "status":"active","nactvet_category":None},
    {"code":"UDOM",    "name":"Chuo Kikuu cha Dodoma (UDOM)",                   "type":"tcu","region_id":4, "region_name":"Dodoma",      "status":"active","nactvet_category":None},
    {"code":"MUST",    "name":"Chuo Kikuu cha Sayansi na Teknolojia Mbeya (MUST)","type":"tcu","region_id":14,"region_name":"Mbeya",    "status":"active","nactvet_category":None},
    {"code":"MOCU",    "name":"Chuo Kikuu cha Moshi (MoCU)",                    "type":"tcu","region_id":10,"region_name":"Kilimanjaro","status":"active","nactvet_category":None},
    {"code":"NMAIST",  "name":"Chuo cha Teknolojia ya Juu Kaskazini (NM-AIST)", "type":"tcu","region_id":1, "region_name":"Arusha",      "status":"active","nactvet_category":None},
    {"code":"MJNUAT",  "name":"Chuo Kikuu cha Julius Nyerere Mara (MJNUAT)",    "type":"tcu","region_id":13,"region_name":"Mara",        "status":"active","nactvet_category":None},
    {"code":"SUZA",    "name":"Chuo Kikuu cha Zanzibar (SUZA)",                 "type":"tcu","region_id":None,"region_name":"Zanzibar", "status":"active","nactvet_category":None},
    # NACTVET — Higher Technical
    {"code":"DIT",     "name":"Dar es Salaam Institute of Technology (DIT)",    "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    {"code":"CBE",     "name":"College of Business Education (CBE)",            "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    {"code":"IFM",     "name":"Institute of Finance Management (IFM)",          "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    {"code":"TIA",     "name":"Tanzania Institute of Accountancy (TIA)",        "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    {"code":"ATC",     "name":"Arusha Technical College (ATC)",                 "type":"nactvet","region_id":1, "region_name":"Arusha",      "status":"active","nactvet_category":"higher_technical"},
    {"code":"VITI",    "name":"Vocational Institute of Textile (VITI)",         "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    {"code":"SIDO_HQ", "name":"SIDO Training Centre",                           "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"higher_technical"},
    # NACTVET — TTC (Vyuo vya Ualimu)
    {"code":"TTC_BUTIMBA", "name":"Chuo cha Ualimu Butimba",                   "type":"nactvet","region_id":17,"region_name":"Mwanza",      "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_MOROGORO","name":"Chuo cha Ualimu Morogoro",                   "type":"nactvet","region_id":15,"region_name":"Morogoro",    "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_KLERUU",  "name":"Chuo cha Ualimu Kleruu",                     "type":"nactvet","region_id":6, "region_name":"Iringa",      "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_CHANGOMBE","name":"Chuo cha Ualimu Chang'ombe",                "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"ttc"},
    {"code":"TTC_MONDULI", "name":"Chuo cha Ualimu Monduli",                    "type":"nactvet","region_id":1, "region_name":"Arusha",      "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_MTWARA",  "name":"Chuo cha Ualimu Mtwara",                     "type":"nactvet","region_id":16,"region_name":"Mtwara",      "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_TABORA",  "name":"Chuo cha Ualimu Tabora",                     "type":"nactvet","region_id":25,"region_name":"Tabora",      "status":"active","nactvet_category":"ttc"},
    {"code":"TTC_MPUGUSO", "name":"Chuo cha Ualimu Mpuguso",                    "type":"nactvet","region_id":14,"region_name":"Mbeya",       "status":"active","nactvet_category":"ttc"},
    # NACTVET — Health / Agriculture / Ministry
    {"code":"MUHAS_INST",  "name":"Muhimbili Health Institute",                 "type":"nactvet","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":"health_agric"},
    {"code":"MATI_ILONGA", "name":"MATI Ilonga (Morogoro)",                     "type":"nactvet","region_id":15,"region_name":"Morogoro",    "status":"active","nactvet_category":"health_agric"},
    {"code":"MATI_MLINGANO","name":"MATI Mlingano (Tanga)",                     "type":"nactvet","region_id":26,"region_name":"Tanga",       "status":"active","nactvet_category":"health_agric"},
    {"code":"MATI_UYOLE",  "name":"MATI Uyole (Mbeya)",                         "type":"nactvet","region_id":14,"region_name":"Mbeya",       "status":"active","nactvet_category":"health_agric"},
    {"code":"LITI",        "name":"Land and Industrial Technology Institute (LITI)","type":"nactvet","region_id":3,"region_name":"Dar Es Salaam","status":"active","nactvet_category":"health_agric"},
    {"code":"TENGERU",     "name":"Tengeru Agricultural Training Institute",    "type":"nactvet","region_id":1, "region_name":"Arusha",      "status":"active","nactvet_category":"health_agric"},
    # VETA — Vituo
    {"code":"VETA_DAR_CHANGOMBE","name":"VETA Chang'ombe (Dar es Salaam)",      "type":"veta","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"VETA_DAR_KIPAWA",   "name":"VETA Kipawa (Dar es Salaam)",          "type":"veta","region_id":3, "region_name":"Dar Es Salaam","status":"active","nactvet_category":None},
    {"code":"VETA_MOROGORO",     "name":"VETA Morogoro",                        "type":"veta","region_id":15,"region_name":"Morogoro",    "status":"active","nactvet_category":None},
    {"code":"VETA_ARUSHA",       "name":"VETA Arusha",                          "type":"veta","region_id":1, "region_name":"Arusha",      "status":"active","nactvet_category":None},
    {"code":"VETA_DODOMA",       "name":"VETA Dodoma",                          "type":"veta","region_id":4, "region_name":"Dodoma",      "status":"active","nactvet_category":None},
    {"code":"VETA_MWANZA",       "name":"VETA Mwanza",                          "type":"veta","region_id":17,"region_name":"Mwanza",      "status":"active","nactvet_category":None},
    {"code":"VETA_MBEYA",        "name":"VETA Mbeya",                           "type":"veta","region_id":14,"region_name":"Mbeya",       "status":"active","nactvet_category":None},
    {"code":"VETA_MOSHI",        "name":"VETA Moshi (Kilimanjaro)",             "type":"veta","region_id":10,"region_name":"Kilimanjaro","status":"active","nactvet_category":None},
    {"code":"VETA_TANGA",        "name":"VETA Tanga",                           "type":"veta","region_id":26,"region_name":"Tanga",       "status":"active","nactvet_category":None},
    {"code":"VETA_TABORA",       "name":"VETA Tabora",                          "type":"veta","region_id":25,"region_name":"Tabora",      "status":"active","nactvet_category":None},
    {"code":"VETA_MTWARA",       "name":"VETA Mtwara",                          "type":"veta","region_id":16,"region_name":"Mtwara",      "status":"active","nactvet_category":None},
    {"code":"VETA_SHINYANGA",    "name":"VETA Shinyanga",                       "type":"veta","region_id":21,"region_name":"Shinyanga",   "status":"active","nactvet_category":None},
    {"code":"VETA_LINDI",        "name":"VETA Lindi",                           "type":"veta","region_id":11,"region_name":"Lindi",       "status":"active","nactvet_category":None},
    {"code":"VETA_KIGOMA",       "name":"VETA Kigoma",                          "type":"veta","region_id":9, "region_name":"Kigoma",      "status":"active","nactvet_category":None},
    {"code":"VETA_MARA",         "name":"VETA Mara",                            "type":"veta","region_id":13,"region_name":"Mara",        "status":"active","nactvet_category":None},
    {"code":"VETA_IRINGA",       "name":"VETA Iringa",                          "type":"veta","region_id":6, "region_name":"Iringa",      "status":"active","nactvet_category":None},
    {"code":"VETA_SINGIDA",      "name":"VETA Singida",                         "type":"veta","region_id":23,"region_name":"Singida",     "status":"active","nactvet_category":None},
    {"code":"VETA_KIBAHA",       "name":"VETA Kibaha (Pwani)",                  "type":"veta","region_id":2, "region_name":"Coast",       "status":"active","nactvet_category":None},
]

SEED_VETA_TRADES = [
    {"code":"ELECTRICAL","name":"Electrical & Electronics","sort_order":1,"specializations":[
        {"code":"ELEC_INSTALL","name":"Electrical Installation"},
        {"code":"ELECTRONICS","name":"Electronics & Telecommunication"},
        {"code":"SOLAR_PV",   "name":"Solar PV Installation"},
        {"code":"REFRIG",     "name":"Refrigeration & Air Conditioning"},
    ]},
    {"code":"MECHANICAL","name":"Mechanical & Automotive","sort_order":2,"specializations":[
        {"code":"MVM",        "name":"Motor Vehicle Mechanics (MVM)"},
        {"code":"AUTO_ELEC",  "name":"Auto Electrical"},
        {"code":"WELDING",    "name":"Welding & Metal Fabrication"},
        {"code":"FITTER",     "name":"Fitter & Turner (Machining)"},
        {"code":"HEAVY_DUTY", "name":"Heavy Duty Equipment Mechanics"},
    ]},
    {"code":"CIVIL","name":"Civil & Building Construction","sort_order":3,"specializations":[
        {"code":"MASONRY",    "name":"Masonry & Bricklaying"},
        {"code":"CARPENTRY",  "name":"Carpentry & Joinery"},
        {"code":"PLUMBING",   "name":"Plumbing & Pipe Fitting"},
        {"code":"PAINTING",   "name":"Painting & Signwriting"},
        {"code":"CIVIL_DRAFT","name":"Civil Drafting"},
    ]},
    {"code":"HOSPITALITY","name":"Hospitality & Cosmetology","sort_order":4,"specializations":[
        {"code":"COOKERY",    "name":"Food Production (Cookery)"},
        {"code":"F_AND_B",    "name":"Food & Beverage Sales / Services"},
        {"code":"FRONT_OFFICE","name":"Front Office & Housekeeping"},
        {"code":"TOUR_GUIDE", "name":"Tour Guiding"},
        {"code":"COSMETOLOGY","name":"Cosmetology & Beauty Therapy"},
    ]},
    {"code":"TEXTILE","name":"Textile, Clothing & Design","sort_order":5,"specializations":[
        {"code":"GARMENT",    "name":"Garment Making & Design"},
        {"code":"WEAVING",    "name":"Weaving & Knitting"},
    ]},
    {"code":"ICT_BUSINESS","name":"ICT & Business","sort_order":6,"specializations":[
        {"code":"ICT",        "name":"ICT"},
        {"code":"SECRETARIAL","name":"Secretarial & Computer Applications"},
        {"code":"OFFICE_MGT", "name":"Office Management"},
        {"code":"STOREKEEPING","name":"Storekeeping & Supplies"},
    ]},
    {"code":"AGRIC_MINING","name":"Agriculture, Livestock & Mining","sort_order":7,"specializations":[
        {"code":"AGRIC_GENERAL","name":"General Agriculture / Agro-Mechanics"},
        {"code":"ANIMAL_HUSB",  "name":"Animal Husbandry"},
        {"code":"MINING",       "name":"Mining Operations & Mineral Processing"},
    ]},
    {"code":"CROSS_CUTTING","name":"Cross-cutting Subjects","sort_order":8,"specializations":[
        {"code":"ENGG_SCIENCE","name":"Engineering Science"},
        {"code":"MATHEMATICS", "name":"Mathematics"},
        {"code":"TECH_DRAWING","name":"Technical Drawing"},
        {"code":"ENG_COMM",    "name":"English & Communication Skills"},
        {"code":"ENTREPREN",   "name":"Entrepreneurship & Life Skills"},
    ]},
]

SEED_EDUCATION_LEVELS = [
    {"code":"certificate",  "label":"Cheti (Certificate)",        "categories":["education","watumishi_wa_umma","kilimo","health"],               "sort_order":1,"status":"active"},
    {"code":"diploma",      "label":"Stashahada (Diploma)",        "categories":["education","watumishi_wa_umma","kilimo","health","nactvet"],      "sort_order":2,"status":"active"},
    {"code":"degree",       "label":"Shahada (Degree / Bachelor's)","categories":["education","watumishi_wa_umma","kilimo","health","tcu","nactvet"],"sort_order":3,"status":"active"},
    {"code":"masters",      "label":"Uzamili (Master's)",          "categories":["education","watumishi_wa_umma","kilimo","health","tcu","nactvet"],"sort_order":4,"status":"active"},
    {"code":"phd",          "label":"Uzamivu (PhD)",               "categories":["tcu","nactvet","kilimo"],                                      "sort_order":5,"status":"active"},
    {"code":"md",           "label":"Dawa (MD)",                   "categories":["health"],                                                         "sort_order":6,"status":"active"},
    {"code":"specialist",   "label":"Mtaalamu (Specialist)",       "categories":["health"],                                                         "sort_order":7,"status":"active"},
    {"code":"veta_nva3",    "label":"NVA Daraja la 3 + VTTC",     "categories":["veta"],                                                           "sort_order":1,"status":"active"},
    {"code":"veta_cert",    "label":"Cheti NTA 4/5 + VTTC",       "categories":["veta"],                                                           "sort_order":2,"status":"active"},
    {"code":"veta_diploma", "label":"Stashahada NTA 6 + VTTC",    "categories":["veta"],                                                           "sort_order":3,"status":"active"},
    {"code":"veta_degree",  "label":"Shahada + VTTC",             "categories":["veta"],                                                           "sort_order":4,"status":"active"},
    {"code":"veta_masters", "label":"Uzamili (Master's)",          "categories":["veta"],                                                           "sort_order":5,"status":"active"},
]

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

        # 1a2. Fix Watumishi wa Umma cadre display names (zamani VEO ilikuwa "IDARA YA UTAWALA(VEO)")
        umma_name_fixes = {
            "VEO": "Village Executive Officer (VEO)",
            "MEO": "Mtaa Executive Officer (MEO)",
            "WEO": "Ward Executive Officer (WEO)",
            "HRO": "Human Resources Officer (HRO)",
            "AO":  "Administrative Officer (AO)",
        }
        cadres_modified = 0
        for code, name in umma_name_fixes.items():
            r2 = await db.cadres.update_one(
                {"code": code, "display_name": {"$ne": name}},
                {"$set": {"display_name": name, "salary_scheme": "TGS"}}
            )
            cadres_modified += r2.modified_count

        # 1a3. Flush cadres cache baada ya fixes (ili API isirudishe majina ya zamani)
        if cadres_modified:
            try:
                from .cache import get_redis
                r_cache = get_redis()
                cadre_keys = []
                async for k in r_cache.scan_iter("cadres:*"):
                    cadre_keys.append(k)
                async for k in r_cache.scan_iter("admin:data:cadres*"):
                    cadre_keys.append(k)
                if cadre_keys:
                    await r_cache.delete(*cadre_keys)
                    logger.info(f"startup_seed: flushed {len(cadre_keys)} cadre cache keys after name fixes")
            except Exception as e:
                logger.warning(f"startup_seed: cadre cache flush imefeli — {e}")

        # 1b. Fix NACTVET cadre display names (old data had wrong names for PHTS 1-3)
        nactvet_fixes = [
            ("PHTS_1", {"display_name":"Tutorial Assistant",  "nactvet_category":"higher_technical","salary_grade":"PHTS 1"}),
            ("PHTS_2", {"display_name":"Assistant Lecturer",  "nactvet_category":"higher_technical","salary_grade":"PHTS 2"}),
            ("PHTS_3", {"display_name":"Lecturer",            "nactvet_category":"higher_technical","salary_grade":"PHTS 3"}),
            ("PTSS_1", {"display_name":"Instructor Grade I",  "nactvet_category":"other",           "salary_grade":"PTSS 1"}),
            ("PTSS_2", {"display_name":"Instructor Grade II", "nactvet_category":"other",           "salary_grade":"PTSS 2"}),
        ]
        for code, fields in nactvet_fixes:
            await db.cadres.update_one({"code": code}, {"$set": fields})

        # 1c. Remove old TTC cadres with wrong codes (replaced by NCA_TTC_D/E/F/G)
        r = await db.cadres.delete_many({"code": {"$in": ["TGTS_TTC_A", "TGTS_TTC_B"]}})
        if r.deleted_count:
            logger.info(f"startup_seed: removed {r.deleted_count} old TTC cadres")

        # 1d. Update VETA cadre display names + add salary_grade
        veta_fixes = [
            ("VTS_2", "Assistant Vocational Teacher II"),
            ("VTS_3", "Assistant Vocational Teacher I"),
            ("VTS_4", "Vocational Teacher II"),
            ("VTS_5", "Vocational Teacher I"),
            ("VTS_6", "Senior Vocational Teacher"),
            ("VTS_7", "Principal Vocational Teacher II"),
            ("VTS_8", "Principal Vocational Teacher I"),
        ]
        for code, name in veta_fixes:
            grade = f"VTS {code.split('_')[1]}"
            await db.cadres.update_one({"code": code}, {"$set": {"display_name": name, "salary_grade": grade}})

        # 1e. Add salary_grade to TCU cadres
        for n in range(1, 7):
            await db.cadres.update_one({"code": f"PUTS_{n}"}, {"$set": {"salary_grade": f"PUTS {n}"}})

        # 1f. Update PHTS grade labels in salary_grades collection
        for n in range(1, 4):
            lbl = f"PHTS {n} — {_PHTS_LABELS[n]}"
            await db.salary_grades.update_one({"code": f"PHTS {n}"}, {"$set": {"label": lbl}})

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

        # 6. Higher Education Institutions (TCU/NACTVET/VETA)
        for inst in SEED_HIGHER_ED:
            await db.higher_ed_institutions.update_one(
                {"code": inst["code"]},
                {"$setOnInsert": inst},
                upsert=True,
            )

        # 7. VETA Trades (makundi ya fani)
        for trade in SEED_VETA_TRADES:
            await db.veta_trades.update_one(
                {"code": trade["code"]},
                {"$setOnInsert": trade},
                upsert=True,
            )

        # 7b. Fix PhD education level categories (education ilikuwa mbaya — inaonyesha kwa Msingi/Sekondari)
        await db.education_levels.update_one(
            {"code": "phd"},
            {"$set": {"categories": ["tcu", "nactvet", "kilimo"]}}
        )

        # 7c. Fix department names (Kilimo ilikuwa "Kilimo na ufugaji" — pungufu)
        dept_name_fixes = {
            "kilimo":            "Kilimo na Ufugaji na Uvuvi",
            "watumishi_wa_umma": "Watumishi wa Umma",
            "health":            "Afya",
            "education":         "Elimu",
        }
        for code, name in dept_name_fixes.items():
            await db.departments.update_one({"code": code}, {"$set": {"name": name}})

        # 7d. Flush Redis cache ya education_levels na departments ili fix 7b/7c ionekane papo hapo
        try:
            from .cache import get_redis
            r = get_redis()
            keys_to_del = []
            async for k in r.scan_iter("education_levels:*"):
                keys_to_del.append(k)
            async for k in r.scan_iter("locations:departments*"):
                keys_to_del.append(k)
            async for k in r.scan_iter("admin:data:departments*"):
                keys_to_del.append(k)
            if keys_to_del:
                await r.delete(*keys_to_del)
                logger.info(f"startup_seed: flushed {len(keys_to_del)} cache keys (education_levels + departments)")
        except Exception as e:
            logger.warning(f"startup_seed: cache flush imefeli (non-fatal) — {e}")

        # 8. Education Levels
        for el in SEED_EDUCATION_LEVELS:
            await db.education_levels.update_one(
                {"code": el["code"]},
                {"$setOnInsert": el},
                upsert=True,
            )

        # 9. Ensure performance indexes kwa admin queries
        try:
            from pymongo import ASCENDING, DESCENDING
            # has_match + created_at: admin/users filter ya hali ya mechi
            await db.users.create_index([("has_match", ASCENDING), ("created_at", DESCENDING)], background=True)
            # is_verified + created_at: admin/users filter ya malipo
            await db.users.create_index([("is_verified", ASCENDING), ("created_at", DESCENDING)], background=True)
            # category + has_match + created_at: filter ya pamoja
            await db.users.create_index([("category", ASCENDING), ("has_match", ASCENDING), ("created_at", DESCENDING)], background=True)
            # status + has_match: query ya kawaida
            await db.users.create_index([("status", ASCENDING), ("has_match", ASCENDING)], background=True)
        except Exception as idx_err:
            logger.warning(f"startup_seed: index creation imefeli (non-fatal) — {idx_err}")

        counts = {
            "cadres":                await db.cadres.count_documents({}),
            "salary_grades":         await db.salary_grades.count_documents({}),
            "departments":           await db.departments.count_documents({}),
            "subjects":              await db.subjects.count_documents({}),
            "higher_ed_institutions":await db.higher_ed_institutions.count_documents({}),
            "veta_trades":           await db.veta_trades.count_documents({}),
            "education_levels":      await db.education_levels.count_documents({}),
        }
        logger.info(f"startup_seed: done — {counts}")
    except Exception as exc:
        logger.warning(f"startup_seed: failed (non-fatal) — {exc}")
