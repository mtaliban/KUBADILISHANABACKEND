"""Payments module — manual donation verification flow.

Flow:
1. Donor sees the admin's mobile-money number (`GET /payments/info`).
2. Donor pays that number from any network (M-Pesa, Tigo Pesa, Airtel Money,
   Halopesa, …) and receives an SMS confirmation.
3. Donor pastes the SMS text on the donate page and submits (`POST /payments/donate`).
4. Admin reviews the submission on the admin panel, confirms the money on their
   own phone, then approves or rejects (`POST /payments/admin/{id}/approve|reject`).
5. Donor's status flips from `verifying` → `approved` | `rejected`.

Each step publishes an MQTT event for the audit stream and live toasts.
"""
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query

from ...config import settings
from ...db import get_db
from ...events.publisher import publish
from ...events.topics import (
    TOPIC_PAYMENT_SUBMITTED, TOPIC_PAYMENT_APPROVED, TOPIC_PAYMENT_REJECTED,
    TOPIC_PAYMENT_REPLY, TOPIC_USER_PROFILE_UPDATED,
)
from ...security import current_user, current_admin, normalize_phone
from .schemas import DonateRequest, DonateResponse, AdminReviewRequest, PaymentMessageRequest, PaymentReplyRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/payments", tags=["payments"])


def _new_order_id() -> str:
    """Reference kama ya M-PESA: herufi kubwa 10 (k.m. C2H8MZ3JX1) —
    inaonekana kisomi kwa mchangiaji na admin (sio prefix ya mfumo)."""
    return secrets.token_hex(5).upper()


def _donation_out(doc: dict) -> dict:
    now = datetime.now(timezone.utc)
    exp = doc.get("expires_at")
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    expired = (doc["status"] == "verifying" and exp is not None and exp < now)
    return {
        "order_id": doc["_id"],
        "user_id": doc.get("user_id"),
        "user_name": doc.get("user_name"),
        "amount": doc["amount"],
        "currency": doc.get("currency", "TZS"),
        "phone": doc.get("phone"),
        "sms_text": doc.get("sms_text"),
        "purpose": doc.get("purpose", "donation"),
        "status": doc["status"],
        "expired": expired,
        "note": doc.get("note"),
        "created_at": doc["created_at"],
        "expires_at": doc.get("expires_at"),
        "approved_at": doc.get("approved_at"),
        "rejected_at": doc.get("rejected_at"),
        "messages": doc.get("messages", []),
    }


@router.get("/info")
async def donation_info(_=Depends(current_user)):
    """Admin's mobile-money number that donors pay into (any network)."""
    # Static config — tunacache kwa muda mrefu (cache inabaki mpaka restart)
    from ...cache import cached
    async def _load():
        return {"phone": settings.donation_phone, "currency": settings.payment_currency}
    return await cached("payments:info", _load, ttl=3600)


@router.post("/donate", response_model=DonateResponse)
async def submit_donation(body: DonateRequest, user=Depends(current_user)):
    db = get_db()
    order_id = _new_order_id()
    now = datetime.now(timezone.utc)
    try:
        buyer_phone = normalize_phone(body.phone) if body.phone else user["phone_primary"]
    except ValueError as e:
        raise HTTPException(422, f"phone: {e}")

    # Uthibitisho wa malipo una muda: dakika 15 baada ya kuwasilisha,
    # vinginevyo order inaoneshwa kama "imeisha" kwa mchangiaji (na admin)
    # na anaweza kuwasilisha upya. (Expiry ni mwongozo wa UI — malipo
    # yaliyofanyika kwenye simu yanaweza kuthibitishwa na admin bado.)
    expires_at = now + timedelta(minutes=15)
    doc = {
        "_id": order_id,
        "user_id": str(user["_id"]),
        "user_name": user["full_name"],
        "amount": body.amount,
        "currency": settings.payment_currency,
        "phone": buyer_phone,
        "sms_text": body.sms_text.strip(),
        "purpose": body.purpose,
        "status": "verifying",
        "note": None,
        "created_at": now,
        "expires_at": expires_at,
        "approved_at": None,
        "rejected_at": None,
    }
    await db.payments.insert_one(doc)

    publish(f"{TOPIC_PAYMENT_SUBMITTED}/{user['_id']}", {
        "event": "payment.submitted", "order_id": order_id,
        "amount": body.amount, "currency": settings.payment_currency,
        "status": "verifying", "occurred_at": now.isoformat(),
    })
    # MQTT subscriber ndio hutuma notification kwa admin (si direct WS — duplicate)
    logger.info(f"Donation {order_id} submitted by {doc['user_id']} — awaiting verification")
    return DonateResponse(
        order_id=order_id, status="verifying", amount=body.amount,
        message="Tumepokea uthibitisho wako. Admin anathibitisha malipo — status itabadilika hivi karibuni.",
    )


