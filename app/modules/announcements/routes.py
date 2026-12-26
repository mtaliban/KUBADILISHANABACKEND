"""Admin announcements (matangazo).

- Admin sends a broadcast → stored + MQTT event `kv/announcement/{recipient}` for
  every recipient so the subscriber turns it into a notification for each user.
- Any user can list active announcements aimed at them and dismiss (cancel) them.
"""
import logging
from datetime import datetime, timedelta, timezone, date
from typing import Optional
from bson import ObjectId
import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from ...db import get_db, get_sync_db
from ...cache import cached
from ...security import current_user, current_admin
from ...events.publisher import publish
from ...events.topics import TOPIC_ANNOUNCEMENT
from ...services import notify
from ...services.sms import send_bulk_sms, get_at_balance

router = APIRouter(tags=["announcements"])
logger = logging.getLogger(__name__)


class AnnouncementCreate(BaseModel):
    # Ujumbe
    title: str = Field(..., min_length=3, max_length=120)
    message: str = Field(..., min_length=3, max_length=460)
    link: Optional[str] = Field(None, max_length=300)  # Link inayoongezwa mwishoni mwa SMS

    # Walengwa
    audiences: list[str] = Field(default_factory=list)
    audience: str = "all"  # backward compat
    target_user_id: Optional[str] = None

    # Channels
    channels: list[str] = Field(default_factory=lambda: ["sms"])

    # ── Vichujio vya ziada (vyote ni hiari) ──────────────────────────────
    # Mkoa wa kwenda
    destination_region_ids: list[int] = Field(default_factory=list)
    # Tarehe za usajili
    registered_from: Optional[str] = Field(None, description="ISO date YYYY-MM-DD")
    registered_to: Optional[str] = Field(None, description="ISO date YYYY-MM-DD")
    # Hali ya kupata mwenzi
    has_match_filter: Optional[str] = Field(None, pattern="^(hajapata|amepata|hajajibu)$")
    # Hali ya malipo
    is_verified_filter: Optional[bool] = None
    # Sub-idara: sector (kwa afya) au kada maalum
    employment_sector_filter: Optional[str] = None   # wizara_afya | tamisemi
    cadre_codes_filter: list[str] = Field(default_factory=list)  # ["VEO","MEO"] etc.


def _parse_date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = date.fromisoformat(s)
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    except Exception:
        return None


def _extra_filters(body: AnnouncementCreate) -> dict:
    """Vichujio vyote vya ziada kwa MongoDB query."""
    f: dict = {}
    # Mkoa wa kwenda
    if body.destination_region_ids:
        f["desired_destinations.region_id"] = {"$in": body.destination_region_ids}
    # Tarehe za usajili
    created: dict = {}
    dt_from = _parse_date(body.registered_from)
    dt_to = _parse_date(body.registered_to)
    if dt_from:
        created["$gte"] = dt_from
    if dt_to:
        # Mwisho wa siku hiyo
        created["$lte"] = dt_to.replace(hour=23, minute=59, second=59)
    if created:
        f["created_at"] = created
    # Hali ya kupata mwenzi
    if body.has_match_filter:
        f["has_match"] = body.has_match_filter
    # Hali ya malipo
    if body.is_verified_filter is not None:
        f["is_verified"] = body.is_verified_filter
    # Sub-idara ya afya (wizara/tamisemi)
    if body.employment_sector_filter:
        f["employment_sector"] = body.employment_sector_filter
    # Kada maalum (elimu msingi/sekondari, umma VEO/MEO, kilimo, n.k.)
    if body.cadre_codes_filter:
        f["cadre_code"] = {"$in": body.cadre_codes_filter}
    return f


async def _resolve_recipients(db, body: AnnouncementCreate) -> list[str]:
    # Single user (Mtu Mmoja)
    if body.audience == "user" or (body.target_user_id and not (body.audiences or [body.audience] != ["user"])):
        try:
            oid = ObjectId(body.target_user_id or "")
        except Exception:
            raise HTTPException(400, "target_user_id sahihi inahitajika kwa audience=user")
        u = await db.users.find_one({"_id": oid}, {"_id": 1})
        if not u:
            raise HTTPException(404, "Target user not found")
        return [str(u["_id"])]

    # Multi-select: audiences (mpya) au audience (ya kale — backward compat)
    auds = [a for a in (body.audiences or []) if a and a != "user"]
    if not auds and body.audience and body.audience not in ("all", "user", ""):
        auds = [body.audience]

    if "all" in (body.audiences or []) or body.audience == "all" or not auds:
        cur = db.users.find({"status": "active", **_extra_filters(body)}, {"_id": 1})
        return [str(u["_id"]) async for u in cur]

    # Idara nyingi (dynamic) — mtu yeyote wa idara yoyote iliyochaguliwa anapokea
    cur = db.users.find({"category": {"$in": auds}, "status": "active", **_extra_filters(body)}, {"_id": 1})
    return [str(u["_id"]) async for u in cur]


