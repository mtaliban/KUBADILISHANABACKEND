"""Futa masomo (subjects) ya walimu wote wa Msingi.

Msingi hawana masomo tena kwenye mfumo mpya — walisajiliwa zamani
na data ya masomo ambayo sasa haihitajiki. Script hii inafuta
subjects zao zote kwenye DB bila kugusa data nyingine.

Run:
    docker exec kv_backend python scripts/clear_msingi_subjects.py
au:
    python scripts/clear_msingi_subjects.py
"""
import os
from pymongo import MongoClient

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://admin:changeme@localhost:27017/kubadilishana_vituo?authSource=admin",
)

client = MongoClient(MONGO_URI)
db = client["kubadilishana_vituo"]

# Walimu wa Msingi = category education + cadre_display au cadre_code ya Msingi
query = {
    "category": "education",
    "$or": [
        {"cadre_code": "TEACHER_PRIMARY"},
        {"cadre_display": {"$regex": "msingi", "$options": "i"}},
    ],
    "subjects": {"$exists": True, "$ne": []},
}

before = db.users.count_documents(query)
print(f"Walimu wa Msingi wenye subjects: {before}")

if before == 0:
    print("Hakuna kitu cha kufuta.")
else:
    result = db.users.update_many(query, {"$set": {"subjects": []}})
    print(f"Imesasishwa: {result.modified_count} watumiaji — subjects zimefutwa.")

client.close()
