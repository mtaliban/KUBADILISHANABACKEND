import re
from typing import Literal, Optional
from fastapi import APIRouter, HTTPException, Query
from ...db import get_db
from ...cache import cached

router = APIRouter(tags=["locations"])


def _escape_regex(q: str) -> str:
    """Escape user input used inside a MongoDB $regex (prevents ReDoS/injection)."""
    return re.escape(q)


# NOTE: hakuna hardcoded VALID_REGIONS tena — admin sasa ana uwezo wa kusimamia
# mikoa kupitia Data Management. Mikoa yote ya DB inaonyeshwa kama ilivyo.


@router.get("/locations/data-version")
async def data_version():
    """Return a lightweight version hash for all reference data collections.
    Frontend (registration / unauthenticated pages) polls this to detect changes
    without fetching full datasets. Changes when admin mutates any data."""
    import hashlib, json
    db = get_db()
    counts = {}
    # collections halisi za reference data (`facilities` haipo — ni
    # `health_facilities` + `schools`; `events` haipo — ni `event_log`).
    # Bila hii hash haikubadiliki hata admin akiongeza data → frontend
    # cache za kale hazifutwi → "nimeongeza idara, usajili haioni".
    for col in ["regions", "districts", "health_facilities", "schools",
                "departments", "cadres", "subjects",
                "salary_grades", "higher_ed_institutions", "veta_trades",
                "education_levels"]:
        counts[col] = await db[col].count_documents({})
    # include latest modified timestamp from admin audit if available
    try:
        last = await db.event_log.find_one({}, sort=[("occurred_at", -1)])
        counts["_ts"] = str(last.get("occurred_at", "")) if last else ""
    except Exception:
        counts["_ts"] = ""
    h = hashlib.md5(json.dumps(counts, sort_keys=True).encode()).hexdigest()[:12]
    return {"version": h, **counts}


@router.get("/locations/regions")
async def list_regions():
    async def _load():
        cursor = get_db().regions.find({}, {"_id": 0}).sort("name", 1)
        return [d async for d in cursor]
    return await cached("locations:regions", _load)


@router.get("/locations/regions/{region_id}/districts")
async def list_districts(region_id: int):
    async def _load():
        cursor = get_db().districts.find({"region_id": region_id}, {"_id": 0}).sort("name", 1)
        return [d async for d in cursor]
    result = await cached(f"locations:districts:{region_id}", _load)
    if not result:
        raise HTTPException(404, "Region not found or has no districts")
    return result


@router.get("/locations/districts/{district_id}/facilities")
async def list_facilities_in_district(
    district_id: int,
    category: Literal["health", "education"] = Query(...),
    level: Optional[Literal["Primary", "Secondary"]] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(200, le=1000),
):
    db = get_db()
    if category == "education":
        query = {"district_id": district_id}
        if level: query["level"] = level
        if q: query["name"] = {"$regex": _escape_regex(q), "$options": "i"}
        cursor = db.schools.find(query, {"_id": 0, "id": 1, "name": 1, "school_code": 1, "level": 1, "ownership": 1}).sort("name", 1).limit(limit)
        return [d async for d in cursor]

    district = await db.districts.find_one({"id": district_id}, {"_id": 0, "name": 1})
    if not district: raise HTTPException(404, "District not found")
    query = {"district": district["name"]}
    if q: query["name"] = {"$regex": _escape_regex(q), "$options": "i"}
    cursor = db.health_facilities.find(query, {"_id": 0, "code": 1, "name": 1, "type": 1, "type_category": 1, "ownership_category": 1, "status": 1}).sort("name", 1).limit(limit)
    return [d async for d in cursor]


