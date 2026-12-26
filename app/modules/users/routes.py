from datetime import datetime, timedelta, timezone
from typing import Optional
from bson import ObjectId
from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Query
from ...db import get_db
from ...security import current_user, current_admin, verify_password, hash_password, normalize_phone
from ...events.publisher import publish
from ...events.topics import (
    TOPIC_USER_PROFILE_UPDATED, TOPIC_USER_STATION_CHANGED, TOPIC_USER_DESTINATION_CHANGED,
    TOPIC_USER_PREFS_UPDATED,
)
from ..auth.schemas import StationInput, DestinationInput
from ..messaging.ws_manager import manager as ws_manager

router = APIRouter(prefix="/users", tags=["users"])


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=3, max_length=100)
    phone_alt: Optional[str] = None
    phone_whatsapp: Optional[str] = None
    phone_primary: Optional[str] = None
    subjects: Optional[list[str]] = None
    cadre_code: Optional[str] = None
    current_station: Optional[StationInput] = None
    desired_destinations: Optional[list[DestinationInput]] = None
    # Elimu ya Juu / Cheo cha Kitaaluma
    education_level: Optional[str] = None       # "primary","secondary","certificate","diploma","degree","masters","phd"
    edu_qualification: Optional[str] = None     # jina la shahada/diploma
    salary_grade: Optional[str] = None          # e.g. "TGTS D", "PUTS 3", "TGS B"
    cheo: Optional[str] = None                  # cheo cha kazi (hadhi)
    fani: Optional[str] = None                  # utaalamu / mada kuu (free text)
    institution: Optional[str] = None           # jina la chuo alichosoma
    institution_name: Optional[str] = None      # jina la kituo cha kazi (kwa elimu ya juu)
    institution_category: Optional[str] = None  # "university","college","veta","nactvet","secondary","primary"
    years_of_service: Optional[int] = Field(None, ge=1, le=50)


class UpdateStationRequest(BaseModel):
    current_station: StationInput


class UpdateDestinationsRequest(BaseModel):
    desired_destinations: list[DestinationInput] = Field(..., min_length=1)


class NotificationPrefs(BaseModel):
    new_matches: bool = True
    messages: bool = True


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=6, max_length=128)


class FollowedRegionsRequest(BaseModel):
    """Mikoa ya chanzo ya kufuata kwa notifications/board (default: destination yako)."""
    region_ids: list[int] = Field(default_factory=list, max_length=31)


def _to_response(user: dict):
    return {
        "user_id": str(user["_id"]),
        "full_name": user["full_name"],
        "phone_primary": user["phone_primary"],
        "phone_alt": user.get("phone_alt"),
        "phone_whatsapp": user.get("phone_whatsapp"),
        "email": user.get("email"),
        "email_verified": user.get("email_verified", False),
        "category": user["category"],
        "cadre_code": user["cadre_code"],
        "cadre_display": user.get("cadre_display", user["cadre_code"]),
        "subjects": user.get("subjects", []),
        "current_station": user["current_station"],
        "desired_destinations": user.get("desired_destinations", []),
        "notification_prefs": user.get("notification_prefs", {"new_matches": True, "messages": True}),
        "followed_regions": user.get("followed_regions", []),
        "status": user.get("status", "active"),
        "is_verified": user.get("is_verified", False),
        "is_admin": user.get("is_admin", False),
        # Fields mpya — za zamani zitaonyesha null (Hajajaza kwenye UI)
        "education_level": user.get("education_level"),
        "edu_qualification": user.get("edu_qualification"),
        "salary_grade": user.get("salary_grade"),
        "cheo": user.get("cheo"),
        "fani": user.get("fani"),
        "institution": user.get("institution"),
        "institution_name": user.get("institution_name"),
        "institution_category": user.get("institution_category"),
        "outcome": user.get("outcome"),          # "got_transfer" | "found_partner" | "transferred" | null
        "outcome_at": user.get("outcome_at"),
        "profile_complete": user.get("profile_complete", False),
        "has_match": user.get("has_match", "hajapata"),
        "years_of_service": user.get("years_of_service"),
        "employment_sector": user.get("employment_sector"),
        "sector": user.get("sector"),
        "salary_scheme": user.get("salary_scheme"),
        "created_at": user.get("created_at"),
    }


@router.get("/me")
async def get_me(user=Depends(current_user)):
    return _to_response(user)


