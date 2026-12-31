"""FastAPI conversion server for DocConvert Studio.

Features:
- Serves responsive PWA frontend at /
- Single & batch conversion API (/api/convert, /api/batch)
- PDF merge API (/api/merge)
- Login & data sync API (/api/auth/register, /api/auth/login, /api/sync)
- Security: extension allowlist, size limit, UUID storage, path traversal guard
- Automatic file cleanup background task
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import socket
import time
import uuid
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Any, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Header, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .converter import convert_file, merge_pdfs

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "server" / "data"
UPLOAD_DIR = BASE_DIR / "server" / "tmp_uploads"
OUTPUT_DIR = BASE_DIR / "server" / "tmp_outputs"

for d in (DATA_DIR, UPLOAD_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

USERS_FILE = DATA_DIR / "users.json"
ALLOWED_EXTENSIONS = {
    ".pdf", ".hwpx", ".hwp", ".docx", ".xlsx", ".pptx",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".txt", ".md", ".csv",
}
MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB
DEFAULT_RETENTION_MINUTES = 30

# In-memory token store (persisted across requests while server runs)
ACTIVE_TOKENS: Dict[str, str] = {}
DOWNLOAD_REGISTRY: Dict[str, Dict[str, Any]] = {}


def _load_users() -> Dict[str, Any]:
    if not USERS_FILE.exists():
        return {}
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_users(users: Dict[str, Any]) -> None:
    USERS_FILE.write_text(json.dumps(users, ensure_ascii=False, indent=2), encoding="utf-8")


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def cleanup_expired_files(max_age_minutes: int = DEFAULT_RETENTION_MINUTES) -> int:
    cutoff = time.time() - max(1, max_age_minutes) * 60
    removed = 0
    for folder in (UPLOAD_DIR, OUTPUT_DIR):
        for p in folder.iterdir():
            if p.is_file() and p.stat().st_mtime < cutoff:
                try:
                    p.unlink()
                    removed += 1
                except Exception:
                    pass
    expired_keys = [
        k for k, v in DOWNLOAD_REGISTRY.items() if v.get("created_at", 0) < cutoff
    ]
    for k in expired_keys:
        DOWNLOAD_REGISTRY.pop(k, None)
    return removed


async def _cleanup_loop():
    while True:
        await asyncio.sleep(300)
        cleanup_expired_files(DEFAULT_RETENTION_MINUTES)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="DocConvert Studio API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AuthPayload(BaseModel):
    email: str
    password: str
    name: Optional[str] = None


class SyncPayload(BaseModel):
    history: List[Dict[str, Any]] = []
    settings: Dict[str, Any] = {}


def _require_user(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    token = authorization.replace("Bearer ", "", 1).strip()
    email = ACTIVE_TOKENS.get(token)
    if not email:
        raise HTTPException(status_code=401, detail="세션이 만료되었습니다. 다시 로그인해 주세요.")
    return email


def _validate_upload(upload: UploadFile) -> str:
    ext = Path(upload.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 파일 형식입니다: {ext or '없음'}")
    return ext


async def _save_upload_temp(upload: UploadFile) -> Path:
    ext = _validate_upload(upload)
    content = await upload.read()
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="파일 크기는 최대 50MB까지 허용됩니다.")
    dest = UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    dest.write_bytes(content)
    return dest


@app.get("/api/health")
async def health():
    ip = _get_lan_ip()
    return {
        "status": "ok",
        "lan_ip": ip,
        "mobile_url": f"http://{ip}:8000",
        "retention_minutes": DEFAULT_RETENTION_MINUTES,
        "max_file_mb": MAX_FILE_BYTES // (1024 * 1024),
        "supported_formats": sorted(ALLOWED_EXTENSIONS),
    }


@app.post("/api/convert")
async def api_convert(
    file: UploadFile = File(...),
    target_format: str = Form(...),
    page_range: str = Form(""),
    rotation: int = Form(0),
    optimize: str = Form("balanced"),
    ocr: bool = Form(False),
    ocr_lang: str = Form("kor+eng"),
    detect_tables: bool = Form(True),
    preserve_layout: bool = Form(False),
    ai_ocr: bool = Form(False),
    gemini_api_key: str = Form(""),
):
    temp_in = await _save_upload_temp(file)
    job_id = uuid.uuid4().hex
    job_out_dir = OUTPUT_DIR / job_id
    job_out_dir.mkdir(parents=True, exist_ok=True)
    orig_size = temp_in.stat().st_size

    try:
        res = convert_file(
            input_path=str(temp_in),
            target_format=target_format,
            output_dir=str(job_out_dir),
            original_name=file.filename or "document",
            options={
                "page_range": page_range,
                "rotation": rotation,
                "optimize": optimize,
                "ocr": ocr,
                "ocr_lang": ocr_lang,
                "detect_tables": detect_tables,
                "preserve_layout": preserve_layout,
                "ai_ocr": ai_ocr,
                "gemini_api_key": gemini_api_key,
            },
        )
        DOWNLOAD_REGISTRY[job_id] = {
            "path": res["path"],
            "filename": res["filename"],
            "created_at": time.time(),
        }
        return {
            "job_id": job_id,
            "original_name": file.filename,
            "output_name": res["filename"],
            "original_size": orig_size,
            "output_size": res["size"],
            "target_format": target_format,
            "download_url": f"/api/download/{job_id}",
            "notes": res["notes"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"변환 중 오류 발생: {exc}")
    finally:
        if temp_in.exists():
            try:
                temp_in.unlink()
            except Exception:
                pass


@app.post("/api/batch")
async def api_batch(
    files: List[UploadFile] = File(...),
    target_format: str = Form(...),
    page_range: str = Form(""),
    rotation: int = Form(0),
    optimize: str = Form("balanced"),
    ocr: bool = Form(False),
    ocr_lang: str = Form("kor+eng"),
    detect_tables: bool = Form(True),
    preserve_layout: bool = Form(False),
    ai_ocr: bool = Form(False),
    gemini_api_key: str = Form(""),
):
    if not files:
        raise HTTPException(status_code=400, detail="파일을 선택해 주세요.")
    job_id = uuid.uuid4().hex
    job_out_dir = OUTPUT_DIR / job_id
    job_out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    errors = []

    for upload in files:
        temp_in = await _save_upload_temp(upload)
        try:
            res = convert_file(
                input_path=str(temp_in),
                target_format=target_format,
                output_dir=str(job_out_dir),
                original_name=upload.filename or "document",
                options={
                    "page_range": page_range,
                    "rotation": rotation,
                    "optimize": optimize,
                    "ocr": ocr,
                    "ocr_lang": ocr_lang,
                    "detect_tables": detect_tables,
                    "preserve_layout": preserve_layout,
                    "ai_ocr": ai_ocr,
                    "gemini_api_key": gemini_api_key,
                },
            )
            results.append(res)
        except Exception as exc:
            errors.append({"file": upload.filename, "error": str(exc)})
        finally:
            if temp_in.exists():
                try:
                    temp_in.unlink()
                except Exception:
                    pass

    if not results:
        raise HTTPException(status_code=400, detail={"message": "변환된 파일이 없습니다.", "errors": errors})

    zip_name = f"batch_{target_format}_{time.strftime('%Y%m%d_%H%M%S')}.zip"
    zip_path = OUTPUT_DIR / f"{job_id}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for r in results:
            zf.write(r["path"], arcname=r["filename"])

    DOWNLOAD_REGISTRY[job_id] = {
        "path": str(zip_path),
        "filename": zip_name,
        "created_at": time.time(),
    }
    return {
        "job_id": job_id,
        "output_name": zip_name,
        "output_size": zip_path.stat().st_size,
        "count": len(results),
        "errors": errors,
        "download_url": f"/api/download/{job_id}",
    }


@app.post("/api/merge")
async def api_merge(
    files: List[UploadFile] = File(...),
    optimize: str = Form("balanced"),
    output_name: str = Form("merged.pdf"),
):
    if len(files) < 2:
        raise HTTPException(status_code=400, detail="PDF 병합은 최소 2개 파일이 필요합니다.")
    temp_paths: List[Path] = []
    job_id = uuid.uuid4().hex
    safe_name = Path(output_name).stem or "merged"
    final_name = f"{safe_name}.pdf"
    out_path = OUTPUT_DIR / f"{job_id}.pdf"
    try:
        for f in files:
            p = await _save_upload_temp(f)
            if p.suffix.lower() != ".pdf":
                raise HTTPException(status_code=400, detail=f"PDF 파일만 병합할 수 있습니다: {f.filename}")
            temp_paths.append(p)
        res = merge_pdfs([str(p) for p in temp_paths], str(out_path), optimize=optimize)
        DOWNLOAD_REGISTRY[job_id] = {
            "path": str(out_path),
            "filename": final_name,
            "created_at": time.time(),
        }
        return {
            "job_id": job_id,
            "output_name": final_name,
            "pages": res["pages"],
            "output_size": res["size"],
            "download_url": f"/api/download/{job_id}",
        }
    finally:
        for p in temp_paths:
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass


@app.get("/api/download/{job_id}")
async def api_download(job_id: str):
    item = DOWNLOAD_REGISTRY.get(job_id)
    if not item or not os.path.exists(item["path"]):
        raise HTTPException(status_code=404, detail="파일이 만료되었거나 존재하지 않습니다.")
    return FileResponse(item["path"], filename=item["filename"])


@app.delete("/api/cleanup")
async def api_cleanup():
    removed = cleanup_expired_files(max_age_minutes=0)
    return {"removed": removed, "message": "임시 파일을 모두 정리했습니다."}


@app.post("/api/auth/register")
async def api_register(payload: AuthPayload):
    email = payload.email.strip().lower()
    if "@" not in email or len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="유효한 이메일과 4자 이상 비밀번호를 입력하세요.")
    users = _load_users()
    if email in users:
        raise HTTPException(status_code=409, detail="이미 가입된 이메일입니다.")
    salt = secrets.token_hex(16)
    users[email] = {
        "email": email,
        "name": (payload.name or email.split("@")[0]).strip(),
        "salt": salt,
        "password_hash": _hash_password(payload.password, salt),
        "history": [],
        "settings": {},
    }
    _save_users(users)
    token = secrets.token_urlsafe(32)
    ACTIVE_TOKENS[token] = email
    return {"token": token, "user": {"email": email, "name": users[email]["name"]}}


@app.post("/api/auth/login")
async def api_login(payload: AuthPayload):
    email = payload.email.strip().lower()
    users = _load_users()
    user = users.get(email)
    if not user or user["password_hash"] != _hash_password(payload.password, user["salt"]):
        raise HTTPException(status_code=401, detail="이메일 또는 비밀번호가 올바르지 않습니다.")
    token = secrets.token_urlsafe(32)
    ACTIVE_TOKENS[token] = email
    return {
        "token": token,
        "user": {"email": email, "name": user["name"]},
        "history": user.get("history", []),
        "settings": user.get("settings", {}),
    }


@app.get("/api/sync")
async def api_get_sync(authorization: Optional[str] = Header(None)):
    email = _require_user(authorization)
    users = _load_users()
    user = users.get(email, {})
    return {
        "email": email,
        "name": user.get("name", email),
        "history": user.get("history", []),
        "settings": user.get("settings", {}),
    }


@app.post("/api/sync")
async def api_post_sync(payload: SyncPayload, authorization: Optional[str] = Header(None)):
    email = _require_user(authorization)
    users = _load_users()
    if email not in users:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다.")
    users[email]["history"] = payload.history[:200]
    users[email]["settings"] = payload.settings
    _save_users(users)
    return {"status": "synced", "history_count": len(users[email]["history"])}


# Serve PWA frontend
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


@app.get("/manifest.json")
async def manifest():
    return FileResponse(str(FRONTEND_DIR / "manifest.json"), media_type="application/manifest+json")


@app.get("/sw.js")
async def sw():
    return FileResponse(str(FRONTEND_DIR / "sw.js"), media_type="application/javascript")


@app.get("/styles.css")
async def styles():
    return FileResponse(str(FRONTEND_DIR / "styles.css"), media_type="text/css")


@app.get("/app.js")
async def app_js():
    return FileResponse(str(FRONTEND_DIR / "app.js"), media_type="application/javascript")


@app.get("/icons/{icon_name}")
async def icons(icon_name: str):
    target = (FRONTEND_DIR / "icons" / icon_name).resolve()
    if not str(target).startswith(str((FRONTEND_DIR / "icons").resolve())) or not target.exists():
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return FileResponse(str(target))
