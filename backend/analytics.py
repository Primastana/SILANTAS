"""Pipeline agregasi MongoDB untuk dashboard + rekomendasi keputusan."""
from . import config
from .db import db

def statistik():
    ringkas = list(db.video.aggregate([
        {"$group": {"_id": None, "jumlah_video": {"$sum": 1}, "total_durasi": {"$sum": "$durasi_detik"},
                    "kendaraan": {"$sum": "$kendaraan_unik"}, "rata2_pce": {"$avg": "$rata2_pce"}}}]))
    distribusi = {r["_id"]: r["n"] for r in db.jendela.aggregate([
        {"$group": {"_id": "$label", "n": {"$sum": 1}}}])}
    lokasi = list(db.jendela.aggregate([
        {"$group": {"_id": "$lokasi", "rata2_pce": {"$avg": "$pce"}, "jendela": {"$sum": 1},
                    "macet": {"$sum": {"$cond": [{"$eq": ["$label", "macet"]}, 1, 0]}}}},
        {"$sort": {"rata2_pce": -1}}]))
    jam = list(db.jendela.aggregate([
        {"$match": {"jam": {"$type": "number"}}},
        {"$group": {"_id": "$jam", "rata2_pce": {"$avg": "$pce"}, "jendela": {"$sum": 1},
                    "macet": {"$sum": {"$cond": [{"$eq": ["$label", "macet"]}, 1, 0]}},
                    "padat": {"$sum": {"$cond": [{"$eq": ["$label", "padat"]}, 1, 0]}}}},
        {"$sort": {"_id": 1}}]))

    def tingkat(r):
        macet, padat = r["macet"] / r["jendela"], r.get("padat", 0) / r["jendela"]
        return "macet" if macet >= 0.4 else "padat" if macet + padat >= 0.4 else "lancar"

    pola = []
    for r in jam:
        lv = tingkat(r)
        pola.append({"jam": int(r["_id"]), "rata2_pce": round(r["rata2_pce"], 2), "jendela": r["jendela"],
                     "persen_macet": round(100 * r["macet"] / r["jendela"], 1), "tingkat": lv,
                     **config.STAFFING[lv]})
    s = ringkas[0] if ringkas else {}
    return {
        "ringkasan": {"jumlah_video": s.get("jumlah_video", 0), "total_menit": round((s.get("total_durasi") or 0) / 60, 1),
                      "kendaraan_terlacak": s.get("kendaraan", 0), "rata2_pce": round(s.get("rata2_pce") or 0, 2)},
        "distribusi": distribusi,
        "lokasi": [{"lokasi": r["_id"] or "Tanpa lokasi", "rata2_pce": round(r["rata2_pce"], 2),
                    "persen_macet": round(100 * r["macet"] / r["jendela"], 1)} for r in lokasi],
        "jam_sibuk": pola,
    }