@router.get("/locations/regions/{region_id}/facilities")
async def list_facilities_in_region(
    region_id: int,
    category: Literal["health", "education"] = Query(...),
    level: Optional[Literal["Primary", "Secondary"]] = Query(None),
    sector: Optional[Literal["wizara_afya", "tamisemi"]] = Query(None),
    q: Optional[str] = Query(None),
    limit: int = Query(500, le=2000),
):
    db = get_db()
    if category == "education":
        query = {"region_id": region_id}
        if level: query["level"] = level
        if q: query["name"] = {"$regex": _escape_regex(q), "$options": "i"}
        cursor = db.schools.find(query, {"_id": 0, "id": 1, "name": 1, "school_code": 1, "district_name": 1, "level": 1}).sort("name", 1).limit(limit)
        return [d async for d in cursor]
    region = await db.regions.find_one({"id": region_id}, {"_id": 0, "name": 1})
    if not region: raise HTTPException(404, "Region not found")
    query = {"region": region["name"]}
    if q: query["name"] = {"$regex": _escape_regex(q), "$options": "i"}
    # Sector filter: wizara_afya → referral hospitals only; tamisemi → non-referral
    if sector == "wizara_afya":
        query["type_category"] = {"$in": ["Hospitali ya Taifa (Rufaa)", "Hospitali ya Mkoa (Rufaa)"]}
    elif sector == "tamisemi":
        query["type_category"] = {"$in": ["Hospitali ya Wilaya", "Kituo cha Afya", "Zahanati (Dispensary)"]}
    cursor = db.health_facilities.find(query, {"_id": 0, "code": 1, "name": 1, "district": 1, "type": 1, "type_category": 1}).sort("name", 1).limit(limit)
    return [d async for d in cursor]


@router.get("/locations/departments")
async def list_departments():
    """Idara zote ACTIVE (kwa usajili na dropdown) — idara zilizositishwa
    hazionekani kwa watumiaji (suspend ya idara)."""
    # Hakikisha idara za msingi zipo — LAKINI tusifute idara nyingine yoyote.
    # (Zamani hapa tulikuwa tunafuta `$nin` defaults — hivyo idara yoyote
    # iliyoongezwa na admin ilifutwa mara tu mtumiaji akifungua usajili.)
    db = get_db()
    defaults = [
        {"code": "health",            "name": "Afya",                       "status": "active", "icon": None},
        {"code": "education",         "name": "Elimu",                      "status": "active", "icon": None},
        {"code": "kilimo",            "name": "Kilimo na Ufugaji na Uvuvi",  "status": "active", "icon": None},
        {"code": "watumishi_wa_umma", "name": "Watumishi wa Umma",           "status": "active", "icon": None},
    ]
    for d in defaults:
        if not await db.departments.find_one({"code": d["code"]}):
            await db.departments.insert_one(dict(d))
    try:
        from ...cache import get_redis
        r = get_redis()
        await r.delete("locations:departments", "admin:data:departments")
    except Exception:
        pass
    key = "locations:departments"
    async def _load():
        q = {"status": "active"}
        return [d async for d in get_db().departments.find(q, {"_id": 0}).sort("name", 1)]
    return await cached(key, _load)


# Kada za zamani zenye `category` isiyolingana na code ya idara. Idara ni
# `watumishi_wa_umma`, lakini kadha ya VEO ilihifadhiwa na category `waumma` —
# hivyo usajili wa idara hiyo ulikuta orodha tupu ya kada na mtumiaji alikwama.
LEGACY_CADRE_CATEGORIES = {
    "waumma":  "watumishi_wa_umma",
    "service": "watumishi_wa_umma",
    "utawala": "watumishi_wa_umma",
}


async def _normalize_cadre_categories() -> int:
    """Rudisha kada za zamani kwenye code sahihi ya idara (idempotent).
    Inarudisha idadi ya kada zilizorekebishwa."""
    db = get_db()
    fixed = 0
    for legacy, correct in LEGACY_CADRE_CATEGORIES.items():
        if legacy == correct:
            continue
        res = await db.cadres.update_many(
            {"category": legacy}, {"$set": {"category": correct}}
        )
        fixed += res.modified_count
    return fixed


