"""Notula • API ringkasan rapat dan halaman web lokal."""

import os
from pathlib import Path
from typing import Annotated, Literal

import httpx
import httpx2
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from prompts import PROMPTS

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.1-flash-lite"
app = FastAPI(
    title="Notula",
    description="Ubah catatan rapat menjadi keputusan dan tugas tim dengan Gemini.",
    version="1.0.0",
)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(
        min_length=1, max_length=8000,
        examples=["Tim sepakat merilis fitur pada Jumat. Rina menulis panduan hari Kamis."],
    )
    prompt_version: Literal["A", "B", "C"] = "C"


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Task(BaseModel):
    pekerjaan: Text
    penanggung_jawab: Text | None
    tenggat: Text | None


class Minutes(BaseModel):
    ringkasan: Text
    keputusan: list[Text]
    tugas: list[Task]
    pertanyaan_terbuka: list[Text]


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    # Jangan sertakan catatan pengguna dalam respons error.
    error = exc.errors()[0]
    message = "Kirim objek JSON dengan field text dan prompt_version opsional."
    if error["loc"][-1:] == ("text",):
        message = "Isi catatan rapat dengan 1 sampai 8.000 karakter."
    elif error["loc"][-1:] == ("prompt_version",):
        message = "Pilih versi prompt A, B, atau C."
    return JSONResponse(status_code=422, content={"detail": message})


def generate_minutes(data: AnalyzeRequest) -> Minutes:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise HTTPException(503, "Isi GEMINI_API_KEY di .env lalu mulai ulang server.")

    options = types.HttpOptions(
        timeout=45_000, retry_options=types.HttpRetryOptions(attempts=1),
    )
    config = types.GenerateContentConfig(
        system_instruction=PROMPTS[data.prompt_version],
        response_mime_type="application/json",
        response_json_schema=Minutes.model_json_schema(),
        max_output_tokens=4096,
    )
    try:
        with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
            result = client.models.generate_content(
                model=MODEL, contents=data.text, config=config,
            )
        if not result.text:
            raise HTTPException(502, "Gemini tidak mengembalikan teks. Periksa catatan, lalu coba lagi.")
        return Minutes.model_validate_json(result.text)
    except errors.APIError as exc:
        # Pesan asli provider bisa memuat informasi sensitif.
        if exc.code == 429:
            raise HTTPException(429, "Batas pemakaian Gemini tercapai. Cek kuota atau coba lagi nanti.") from None
        if exc.code in (400, 401, 403, 404):
            raise HTTPException(503, "Gemini menolak permintaan. Periksa kunci API, akses model, dan konfigurasi.") from None
        raise HTTPException(502, "Gemini sedang bermasalah. Coba beberapa saat lagi.") from None
    except (httpx.TimeoutException, httpx2.TimeoutException, TimeoutError):
        raise HTTPException(504, "Gemini terlalu lama merespons. Coba lagi atau persingkat catatan.") from None
    except (httpx.HTTPError, httpx2.HTTPError, OSError):
        raise HTTPException(502, "Gagal terhubung ke Gemini. Periksa koneksi internet.") from None
    except (ValidationError, ValueError):
        raise HTTPException(502, "Format hasil Gemini tidak lengkap. Silakan coba lagi.") from None


@app.post("/analyze", response_model=Minutes, summary="Rangkum catatan rapat")
def analyze(data: AnalyzeRequest) -> Minutes:
    return generate_minutes(data)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
