import hmac
import os
import tempfile
import threading
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(title="STCET College Assistant")
_upload_lock = threading.Lock()
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class StudentProfile(BaseModel):
    department: str | None = None
    semester: int | None = None
    admission_year: int | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    role: Literal["student", "teacher"] = "student"
    profile: StudentProfile | None = None


def require_backend_key(x_backend_key: str | None) -> None:
    backend_key = os.getenv("BACKEND_KEY")
    if not backend_key:
        raise HTTPException(
            status_code=503,
            detail="Backend key is not configured.",
        )
    if not x_backend_key or not hmac.compare_digest(x_backend_key, backend_key):
        raise HTTPException(status_code=403, detail="Backend access denied.")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat")
def chat(
    request: ChatRequest,
    x_backend_key: str | None = Header(default=None),
):
    if request.role == "teacher" or request.profile is not None:
        require_backend_key(x_backend_key)
    profile = request.profile.dict(exclude_none=True) if request.profile else None
    try:
        from app.assistant import assistant

        response = assistant(request.question, request.role, profile)
    except (FileNotFoundError, ImportError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"response": response}


@app.post("/documents/upload")
def upload_document(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1),
    department: str = Form(..., min_length=1),
    semester: str = Form(..., min_length=1),
    subject: str = Form(..., min_length=1),
    access: Literal["all", "teacher"] = Form("all"),
    uploaded_by: str | None = Form(None),
    category: str | None = Form(None),
    year: int | None = Form(None),
    x_backend_key: str | None = Header(default=None),
):
    require_backend_key(x_backend_key)
    filename = os.path.basename((file.filename or "").replace("\\", "/"))
    if Path(filename).suffix.lower() not in {".pdf", ".docx"}:
        raise HTTPException(status_code=422, detail="Only PDF and DOCX files are supported.")

    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 20 MB.")

    from ingest.build_store import build
    from ingest.uploads import add_file
    from app import retrieval

    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / filename
        path.write_bytes(content)
        try:
            with _upload_lock:
                result = add_file(
                    path,
                    title=title,
                    department=department,
                    semester=semester,
                    subject=subject,
                    category=category,
                    access=access,
                    uploaded_by=uploaded_by,
                    year=year,
                )
                build()
                retrieval.reset_store()
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except (FileNotFoundError, ImportError, RuntimeError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
    return {"status": "ok", **result}