def _announcement_text(title: str, message: str, link: str | None) -> str:
    text = f"{title}\n{message}"
    if link:
        text += f"\n{link}"
    return text


def _broadcast(recipients: list[str], title: str, message: str, link: str | None, channels: list[str]) -> int:
    """Tuma SMS bulk kwa walengwa wote. Rudisha idadi ya SMS zilizotumwa."""
    from ...services.sms import sms_enabled
    if "sms" not in (channels or []) or not recipients or not sms_enabled():
        return 0
    db = get_sync_db()
    text = _announcement_text(title, message, link)
    oids = []
    for uid in recipients:
        try:
            oids.append(ObjectId(uid))
        except Exception:
            continue
    phones = []
    for u in db.users.find({"_id": {"$in": oids}}, {"phone_primary": 1}):
        p = (u.get("phone_primary") or "").strip()
        if p:
            phones.append(p)
    if not phones:
        return 0
    sent = send_bulk_sms(phones, text[:480])
    if sent == 0:
        logger.warning("Tangazo '%s': SMS 0/%d zilitumwa — angalia salio la AT", title, len(phones))
    else:
        logger.info("Tangazo '%s' limetumwa kwa SMS: %d/%d", title, sent, len(phones))
    return sent


@router.post("/admin/announcements/preview", tags=["admin"])
async def preview_announcement(body: AnnouncementCreate, _=Depends(current_admin)):
    """Hesabu wangapi watakapata SMS bila kutuma — preview ya walengwa."""
    db = get_db()
    recipients = await _resolve_recipients(db, body)
    return {"count": len(recipients)}


@router.post("/admin/announcements", tags=["admin"])
async def send_announcement(body: AnnouncementCreate, admin=Depends(current_admin)):
    """Tuma SMS kwa walengwa wote wanaofaa."""
    db = get_db()
    from ...services.sms import sms_enabled
    sms_requested = "sms" in (body.channels or [])
    # Kama SMS imehitajika lakini AT haijawekwa — acha kabla ya kuhifadhi
    if sms_requested and not sms_enabled():
        raise HTTPException(503, "SMS haiwezekani — Africa's Talking API key haijawekwa kwenye mfumo. Tangazo halijahifadhiwa.")
    # Angalia salio la AT kabla ya kutuma SMS
    if sms_requested and sms_enabled():
        balance = get_at_balance()
        logger.info("AT balance check: %s", balance)
        if balance is not None and balance <= 0:
            raise HTTPException(402, f"Salio la Africa's Talking haitoshi (USD {balance:.2f}). Tia salio kwanza kabla ya kutuma SMS.")
    recipients = await _resolve_recipients(db, body)

    # Tuma SMS KABLA ya kuhifadhi — ikiwa AT inasema 0 zilizotumwa, acha mara moja.
    # Usihifadhi tangazo ambazo halikutumwa kwa sababu ya tatizo la AT.
    sms_sent = 0
    if sms_requested and sms_enabled() and recipients:
        sms_sent = await asyncio.to_thread(
            _broadcast, recipients, body.title.strip(), body.message.strip(), body.link, body.channels
        )
        if sms_sent == 0:
            raise HTTPException(
                502,
                "Africa's Talking haikutuma SMS yoyote (0 kati ya zilizopangwa). "
                "Angalia salio la akaunti ya AT au uhakikishe namba za simu ni sahihi. "
                "Tangazo halijahifadhiwa."
            )

    now = datetime.now(timezone.utc)
    aud_store = [a for a in (body.audiences or []) if a] or (
        [body.audience] if body.audience else ["all"])
    if "all" in aud_store:
        aud_store = ["all"]
    doc_audience = "user" if body.audience == "user" else (
        aud_store[0] if len(aud_store) == 1 else "all")
    doc = {
        "title": body.title.strip(),
        "message": body.message.strip(),
        "link": body.link,
        "audience": doc_audience,
        "audiences": aud_store,
        "target_user_id": body.target_user_id,
        "channels": notify.normalise_channels(body.channels),
        "destination_region_ids": body.destination_region_ids,
        "registered_from": body.registered_from,
        "registered_to": body.registered_to,
        "has_match_filter": body.has_match_filter,
        "is_verified_filter": body.is_verified_filter,
        "employment_sector_filter": body.employment_sector_filter,
        "cadre_codes_filter": body.cadre_codes_filter,
        "recipient_ids": recipients,
        "recipient_count": len(recipients),
        "created_by": str(admin["_id"]),
        "created_by_name": admin["full_name"],
        "created_at": now,
        "active": True,
        "dismissed_by": [],
    }
    res = await db.announcements.insert_one(doc)
    ann_id = str(res.inserted_id)
    for uid in recipients:
        publish(f"{TOPIC_ANNOUNCEMENT}/{uid}", {
            "event": "announcement.new", "announcement_id": ann_id,
            "title": doc["title"], "message": doc["message"],
            "audience": doc["audience"], "created_at": now.isoformat(), "user_id": uid,
        })
    return {
        "announcement_id": ann_id,
        "sent_to": len(recipients),
        "sms_sent": sms_sent,
        "audience": doc_audience,
        "audiences": aud_store,
        "channels": doc["channels"],
        "created_at": now.isoformat(),
    }


