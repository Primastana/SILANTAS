(() => {
  const el = document.getElementById("intro");
  if (!el) return;

  let pernah = false;
  try {
    pernah = sessionStorage.getItem("introSelesai");
  } catch (error) {
    // Penyimpanan sesi tidak tersedia.
  }

  if (pernah || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    el.remove();
    return;
  }

  const tutup = () => {
    try {
      sessionStorage.setItem("introSelesai", "1");
    } catch (error) {
      // Tetap tutup intro meskipun penyimpanan sesi gagal.
    }

    el.classList.add("selesai");
    setTimeout(() => el.remove(), 700);
  };

  el.onclick = tutup;
  setTimeout(tutup, 3200);
})();

const $ = s => document.querySelector(s);
const LV = ["lancar", "padat", "macet"], COL = {lancar: "#16a34a", padat: "#f59e0b", macet: "#dc2626"};
const esc = v => String(v ?? "-").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const charts = {};
let apiKeyRequired = false;

async function api(path, opt = {}) {
  opt.headers = {...(opt.headers || {})};
  if (opt.method && apiKeyRequired) {
    let k = sessionStorage.getItem("apiKey") || prompt("Masukkan API key:") || "";
    sessionStorage.setItem("apiKey", k); opt.headers["X-API-Key"] = k;
  }
  const r = await fetch(path, opt), j = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401) sessionStorage.removeItem("apiKey");
    throw new Error(typeof j.detail === "string" ? j.detail : `Permintaan gagal (${r.status})`);
  }
  return j;
}
function chart(id, cfg) {
  charts[id]?.destroy();
  cfg.options = {responsive: true, maintainAspectRatio: false, animation: false, ...(cfg.options || {})};
  charts[id] = new Chart($("#" + id), cfg);
}
const badge = l => `<span class="badge ${LV.includes(l) ? l : ""}">${esc(l)}</span>`;

async function loadDashboard() {
  const s = await api("/api/stats"), r = s.ringkasan;
  $("#kpis").innerHTML = [["Video dianalisis", r.jumlah_video], ["Total durasi (menit)", r.total_menit],
    ["Kendaraan terlacak", r.kendaraan_terlacak], ["Rata-rata PCE", r.rata2_pce]]
    .map(([k, v]) => `<div class="kpi"><small>${k}</small><b>${esc(v)}</b></div>`).join("");
  chart("c-dist", {type: "doughnut", data: {labels: LV, datasets: [{data: LV.map(l => s.distribusi[l] || 0), backgroundColor: LV.map(l => COL[l])}]}});
  chart("c-lokasi", {type: "bar", data: {labels: s.lokasi.map(x => x.lokasi), datasets: [{label: "PCE rata-rata", data: s.lokasi.map(x => x.rata2_pce), backgroundColor: "#175cd3"}]},
    options: {indexAxis: "y", plugins: {legend: {display: false}}}});
  const j = s.jam_sibuk, fmt = h => String(h).padStart(2, "0") + ".00";
  $("#jam-kosong").hidden = !!j.length; $("#jam-wrap").hidden = !j.length;
  if (j.length) chart("c-jam", {type: "bar", data: {labels: j.map(x => fmt(x.jam)), datasets: [{label: "PCE rata-rata (warna = tingkat)", data: j.map(x => x.rata2_pce), backgroundColor: j.map(x => COL[x.tingkat])}]}});
  $("#rekomendasi").innerHTML = j.length ? `<div class="scroll"><table><thead><tr><th>Jam</th><th>Tingkat</th><th>% jendela macet</th><th>Petugas</th><th>Tindakan</th></tr></thead><tbody>${
    j.map(x => `<tr><td>${fmt(x.jam)}</td><td>${badge(x.tingkat)}</td><td>${x.persen_macet}%</td><td><b>${x.petugas}</b></td><td>${esc(x.aksi)}</td></tr>`).join("")}</tbody></table></div>`
    : `<p class="muted">Rekomendasi muncul setelah ada data dengan waktu rekam.</p>`;
}

