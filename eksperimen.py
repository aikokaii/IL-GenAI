"""Jalankan melalui FastAPI. Setiap kasus mengirim satu permintaan ke Gemini."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from main import MODEL, app
from prompts import PROMPTS

RAPAT = (
    "Rapat tim Pustaka, 12 Oktober 2026. Kami sepakat membuka pendaftaran kelas "
    "menulis pada 20 Oktober dengan kuota 30 peserta. Naya menyiapkan poster "
    "paling lambat 15 Oktober. Bimo akan memperbarui formulir. "
    "Raka mengusulkan sesi kedua, tetapi belum disetujui. "
    "Siapa yang akan menjadi moderator masih perlu dibahas."
)
KOREKSI = (
    "Catatan rapat pameran. Rencana awal: Tio mengirim undangan pada Senin. "
    "Koreksi akhir: tugas Tio dibatalkan. Undangan sudah dikirim panitia tadi pagi. "
    "Tim sepakat tetap memakai aula. Papan petunjuk perlu dipasang sebelum Jumat, "
    "belum ada yang ditunjuk. Belum diputuskan apakah perlu menyewa proyektor."
)
KASUS = [(versi, RAPAT) for versi in "ABC"] + [("A", KOREKSI), ("C", KOREKSI)]


def run():
    path = Path(__file__).with_name("hasil_uji.json")
    results = []
    with TestClient(app) as client:
        for version, text in KASUS:
            body = {"text": text, "prompt_version": version}
            response = client.post("/analyze", json=body)
            if response.status_code != 200:
                raise SystemExit(f"Prompt {version} | HTTP {response.status_code} | {response.json()['detail']}")
            results.append({
                "model": MODEL, "request": body, "system_prompt": PROMPTS[version],
                "response": response.json(),
            })
            path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"{len(results)}/{len(KASUS)} | Prompt {version} | hasil tersimpan", flush=True)


if __name__ == "__main__":
    run()