@router.get("/cadres")
async def list_cadres(
    category: Optional[str] = Query(None),
    sector: Optional[Literal["wizara_afya", "tamisemi"]] = Query(None),
    nactvet_category: Optional[str] = Query(None),
):
    """Cadres — zinaload kutoka DB first time, kisha kutoka cache.
    `sector` inatumika kwa afya tu: wizara_afya vs tamisemi.
    `nactvet_category` inatumika kwa NACTVET: higher_technical | ttc | health_agric | other."""
    if await _normalize_cadre_categories():
        try:
            from ...cache import get_redis
            r = get_redis()
            keys = [k async for k in r.scan_iter("cadres:*")]
            keys += [k async for k in r.scan_iter("admin:data:cadres*")]
            if keys:
                await r.delete(*keys)
        except Exception:
            pass
    key = f"cadres:{category or 'all'}:{sector or 'all'}:{nactvet_category or 'all'}"
    async def _load():
        q = {}
        if category:
            q["category"] = category
        if sector:
            q["$or"] = [
                {"sector": {"$in": [sector, "all"]}},
                {"sector": {"$exists": False}},
            ]
        if nactvet_category:
            q["nactvet_category"] = nactvet_category
        return [d async for d in get_db().cadres.aggregate([
            {"$match": q},
            {"$addFields": {"_so": {"$ifNull": ["$sort_order", 999]}}},
            {"$sort": {"_so": 1, "display_name": 1}},
            {"$project": {"_id": 0, "_so": 0}},
        ])]
    return await cached(key, _load)


@router.get("/cadres/subjects")
async def list_subjects(level: Optional[str] = Query(None)):
    """Masomo — bila `level` inarudisha yote (Secondary tu sasa); ukibainisha
    `level=Secondary` unapata Secondary tu."""
    key = f"subjects:{level or 'all'}"
    async def _load():
        q = {"level": level} if level else {}
        return [d async for d in get_db().subjects.find(q, {"_id": 0}).sort("name", 1)]
    return await cached(key, _load)


@router.get("/salary-grades")
async def list_salary_grades(scheme: Optional[str] = Query(None)):
    """Ngazi za mishahara — scheme ni TGTS/TGHS/TGS/PUTS/PHTS/PTSS/VTS.
    Bila scheme inarudisha zote. Zinatoka DB (salary_grades collection)."""
    key = f"salary_grades:{scheme or 'all'}"
    async def _load():
        q = {"scheme": scheme} if scheme else {}
        return [d async for d in get_db().salary_grades.find(q, {"_id": 0}).sort("code", 1)]
    return await cached(key, _load)


@router.get("/higher-ed/institutions")
async def list_higher_ed_institutions(
    type: Optional[Literal["tcu", "nactvet", "veta"]] = Query(None),
    region_id: Optional[int] = Query(None),
    nactvet_category: Optional[str] = Query(None),
):
    """Taasisi za elimu ya juu — TCU (vyuo vikuu), NACTVET, VETA.
    Filter kwa type na/au region_id. NACTVET inaweza kuchujwa kwa
    nactvet_category: higher_technical | ttc | health_agric."""
    key = f"higher_ed:{type or 'all'}:{region_id or 'all'}:{nactvet_category or 'all'}"
    async def _load():
        q: dict = {"status": "active"}
        if type:            q["type"] = type
        if region_id:       q["region_id"] = region_id
        if nactvet_category: q["nactvet_category"] = nactvet_category
        return [d async for d in get_db().higher_ed_institutions.find(q, {"_id": 0}).sort("name", 1)]
    return await cached(key, _load)


@router.get("/veta-trades")
async def list_veta_trades():
    """Makundi ya fani za VETA na taaluma zake (specializations)."""
    async def _load():
        return [d async for d in get_db().veta_trades.find({}, {"_id": 0}).sort("sort_order", 1)]
    return await cached("veta_trades:all", _load)


@router.get("/education-levels")
async def list_education_levels(
    category: Optional[str] = Query(None),
):
    """Viwango vya elimu — certificate/diploma/degree/masters/phd/md/specialist/veta_*.
    Filter kwa category (health/education/watumishi_wa_umma/kilimo/tcu/nactvet/veta).
    Bila category inarudisha zote."""
    key = f"education_levels:{category or 'all'}"
    async def _load():
        q: dict = {"status": "active"}
        if category:
            q["categories"] = category  # MongoDB: category ndani ya array
        return [d async for d in get_db().education_levels.find(q, {"_id": 0}).sort("sort_order", 1)]
    return await cached(key, _load)
