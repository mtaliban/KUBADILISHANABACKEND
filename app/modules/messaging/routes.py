import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from ...db import get_db
from ...security import current_user, current_admin, user_id_from_token
from ...events.publisher import publish
from ...events.topics import TOPIC_CALL_INITIATED, TOPIC_USER_PRESENCE
from ...services.sms import send_bulk_sms, get_at_balance, sms_enabled
from .ws_manager import manager

router = APIRouter(prefix="/messages", tags=["messages"])
ws_router = APIRouter()


def _safe_oid(value: str):
    """Parse a Mongo ObjectId from user input, else 400 (no unhandled 500)."""
    try:
        return ObjectId(value)
    except Exception:
        raise HTTPException(400, "Invalid ID")


def _try_oid(value: str):
    """Parse an ObjectId from DB-derived data; None if malformed (skip entry)."""
    try:
        return ObjectId(value)
    except Exception:
        return None


class CallLogRequest(BaseModel):
    to_user_id: str
    outcome: str = Field("initiated", pattern="^(initiated|answered|missed)$")
    contact_type: str = Field("call", pattern="^(call|sms|whatsapp)$")


class ContactSmsPreviewRequest(BaseModel):
    # Kipindi — shortcuts (custom dates hushinda shortcut)
    period: str = Field("all", pattern="^(all|today|yesterday|this_week|this_month)$")
    date_from: Optional[str] = None   # ISO date YYYY-MM-DD
    date_to: Optional[str] = None     # ISO date YYYY-MM-DD
    # Lengo — nani wa kujumuisha
    lengo: str = Field("both", pattern="^(both|senders|receivers)$")
    contact_type: Optional[str] = Field(None, pattern="^(call|sms|whatsapp)$")
    # Vichujio vya watumiaji
    category: Optional[str] = None           # health|education|kilimo|utawala|tcu|nactvet|veta
    employment_sector_filter: Optional[str] = None   # wizara_afya|tamisemi
    cadre_codes_filter: Optional[str] = None  # comma-separated cadre codes
    has_match_filter: Optional[str] = Field(None, pattern="^(hajapata|amepata|hajajibu)$")
    is_verified_filter: Optional[bool] = None


class ContactSmsSendRequest(ContactSmsPreviewRequest):
    message: str = Field(..., min_length=3, max_length=460)
    link: Optional[str] = Field(None, max_length=300)


@router.post("/call")
async def log_call(body: CallLogRequest, user=Depends(current_user)):
    db = get_db(); from_id = str(user["_id"]); now = datetime.now(timezone.utc)
    to_user = await db.users.find_one({"_id": _try_oid(body.to_user_id)}, {"full_name": 1, "phone_primary": 1})
    to_name = to_user["full_name"] if to_user else "Mtumiaji"
    doc = {
        "from_user_id": from_id, "to_user_id": body.to_user_id,
        "from_name": user.get("full_name", "Mtumiaji"),
        "to_name": to_name,
        "initiated_at": now, "status": body.outcome,
        "contact_type": body.contact_type,  # call | sms | whatsapp
    }
    res = await db.call_logs.insert_one(doc)
    payload = {
        "event": "contact.activity", "call_id": str(res.inserted_id),
        "from_user_id": from_id, "from_full_name": user["full_name"],
        "to_user_id": body.to_user_id, "to_full_name": to_name,
        "contact_type": body.contact_type,
        "initiated_at": now.isoformat(),
    }
    publish(f"{TOPIC_CALL_INITIATED}/{body.to_user_id}", payload)
    # Broadcast to all admins (real-time admin panel update)
    admin_ids = [str(a["_id"]) async for a in db.users.find({"is_admin": True}, {"_id": 1})]
    for aid in admin_ids:
        try:
            await manager.send_to_user(aid, {"event": "notification", "type": "contact.activity", **payload})
        except Exception:
            pass
    return {"call_id": str(res.inserted_id), "initiated_at": now.isoformat()}


