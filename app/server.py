from __future__ import annotations

import logging
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import get_settings
from .rag import RagAuthenticationError, RagConfigurationError, VectorlessRagService

load_dotenv()

log_dir = Path(__file__).resolve().parent.parent / "logs"
log_dir.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    handlers=[
        logging.FileHandler(log_dir / "app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("vectorless_rag")

settings = get_settings()
rag_service = VectorlessRagService(settings)

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

static_dir = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=static_dir), name="static")


class AskRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    doc_id: str = Field(min_length=1)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(static_dir / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@app.get("/api/credentials")
def credentials() -> dict[str, str]:
    try:
        return rag_service.check_llm_credentials()
    except RagConfigurationError as exc:
        logger.exception("Credential check configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RagAuthenticationError as exc:
        logger.warning("Credential check failed: %s", exc)
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)) -> dict[str, object]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Upload a PDF file.")

    safe_name = Path(file.filename).name
    target = settings.upload_dir / f"{uuid4().hex}-{safe_name}"
    target.write_bytes(await file.read())

    try:
        result = rag_service.upload_document(target)
    except RagConfigurationError as exc:
        logger.exception("Document upload configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Document upload failed")
        raise HTTPException(status_code=502, detail=f"Document upload failed: {exc}") from exc

    return {"doc_id": result["doc_id"], "filename": safe_name}


@app.get("/api/documents/{doc_id}/tree")
def document_tree(doc_id: str) -> dict[str, object]:
    try:
        tree = rag_service.get_tree(doc_id)
    except RagConfigurationError as exc:
        logger.exception("Tree fetch configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Tree fetch failed")
        raise HTTPException(status_code=502, detail=f"Tree fetch failed: {exc}") from exc

    return {"doc_id": doc_id, "tree": tree}


@app.post("/api/ask")
def ask(request: AskRequest) -> dict[str, object]:
    try:
        result = rag_service.answer(request.query, request.doc_id)
    except RagConfigurationError as exc:
        logger.exception("Answer generation configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except RagAuthenticationError as exc:
        logger.warning("Answer generation authentication failed: %s", exc)
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Answer generation failed")
        raise HTTPException(status_code=502, detail=f"Answer generation failed: {exc}") from exc

    return {
        "answer": result.answer,
        "thinking": result.thinking,
        "node_ids": result.node_ids,
        "sections": result.sections,
    }


@app.post("/api/ask-form")
def ask_form(query: str = Form(...), doc_id: str = Form(...)) -> dict[str, object]:
    return ask(AskRequest(query=query, doc_id=doc_id))