@router.get("/announcements/active")
async def active_announcements(user=Depends(current_user), limit: int = Query(20, le=100)):
    """Tangazo zinazolenga mimi, ambazo sija-dismiss (cancel)."""
    db = get_db(); uid = str(user["_id"])
    async def _load():
        cur = db.announcements.find(
            {"active": True, "recipient_ids": uid, "dismissed_by": {"$ne": uid}},
            {"title": 1, "message": 1, "audience": 1, "created_by_name": 1, "created_at": 1,
             "recipient_count": 1, "dismissed_by": 1},
        ).sort("created_at", -1).limit(limit)
        out = []
        async for a in cur:
            out.append({
                "announcement_id": str(a["_id"]),
                "title": a["title"],
                "message": a["message"],
                "audience": a["audience"],
                "created_by_name": a.get("created_by_name"),
                "created_at": a["created_at"],
                "recipient_count": a.get("recipient_count", 0),
                "dismissed": uid in (a.get("dismissed_by") or []),
            })
        return {"count": len(out), "announcements": out}
    return await cached(f"announcements:active:{uid}", _load, ttl=60)


@router.get("/announcements/unread-count")
async def announcement_unread_count(user=Depends(current_user)):
    """Tangazo ambazo bado hazija-dismissed — badge ya icon ya megaphone."""
    db = get_db(); uid = str(user["_id"])
    n = await db.announcements.count_documents(
        {"active": True, "recipient_ids": uid, "dismissed_by": {"$ne": uid}}
    )
    return {"unread": n}


@router.post("/announcements/{announcement_id}/dismiss")
async def dismiss_announcement(announcement_id: str, user=Depends(current_user)):
    """User akubali/kufuta tangazo — halionekani tena kwa ajili yake."""
    db = get_db(); uid = str(user["_id"])
    r = await db.announcements.update_one(
        {"_id": ObjectId(announcement_id), "recipient_ids": uid},
        {"$addToSet": {"dismissed_by": uid}},
    )
    if not r.matched_count:
        raise HTTPException(404, "Announcement not found")
    return {"ok": True}


@router.get("/admin/announcements", tags=["admin"])
async def admin_list_announcements(_=Depends(current_admin), limit: int = Query(50, le=200)):
    db = get_db()
    total = await db.announcements.count_documents({})
    cur = db.announcements.find().sort("created_at", -1).limit(limit)
    out = []
    async for a in cur:
        out.append({
            "announcement_id": str(a["_id"]),
            "title": a["title"], "message": a["message"], "audience": a["audience"],
            "audiences": a.get("audiences") or [a.get("audience", "all")],
            "target_user_id": a.get("target_user_id"),
            "recipient_count": a.get("recipient_count", 0),
            "dismissed_count": len(a.get("dismissed_by") or []),
            "created_by_name": a.get("created_by_name"),
            "created_at": a["created_at"], "active": a.get("active", True),
        })
    return {"total": total, "announcements": out}