@router.get("/status/{order_id}")
async def get_status(order_id: str, user=Depends(current_user)):
    order = await get_db().payments.find_one({"_id": order_id, "user_id": str(user["_id"])})
    if not order:
        raise HTTPException(404, "Order not found")
    return {"order_id": order_id, "status": order["status"], "amount": order["amount"],
            "note": order.get("note"), "created_at": order["created_at"],
            "approved_at": order.get("approved_at"), "rejected_at": order.get("rejected_at")}


@router.get("/my-history")
async def my_history(user=Depends(current_user), limit: int = Query(50, le=200)):
    cur = get_db().payments.find({"user_id": str(user["_id"])}).sort("created_at", -1).limit(limit)
    return [_donation_out(p) async for p in cur]


@router.get("/admin/all")
async def admin_list_payments(_=Depends(current_admin),
                              status: Optional[str] = Query(None),
                              limit: int = Query(200, le=1000)):
    q = {"status": status} if status else {}
    cur = get_db().payments.find(q).sort("created_at", -1).limit(limit)
    payments = [_donation_out(p) async for p in cur]
    total_approved = await get_db().payments.aggregate([
        {"$match": {"status": "approved"}}, {"$group": {"_id": None, "s": {"$sum": "$amount"}}}
    ]).to_list(1)
    # Counts KAMILI za kila status (sio za list iliyochujwa) — dropdown ya
    # admin inahesabu sahihi kila mara (verifying/approved/rejected) bila
    # kujali kichujio cha sasa. Real-time: inajirefresh kupitia WS event.
    counts = {}
    async for r in get_db().payments.aggregate([
        {"$group": {"_id": "$status", "n": {"$sum": 1}}}
    ]):
        counts[r["_id"]] = r["n"]
    return {"total_approved_tzs": (total_approved[0]["s"] if total_approved else 0),
            "count": len(payments), "payments": payments,
            "counts": {"verifying": counts.get("verifying", 0),
                        "approved": counts.get("approved", 0),
                        "rejected": counts.get("rejected", 0),
                        "all": sum(counts.values())}}


async def _review(order_id: str, new_status: Literal["approved", "rejected"],
                  note: str | None, _=Depends(current_admin)) -> dict:
    db = get_db()
    now = datetime.now(timezone.utc)
    r = await db.payments.update_one(
        {"_id": order_id, "status": "verifying"},
        {"$set": {**{"status": new_status, "note": note},
                   **({f"{new_status}_at": now} if new_status in ("approved", "rejected") else {})}},
    )
    if not r.matched_count:
        raise HTTPException(400, "Donation haiko kwenye status 'verifying' au haipo")
    order = await db.payments.find_one({"_id": order_id})
    # Kuthibitisha malipo = kumthibitisha mtumiaji: weka is_verified=True
    # ili aweze kuona namba za simu za wale waliowasiliana nao.
    if new_status == "approved" and order.get("user_id"):
        r = await db.users.update_one(
            {"_id": ObjectId(order["user_id"])},
            {"$set": {"is_verified": True, "updated_at": now}},
        )
        if r.matched_count == 0:
            logger.warning(f"is_verified update matched 0 users for user_id={order['user_id']}")
        else:
            # Trigger real-time board refresh kwa wote — mtu amelipa = aonekane kwenye boards
            publish(TOPIC_USER_PROFILE_UPDATED, {
                "event": "user.changed",
                "user_id": order["user_id"],
                "changed_fields": ["is_verified"],
                "occurred_at": now.isoformat(),
            })
    topic = TOPIC_PAYMENT_APPROVED if new_status == "approved" else TOPIC_PAYMENT_REJECTED
    publish(f"{topic}/{order['user_id']}", {
        "event": f"payment.{new_status}", "order_id": order_id,
        "amount": order["amount"], "currency": order["currency"], "status": new_status, "occurred_at": now.isoformat(),
    })
    # DIRECT WS push kwa mtumiaji — session inasasishwa papo hapo
    # (MQTT subscriber tayari huteremsha notification — usitume duplicate)
    from ..messaging.ws_manager import manager
    uid = str(order["user_id"])
    if new_status == "approved":
        try:
            await manager.send_to_user(uid, {
                "event": "user.verified",
                "user_id": uid,
                "message": "Malipo yako yamethibitishwa!",
                "occurred_at": now.isoformat(),
            })
        except Exception as e:
            logger.exception(f"WS push verified failed: {e}")
    logger.info(f"Donation {order_id} → {new_status} (TZS {order['amount']})")
    return {"ok": True, "order_id": order_id, "status": new_status}


@router.post("/admin/{order_id}/approve")
async def approve_donation(order_id: str, body: AdminReviewRequest | None = None,
                          admin=Depends(current_admin)):
    return await _review(order_id, "approved", body.note if body else None, admin)


@router.post("/admin/{order_id}/reject")
async def reject_donation(order_id: str, body: AdminReviewRequest | None = None,
                          admin=Depends(current_admin)):
    return await _review(order_id, "rejected", body.note if body else None, admin)


