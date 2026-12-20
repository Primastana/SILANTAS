"""Alur: video -> sampling frame -> preprocessing -> YOLOv8+ByteTrack -> optical flow -> fitur -> model.
Perhitungan fitur mengikuti notebook Colab agar cocok dengan model yang dilatih di sana."""
import base64, time
from collections import Counter
import cv2, joblib, numpy as np, pandas as pd
from . import config

DIRS = ["E", "NE", "N", "NW", "W", "SW", "S", "SE"]
FLOW_COLS = ["flow_mag", "flow_moving_ratio", "flow_coherence", "flow_dx", "flow_dy"]
DIR_COLS = [f"dir_{d}" for d in DIRS]
GRID_COLS = [f"g{i}" for i in range(9)]

def load_bundle():
    cfg = dict(config.PIPELINE)
    path = config.MODEL_DIR / "model_kepadatan.joblib"
    bundle, error = None, None
    if path.exists():
        try:
            bundle = joblib.load(path)
            saved = bundle.get("config", {})
            cfg.update({k: saved[k] for k in cfg if k in saved})
        except Exception as e:
            bundle, error = None, f"{type(e).__name__}: {e}"
    else:
        error = "model/model_kepadatan.joblib belum ada"
    cfg["VEHICLE_CLASSES"] = {int(k): v for k, v in cfg["VEHICLE_CLASSES"].items()}
    if config.YOLO_WEIGHTS:
        cfg["YOLO_WEIGHTS"] = config.YOLO_WEIGHTS
    if config.IMGSZ:
        cfg["IMGSZ"] = int(config.IMGSZ)
    return bundle, cfg, error

def preprocess(frame, cfg, regions):
    h, w = frame.shape[:2]
    W = cfg["FRAME_WIDTH"]
    if W and w > W:
        frame = cv2.resize(frame, (W, int(h * W / w)), interpolation=cv2.INTER_AREA)
    if cfg["USE_CLAHE"]:
        l, a, b = cv2.split(cv2.cvtColor(frame, cv2.COLOR_BGR2LAB))
        l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
        frame = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)
    frame = frame.copy()
    H, W2 = frame.shape[:2]
    for x1, y1, x2, y2 in regions:
        frame[int(y1 * H):int(y2 * H), int(x1 * W2):int(x2 * W2)] = 0
    # notebook menyimpan frame sebagai JPEG q90 sebelum diproses; samakan
    _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return buf

