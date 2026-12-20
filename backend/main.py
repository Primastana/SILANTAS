"""REST API + penyaji halaman web. Jalankan: uvicorn backend.main:app"""
import csv, hmac, logging, threading, time, uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pymongo.errors import PyMongoError
from . import analytics, config, processing, store
from .db import db, init_indexes

log = logging.getLogger("traffic")
log.setLevel(logging.INFO)
for h in (logging.StreamHandler(), RotatingFileHandler(config.LOG_DIR / "api.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")):
    h.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    log.addHandler(h)

pool = ThreadPoolExecutor(max_workers=1)   # satu video diproses pada satu waktu

@asynccontextmanager
async def lifespan(app):
    try:
        init_indexes()
        db.jobs.update_many({"status": {"$in": ["antre", "diproses"]}},
                            {"$set": {"status": "gagal", "error": "Server dimulai ulang. Unggah kembali videonya."}})
        log.info("MongoDB terhubung: %s", config.MONGO_DB)
    except PyMongoError as e:
        log.error("MongoDB tidak terhubung. Cek MONGO_URI di .env. Detail: %s", e)
    yield

app = FastAPI(title="API Analisis Kepadatan Lalu Lintas", version="1.0", lifespan=lifespan)

@app.middleware("http")
async def validasi_dan_log(request: Request, call_next):
    t0 = time.perf_counter()
    path, method = request.url.path, request.method
    if path.startswith("/api/") and method in {"POST", "PATCH", "PUT", "DELETE"}:
        key = request.headers.get("x-api-key", "")
        if config.API_KEY and not hmac.compare_digest(key.encode(), config.API_KEY.encode()):
            log.warning("%s %s -> 401", method, path)
            return JSONResponse({"detail": "API key salah atau belum diisi."}, 401)
        size = request.headers.get("content-length", "")
        if size.isdigit() and int(size) > (config.MAX_UPLOAD_MB + 1) * 1024 * 1024:
            return JSONResponse({"detail": f"Ukuran melebihi {config.MAX_UPLOAD_MB} MB."}, 413)
    resp = await call_next(request)
    log.info("%s %s -> %s (%.0f ms)", method, path, resp.status_code, (time.perf_counter() - t0) * 1000)
    return resp

@app.exception_handler(PyMongoError)
async def db_error(request, exc):
    log.error("Kesalahan database: %s", exc)
    return JSONResponse({"detail": "Database tidak dapat diakses. Pastikan MongoDB berjalan."}, 503)

def cek_waktu(waktu):
    if not waktu:
        return None
    try:
        return datetime.fromisoformat(waktu).isoformat(timespec="minutes")
    except ValueError:
        raise HTTPException(422, "Format waktu_rekam salah. Contoh: 2026-12-17T08:30")

def kerjakan(job_id, path: Path, preset, meta):
    last = [-5]
    def progress(p):
        if p - last[0] >= 3:
            last[0] = p
            db.jobs.update_one({"_id": job_id}, {"$set": {"progress": p}})
    try:
        db.jobs.update_one({"_id": job_id}, {"$set": {"status": "diproses"}})
        summary, windows, dets = processing.analyze(path, preset, progress)
        store.simpan(job_id, meta, summary, windows, dets)
        db.jobs.update_one({"_id": job_id}, {"$set": {"status": "selesai", "progress": 100}})
        log.info("Job %s selesai dalam %s detik", job_id, summary["waktu_proses_detik"])
    except Exception as e:
        log.exception("Job %s gagal", job_id)
        db.jobs.update_one({"_id": job_id}, {"$set": {"status": "gagal", "error": f"{type(e).__name__}: {e}"}})
    finally:
        path.unlink(missing_ok=True)   # video mentah tidak disimpan (privasi)

