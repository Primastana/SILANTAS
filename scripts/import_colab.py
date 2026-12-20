"""Impor hasil notebook Colab (folder `hasil` dari Google Drive) ke MongoDB.
Pemakaian:  python -m scripts.import_colab "C:/path/ke/folder/hasil"
"""
import json, shutil, sys
from collections import Counter
from pathlib import Path
import pandas as pd
from backend import config, store
from backend.db import db, init_indexes

def main(folder):
    src = Path(folder)
    need = ["ringkasan_video.json", "fitur_jendela.csv", "deteksi.csv"]
    missing = [f for f in need if not (src / f).exists()]
    if missing:
        sys.exit(f"File tidak ditemukan di {src}: {', '.join(missing)}")
    init_indexes()
    win = pd.read_csv(src / "fitur_jendela.csv")
    det = pd.read_csv(src / "deteksi.csv")
    for s in json.loads((src / "ringkasan_video.json").read_text(encoding="utf-8")):
        vid = s.pop("video_id")
        w = win[win.video == vid]
        rows = json.loads(w.drop(columns="video").to_json(orient="records"))
        d = det[det.video == vid].to_dict("records")
        waktu = s.pop("waktu_rekam", None)
        try:
            waktu = pd.to_datetime(waktu).isoformat(timespec="minutes") if waktu else None
        except (ValueError, TypeError):
            waktu = None
        meta = {"lokasi": s.pop("lokasi", vid), "waktu_rekam": waktu,
                "sumber": s.pop("sumber", None), "lisensi": s.pop("lisensi", None)}
        s["tingkat_kepadatan"] = Counter(w.label).most_common(1)[0][0]
        s["metode"] = "Impor dari notebook (label data latih)"
        store.simpan(vid, meta, s, rows, d)
        print(f"  {vid}: {len(rows)} jendela")

    ev = {}
    if (src / "metrik.json").exists():
        ev["metrik"] = json.loads((src / "metrik.json").read_text(encoding="utf-8"))
    if (src / "evaluasi_preprocessing.csv").exists():
        ev["preprocessing"] = json.loads(pd.read_csv(src / "evaluasi_preprocessing.csv").to_json(orient="records"))
    test = win[win["split"] == "uji"] if "split" in win else win.iloc[0:0]
    ev["confusion"] = {}
    for c in [c for c in win.columns if c.startswith("pred_")]:
        ev["confusion"][c[5:]] = [[int(((test.label == a) & (test[c] == p)).sum()) for p in config.LEVELS] for a in config.LEVELS]
    db.evaluasi.replace_one({"_id": "notebook"}, ev, upsert=True)

    for f in ["model_kepadatan.joblib", "model_lstm.pt"]:
        if (src / f).exists():
            shutil.copy(src / f, config.MODEL_DIR / f)
            print(f"  {f} disalin ke folder model/")
    print("Selesai.")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
