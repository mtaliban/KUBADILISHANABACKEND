"""Reverse-matching: A ↔ B iff compatible group, subjects overlap (if any),
and both stations satisfy at least one of the other's desired destinations.

Sheria za ufanani wa kada:
  - Elimu: cadre_code lazima ilingane KABISA (PRIMARY↔PRIMARY, SECONDARY↔SECONDARY,
    LAB_TECH_SCHOOL↔LAB_TECH_SCHOOL) — walimu hawabadilishani ngazi tofauti.
  - Afya: employment_sector lazima ilingane (tamisemi↔tamisemi,
    wizara_afya↔wizara_afya) — kada yoyote ya afya katika sekta moja inaweza
    kubadilishana na yoyote nyingine ya sekta hiyo.
  - TCU / NACTVET / VETA: idara (category) tu inatosha — kada zote za
    TCU zinaonana, NACTVET zinaonana, n.k.
  - Watumishi wa Umma / Utawala: idara yoyote kati ya hizi mbili inaonana.
  - Kilimo / Ufugaji / Uvuvi: idara moja — zinaonana zote."""
from datetime import datetime, timezone
from typing import Iterable

# Legacy "utawala" na "watumishi_wa_umma" ni idara moja — treat kama sawa
_UMMA = {"watumishi_wa_umma", "utawala"}

# Kilimo / Ufugaji / Uvuvi — idara moja
_KILIMO = {"kilimo", "agriculture", "ufugaji", "uvuvi"}

# Elimu ya Juu — TCU / NACTVET / VETA — idara moja
_ELIMU_JUU = {"tcu", "nactvet", "veta"}

# Elimu — kada zinazohitaji ufanani wa hali ya juu
_EDUC_STRICT = {"education"}


def _same_category(cat_a: str, cat_b: str) -> bool:
    if cat_a == cat_b:
        return True
    if cat_a in _UMMA and cat_b in _UMMA:
        return True
    if cat_a in _KILIMO and cat_b in _KILIMO:
        return True
    # TCU↔TCU tu, NACTVET↔NACTVET tu, VETA↔VETA tu — hazibadilishani
    return False


def _compatible_cadres(a: dict, b: dict) -> bool:
    """Je A na B wanaweza kubadilishana kulingana na kada na sekta?"""
    cat = a.get("category", "")

    # Elimu: PRIMARY↔PRIMARY tu, SECONDARY↔SECONDARY tu, LAB↔LAB tu
    if cat in _EDUC_STRICT:
        return a.get("cadre_code") == b.get("cadre_code")

    # Afya: sekta + kada lazima zilingane — ANO↔ANO, CO↔CO tu
    if cat == "health":
        sec_a = a.get("employment_sector") or ""
        sec_b = b.get("employment_sector") or ""
        if not sec_a or not sec_b:
            return True
        if sec_a != sec_b:
            return False
        # Kada lazima ilingane (data ya zamani bila kada — ruhusu)
        cadre_a = a.get("cadre_code") or ""
        cadre_b = b.get("cadre_code") or ""
        if not cadre_a or not cadre_b:
            return True
        return cadre_a == cadre_b

    # TCU, NACTVET, VETA, Kilimo, Watumishi wa Umma — idara tu inatosha
    return True


def _station_satisfies_destination(st: dict, d: dict) -> bool:
    """SCORE precision: je destination d inatimizwa NA KWELI na station st
    (kituo sawa > wilaya sawa > mkoa sawa)?"""
    if d.get("facility_id"):
        return st.get("facility_id") == d["facility_id"]
    if d.get("district_id"):
        return st.get("district_id") == d["district_id"]
    return st.get("region_id") == d["region_id"]


def _station_in_region(st: dict, d: dict) -> bool:
    """INCLUSION check: Mkoa tu unaamua kuonekana."""
    return st.get("region_id") is not None and st.get("region_id") == d.get("region_id")


def _any_in_region(st: dict, dests: Iterable[dict]) -> bool:
    return any(_station_in_region(st, d) for d in dests)


