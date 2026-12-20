# SiLantas: Aplikasi Analisis Kepadatan Lalu Lintas (Kasus 8, PDTT 2026/2027)

Unggah video CCTV -> jumlah kendaraan per menit + tingkat kepadatan (lancar/padat/macet) -> tersimpan di MongoDB -> tampil di dashboard jam sibuk dan rekomendasi petugas.

## 1. Kesesuaian dengan ketentuan tugas (Bagian D)

| Ketentuan | Implementasi | File |
|---|---|---|
| D.1 Data >= 10 video | 10 video, 10,8 menit; sumber dan lisensi ikut tersimpan | notebook, `scripts/import_colab.py` |
| D.2 Preprocessing + evaluasi | Sampling 5 fps, resize, masking overlay; tabel tampil di tab Evaluasi model | `backend/processing.py` |
| D.3 Ekstraksi fitur + visualisasi | Optical flow Farneback + fitur deteksi; grafik arah gerak | `backend/processing.py`, `static/app.js` |
| D.4 Minimal 2 model | LogReg vs Random Forest vs LSTM (dilatih di Colab); metrik + confusion matrix di web | notebook, tab Evaluasi model |
| D.5 NoSQL + agregasi | MongoDB: `video`, `jendela`, `deteksi`, `jobs`, `evaluasi` | `backend/db.py`, `backend/analytics.py` |
| D.6 REST API + middleware | FastAPI, validasi, API key, log, penanganan error | `backend/main.py` |
| D.7 Web + dashboard | Form unggah, prediksi, grafik, ringkasan, rekomendasi | `static/` |
| D.8 Pemeliharaan | Drift, backup, keamanan, pemantauan | `docs/PEMELIHARAAN.md` |

## 2. Arsitektur

```
Browser (HTML/CSS/JS + Chart.js)
        |  REST
        v
FastAPI  --- middleware: API key, batas ukuran, log
        |
        v
Sampling frame -> Preprocessing -> YOLOv8 + ByteTrack -> Optical flow
        -> 18 fitur per 2 detik -> Model (.joblib dari Colab)
        |
        v
MongoDB  -> pipeline agregasi -> /api/stats -> Dashboard
```

## 3. Struktur folder

```
kasus8-traffic-app/
├── backend/
│   ├── main.py         REST API + middleware
│   ├── processing.py   pipeline video dan prediksi
│   ├── analytics.py    agregasi MongoDB + rekomendasi
│   ├── store.py        penyimpanan hasil
│   ├── db.py           koneksi dan indeks
│   └── config.py       pengaturan
├── static/             halaman web dan dashboard
├── scripts/import_colab.py
├── model/              model_kepadatan.joblib diletakkan di sini
├── docs/PEMELIHARAAN.md
├── requirements.txt
└── .env.example
```

## 4. Cara menjalankan (Windows)

**Langkah 1. Pasang perangkat lunak**
- Python 3.10-3.12: https://www.python.org/downloads/ (centang *Add Python to PATH*)
- MongoDB Community Server: https://www.mongodb.com/try/download/community (biarkan *Install as a Service*). Alternatif: MongoDB Atlas, lalu isi URI-nya di `.env`.

**Langkah 2. Ekstrak ZIP**, buka foldernya di VS Code, buka Terminal.

**Langkah 3. Buat environment dan pasang library**
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
Jika PowerShell menolak `activate`, pakai terminal *Command Prompt*.
Mac/Linux: `python3 -m venv .venv && source .venv/bin/activate`

**Langkah 4. Buat file konfigurasi**
```bash
copy .env.example .env
```
(Mac/Linux: `cp .env.example .env`)

**Langkah 5. Ambil hasil notebook**
Unduh folder `kasus_analisis_kepadatan_anteran/hasil` dari Google Drive, ekstrak, lalu:
```bash
python -m scripts.import_colab "C:\Users\NamaAnda\Downloads\hasil"
```
Perintah ini memasukkan 10 video ke MongoDB, mengisi tab Evaluasi model, dan menyalin model ke folder `model/`.

**Langkah 6. Jalankan**
```bash
uvicorn backend.main:app
```
Buka http://127.0.0.1:8000 (dokumentasi API: http://127.0.0.1:8000/docs).
Analisis pertama butuh internet untuk mengunduh bobot `yolov8m.pt` (sekitar 50 MB).

## 5. Endpoint API