@router.patch("/me")
async def update_me(body: UpdateProfileRequest, user=Depends(current_user)):
    """Update KAMILI ya wasifu: jina, simu, masomo, kituo, destinations —
    yote kwenye hatua moja (profile edit ya mtumiaji). Hakuna cache ya kale."""
    db = get_db()
    updates = {}
    if body.full_name is not None:
        updates["full_name"] = body.full_name.strip()
    if body.phone_alt is not None:
        updates["phone_alt"] = body.phone_alt
    if body.phone_whatsapp is not None:
        if body.phone_whatsapp.strip():
            try:
                updates["phone_whatsapp"] = normalize_phone(body.phone_whatsapp)
            except ValueError as e:
                raise HTTPException(422, str(e))
        else:
            updates["phone_whatsapp"] = None
    if body.phone_primary is not None:
        try:
            phone = normalize_phone(body.phone_primary)
        except ValueError as e:
            raise HTTPException(422, str(e))
        # Ipo kwa mtu mwingine? (usiweze kuiba namba ya mtu)
        other = await db.users.find_one({
            "$or": [{"phone_primary": phone}, {"phone_alt": phone}],
            "_id": {"$ne": user["_id"]},
        }, {"_id": 1})
        if other:
            raise HTTPException(409, "Namba hii inatumiwa na akaunti nyingine")
        updates["phone_primary"] = phone
    if body.subjects is not None:
        updates["subjects"] = list(dict.fromkeys(body.subjects))
    if body.cadre_code is not None:
        cadre = await db.cadres.find_one({"code": body.cadre_code})
        if not cadre:
            raise HTTPException(422, f"Kada '{body.cadre_code}' haipo")
        if cadre.get("category") != user.get("category"):
            raise HTTPException(422, "Kada hii hailingani na idara yako")
        updates["cadre_code"] = cadre["code"]
        updates["cadre_display"] = cadre.get("display_name") or cadre.get("name") or cadre["code"]
    if body.current_station is not None:
        updates["current_station"] = body.current_station.model_dump()
    if body.desired_destinations is not None:
        updates["desired_destinations"] = [d.model_dump() for d in body.desired_destinations]
    for field in ("education_level", "edu_qualification", "salary_grade", "cheo",
                  "fani", "institution", "institution_name", "institution_category"):
        val = getattr(body, field, None)
        if val is not None:
            updates[field] = val.strip() if isinstance(val, str) else val
    if body.years_of_service is not None:
        updates["years_of_service"] = body.years_of_service
    if updates:
        updates["updated_at"] = datetime.now(timezone.utc)
        await db.users.update_one({"_id": user["_id"]}, {"$set": updates})
        publish(TOPIC_USER_PROFILE_UPDATED, {
            "event": "user.profile_updated", "user_id": str(user["_id"]),
            "changed_fields": list(updates.keys()), "occurred_at": updates["updated_at"].isoformat(),
        })
    fresh = await db.users.find_one({"_id": user["_id"]})
    return _to_response(fresh)


@router.post("/me/password")
async def change_my_password(body: ChangePasswordRequest, user=Depends(current_user)):
    """Badilisha password ya mtumiaji mwenyewe (anahitaji password ya sasa)."""
    if not verify_password(body.current_password, user["password_hash"]):
        raise HTTPException(400, "Password ya sasa si sahihi")
    now = datetime.now(timezone.utc)
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"password_hash": hash_password(body.new_password), "updated_at": now}},
    )
    publish(TOPIC_USER_PROFILE_UPDATED, {
        "event": "user.profile_updated", "user_id": str(user["_id"]),
        "changed_fields": ["password_hash"], "occurred_at": now.isoformat(),
    })
    return {"ok": True, "message": "Password imebadilishwa ✓"}


@router.put("/me/station")
async def update_station(body: UpdateStationRequest, user=Depends(current_user)):
    now = datetime.now(timezone.utc)
    station = body.current_station.model_dump()
    await get_db().users.update_one({"_id": user["_id"]}, {"$set": {"current_station": station, "updated_at": now}})
    publish(TOPIC_USER_STATION_CHANGED, {
        "event": "user.station_changed", "user_id": str(user["_id"]),
        "current_station": station, "occurred_at": now.isoformat(),
    })
    fresh = await get_db().users.find_one({"_id": user["_id"]})
    return _to_response(fresh)