@router.get("/calls")
async def my_call_history(user=Depends(current_user), limit: int = Query(50, le=200)):
    db = get_db(); uid = str(user["_id"])
    cur = db.call_logs.find({"$or": [{"from_user_id": uid}, {"to_user_id": uid}]}).sort("initiated_at", -1).limit(limit)
    calls = []
    async for c in cur:
        other_id = c["to_user_id"] if c["from_user_id"] == uid else c["from_user_id"]
        other = await db.users.find_one({"_id": _try_oid(other_id)}, {"full_name": 1, "phone_primary": 1})
        calls.append({"call_id": str(c["_id"]), "direction": "out" if c["from_user_id"] == uid else "in",
                      "with_user_id": other_id,
                      "with_full_name": other["full_name"] if other else "Mtumiaji",
                      "with_phone": other["phone_primary"] if other else None,
                      "contact_type": c.get("contact_type", "call"),
                      "status": c.get("status"), "initiated_at": c.get("initiated_at")})
    return calls


@router.get("/admin/contacts")
async def admin_contact_activity(_=Depends(current_admin), limit: int = Query(100, le=500)):
    """Admin: onyesha mawasiliano yote (call/sms/whatsapp) kati ya watumiaji.
    Real-time — inajirefresh kupitia SSE/WS event (contact.activity).
    Kila row inaonyesha: nani aliwasiliana na nani, aina ya mawasiliano, na wakati."""
    db = get_db()
    _FIELDS = {
        "full_name": 1, "phone_primary": 1, "category": 1,
        "cadre_code": 1, "cadre_display": 1,
        "current_station": 1, "desired_destinations": 1,
        "salary_grade": 1, "education_level": 1,
        "has_match": 1, "is_verified": 1,
    }
    cur = db.call_logs.find({}).sort("initiated_at", -1).limit(limit)
    results = []

    def _user_info(u: dict | None, prefix: str) -> dict:
        if not u:
            return {f"{prefix}full_name": "Mtumiaji"}
        st = u.get("current_station") or {}
        dests = u.get("desired_destinations") or []
        dest_names = [d.get("region_name") for d in dests if d.get("region_name")]
        return {
            f"{prefix}full_name": u.get("full_name", "Mtumiaji"),
            f"{prefix}phone": u.get("phone_primary"),
            f"{prefix}category": u.get("category"),
            f"{prefix}cadre": u.get("cadre_display") or u.get("cadre_code"),
            f"{prefix}region": st.get("region_name"),
            f"{prefix}district": st.get("district_name"),
            f"{prefix}facility": st.get("facility_name"),
            f"{prefix}destinations": dest_names,
            f"{prefix}salary_grade": u.get("salary_grade"),
            f"{prefix}education_level": u.get("education_level"),
            f"{prefix}has_match": u.get("has_match", "hajapata"),
            f"{prefix}is_verified": u.get("is_verified", False),
        }

    async for c in cur:
        from_user = await db.users.find_one({"_id": _try_oid(c["from_user_id"])}, _FIELDS)
        if not from_user:
            from_user = await db.trash.find_one({"_id": _try_oid(c["from_user_id"])}, _FIELDS)
        to_user = await db.users.find_one({"_id": _try_oid(c["to_user_id"])}, _FIELDS)
        if not to_user:
            to_user = await db.trash.find_one({"_id": _try_oid(c["to_user_id"])}, _FIELDS)
        from_info = _user_info(from_user, "from_")
        to_info = _user_info(to_user, "to_")
        # fallback to stored snapshot name if user purged completely
        if not from_user and c.get("from_name"):
            from_info["from_full_name"] = c["from_name"]
        if not to_user and c.get("to_name"):
            to_info["to_full_name"] = c["to_name"]
        results.append({
            "call_id": str(c["_id"]),
            "contact_type": c.get("contact_type", "call"),
            "from_user_id": c["from_user_id"],
            **from_info,
            "to_user_id": c["to_user_id"],
            **to_info,
            "status": c.get("status", "initiated"),
            "initiated_at": c.get("initiated_at"),
        })
    return {"count": len(results), "contacts": results}


