"""Admin announcements (matangazo).

- Admin sends a broadcast → stored + MQTT event `kv/announcement/{recipient}` for
  every recipient so the subscriber turns it into a notification for each user.
- Any user can list active announcements aimed at them and dismiss (cancel) them.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...db import get_db, get_sync_db
from ...cache import cached
from ...security import current_user, current_admin
from ...events.publisher import publish
from ...events.topics import TOPIC_ANNOUNCEMENT
from ...services import notify

router = APIRouter(tags=["announcements"])
logger = logging.getLogger(__name__)


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=120)
    message: str = Field(..., min_length=3, max_length=2000)
    audience: str = "all"  # 'all' | 'user' | code ya idara (k.m. health, education, au mpya)
    audiences: list[str] = Field(default_factory=list)  # multi-select: ['all'] au ['health', 'education'] au ['user']
    target_user_id: Optional[str] = None
    # SMS delivery — kwa namba za simu (NextSMS/WhatsApp)
    send_sms: bool = False
    sms_message: Optional[str] = Field(None, max_length=460)  # SMS text (hiari — default ni message)
    link: Optional[str] = Field(None, max_length=200)  # Kiungo (link) cha kuongeza kwenye SMS

    # Njia za kutuma. app = notification ya ndani, sms = SMS ya AT.
    # WhatsApp haitumiki kwa sasa — haipo kwenye default.
    channels: list[str] = Field(default_factory=lambda: ["app", "sms"])
    # Vichujio vya ziada (hiari)
    destination_region_ids: list[int] = Field(default_factory=list)  # wanaokwenda mikoa hii
    registered_after_days: Optional[int] = Field(None, ge=1, le=3650)  # zaidi ya siku hizi
    registered_before_days: Optional[int] = Field(None, ge=1, le=3650)  # ndani ya siku hizi
    link: Optional[str] = Field(None, max_length=300)


def _extra_filters(body: AnnouncementCreate) -> dict:
    """Vichujio vya ziada: mkoa wa kwenda na muda tangu kujisajili."""
    f: dict = {}
    if body.destination_region_ids:
        f["desired_destinations.region_id"] = {"$in": body.destination_region_ids}
    created: dict = {}
    now = datetime.now(timezone.utc)
    if body.registered_after_days:
        created["$lte"] = now - timedelta(days=body.registered_after_days)
    if body.registered_before_days:
        created["$gte"] = now - timedelta(days=body.registered_before_days)
    if created:
        f["created_at"] = created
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


def _broadcast(recipients: list[str], title: str, message: str, link: str | None, channels: list[str]) -> None:
    """Tuma SMS kwa walengwa (background — ombi halisubiri)."""
    chans = [c for c in (channels or []) if c == "sms"]
    if not chans or not recipients:
        return
    db = get_sync_db()
    text = _announcement_text(title, message, link)
    sent: dict[str, int] = {}
    for uid in recipients:
        try:
            u = db.users.find_one({"_id": ObjectId(uid)}, {"phone_primary": 1, "phone_whatsapp": 1, "full_name": 1})
            if not u:
                continue
            used = notify.dispatch(u, text, chans, sms_limit=480)
            if used:
                sent[used] = sent.get(used, 0) + 1
        except Exception:
            continue
    logger.info("Tangazo '%s' limetumwa: %s", title, sent)


@router.post("/admin/announcements", tags=["admin"])
async def send_announcement(body: AnnouncementCreate, background: BackgroundTasks, admin=Depends(current_admin)):
    """Admin sends a tangazo to all users / a category / a single user."""
    db = get_db()
    recipients = await _resolve_recipients(db, body)
    now = datetime.now(timezone.utc)
    aud_store = [a for a in (body.audiences or []) if a] or (
        [body.audience] if body.audience else ["all"])
    if "all" in aud_store:
        aud_store = ["all"]
    doc_audience = body.audience if body.audience == "user" else (
        aud_store[0] if len(aud_store) == 1 else "all")
    doc = {
        "title": body.title.strip(),
        "message": body.message.strip(),
        "audience": doc_audience,
        "audiences": aud_store,
        "target_user_id": body.target_user_id,
        "channels": notify.normalise_channels(body.channels),
        "destination_region_ids": body.destination_region_ids,
        "registered_after_days": body.registered_after_days,
        "registered_before_days": body.registered_before_days,
        "link": body.link,
        "recipient_ids": recipients,
        "recipient_count": len(recipients),
        "created_by": str(admin["_id"]),
        "created_by_name": admin["full_name"],
        "created_at": now,
        "active": True,
        "dismissed_by": [],
    }
    # Ongeza SMS fields kwenye document
    if body.send_sms:
        doc["send_sms"] = True
        doc["sms_message"] = (body.sms_message or body.message)[:460]
        doc["link"] = body.link or None
    res = await db.announcements.insert_one(doc)
    ann_id = str(res.inserted_id)
    # Event-driven: one MQTT event per recipient → subscriber notifies each user
    base = {
        "event": "announcement.new",
        "announcement_id": ann_id,
        "title": doc["title"],
        "message": doc["message"],
        "audience": doc["audience"],
        "created_at": now.isoformat(),
    }
    for uid in recipients:
        publish(f"{TOPIC_ANNOUNCEMENT}/{uid}", {**base, "user_id": uid})
    # SMS zinatumwa nyuma (background) — ombi halisubiri.
    sms_sent = 0
    background.add_task(_broadcast, recipients, doc["title"], doc["message"], doc["link"], doc["channels"])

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
async def resend_announcement(announcement_id: str, background: BackgroundTasks, admin=Depends(current_admin)):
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
        registered_after_days=doc.get("registered_after_days"),
        registered_before_days=doc.get("registered_before_days"),
        link=doc.get("link"),
    )
    recipients = await _resolve_recipients(db, body)
    now = datetime.now(timezone.utc)
    new_doc = {
        "title": body.title,
        "message": body.message,
        "audience": body.audience,
        "audiences": body.audiences or [body.audience],
        "channels": notify.normalise_channels(body.channels),
        "destination_region_ids": body.destination_region_ids,
        "registered_after_days": body.registered_after_days,
        "registered_before_days": body.registered_before_days,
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
    background.add_task(_broadcast, recipients, new_doc["title"], new_doc["message"], new_doc["link"], new_doc["channels"])
    return {
        "announcement_id": ann_id,
        "sent_to": len(recipients),
        "audience": body.audience,
        "audiences": body.audiences or [body.audience],
        "channels": new_doc["channels"],
        "created_at": now.isoformat(),
    }


@router.delete("/admin/announcements/{announcement_id}", tags=["admin"])
async def delete_announcement(announcement_id: str, _=Depends(current_admin)):
    """Futa tangazo (CRUD) — halionekani tena kwenye orodha ya admin wala
    kwa watumiaji (dismissed pia)."""
    db = get_db()
    r = await db.announcements.delete_one({"_id": ObjectId(announcement_id)})
    if not r.deleted_count:
        raise HTTPException(404, "Tangazo halipo")
    return {"ok": True, "deleted": announcement_id}