async function showResult(id) {
  const v = await api("/api/videos/" + encodeURIComponent(id));
  $("#hasil").innerHTML = `<h3>${esc(v.lokasi)} ${badge(v.tingkat_kepadatan)}</h3>
   <p class="muted">Durasi ${esc(v.durasi_detik)} detik · ${esc(v.kendaraan_unik)} kendaraan terlacak · PCE rata-rata ${esc(v.rata2_pce)} · Metode: ${esc(v.metode)}</p>
   ${v.preview?.startsWith("data:image/jpeg;base64,") ? `<img class="preview" src="${esc(v.preview)}" alt="Contoh hasil deteksi (objek dipikselasi)">` : ""}
   <h3>Jumlah objek per menit</h3>
   <div class="scroll"><table><thead><tr><th>Menit ke-</th><th>Terekam</th><th>Mobil</th><th>Motor</th><th>Bus</th><th>Truk</th><th>Total</th><th>Tingkat</th></tr></thead><tbody>${
   (v.per_menit || []).map(m => `<tr><td>${m.minute + 1}</td><td>${Math.round(m.detik_terekam)} dtk</td><td>${m.mobil}</td><td>${m.motor}</td><td>${m.bus}</td><td>${m.truk}</td><td><b>${m.total_kendaraan}</b></td><td>${m.tingkat_kepadatan ? badge(m.tingkat_kepadatan) : "-"}</td></tr>`).join("")}</tbody></table></div>
   <h3 style="margin-top:20px">Kepadatan per 2 detik</h3><div class="chart"><canvas id="c-win"></canvas></div>
   <h3 style="margin-top:20px">Arah gerak (optical flow)</h3><div class="chart"><canvas id="c-arah"></canvas></div>`;
  chart("c-win", {type: "bar", data: {labels: v.jendela.map(w => Math.round(w.t_start) + "s"), datasets: [{label: "PCE (warna = prediksi)", data: v.jendela.map(w => w.pce), backgroundColor: v.jendela.map(w => COL[w.label])}]}});
  const D = ["E","NE","N","NW","W","SW","S","SE"], N = ["Kanan","Kanan atas","Atas","Kiri atas","Kiri","Kiri bawah","Bawah","Kanan bawah"];
  chart("c-arah", {type: "radar", data: {labels: N, datasets: [{label: "% gerak", data: D.map(d => +(100 * (v.arah_dominan_share?.[d] || 0)).toFixed(1)), borderColor: "#175cd3", backgroundColor: "#175cd322"}]}});
}

$("#form").addEventListener("submit", async e => {
  e.preventDefault();
  const btn = e.target.querySelector("button"), p = $("#progress");
  const show = (pct, t) => { p.hidden = false; p.querySelector("i").style.width = pct + "%"; p.querySelector("span").textContent = t; };
  btn.disabled = true; $("#error").textContent = ""; show(0, "Mengunggah...");
  try {
    const {job_id} = await api("/api/predict", {method: "POST", body: new FormData(e.target)});
    for (;;) {
      await new Promise(r => setTimeout(r, 2000));
      const j = await api("/api/jobs/" + job_id);
      if (j.status === "gagal") throw new Error(j.error);
      if (j.status === "selesai") break;
      show(j.progress, j.status === "antre" ? "Menunggu antrean..." : `Menganalisis video... ${j.progress}%`);
    }
    p.hidden = true; await showResult(job_id);
  } catch (err) { p.hidden = true; $("#error").textContent = err.message; }
  btn.disabled = false;
});

