"""Simpan hasil analisis ke MongoDB."""
from datetime import datetime, timezone
from .db import db

def jam_dari(waktu):
    return datetime.fromisoformat(waktu).hour if waktu else None

def simpan(video_id, meta, summary, windows, dets):
    db.jendela.delete_many({"video_id": video_id})
    db.deteksi.delete_many({"video_id": video_id})
    jam = jam_dari(meta.get("waktu_rekam"))
    extra = {"video_id": video_id, "lokasi": meta.get("lokasi"), "jam": jam}
    if windows:
        db.jendela.insert_many([{**w, **extra} for w in windows])
    frames = {}
    for d in dets:
        frames.setdefault((int(d["frame_idx"]), float(d["t_sec"])), []).append(
            {"track_id": int(d["track_id"]), "kelas": d["label"], "conf": float(d["conf"]),
             "bbox": [round(float(d[k]), 4) for k in ("x1", "y1", "x2", "y2")]})
    if frames:
        db.deteksi.insert_many([{"video_id": video_id, "frame_idx": f, "t_sec": t, "kendaraan": k}
                                for (f, t), k in frames.items()])
    doc = {**summary, **meta, "video_id": video_id, "dibuat": datetime.now(timezone.utc).isoformat()}
    db.video.replace_one({"video_id": video_id}, doc, upsert=True)
