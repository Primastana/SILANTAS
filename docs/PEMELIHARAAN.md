# Rencana Pemeliharaan Sistem

## 1. Pembaruan model (model drift)
- **Penyebab:** kamera dipindah, cuaca/malam hari, pola lalu lintas berubah, lokasi baru.
- **Deteksi:** tiap bulan, label manual 50 jendela acak (2 detik) dan bandingkan dengan prediksi.
- **Pemicu latih ulang:** F1 macro turun lebih dari 10 poin dari baseline, ada kamera baru, atau distribusi kelas berubah tajam.
- **Prosedur:** tambah data -> jalankan notebook -> bandingkan dengan model lama pada data uji yang sama -> simpan model lama dengan tanggal -> ganti file di `model/`.
- **Rollback:** kembalikan file `.joblib` sebelumnya.

## 2. Backup data
- Harian: `mongodump --db traffic_dss --out backup/<tanggal>` (MongoDB Database Tools).
- Simpan 7 backup harian dan 4 mingguan, satu salinan di luar server.
- Uji pemulihan tiap bulan: `mongorestore backup/<tanggal>`.
- Folder `model/` ikut dibackup.

## 3. Keamanan API
- Isi `API_KEY` di `.env` agar unggah, ubah, dan hapus memerlukan kunci.
- Endpoint baca masih terbuka; sebelum dipublikasikan ke internet tambahkan login, HTTPS (reverse proxy), dan rate limiting.
- `.env` tidak di-commit ke GitHub. MongoDB memakai autentikasi dan tidak dibuka ke internet.
- Video mentah dihapus setelah diproses; data pribadi dianonimkan sebelum dipublikasikan.
- Perbarui dependensi tiap 3 bulan.

## 4. Pemantauan
| Indikator | Sumber | Tindakan bila bermasalah |
|---|---|---|
| Status MongoDB dan model | `GET /api/health` | Restart service / pasang ulang model |
| Error dan waktu respons API | `logs/api.log` | Periksa stack trace |
| Job gagal | koleksi `jobs`, `status: "gagal"` | Periksa field `error` |
| Waktu proses per video | field `waktu_proses_detik` | Evaluasi perangkat/GPU |
| Kapasitas disk | OS | Arsipkan koleksi `deteksi` lama |

## 5. Dinamika organisasi
- Perubahan jumlah petugas atau SOP Dishub: perbarui `STAFFING` di `backend/config.py`.
- Penambahan simpang/kamera: tambah preset masking dan validasi akurasi di lokasi baru.
- Pergantian pengelola: serah terima repositori, README, kredensial, dan jadwal backup.
