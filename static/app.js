"use strict";

const byId = id => document.getElementById(id);
const editor = byId("editor");
const notes = byId("notes");
const descriptions = {
  A: "Permintaan ringkas dan sederhana",
  B: "Peran, tugas, dan konteks",
  C: "Instruksi lengkap dan terstruktur"
};
const sample = "Rapat tim Pustaka, 12 Oktober 2026. Kami sepakat membuka pendaftaran kelas menulis pada 20 Oktober dengan kuota 30 peserta. Naya menyiapkan poster paling lambat 15 Oktober. Bimo akan memperbarui formulir. Raka mengusulkan sesi kedua, tetapi belum disetujui. Siapa yang akan menjadi moderator masih perlu dibahas.";
const results = new Map();
const version = () => editor.elements.prompt.value;
const formatNumber = new Intl.NumberFormat("id-ID");
let jsonMode = false;
let busy = false;
let toastTimer;

function add(parent, tag, value, className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = value;
  parent.append(element);
  return element;
}

function list(parent, title, entries, empty) {
  add(parent, "h3", title);
  if (!entries.length) return add(parent, "p", empty);
  const ul = add(parent, "ul", "");
  for (const item of entries) add(ul, "li", item);
}

function render() {
  const data = results.get(version());
  byId("empty").hidden = Boolean(data) || busy;
  byId("pending").hidden = !busy;
  byId("actions").hidden = !data || busy;
  byId("result").hidden = !data || busy;
  byId("description").textContent = descriptions[version()];
  const summary = byId("summary");
  summary.replaceChildren();
  byId("json").textContent = "";
  if (!data || busy) return;
  byId("version").textContent = "Prompt " + version();
  byId("json").textContent = JSON.stringify(data, null, 2);
  add(summary, "p", data.ringkasan);
  list(summary, "Keputusan", data.keputusan, "Belum ada keputusan final.");
  add(summary, "h3", "Tindak lanjut");
  if (!data.tugas.length) add(summary, "p", "Tidak ada tugas aktif.");
  for (const task of data.tugas) {
    const row = add(summary, "div", task.pekerjaan, "task");
    add(row, "small", (task.penanggung_jawab || "Belum ditunjuk") +
      "  ·  " + (task.tenggat || "Tanpa tenggat"));
  }
  list(summary, "Pertanyaan terbuka", data.pertanyaan_terbuka, "Tidak ada pertanyaan terbuka.");
}

function selectView(showJSON) {
  jsonMode = showJSON;
  byId("json").hidden = !showJSON;
  byId("summary").hidden = showJSON;
  byId("pretty").setAttribute("aria-pressed", String(!showJSON));
  byId("raw").setAttribute("aria-pressed", String(showJSON));
}

function onEdit() {
  results.clear();
  byId("count").textContent = formatNumber.format(notes.value.length);
  byId("example").hidden = !!notes.value;
  byId("clear").hidden = !notes.value;
  byId("error").hidden = true;
  byId("status").textContent = "";
  selectView(false);
  render();
}

function fillNotes(value) {
  notes.value = value;
  onEdit();
  notes.focus();
}

async function analyze(event) {
  event.preventDefault();
  if (busy) return;
  const text = notes.value.trim();
  const error = byId("error");
  if (!text) {
    error.textContent = "Tulis catatan rapat atau gunakan contoh terlebih dahulu.";
    error.hidden = false;
    notes.focus();
    return;
  }
  const chosen = version();
  busy = true;
  error.hidden = true;
  for (const control of editor.elements) control.disabled = true;
  byId("submit").querySelector("span").textContent = "Merangkum…";
  render();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 60000);
  try {
    const response = await fetch("/analyze", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, prompt_version: chosen }), signal: controller.signal
    });
    const body = await response.json();
    if (!response.ok) {
      error.textContent = body.detail || "Gagal membuat ringkasan. Silakan ulangi.";
      error.hidden = false;
      return;
    }
    results.set(chosen, body);
    byId("status").textContent = "Ringkasan prompt " + chosen + " sudah tersedia.";
    if (window.matchMedia("(max-width: 760px)").matches) {
      byId("outcome").scrollIntoView({ block: "start" });
    }
  } catch {
    error.textContent = controller.signal.aborted
      ? "Waktu permintaan habis. Coba lagi."
      : "Server tidak merespons. Periksa koneksi dan jalankan kembali aplikasi.";
    error.hidden = false;
  } finally {
    clearTimeout(timer);
    busy = false;
    for (const control of editor.elements) control.disabled = false;
    byId("submit").querySelector("span").textContent = "Buat ringkasan";
    render();
  }
}

function exportText() {
  if (jsonMode) return byId("json").textContent;
  const data = results.get(version());
  const items = lines => lines.length ? lines.map(line => "- " + line).join("\n") : "Tidak ada.";
  const tasks = data.tugas.map(t => t.pekerjaan + " (" +
    (t.penanggung_jawab || "Belum ditunjuk") + ", " + (t.tenggat || "tanpa tenggat") + ")");
  return ["Ringkasan", data.ringkasan, "", "Keputusan", items(data.keputusan), "",
    "Tindak lanjut", items(tasks), "", "Pertanyaan terbuka", items(data.pertanyaan_terbuka)].join("\n");
}

function toast(message) {
  clearTimeout(toastTimer);
  byId("toast").textContent = message;
  byId("toast").hidden = false;
  toastTimer = setTimeout(() => { byId("toast").hidden = true; }, 3000);
}

byId("copy-result").onclick = async () => {
  try {
    await navigator.clipboard.writeText(exportText());
    toast("Hasil tersalin");
  } catch {
    toast("Akses salin ditolak. Gunakan tombol unduh.");
  }
};
byId("download-result").onclick = () => {
  const mime = jsonMode ? "application/json" : "text/plain";
  const url = URL.createObjectURL(new Blob([exportText()], {type: mime + ";charset=utf-8"}));
  const link = document.createElement("a");
  link.download = "notula-" + version() + (jsonMode ? ".json" : ".txt");
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
byId("guide").onclick = byId("explain").onclick = () => byId("dialog").showModal();
byId("close-guide").onclick = () => byId("dialog").close();
byId("example").onclick = () => fillNotes(sample);
byId("clear").onclick = () => fillNotes("");
byId("pretty").onclick = () => selectView(false);
byId("raw").onclick = () => selectView(true);
notes.addEventListener("input", onEdit);
notes.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
    e.preventDefault();
    editor.requestSubmit();
  }
});
editor.addEventListener("change", e => {
  if (e.target.name === "prompt") {
    byId("error").hidden = true;
    render();
  }
});
editor.addEventListener("submit", analyze);
onEdit();
