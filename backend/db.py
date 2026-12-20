"""Koneksi MongoDB. Koleksi: video, jendela, deteksi, jobs, evaluasi."""
from pymongo import ASCENDING, MongoClient
from . import config

client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[config.MONGO_DB]

def init_indexes():
    client.admin.command("ping")
    db.video.create_index("video_id", unique=True)
    db.jendela.create_index([("video_id", ASCENDING), ("t_start", ASCENDING)])
    db.deteksi.create_index([("video_id", ASCENDING), ("frame_idx", ASCENDING)])