async function loadData() {
  const {data} = await api("/api/videos?limit=200");
  $("#rows").innerHTML = data.length ? data.map(v => `<tr><td>${esc(v.lokasi)}</td><td>${esc(v.waktu_rekam?.replace("T", " "))}</td><td>${esc(v.durasi_detik)} s</td><td>${esc(v.kendaraan_unik)}</td><td>${esc(v.rata2_pce)}</td><td>${badge(v.tingkat_kepadatan)}</td><td>${esc(v.metode)}</td>
    <td data-id="${esc(v.video_id)}"><button class="small" data-act="lihat">Lihat</button><button class="small" data-act="waktu">Isi waktu</button><button class="small" data-act="hapus">Hapus</button></td></tr>`).join("")
    : `<tr><td colspan="8" class="muted">Belum ada data.</td></tr>`;
}
$("#rows").addEventListener("click", async e => {
  const act = e.target.dataset.act; if (!act) return;
  const id = e.target.parentElement.dataset.id, url = "/api/videos/" + encodeURIComponent(id);
  try {
    if (act === "lihat") { open_("analisis"); await showResult(id); }
    if (act === "hapus" && confirm("Hapus data video ini?")) { await api(url, {method: "DELETE"}); loadData(); }
    if (act === "waktu") {
      const t = prompt("Waktu rekam (contoh: 2026-12-17 08:30)"); if (!t) return;
      await api(url, {method: "PATCH", headers: {"Content-Type": "application/json"}, body: JSON.stringify({waktu_rekam: t.replace(" ", "T")})}); loadData();
    }
  } catch (err) { alert(err.message); }
});

async function loadEval() {
  const e = await api("/api/evaluasi"), el = $("#evaluasi");
  if (!e.metrik && !e.preprocessing) { el.innerHTML = `<div class="card"><p class="muted">Belum ada data evaluasi. Jalankan <code>python -m scripts.import_colab "folder_hasil"</code>.</p></div>`; return; }
  const table = rows => { const k = Object.keys(rows[0]); return `<div class="scroll"><table><thead><tr>${k.map(x => `<th>${esc(x)}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${k.map(x => `<td>${esc(r[x])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`; };
  let h = "";
  if (e.metrik) h += `<div class="card"><h3>Perbandingan model (${esc(e.metrik.n_latih)} latih, ${esc(e.metrik.n_uji)} uji, split ${esc(e.metrik.split)})</h3>${table(e.metrik.perbandingan)}<div class="chart" style="margin-top:16px"><canvas id="c-model"></canvas></div></div>`;
  const cm = Object.entries(e.confusion || {});
  if (cm.length) h += `<div class="card"><h3>Confusion matrix (data uji; baris = label, kolom = prediksi)</h3><div class="cm">${cm.map(([n, m]) => `<div><b>${esc(n)}</b><table><tr><th></th>${LV.map(l => `<th>${l}</th>`).join("")}</tr>${m.map((r, i) => `<tr><th>${LV[i]}</th>${r.map(x => `<td style="background:rgba(23,92,211,${x / (Math.max(...m.flat()) || 1) * .55})">${x}</td>`).join("")}</tr>`).join("")}</table></div>`).join("")}</div></div>`;
  if (e.preprocessing?.length) h += `<div class="card"><h3>Evaluasi preprocessing (sebelum-sesudah)</h3>${table(e.preprocessing)}</div>`;
  el.innerHTML = h;
  if (e.metrik) { const p = e.metrik.perbandingan, M = ["Akurasi", "Presisi (macro)", "Recall (macro)", "F1 (macro)"], C = ["#175cd3", "#53b1fd", "#7a5af8", "#101828"];
    chart("c-model", {type: "bar", data: {labels: p.map(x => x.Model), datasets: M.map((m, i) => ({label: m, data: p.map(x => x[m]), backgroundColor: C[i]}))}, options: {scales: {y: {min: 0, max: 1}}}}); }
}

const loaders = {dashboard: loadDashboard, data: loadData, model: loadEval};
function open_(t) {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("active", x.id === "tab-" + t));
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("active", x.dataset.tab === t));
  location.hash = t;
  loaders[t]?.().catch(err => console.error(err));
}
document.querySelectorAll("nav button").forEach(b => b.onclick = () => open_(b.dataset.tab));
api("/api/health").then(h => {
  apiKeyRequired = h.api_key_aktif;
  $("#health").textContent = `MongoDB: ${h.mongodb ? "terhubung" : "terputus"} · Model: ${h.model || "belum dipasang"}`;
}).catch(() => $("#health").textContent = "API tidak merespons");
open_(["dashboard", "analisis", "data", "model"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "dashboard");