# ---------- 1. input -> prediksi ----------
@app.post("/api/predict", status_code=202)
def predict(file: UploadFile = File(...), lokasi: str = Form(..., min_length=2, max_length=120),
            waktu_rekam: str = Form(""), preset: str = Form("default"),
            sumber: str = Form("", max_length=300), lisensi: str = Form("", max_length=300)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in config.ALLOWED_EXT:
        raise HTTPException(415, "Format harus .mp4, .mov, .avi, atau .mkv")
    if preset not in config.PIPELINE["MASK_PRESETS"]:
        raise HTTPException(422, "Preset masking tidak dikenal.")
    meta = {"lokasi": lokasi.strip(), "waktu_rekam": cek_waktu(waktu_rekam), "sumber": sumber, "lisensi": lisensi}
    db.client.admin.command("ping")
    job_id = uuid.uuid4().hex
    path = config.UPLOAD_DIR / f"{job_id}{ext}"
    size = 0
    with open(path, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > config.MAX_UPLOAD_MB * 1024 * 1024:
                out.close(); path.unlink()
                raise HTTPException(413, f"Ukuran melebihi {config.MAX_UPLOAD_MB} MB.")
            out.write(chunk)
    if not size:
        path.unlink()
        raise HTTPException(422, "File kosong.")
    db.jobs.insert_one({"_id": job_id, "status": "antre", "progress": 0})
    pool.submit(kerjakan, job_id, path, preset, meta)
    return {"job_id": job_id, "status": "antre"}

@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    j = db.jobs.find_one({"_id": job_id})
    if not j:
        raise HTTPException(404, "Job tidak ditemukan.")
    return {"job_id": j["_id"], "status": j["status"], "progress": j.get("progress", 0), "error": j.get("error")}

# ---------- 2. daftar data ----------
@app.get("/api/videos")
def daftar(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    cur = db.video.find({}, {"_id": 0, "preview": 0}).sort("dibuat", -1).skip(skip).limit(limit)
    return {"total": db.video.count_documents({}), "data": list(cur)}

@app.get("/api/videos/{video_id}")
def detail(video_id: str):
    v = db.video.find_one({"video_id": video_id}, {"_id": 0})
    if not v:
        raise HTTPException(404, "Video tidak ditemukan.")
    v["jendela"] = list(db.jendela.find({"video_id": video_id},
                        {"_id": 0, "t_start": 1, "pce": 1, "label": 1, "flow_mag": 1}).sort("t_start", 1))
    return v

class Ubah(BaseModel):
    lokasi: str | None = None
    waktu_rekam: str | None = None

@app.patch("/api/videos/{video_id}")
def ubah(video_id: str, body: Ubah):
    v, w = {}, {}
    if body.lokasi is not None:
        if len(body.lokasi.strip()) < 2:
            raise HTTPException(422, "Lokasi minimal 2 karakter.")
        v["lokasi"] = w["lokasi"] = body.lokasi.strip()
    if body.waktu_rekam is not None:
        v["waktu_rekam"] = cek_waktu(body.waktu_rekam)
        w["jam"] = store.jam_dari(v["waktu_rekam"])
    if not v:
        raise HTTPException(422, "Tidak ada perubahan.")
    if not db.video.update_one({"video_id": video_id}, {"$set": v}).matched_count:
        raise HTTPException(404, "Video tidak ditemukan.")
    db.jendela.update_many({"video_id": video_id}, {"$set": w})
    return {"ok": True}

@app.delete("/api/videos/{video_id}")
def hapus(video_id: str):
    if not db.video.delete_one({"video_id": video_id}).deleted_count:
        raise HTTPException(404, "Video tidak ditemukan.")
    db.jendela.delete_many({"video_id": video_id})
    db.deteksi.delete_many({"video_id": video_id})
    return {"ok": True}

# ---------- 3. statistik ----------
@app.get("/api/stats")
def stats():
    return analytics.statistik()

@app.get("/api/evaluasi")
def evaluasi():
    doc = db.evaluasi.find_one({"_id": "notebook"}, {"_id": 0})
    return doc or {}

@app.get("/api/health")
def health():
    bundle, cfg, err = processing.load_bundle()
    try:
        db.client.admin.command("ping"); mongo = True
    except PyMongoError:
        mongo = False
    return {"mongodb": mongo, "model": bundle.get("nama") if bundle else None, "model_error": err,
            "yolo": cfg["YOLO_WEIGHTS"], "api_key_aktif": bool(config.API_KEY)}

app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(config.STATIC_DIR / "index.html")
