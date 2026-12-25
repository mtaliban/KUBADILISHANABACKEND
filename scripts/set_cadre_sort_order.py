"""Weka sort_order kwa VEO, MEO, WEO ili zionekane juu ya orodha ya Watumishi wa Umma.

Run:
    docker exec kv_backend python scripts/set_cadre_sort_order.py
au:
    python scripts/set_cadre_sort_order.py
"""
import os
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin",
)

PRIORITY = [
    ("VEO", 1),
    ("MEO", 2),
    ("WEO", 3),
]


def main():
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()
    print(f"Connected: {db.name}")

    for code, order in PRIORITY:
        r = db.cadres.update_one({"code": code}, {"$set": {"sort_order": order}})
        status = "updated" if r.modified_count else "already set / not found"
        print(f"  {code} → sort_order={order}  ({status})")

    print("\nDone.")


if __name__ == "__main__":
    main()