def flow_stats(prev, nxt, dt, valid, cfg):
    fw = cfg["FLOW_WIDTH"]
    flow = cv2.calcOpticalFlowFarneback(prev, nxt, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    u, v = flow[..., 0], flow[..., 1]
    mag = np.hypot(u, v)
    mv = (mag > cfg["FLOW_MOVE_THR"]) & valid
    out = {c: 0.0 for c in FLOW_COLS + DIR_COLS}
    out["flow_moving_ratio"] = float(mv.sum() / max(1, valid.sum()))
    if mv.sum() < 20:
        return out
    um, vm, mm = u[mv], v[mv], mag[mv]
    out["flow_mag"] = float(mm.mean() / fw / dt)
    out["flow_dx"] = float(um.mean() / fw / dt)
    out["flow_dy"] = float(vm.mean() / fw / dt)
    out["flow_coherence"] = float(np.hypot(um.mean(), vm.mean()) / mm.mean())
    ang = np.degrees(np.arctan2(-vm, um)) % 360
    hist, _ = np.histogram((ang + 22.5) % 360, bins=8, range=(0, 360), weights=mm)
    out.update({f"dir_{d}": float(h / hist.sum()) for d, h in zip(DIRS, hist)})
    return out

def make_preview(img, dets):
    """Frame contoh dengan kotak deteksi. Isi kotak dipikselasi (anonimisasi plat/wajah pengendara)."""
    out = img.copy()
    H, W = out.shape[:2]
    for d in dets:
        x1, y1, x2, y2 = int(d["x1"] * W), int(d["y1"] * H), int(d["x2"] * W), int(d["y2"] * H)
        roi = out[y1:y2, x1:x2]
        if roi.size:
            s = cv2.resize(roi, (max(1, (x2 - x1) // 14), max(1, (y2 - y1) // 14)))
            out[y1:y2, x1:x2] = cv2.resize(s, (x2 - x1, y2 - y1), interpolation=cv2.INTER_NEAREST)
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 210, 255), 2)
        cv2.putText(out, d["label"], (x1, max(15, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 210, 255), 2)
    if W > 960:
        out = cv2.resize(out, (960, int(H * 960 / W)))
    _, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 75])
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode()

def analyze(path, preset, progress=lambda p: None):
    import torch
    from ultralytics import YOLO
    t_begin = time.perf_counter()
    bundle, cfg, _ = load_bundle()
    regions = cfg["MASK_PRESETS"][preset]
    device = 0 if torch.cuda.is_available() else "cpu"
    imgsz = cfg["IMGSZ"] or (1920 if device == 0 else 960)
    model = YOLO(cfg["YOLO_WEIGHTS"])          # instance baru = ID pelacakan mulai dari awal
    classes = cfg["VEHICLE_CLASSES"]

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("File tidak dapat dibaca sebagai video.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    step = max(1, int(round(fps * cfg["FRAME_EVERY_SEC"])))

    frames, dets = [], []
    prev, prev_t, valid = None, None, None
    best = (-1, None, [])
    i = 0
    try:
        while True:
            if i % step:
                if not cap.grab():
                    break
                i += 1
                continue
            ok, raw = cap.read()
            if not ok:
                break
            img = cv2.imdecode(preprocess(raw, cfg, regions), cv2.IMREAD_COLOR)
            t = round(i / fps, 3)
            r = model.track(img, persist=True, tracker="bytetrack.yaml", conf=cfg["CONF"], iou=cfg["IOU"],
                            imgsz=imgsz, classes=list(classes), device=device, verbose=False)[0]
            cur_d = []
            b = r.boxes
            if b is not None and len(b):
                ids = b.id.cpu().numpy().astype(int) if b.id is not None else np.full(len(b), -1)
                for xy, c, cf, tid in zip(b.xyxyn.cpu().numpy(), b.cls.cpu().numpy().astype(int), b.conf.cpu().numpy(), ids):
                    cur_d.append(dict(frame_idx=i, t_sec=t, track_id=int(tid), label=classes.get(int(c), "lain"),
                                      conf=round(float(cf), 4), x1=float(xy[0]), y1=float(xy[1]), x2=float(xy[2]), y2=float(xy[3])))
            dets += cur_d
            if len(cur_d) > best[0]:
                best = (len(cur_d), img, cur_d)

            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape
            gray = cv2.resize(gray, (cfg["FLOW_WIDTH"], max(1, int(h * cfg["FLOW_WIDTH"] / w))), interpolation=cv2.INTER_AREA)
            if valid is None:
                gh, gw = gray.shape
                valid = np.ones((gh, gw), bool)
                for x1, y1, x2, y2 in regions:
                    valid[int(y1 * gh):int(y2 * gh), int(x1 * gw):int(x2 * gw)] = False
            row = {"frame_idx": i, "t_sec": t}
            if prev is not None and 0 < t - prev_t <= 0.6:
                row.update(flow_stats(prev, gray, t - prev_t, valid, cfg))
            frames.append(row)
            prev, prev_t = gray, t
            i += 1
            if n:
                progress(min(95, int(95 * i / n)))
    finally:
        cap.release()
    if not frames:
        raise ValueError("Video tidak memiliki frame yang dapat dibaca.")

    win, per_min = build_features(pd.DataFrame(frames), dets, cfg)
    if win.empty:
        raise ValueError("Video terlalu pendek untuk dianalisis (minimal sekitar 2 detik).")

    if bundle is not None:
        win["label"] = bundle["model"].predict(win[bundle["features"]].values.astype(float))
        method = bundle.get("nama", "model")
    else:
        q1, q2 = config.DEFAULT_THRESHOLDS
        win["label"] = [config.LEVELS[k] for k in np.digitize(win.pce, [q1, q2])]
        method = "Aturan ambang PCE (model belum dipasang)"

    win["minute"] = (win.t_start // 60).astype(int)
    mode = lambda s: Counter(s).most_common(1)[0][0]
    dom = win.groupby("minute")["label"].agg(mode).to_dict()
    for m in per_min:
        m["tingkat_kepadatan"] = dom.get(m["minute"])

    dist = win.label.value_counts().to_dict()
    ids = {d["track_id"] for d in dets if d["track_id"] >= 0}
    share = {d: round(float(win[f"dir_{d}"].mean()), 3) for d in DIRS}
    summary = dict(
        durasi_detik=round(i / fps, 1),
        jumlah_jendela=int(len(win)), kendaraan_unik=len(ids),
        rata2_kendaraan_per_frame={l: round(float(win[l].mean()), 2) for l in cfg["VEHICLE_CLASSES"].values()},
        rata2_pce=round(float(win.pce.mean()), 2),
        distribusi_kepadatan={k: int(v) for k, v in dist.items()},
        tingkat_kepadatan=mode(win.label),
        arah_dominan_share=share,
        kecepatan_flow=round(float(win.flow_mag.mean()), 4),
        per_menit=per_min, metode=method,
        waktu_proses_detik=round(time.perf_counter() - t_begin, 1),
        preview=make_preview(best[1], best[2]),
    )
    return summary, win.to_dict("records"), dets

def build_features(fdf, dets, cfg):
    labels = list(cfg["VEHICLE_CLASSES"].values())
    cols = ["frame_idx", "t_sec", "track_id", "label", "conf", "x1", "y1", "x2", "y2"]
    d = pd.DataFrame(dets, columns=cols)
    d[["t_sec", "x1", "y1", "x2", "y2"]] = d[["t_sec", "x1", "y1", "x2", "y2"]].astype(float)
    W = cfg["WINDOW_SEC"]
    d["cx"], d["cy"] = (d.x1 + d.x2) / 2, (d.y1 + d.y2) / 2
    d["area"] = (d.x2 - d.x1) * (d.y2 - d.y1)
    d["window"] = (d.t_sec // W).astype(int)
    d["cell"] = np.minimum((d.cx * 3).astype(int), 2) * 3 + np.minimum((d.cy * 3).astype(int), 2)

    ft = fdf.set_index("frame_idx").copy()
    for c in FLOW_COLS + DIR_COLS:
        if c not in ft:
            ft[c] = 0.0
    for l in labels:
        ft[l] = d[d.label == l].groupby("frame_idx").size().reindex(ft.index).fillna(0)
    ft["total"] = ft[labels].sum(axis=1)
    ft["pce"] = sum(cfg["PCE"][l] * ft[l] for l in labels)
    ft["occupancy"] = d.groupby("frame_idx")["area"].sum().reindex(ft.index).fillna(0)

    tr = d[d.track_id >= 0].sort_values(["track_id", "t_sec"]).copy()
    g = tr.groupby("track_id")
    tr["dt"], tr["dx"], tr["dy"] = g["t_sec"].diff(), g["cx"].diff(), g["cy"].diff()
    tr = tr[(tr.dt > 0) & (tr.dt <= 1.0)].copy()
    tr["speed"] = np.hypot(tr.dx.astype(float), tr.dy.astype(float)) / tr.dt
    tr["slow"] = (tr.speed < 0.02).astype(int)
    ft["mean_speed"] = tr.groupby("frame_idx")["speed"].mean().reindex(ft.index)
    ft["slow_ratio"] = tr.groupby("frame_idx")["slow"].mean().reindex(ft.index)
    for k in range(9):
        ft[f"g{k}"] = d[d.cell == k].groupby("frame_idx").size().reindex(ft.index).fillna(0)
    ft = ft.fillna(0).reset_index()
    ft["window"] = (ft.t_sec // W).astype(int)

    agg = {c: "mean" for c in labels + ["total", "pce", "occupancy", "mean_speed", "slow_ratio"] + FLOW_COLS + DIR_COLS + GRID_COLS}
    agg.update(t_sec="min", frame_idx="count")
    win = ft.groupby("window").agg(agg).rename(columns={"t_sec": "t_start", "frame_idx": "n_frames"})
    win = win.join(d.groupby("window")["area"].mean().rename("mean_area")).fillna({"mean_area": 0}).reset_index()
    win = win[win.n_frames >= max(1, int(0.5 * W / cfg["FRAME_EVERY_SEC"]))].reset_index(drop=True)

    # jumlah kendaraan unik per menit, kelas = kelas mayoritas tiap ID
    t = d[d.track_id >= 0].copy()
    cls = t.groupby("track_id")["label"].agg(lambda s: s.mode().iloc[0]).to_dict()
    t["minute"] = (t.t_sec // 60).astype(int)
    per_min = []
    minutes = (fdf.t_sec // 60).astype(int)
    for m, nf in minutes.value_counts().sort_index().items():
        c = Counter(cls[x] for x in t[t.minute == m].track_id.unique())
        sec = nf * cfg["FRAME_EVERY_SEC"]
        row = {"minute": int(m), **{l: int(c[l]) for l in labels}, "total_kendaraan": int(sum(c.values())),
               "detik_terekam": round(float(sec), 1), "menit_penuh": bool(sec >= 55)}
        row["kendaraan_per_menit"] = round(row["total_kendaraan"] * 60 / max(sec, 1), 1) if sec >= 55 else None
        per_min.append(row)
    return win, per_min
