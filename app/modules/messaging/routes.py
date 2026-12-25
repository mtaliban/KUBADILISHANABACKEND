from datetime import datetime, timezone
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from ...db import get_db
from ...security import current_user, current_admin, user_id_from_token
from ...events.publisher import publish
from ...events.topics import TOPIC_CALL_INITIATED, TOPIC_USER_PRESENCE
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


@router.post("/call")
async def log_call(body: CallLogRequest, user=Depends(current_user)):
    db = get_db(); from_id = str(user["_id"]); now = datetime.now(timezone.utc)
    doc = {
        "from_user_id": from_id, "to_user_id": body.to_user_id,
        "initiated_at": now, "status": body.outcome,
        "contact_type": body.contact_type,  # call | sms | whatsapp
    }
    res = await db.call_logs.insert_one(doc)
    # Fetch recipient name for real-time broadcast
    to_user = await db.users.find_one({"_id": _try_oid(body.to_user_id)}, {"full_name": 1})
    to_name = to_user["full_name"] if to_user else "Mtumiaji"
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
        to_user = await db.users.find_one({"_id": _try_oid(c["to_user_id"])}, _FIELDS)
        results.append({
            "call_id": str(c["_id"]),
            "contact_type": c.get("contact_type", "call"),
            "from_user_id": c["from_user_id"],
            **_user_info(from_user, "from_"),
            "to_user_id": c["to_user_id"],
            **_user_info(to_user, "to_"),
            "status": c.get("status", "initiated"),
            "initiated_at": c.get("initiated_at"),
        })
    return {"count": len(results), "contacts": results}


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