@router.put("/me/destinations")
async def update_destinations(body: UpdateDestinationsRequest, user=Depends(current_user)):
    now = datetime.now(timezone.utc)
    dests = [d.model_dump() for d in body.desired_destinations]
    await get_db().users.update_one({"_id": user["_id"]}, {"$set": {"desired_destinations": dests, "updated_at": now}})
    publish(TOPIC_USER_DESTINATION_CHANGED, {
        "event": "user.destination_changed", "user_id": str(user["_id"]),
        "desired_destinations": dests, "occurred_at": now.isoformat(),
    })
    fresh = await get_db().users.find_one({"_id": user["_id"]})
    return _to_response(fresh)


@router.get("/recent")
async def recent_users(_=Depends(current_user), limit: int = Query(15, le=50)):
    """Waliyosajiliwa hivi karibuni — kwa dashboard request feed (Uber-style)."""
    db = get_db()
    cur = db.users.find(
        {"status": "active"},
        {"full_name": 1, "phone_primary": 1, "phone_alt": 1, "phone_whatsapp": 1,
         "cadre_display": 1, "category": 1, "cadre_code": 1,
         "current_station": 1, "desired_destinations": 1,
         "employment_sector": 1, "salary_grade": 1, "education_level": 1,
         "years_of_service": 1, "has_match": 1, "subjects": 1,
         "fani": 1, "cheo": 1, "institution_name": 1, "is_verified": 1,
         "created_at": 1, "last_seen_at": 1, "is_admin": 1},
    ).sort("created_at", -1).limit(limit)
    out = []
    async for u in cur:
        if u.get("is_admin"):
            continue
        out.append({
            "user_id": str(u["_id"]), "full_name": u["full_name"],
            "phone_primary": u["phone_primary"], "phone_alt": u.get("phone_alt"),
            "phone_whatsapp": u.get("phone_whatsapp"),
            "cadre_display": u.get("cadre_display"),
            "cadre_code": u.get("cadre_code"), "category": u["category"],
            "employment_sector": u.get("employment_sector"),
            "salary_grade": u.get("salary_grade"),
            "education_level": u.get("education_level"),
            "years_of_service": u.get("years_of_service"),
            "has_match": u.get("has_match", False),
            "subjects": u.get("subjects", []),
            "fani": u.get("fani"), "cheo": u.get("cheo"),
            "institution_name": u.get("institution_name"),
            "is_verified": u.get("is_verified", False),
            "current_station": u.get("current_station"),
            "desired_destinations": u.get("desired_destinations", []),
            "created_at": u.get("created_at"), "last_seen_at": u.get("last_seen_at"),
            "online": ws_manager.is_online(str(u["_id"])),
        })
    return {"count": len(out), "users": out}


@router.get("/online")
async def online_users(_=Depends(current_user), limit: int = Query(200, le=1000)):
    """List currently online users (WebSocket-connected) with profile summary."""
    db = get_db()
    ids = ws_manager.online_users()[:limit]
    if not ids:
        return {"count": 0, "users": []}
    obj_ids = [ObjectId(i) for i in ids]
    cursor = db.users.find(
        {"_id": {"$in": obj_ids}},
        {"full_name": 1, "phone_primary": 1, "cadre_display": 1, "category": 1,
         "current_station": 1, "last_seen_at": 1, "is_admin": 1},
    )
    out = []
    async for u in cursor:
        out.append({
            "user_id": str(u["_id"]), "full_name": u["full_name"],
            "phone_primary": u["phone_primary"], "cadre_display": u.get("cadre_display"),
            "category": u["category"], "current_station": u.get("current_station"),
            "last_seen_at": u.get("last_seen_at"), "is_admin": u.get("is_admin", False),
        })
    return {"count": len(out), "users": out}