def match_score(a: dict, b: dict) -> float:
    if not _same_category(a.get("category", ""), b.get("category", "")):
        return 0.0
    if not _compatible_cadres(a, b):
        return 0.0
    if a.get("subjects") or b.get("subjects"):
        aa = set(a.get("subjects") or [])
        bb = set(b.get("subjects") or [])
        if aa and bb and not (aa & bb):
            return 0.0
    a_st = a["current_station"]; b_st = b["current_station"]
    a_d = a.get("desired_destinations", []); b_d = b.get("desired_destinations", [])
    if not (_any_in_region(b_st, a_d) and _any_in_region(a_st, b_d)):
        return 0.0
    cat = a.get("category", "")

    # Afya: mkoa=0.5 → kituo/wilaya=+0.3 (→0.8) → elimu=+0.1 (→0.9) → miaka 3+=+0.1 (→1.0)
    # TAMISEMI na Wizara ya Afya zinachanganuliwa kando
    if cat == "health":
        score = 0.5
        sec = a.get("employment_sector", "")
        if sec == "wizara_afya":
            # Wizara: hospitali ile ile (facility_id)
            for d in a_d:
                if d.get("facility_id") and b_st.get("facility_id") == d["facility_id"]:
                    score = max(score, 0.8)
        else:
            # TAMISEMI: wilaya ile ile (district_id)
            for d in a_d:
                if d.get("district_id") and b_st.get("district_id") == d["district_id"]:
                    score = max(score, 0.8)
        edu_a = a.get("education_level") or ""
        edu_b = b.get("education_level") or ""
        if edu_a and edu_b and edu_a == edu_b:
            score = min(1.0, score + 0.1)
        years_a = int(a.get("years_of_service") or 0)
        years_b = int(b.get("years_of_service") or 0)
        if years_a >= 3 and years_b >= 3:
            score = min(1.0, score + 0.1)
        return score

    # Watumishi wa Umma: mkoa=0.5 → kada=+0.2 (→0.7) → wilaya=+0.1 (→0.8) → elimu=+0.1 (→0.9) → miaka3+=+0.1 (→1.0)
    if cat in _UMMA:
        score = 0.5
        if a.get("cadre_code") and a.get("cadre_code") == b.get("cadre_code"):
            score = min(1.0, score + 0.2)
        for d in a_d:
            if d.get("district_id") and b_st.get("district_id") == d["district_id"]:
                score = min(1.0, score + 0.1)
                break
        edu_a = a.get("education_level") or ""
        edu_b = b.get("education_level") or ""
        if edu_a and edu_b and edu_a == edu_b:
            score = min(1.0, score + 0.1)
        years_a = int(a.get("years_of_service") or 0)
        years_b = int(b.get("years_of_service") or 0)
        if years_a >= 3 and years_b >= 3:
            score = min(1.0, score + 0.1)
        return score

    # Kilimo / Ufugaji / Uvuvi: mkoa=0.5 → wilaya=+0.3 (→0.8) → elimu=+0.1 (→0.9) → miaka3+=+0.1 (→1.0)
    if cat in _KILIMO:
        score = 0.5
        for d in a_d:
            if d.get("district_id") and b_st.get("district_id") == d["district_id"]:
                score = min(1.0, score + 0.3)
                break
        edu_a = a.get("education_level") or ""
        edu_b = b.get("education_level") or ""
        if edu_a and edu_b and edu_a == edu_b:
            score = min(1.0, score + 0.1)
        years_a = int(a.get("years_of_service") or 0)
        years_b = int(b.get("years_of_service") or 0)
        if years_a >= 3 and years_b >= 3:
            score = min(1.0, score + 0.1)
        return score

    # Elimu ya Juu (TCU/NACTVET/VETA): mkoa=0.5 → chuo=+0.2 (→0.7) → cheo=+0.1 (→0.8) → elimu=+0.1 (→0.9) → miaka3+=+0.1 (→1.0)
    if cat in _ELIMU_JUU:
        score = 0.5
        for d in a_d:
            if d.get("facility_id") and b_st.get("facility_id") == d["facility_id"]:
                score = min(1.0, score + 0.2)
                break
        cheo_a = (a.get("cheo") or "").strip().lower()
        cheo_b = (b.get("cheo") or "").strip().lower()
        if cheo_a and cheo_b and cheo_a == cheo_b:
            score = min(1.0, score + 0.1)
        edu_a = a.get("education_level") or ""
        edu_b = b.get("education_level") or ""
        if edu_a and edu_b and edu_a == edu_b:
            score = min(1.0, score + 0.1)
        years_a = int(a.get("years_of_service") or 0)
        years_b = int(b.get("years_of_service") or 0)
        if years_a >= 3 and years_b >= 3:
            score = min(1.0, score + 0.1)
        return score

    # Elimu (msingi/sekondari/lab): mkoa=0.80 → wilaya=1.0 → elimu=+0.10 → miaka3+=+0.10
    if cat in _EDUC_STRICT:
        score = 0.80
        for d in a_d:
            if d.get("district_id") and b_st.get("district_id") == d["district_id"]:
                score = 1.0
                break
        edu_a = a.get("education_level") or ""
        edu_b = b.get("education_level") or ""
        if edu_a and edu_b and edu_a == edu_b:
            score = min(1.0, score + 0.1)
        years_a = int(a.get("years_of_service") or 0)
        years_b = int(b.get("years_of_service") or 0)
        if years_a >= 3 and years_b >= 3:
            score = min(1.0, score + 0.1)
        return score

    # Nyingine: facility > wilaya > mkoa
    score = 0.5
    for d in a_d:
        if _station_satisfies_destination(b_st, d):
            if d.get("facility_id"): score = max(score, 1.0)
            elif d.get("district_id"): score = max(score, 0.85)
            else: score = max(score, 0.65)
    return score