def _period_filter(period: str, date_from: Optional[str] = None, date_to: Optional[str] = None) -> dict:
    """Rejesha filter ya MongoDB kwa `initiated_at`. Custom dates hushinda shortcut."""
    from datetime import date as _date
    now = datetime.now(timezone.utc)
    if date_from or date_to:
        created: dict = {}
        if date_from:
            try:
                d = _date.fromisoformat(date_from)
                created["$gte"] = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            except Exception:
                pass
        if date_to:
            try:
                d = _date.fromisoformat(date_to)
                created["$lte"] = datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=timezone.utc)
            except Exception:
                pass
        return {"initiated_at": created} if created else {}
    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return {"initiated_at": {"$gte": start}}
    elif period == "yesterday":
        end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        start = end - timedelta(days=1)
        return {"initiated_at": {"$gte": start, "$lt": end}}
    elif period == "this_week":
        start = now - timedelta(days=7)
        return {"initiated_at": {"$gte": start}}
    elif period == "this_month":
        start = now - timedelta(days=30)
        return {"initiated_at": {"$gte": start}}
    return {}  # all — hakuna filter


async def _contacts_phones(db, body: ContactSmsPreviewRequest) -> tuple[list[str], int]:
    """Pata namba za simu za watumiaji waliofanya mawasiliano kwa vichujio.
    Rejesha (phones, unique_user_count)."""
    query: dict = _period_filter(body.period, body.date_from, body.date_to)
    if body.contact_type:
        query["contact_type"] = body.contact_type
    # Pata user IDs kulingana na lengo (watumaji/wapokeaji/wote)
    unique_user_ids: set[str] = set()
    if body.lengo != "receivers":
        async for c in db.call_logs.find(query, {"from_user_id": 1}):
            uid = c.get("from_user_id")
            if uid:
                unique_user_ids.add(uid)
    if body.lengo != "senders":
        async for c in db.call_logs.find(query, {"to_user_id": 1}):
            uid = c.get("to_user_id")
            if uid:
                unique_user_ids.add(uid)
    if not unique_user_ids:
        return [], 0
    oids = [oid for uid in unique_user_ids if (oid := _try_oid(uid)) is not None]
    # Angalia namba za simu + apply user-level filters
    user_filter: dict = {"_id": {"$in": oids}}
    if body.category:
        user_filter["category"] = body.category
    if body.employment_sector_filter:
        user_filter["employment_sector"] = body.employment_sector_filter
    if body.cadre_codes_filter:
        codes = [c.upper().strip() for c in body.cadre_codes_filter.split(',') if c.strip()]
        if codes:
            user_filter["cadre_code"] = {"$in": codes}
    if body.has_match_filter:
        if body.has_match_filter == "amepata":
            user_filter["has_match"] = "amepata"
        else:
            user_filter["$or"] = [
                {"has_match": "hajapata"},
                {"has_match": "hajajibu"},
                {"has_match": {"$exists": False}},
                {"has_match": None},
            ]
    if body.is_verified_filter is not None:
        user_filter["is_verified"] = body.is_verified_filter
    phones: list[str] = []
    filtered_count = 0
    async for u in db.users.find(user_filter, {"phone_primary": 1}):
        filtered_count += 1
        p = (u.get("phone_primary") or "").strip()
        if p:
            phones.append(p)
    return phones, filtered_count


@router.post("/admin/contacts-sms/preview")
async def contacts_sms_preview(body: ContactSmsPreviewRequest, _=Depends(current_admin)):
    """Preview: angalia wangapi watakapata SMS bila kutuma."""
    db = get_db()
    phones, user_count = await _contacts_phones(db, body)
    return {"count": user_count, "phone_count": len(phones)}