@router.post("/admin/announcements/{announcement_id}/resend", tags=["admin"])
async def resend_announcement(announcement_id: str, admin=Depends(current_admin)):
    """Tuma tena tangazo lililotumwa — kwa walengwa WOTE wa sasa (recipients
    wanahesabiwa upya — watumiaji wapya wanaojiunga wanaingia pia)."""
    db = get_db()
    doc = await db.announcements.find_one({"_id": ObjectId(announcement_id)})
    if not doc:
        raise HTTPException(404, "Tangazo halipo")
    body = AnnouncementCreate(
        title=doc["title"], message=doc["message"],
        audience=doc.get("audience", "all"),
        audiences=doc.get("audiences") or [doc.get("audience", "all")],
        target_user_id=doc.get("target_user_id"),
        channels=doc.get("channels") or ["app", "sms"],
        destination_region_ids=doc.get("destination_region_ids") or [],
        registered_from=doc.get("registered_from"),
        registered_to=doc.get("registered_to"),
        has_match_filter=doc.get("has_match_filter"),
        is_verified_filter=doc.get("is_verified_filter"),
        employment_sector_filter=doc.get("employment_sector_filter"),
        cadre_codes_filter=doc.get("cadre_codes_filter") or [],
        link=doc.get("link"),
    )
    recipients = await _resolve_recipients(db, body)

    from ...services.sms import sms_enabled
    channels_norm = notify.normalise_channels(body.channels)
    sms_requested = "sms" in (body.channels or [])
    if sms_requested and not sms_enabled():
        raise HTTPException(503, "SMS haiwezekani — Africa's Talking API key haijawekwa kwenye mfumo.")
    # Tuma SMS KABLA ya kuhifadhi — kama AT inasema 0, acha mara moja
    sms_sent = 0
    if sms_requested and sms_enabled() and recipients:
        sms_sent = await asyncio.to_thread(
            _broadcast, recipients, body.title, body.message, body.link, body.channels
        )
        if sms_sent == 0:
            raise HTTPException(
                502,
                "Africa's Talking haikutuma SMS yoyote (0 kati ya zilizopangwa). "
                "Angalia salio la akaunti ya AT au uhakikishe namba za simu ni sahihi. "
                "Tangazo halijahifadhiwa."
            )

    now = datetime.now(timezone.utc)
    new_doc = {
        "title": body.title,
        "message": body.message,
        "audience": body.audience,
        "audiences": body.audiences or [body.audience],
        "channels": channels_norm,
        "destination_region_ids": body.destination_region_ids,
        "registered_from": body.registered_from,
        "registered_to": body.registered_to,
        "has_match_filter": body.has_match_filter,
        "is_verified_filter": body.is_verified_filter,
        "employment_sector_filter": body.employment_sector_filter,
        "cadre_codes_filter": body.cadre_codes_filter,
        "link": body.link,
        "target_user_id": body.target_user_id,
        "recipient_ids": recipients,
        "recipient_count": len(recipients),
        "created_by": str(admin["_id"]),
        "created_by_name": admin["full_name"],
        "created_at": now,
        "active": True,
        "dismissed_by": [],
        "resent_from": announcement_id,
    }
    res = await db.announcements.insert_one(new_doc)
    ann_id = str(res.inserted_id)
    base = {
        "event": "announcement.new",
        "announcement_id": ann_id,
        "title": new_doc["title"],
        "message": new_doc["message"],
        "audience": new_doc["audience"],
        "created_at": now.isoformat(),
    }
    for uid in recipients:
        publish(f"{TOPIC_ANNOUNCEMENT}/{uid}", {**base, "user_id": uid})
    return {
        "announcement_id": ann_id,
        "sent_to": len(recipients),
        "sms_sent": sms_sent,
        "audience": body.audience,
        "audiences": body.audiences or [body.audience],
        "channels": new_doc["channels"],
        "created_at": now.isoformat(),
    }


@router.delete("/admin/announcements", tags=["admin"])
async def delete_all_announcements(_=Depends(current_admin)):
    """Futa matangazo YOTE kwenye database."""
    db = get_db()
    r = await db.announcements.delete_many({})
    return {"ok": True, "deleted": r.deleted_count}


@router.delete("/admin/announcements/{announcement_id}", tags=["admin"])
async def delete_announcement(announcement_id: str, _=Depends(current_admin)):
    """Futa tangazo moja."""
    db = get_db()
    r = await db.announcements.delete_one({"_id": ObjectId(announcement_id)})
    if not r.deleted_count:
        raise HTTPException(404, "Tangazo halipo")
    return {"ok": True, "deleted": announcement_id}