@router.get("/recently-active")
async def recently_active(_=Depends(current_user), minutes: int = Query(60), limit: int = Query(100, le=500)):
    """Users active within last N minutes (based on last_seen_at)."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    cursor = get_db().users.find(
        {"last_seen_at": {"$gte": since}},
        {"full_name": 1, "phone_primary": 1, "cadre_display": 1, "category": 1,
         "current_station": 1, "last_seen_at": 1},
    ).sort("last_seen_at", -1).limit(limit)
    out = []
    async for u in cursor:
        out.append({
            "user_id": str(u["_id"]), "full_name": u["full_name"],
            "phone_primary": u["phone_primary"], "cadre_display": u.get("cadre_display"),
            "category": u["category"], "current_station": u.get("current_station"),
            "last_seen_at": u.get("last_seen_at"),
            "online": ws_manager.is_online(str(u["_id"])),
        })
    return {"count": len(out), "users": out}


@router.get("/waliopata")
async def waliopata(
    user=Depends(current_admin),
    category: Optional[str] = Query(None),
    employment_sector_filter: Optional[str] = Query(None),
    cadre_codes_filter: Optional[str] = Query(None),  # comma-separated: "TEACHER_PRIMARY,TEACHER_SECONDARY"
    region_id: Optional[int] = Query(None),
    district_id: Optional[int] = Query(None),
    registered_from: Optional[str] = Query(None),  # ISO date YYYY-MM-DD
    registered_to: Optional[str] = Query(None),    # ISO date YYYY-MM-DD
    is_verified_filter: Optional[bool] = Query(None),
    q: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, le=500),
):
    """Watumiaji wote ambao wamepata mwenzi wa kubadilishana (has_match=amepata)."""
    db = get_db()
    from datetime import date as _date
    filt: dict = {"status": "active", "has_match": "amepata"}
    if category:
        filt["category"] = category
    if employment_sector_filter:
        filt["employment_sector"] = employment_sector_filter
    if cadre_codes_filter:
        codes = [c.upper().strip() for c in cadre_codes_filter.split(',') if c.strip()]
        if codes:
            filt["cadre_code"] = {"$in": codes}
    if region_id:
        filt["current_station.region_id"] = region_id
    if district_id:
        filt["current_station.district_id"] = district_id
    if registered_from or registered_to:
        created: dict = {}
        if registered_from:
            try:
                d = _date.fromisoformat(registered_from)
                created["$gte"] = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            except Exception:
                pass
        if registered_to:
            try:
                d = _date.fromisoformat(registered_to)
                created["$lte"] = datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=timezone.utc)
            except Exception:
                pass
        if created:
            filt["created_at"] = created
    if is_verified_filter is not None:
        filt["is_verified"] = is_verified_filter
    if q:
        import re
        esc = re.escape(q)
        filt["$or"] = [
            {"full_name": {"$regex": esc, "$options": "i"}},
            {"cadre_display": {"$regex": esc, "$options": "i"}},
            {"cadre_code": {"$regex": esc, "$options": "i"}},
        ]
    total = await db.users.count_documents(filt)
    skip = (page - 1) * limit
    cur = db.users.find(filt, {"password_hash": 0}).sort("updated_at", -1).skip(skip).limit(limit)
    users = []
    async for u in cur:
        st = u.get("current_station") or {}
        dests = u.get("desired_destinations") or []
        users.append({
            "user_id": str(u["_id"]),
            "full_name": u["full_name"],
            "phone_primary": u.get("phone_primary"),
            "phone_alt": u.get("phone_alt"),
            "cadre_display": u.get("cadre_display"),
            "cadre_code": u.get("cadre_code"),
            "category": u.get("category"),
            "subjects": u.get("subjects", []),
            "salary_grade": u.get("salary_grade"),
            "education_level": u.get("education_level"),
            "years_of_service": u.get("years_of_service"),
            "employment_sector": u.get("employment_sector"),
            "is_verified": bool(u.get("is_verified", False)),
            "current_station": st,
            "desired_destinations": dests,
            "has_match": u.get("has_match", "hajapata"),
            "created_at": u.get("created_at"),
            "updated_at": u.get("updated_at"),
        })
    return {"total": total, "page": page, "limit": limit, "pages": max(1, -(-total // limit)), "users": users}


@router.get("/{user_id}")
async def get_user_public(user_id: str, _=Depends(current_user)):
    """Public-safe profile of any user (used by chat page to fetch phone/name)."""
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(400, "Invalid user_id")
    u = await get_db().users.find_one({"_id": oid}, {"password_hash": 0})
    if not u:
        raise HTTPException(404, "User not found")
    return {
        "user_id": str(u["_id"]), "full_name": u["full_name"],
        "phone_primary": u["phone_primary"], "phone_alt": u.get("phone_alt"),
        "category": u["category"], "cadre_code": u["cadre_code"],
        "cadre_display": u.get("cadre_display"), "subjects": u.get("subjects", []),
        "current_station": u["current_station"],
        "desired_destinations": u.get("desired_destinations", []),
        "last_seen_at": u.get("last_seen_at"),
        "online": ws_manager.is_online(user_id),
    }


@router.get("/me/followed-regions")
async def get_followed_regions(user=Depends(current_user)):
    """Mikoa ya chanzo user anayofuata (kwa board default + notifications)."""
    return {"region_ids": user.get("followed_regions", [])}


@router.put("/me/followed-regions")
async def set_followed_regions(body: FollowedRegionsRequest, user=Depends(current_user)):
    now = datetime.now(timezone.utc)
    ids = list(dict.fromkeys(body.region_ids))
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"followed_regions": ids, "updated_at": now}},
    )
    publish(TOPIC_USER_PREFS_UPDATED, {
        "event": "user.prefs_updated", "user_id": str(user["_id"]),
        "followed_regions": ids, "occurred_at": now.isoformat(),
    })
    return {"region_ids": ids}


@router.put("/me/notification-prefs")
async def update_prefs(prefs: NotificationPrefs, user=Depends(current_user)):
    now = datetime.now(timezone.utc)
    prefs_dump = prefs.model_dump()
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"notification_prefs": prefs_dump, "updated_at": now}},
    )
    publish(TOPIC_USER_PREFS_UPDATED, {
        "event": "user.prefs_updated", "user_id": str(user["_id"]),
        "notification_prefs": prefs_dump, "occurred_at": now.isoformat(),
    })
    fresh = await get_db().users.find_one({"_id": user["_id"]})
    return _to_response(fresh)


class MatchStatusRequest(BaseModel):
    has_match: str = Field(..., pattern="^(amepata|hajapata)$")


@router.patch("/me/match")
async def set_match_status(body: MatchStatusRequest, user=Depends(current_user)):
    """Mtumiaji aweke hali yake ya kupata au kutopata kubadilishana."""
    now = datetime.now(timezone.utc)
    await get_db().users.update_one(
        {"_id": user["_id"]},
        {"$set": {"has_match": body.has_match, "updated_at": now}},
    )
    publish(TOPIC_USER_PROFILE_UPDATED, {
        "event": "user.match_status_set", "user_id": str(user["_id"]),
        "has_match": body.has_match, "occurred_at": now.isoformat(),
    })
    return {"ok": True, "has_match": body.has_match}


class OutcomeRequest(BaseModel):
    outcome: str = Field(..., pattern="^(got_transfer|found_partner|transferred|none)$")


@router.patch("/me/outcome")
async def set_outcome(body: OutcomeRequest, user=Depends(current_user)):
    """Mtumiaji aripoti matokeo — amepata kubadilishana au amehamilika."""
    now = datetime.now(timezone.utc)
    updates: dict = {"outcome": body.outcome, "updated_at": now}
    if body.outcome != "none":
        updates["outcome_at"] = now
    else:
        updates["outcome_at"] = None
    await get_db().users.update_one({"_id": user["_id"]}, {"$set": updates})
    publish(TOPIC_USER_PROFILE_UPDATED, {
        "event": "user.outcome_set", "user_id": str(user["_id"]),
        "outcome": body.outcome, "occurred_at": now.isoformat(),
    })
    return {"ok": True, "outcome": body.outcome}


@router.get("/me/profile-complete")
async def get_profile_complete(user=Depends(current_user)):
    return {"profile_complete": user.get("profile_complete", False)}


@router.get("/me/needs-prompt")
async def needs_prompt(user=Depends(current_user)):
    """Angalia kama mtumiaji anahitaji kujaza au kujibu swali akiingia."""
    db = get_db()
    # 1. Profile gate
    gate_doc = await db.settings.find_one({"key": "profile_gate"})
    gate_enabled = bool(gate_doc.get("enabled", False)) if gate_doc else False
    missing_fields: list[str] = []
    if gate_enabled and not user.get("is_admin"):
        if not user.get("salary_grade"):
            missing_fields.append("salary_grade")
        if not user.get("years_of_service"):
            missing_fields.append("years_of_service")
        cat = user.get("category", "")
        if cat in ("education", "tcu", "nactvet", "veta") and not user.get("education_level"):
            missing_fields.append("education_level")
    # 2. has_match prompt
    hmp_doc = await db.settings.find_one({"key": "has_match_prompt"})
    hmp_enabled = bool(hmp_doc.get("enabled", False)) if hmp_doc else False
    needs_has_match = (
        hmp_enabled
        and not user.get("is_admin")
        and user.get("has_match") != "amepata"
    )
    return {
        "needs_profile_completion": bool(missing_fields),
        "needs_has_match_prompt": needs_has_match,
        "missing_fields": missing_fields,
    }