| Method | Endpoint | Fungsi |
|---|---|---|
| POST | `/api/predict` | **Input + prediksi**: unggah video, mengembalikan `job_id` |
| GET | `/api/jobs/{job_id}` | Status dan progres analisis |
| GET | `/api/videos` | **Daftar data** |
| GET | `/api/videos/{id}` | Detail hasil satu video |
| PATCH | `/api/videos/{id}` | Ubah lokasi / waktu rekam |
| DELETE | `/api/videos/{id}` | Hapus data |
| GET | `/api/stats` | **Statistik**: agregasi, jam sibuk, rekomendasi |
| GET | `/api/evaluasi` | Metrik model dari notebook |
| GET | `/api/health` | Status MongoDB dan model |

## 6. Desain koleksi MongoDB

| Koleksi | Satu dokumen = | Field utama |
|---|---|---|
| `video` | satu video | `video_id, lokasi, waktu_rekam, per_menit[], distribusi_kepadatan, rata2_pce` |
| `jendela` | 2 detik video | `video_id, t_start, label, pce, jam, 18 fitur` |
| `deteksi` | satu frame | `video_id, frame_idx, t_sec, kendaraan[]` |
| `jobs` | satu proses analisis | `status, progress, error` |
| `evaluasi` | hasil notebook | `metrik, confusion, preprocessing` |

## 7. Langkah-langkah pembuatan (untuk laporan)

1. **Analisis kebutuhan**: memetakan Bagian D dan Kasus 8 menjadi fitur (tabel nomor 1).
2. **Data dan model (M2)**: 10 video CCTV diproses dan tiga model dilatih di Colab.
3. **Desain basis data**: memisahkan ringkasan (`video`), data deret waktu (`jendela`), dan data mentah (`deteksi`).
4. **Porting pipeline**: fungsi preprocessing, optical flow, dan fitur dari notebook dipindah ke `processing.py` dengan rumus yang sama.
5. **REST API**: endpoint FastAPI; analisis berjalan di latar belakang dan frontend memantau progres.
6. **Middleware dan error**: validasi file, batas ukuran, API key, log ke `logs/api.log`.
7. **Agregasi**: `$group`, `$avg`, `$sum`, `$cond` untuk statistik per lokasi dan per jam.
8. **Antarmuka**: empat tab (Dashboard, Analisis video, Data video, Evaluasi model).
9. **Pengujian**: alur unggah -> prediksi -> simpan -> dashboard, termasuk kasus file salah/rusak.
10. **Rencana pemeliharaan**: `docs/PEMELIHARAAN.md`.

## 8. Skenario demo 5 menit

1. Buka Dashboard (data 10 video hasil impor).
2. Tab Analisis video: unggah klip 15-30 detik, isi lokasi dan waktu rekam.
3. Tunjukkan progres, lalu jumlah per menit dan tingkat kepadatan.
4. Buka MongoDB Compass: tunjukkan dokumen baru di koleksi `video`.
5. Kembali ke Dashboard: tunjukkan jam sibuk dan rekomendasi bertambah.

## 9. Troubleshooting

| Masalah | Solusi |
|---|---|
| `MongoDB: terputus` | Jalankan service MongoDB (`services.msc` -> MongoDB Server -> Start) atau cek `MONGO_URI` |
| `Model: belum dipasang` | Jalankan Langkah 5. Tanpa model, aplikasi memakai aturan ambang PCE. Cek `model_error` di `/api/health` |
| Error saat memuat `.joblib` | Versi scikit-learn beda dengan Colab. Di Colab jalankan `import sklearn; print(sklearn.__version__)`, lalu `pip install scikit-learn==<versi itu>` |
| Analisis sangat lama | Tanpa GPU, isi `IMGSZ=960` atau `YOLO_WEIGHTS=yolov8s.pt` di `.env`. Hasil prediksi dapat bergeser karena model dilatih dengan yolov8m @1920 |
| Pola jam sibuk kosong | Isi waktu rekam lewat tab Data video -> *Isi waktu* |

## 10. Catatan

- Label lancar/padat/macet dibuat dari tertile PCE (label lemah). Cantumkan sebagai keterbatasan.
- "Kendaraan terlacak" adalah jumlah ID ByteTrack; ID dapat terpecah, jadi ini perkiraan.
- Video mentah dihapus setelah diproses. Isi kotak kendaraan pada gambar contoh dipikselasi, tetapi pejalan kaki di luar kotak **tidak** otomatis disamarkan.
- `model_kepadatan.joblib` adalah file pickle: muat hanya file buatan kelompok sendiri.