@router.post("/admin/contacts-sms/send")
async def contacts_sms_send(body: ContactSmsSendRequest, _=Depends(current_admin)):
    """Tuma SMS kwa watumiaji waliofanya mawasiliano katika kipindi kilichochaguliwa."""
    db = get_db()
    # Angalia salio la AT kabla ya kutuma
    if sms_enabled():
        balance = get_at_balance()
        if balance is not None and balance <= 0:
            raise HTTPException(402, f"Salio la Africa's Talking haitoshi (USD {balance:.2f}). Tia salio kwanza kabla ya kutuma SMS.")
    phones, user_count = await _contacts_phones(db, body)
    if not phones:
        return {"sent": 0, "recipients": user_count}
    text = f"{body.message}\n{body.link}" if body.link else body.message

    def _do_send():
        return send_bulk_sms(phones, text[:480])

    sent = await asyncio.to_thread(_do_send)
    return {"sent": sent, "recipients": user_count}


@router.get("/presence")
async def presence(user=Depends(current_user)):
    """Who is currently online? (WebSocket-connected right now)"""
    return {"online_user_ids": manager.online_users(), "count": len(manager.online_users())}


@router.get("/presence/{user_id}")
async def check_presence(user_id: str, user=Depends(current_user)):
    """Is a specific user online? Returns online + last_seen_at."""
    db = get_db()
    u = await db.users.find_one({"_id": _safe_oid(user_id)}, {"last_seen_at": 1})
    return {"user_id": user_id, "online": manager.is_online(user_id),
            "last_seen_at": (u or {}).get("last_seen_at")}


@ws_router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket, token: str = Query(...)):
    """
    Client message types:
      - {type: 'ping'} → server replies {type: 'pong'}
      - {type: 'typing', to: userId, on: true|false} → server relays to recipient
      - {type: 'presence_ping'}   → server updates last_seen_at
    Server may push at any time:
      - {event: 'message.sent', ...}     (chat)
      - {event: 'match.found', ...}      (live matches, Uber-style)
      - {event: 'typing', from: id, on: true|false}
      - {event: 'presence', user_id, online: true|false}
      - {event: 'call.initiated', ...}
    """
    uid = user_id_from_token(token)
    if not uid:
        await ws.close(code=4401); return
    await manager.connect(uid, ws)

    # Announce online + update DB last_seen
    now = datetime.now(timezone.utc)
    await get_db().users.update_one({"_id": _safe_oid(uid)}, {"$set": {"last_seen_at": now, "is_online": True}})
    publish(TOPIC_USER_PRESENCE, {
        "event": "user.presence", "user_id": uid, "is_online": True,
        "occurred_at": now.isoformat(),
    })
    # Fanout presence to every other connected user so online status is genuinely live
    await manager.broadcast({"event": "presence", "user_id": uid, "online": True})

    try:
        while True:
            data = await ws.receive_json()
            t = data.get("type")

            if t == "ping":
                await ws.send_json({"type": "pong"})

            elif t == "typing":
                to_id = data.get("to")
                on = bool(data.get("on"))
                if to_id:
                    await manager.send_to_user(to_id, {
                        "event": "typing", "from_user_id": uid, "on": on,
                    })

            elif t == "presence_ping":
                await get_db().users.update_one(
                    {"_id": _safe_oid(uid)},
                    {"$set": {"last_seen_at": datetime.now(timezone.utc)}},
                )
    except WebSocketDisconnect:
        manager.disconnect(uid, ws)
        # Only mark offline if no other connection (e.g. another tab) remains
        still_online = manager.is_online(uid)
        if not still_online:
            await get_db().users.update_one(
                {"_id": _safe_oid(uid)},
                {"$set": {"last_seen_at": datetime.now(timezone.utc), "is_online": False}},
            )
            publish(TOPIC_USER_PRESENCE, {
                "event": "user.presence", "user_id": uid, "is_online": False,
                "occurred_at": datetime.now(timezone.utc).isoformat(),
            })
            # Fanout offline to every connected user too
            await manager.broadcast({"event": "presence", "user_id": uid, "online": False})