def _build_candidate_query(user: dict) -> dict:
    """Jenga MongoDB query inayofaa kulingana na idara na sekta ya mtumiaji."""
    cat = user.get("category", "")
    uid = user["_id"]

    # Msingi: idara moja, hali ya kazi, siyo yeye mwenyewe
    if cat in _UMMA:
        cat_q = {"$in": list(_UMMA)}
    elif cat in _KILIMO:
        cat_q = {"$in": list(_KILIMO)}
    else:
        cat_q = cat  # tcu→tcu, nactvet→nactvet, veta→veta peke yake
    base = {"_id": {"$ne": uid}, "category": cat_q, "status": "active"}

    # Elimu: query ya hali ya juu — cadre_code tu
    if cat in _EDUC_STRICT:
        base["cadre_code"] = user.get("cadre_code")
        return base

    # Afya: chuja kwa sekta kama sekta imewekwa
    if cat == "health":
        sec = user.get("employment_sector")
        if sec:
            base["employment_sector"] = sec
        return base

    # Nyingine (TCU, NACTVET, VETA): idara tu inatosha
    return base


async def find_matches_for_user(db, user: dict) -> list[dict]:
    q = _build_candidate_query(user)
    out = []
    async for c in db.users.find(q):
        s = match_score(user, c)
        if s > 0:
            out.append({
                "user_a_id": str(user["_id"]), "user_b_id": str(c["_id"]), "score": s,
                "candidate": {
                    "user_id": str(c["_id"]), "full_name": c["full_name"],
                    "phone_primary": c["phone_primary"], "phone_alt": c.get("phone_alt"),
                    "cadre_display": c.get("cadre_display"),
                    "current_station": c["current_station"],
                    "desired_destinations": c.get("desired_destinations", []),
                },
            })
    out.sort(key=lambda m: m["score"], reverse=True)
    # AUTO-STORE: hifadhi match kwenye matches collection
    uid = str(user["_id"])
    for m in out:
        a_id, b_id = m["user_a_id"], m["user_b_id"]
        existing = await db.matches.find_one({
            "$or": [
                {"user_a_id": a_id, "user_b_id": b_id},
                {"user_a_id": b_id, "user_b_id": a_id},
            ]
        })
        if not existing:
            await db.matches.insert_one({
                "user_a_id": a_id, "user_b_id": b_id,
                "score": m["score"], "status": "new",
                "matched_at": datetime.now(timezone.utc),
            })
        elif existing.get("score", 0) < m["score"]:
            await db.matches.update_one({"_id": existing["_id"]}, {"$set": {"score": m["score"]}})
    return out
