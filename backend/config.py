"""Konfigurasi aplikasi. Nilai dibaca dari file .env (lihat .env.example)."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent.parent
load_dotenv(BASE / ".env")

MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017")
MONGO_DB = os.getenv("MONGO_DB", "traffic_dss")
API_KEY = os.getenv("API_KEY", "")                 # kosong = tanpa API key
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "500"))
MODEL_DIR = BASE / "model"
UPLOAD_DIR = BASE / "uploads"
STATIC_DIR = BASE / "static"
LOG_DIR = BASE / "logs"
for d in (MODEL_DIR, UPLOAD_DIR, LOG_DIR):
    d.mkdir(exist_ok=True)

# Kosong = ikut konfigurasi notebook. Isi untuk menimpa (mis. di laptop tanpa GPU).
YOLO_WEIGHTS = os.getenv("YOLO_WEIGHTS", "")
IMGSZ = os.getenv("IMGSZ", "")

ALLOWED_EXT = {".mp4", ".mov", ".avi", ".mkv"}

# Nilai bawaan, sama dengan CONFIG di notebook. Ditimpa oleh config di model_kepadatan.joblib.
PIPELINE = {
    "FRAME_EVERY_SEC": 0.2, "FRAME_WIDTH": 1920,
    "MASK_PRESETS": {
        "player_cuaca": [(0.00, 0.00, 0.32, 0.11), (0.80, 0.00, 1.00, 0.22), (0.68, 0.00, 0.82, 0.08), (0.45, 0.94, 1.00, 1.00)],
        "teks_dishub": [(0.00, 0.00, 1.00, 0.17), (0.45, 0.88, 1.00, 1.00)],
        "timestamp_bawah": [(0.45, 0.93, 1.00, 1.00)],
        "tohpati": [(0.72, 0.00, 0.95, 0.07)],
        "default": [(0.80, 0.00, 1.00, 0.22)],
    },
    "USE_CLAHE": False, "YOLO_WEIGHTS": "yolov8m.pt", "IMGSZ": None,
    "CONF": 0.20, "IOU": 0.5,
    "VEHICLE_CLASSES": {2: "mobil", 3: "motor", 5: "bus", 7: "truk"},
    "PCE": {"motor": 0.25, "mobil": 1.0, "bus": 2.5, "truk": 2.5},
    "FLOW_WIDTH": 320, "FLOW_MOVE_THR": 0.5, "WINDOW_SEC": 2.0,
}
LEVELS = ["lancar", "padat", "macet"]
DEFAULT_THRESHOLDS = (5.23, 8.67)   # ambang PCE hasil notebook

# Aturan rekomendasi petugas. Sesuaikan dengan kebijakan instansi.
STAFFING = {
    "lancar": {"petugas": 1, "aksi": "Pemantauan rutin melalui CCTV."},
    "padat": {"petugas": 2, "aksi": "Siagakan petugas di simpang dan evaluasi durasi lampu hijau."},
    "macet": {"petugas": 4, "aksi": "Kerahkan petugas pengatur arus dan siapkan rekayasa lalu lintas."},
}