# ── Payment messages (customer ↔ admin chat — kama feedback) ──
# Customer anaweza kuuliza kwa nini malipo yake yamekataliwa, na admin
# anajibu. Messages zimehifadhiwa kwenye payment document (replies array).

@router.post("/{order_id}/message")
async def customer_message(order_id: str, body: PaymentMessageRequest,
                           user=Depends(current_user)):
    """Customer anatuma ujumbe kuhusu malipo yake (k.m. kuuliza kwa nini
    yamekataliwa). Inapokelewa na admin kupitia SSE/WS."""
    db = get_db()
    uid = str(user["_id"])
    order = await db.payments.find_one({"_id": order_id, "user_id": uid})
    if not order:
        raise HTTPException(404, "Malipo hayajapatikana")
    now = datetime.now(timezone.utc)
    msg = {
        "sender": "customer",
        "sender_name": user["full_name"],
        "message": body.message.strip(),
        "created_at": now.isoformat(),
    }
    await db.payments.update_one(
        {"_id": order_id},
        {"$push": {"messages": msg}},
    )
    # Notify admin — malipo yana ujumbe mpya (WS + FCM + DB)
    from ..messaging.ws_manager import manager as ws_manager
    from ...services.fcm import send_push_to_user as fcm_push
    admin_ids = [str(a["_id"]) async for a in db.users.find({"is_admin": True}, {"_id": 1})]
    notif_title = f"Ujumbe kuhusu malipo"
    notif_body = body.message.strip()[:120]
    notif_data = {"order_id": order_id, "type": "payment.message"}
    for aid in admin_ids:
        notif_doc = {
            "user_id": aid, "type": "payment.message",
            "title": notif_title, "body": notif_body,
            "data": notif_data, "read": False, "created_at": now,
        }
        ins = await db.notifications.insert_one(notif_doc)
        await ws_manager.send_to_user(aid, {
            "event": "notification",
            "notification_id": str(ins.inserted_id),
            "type": "payment.message",
            "title": notif_title,
            "body": notif_body,
            "data": notif_data,
            "occurred_at": now.isoformat(),
        })
        try:
            await fcm_push(aid, notif_title, notif_body, notif_data, ntype="payment.message")
        except Exception:
            pass
    return {"ok": True}


@router.post("/admin/{order_id}/reply")
async def admin_reply(order_id: str, body: PaymentReplyRequest,
                      admin=Depends(current_admin)):
    """Admin anajibu mchango kuhusu malipo yake. Jibu linaonekana kwenye
    donate page ya mtumiaji PAPO HAPO (WS notification)."""
    db = get_db()
    order = await db.payments.find_one({"_id": order_id})
    if not order:
        raise HTTPException(404, "Malipo hayajapatikana")
    now = datetime.now(timezone.utc)
    msg = {
        "sender": "admin",
        "sender_name": admin.get("full_name", "Admin"),
        "message": body.reply.strip(),
        "created_at": now.isoformat(),
    }
    await db.payments.update_one(
        {"_id": order_id},
        {"$push": {"messages": msg}},
    )
    # Notify customer — admin amejibu (WS + FCM + DB)
    uid = str(order["user_id"])
    from ..messaging.ws_manager import manager as ws_manager
    from ...services.fcm import send_push_to_user as fcm_push
    notif_title = "Admin amejibu kuhusu malipo yako"
    notif_body = body.reply.strip()[:120]
    notif_data = {"order_id": order_id, "type": "payment.reply"}
    notif_doc = {
        "user_id": uid, "type": "payment.reply",
        "title": notif_title, "body": notif_body,
        "data": notif_data, "read": False, "created_at": now,
    }
    ins = await db.notifications.insert_one(notif_doc)
    await ws_manager.send_to_user(uid, {
        "event": "notification",
        "notification_id": str(ins.inserted_id),
        "type": "payment.reply",
        "title": notif_title,
        "body": notif_body,
        "data": notif_data,
        "occurred_at": now.isoformat(),
    })
    try:
        await fcm_push(uid, notif_title, notif_body, notif_data, ntype="payment.reply")
    except Exception:
        pass
    publish(f"{TOPIC_PAYMENT_REPLY}/{uid}", {
        "event": "payment.reply", "order_id": order_id,
        "occurred_at": now.isoformat(),
    })
    return {"ok": True}


@router.get("/{order_id}/messages")
async def get_messages(order_id: str, user=Depends(current_user)):
    """Pata messages za malipo haya (customer au admin).
    Customer anaona tu yake; admin anaona zote."""
    db = get_db()
    uid = str(user["_id"])
    order = await db.payments.find_one({"_id": order_id})
    if not order:
        raise HTTPException(404, "Malipo hayajapatikana")
    # Authorization: ni mwenye malipo HAYO au admin
    is_owner = order.get("user_id") == uid
    is_admin = (await db.users.find_one({"_id": user["_id"]}, {"is_admin": 1}))
    if not is_owner and not is_admin:
        raise HTTPException(403, "Huna ruhusa")
    return {"messages": order.get("messages", [])}
