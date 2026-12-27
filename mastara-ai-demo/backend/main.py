
import json
import os
from typing import List

import uvicorn
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi import Depends, Header
from backend.accounts import require
from backend.uploads import validate, LIMIT, PDF_LOCK

from backend.pdf_parser import extract_text_from_pdf
from backend.extractor import OLLAMA_MODEL
from modules.m1_extraction.service import ExtractionError, process_pdf

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

app = FastAPI(
    title="MASTARA AI - Module M1",
    description="Extraction intelligente des procédures administratives marocaines depuis des PDF.",
    version="1.1.0"
)

def admin(authorization: str = Header("")):
    try:
        if not authorization.startswith("Bearer "):
            raise PermissionError
        require(authorization[7:], "admin")
    except PermissionError:
        raise HTTPException(403, "Accès administrateur requis.") from None


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "module": "M1 - PDF Procedure Extraction",
        "model": OLLAMA_MODEL,
        "deployment": "local",
        "ocr_support": True
    }


def process_single_file(file_bytes: bytes, filename: str) -> dict:
    """Traite un PDF ; les erreurs métier deviennent des erreurs HTTP."""

    try:
        return process_pdf(file_bytes, filename)
    except ExtractionError as error:
        raise HTTPException(
            status_code=error.status_code,
            detail=str(error)
        )


@app.post("/extract", dependencies=[Depends(admin)])
async def extract_from_pdf(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read(LIMIT + 1)
        return process_single_file(file_bytes, file.filename)

    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=500,
            detail="LLM returned malformed JSON."
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail="Extraction failed"
        )


@app.post("/extract-batch", dependencies=[Depends(admin)])
async def extract_batch(files: List[UploadFile] = File(...)):

    if not files:
        raise HTTPException(
            status_code=400,
            detail="No files provided"
        )

    if len(files) > 20:
        raise HTTPException(
            status_code=400,
            detail="Maximum 20 files per batch"
        )

    results = []
    successful = 0
    failed = 0

    for file in files:
        try:
            file_bytes = await file.read(LIMIT + 1)
            result = process_single_file(file_bytes, file.filename)
            results.append(result)
            successful += 1

        except Exception as e:
            results.append({
                "success": False,
                "filename": file.filename,
                "error": e.detail if isinstance(e, HTTPException) else "Extraction impossible"
            })
            failed += 1

    return {
        "batch_complete": True,
        "total_files": len(files),
        "successful": successful,
        "failed": failed,
        "results": results
    }


@app.post("/extract-text", dependencies=[Depends(admin)])
async def extract_text_only(file: UploadFile = File(...)):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported"
        )

    file_bytes = await file.read(LIMIT + 1)
    try:
        validate(file.filename, file_bytes, pdf_only=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    with PDF_LOCK:
        doc = extract_text_from_pdf(file_bytes)

    return {
        "filename": file.filename,
        "text": doc["text"],
        "pages_processed": doc["pages_processed"],
        "pages_ocr": doc["pages_ocr"],
        "character_count": doc["character_count"],
        "extraction_method": doc["extraction_method"],
        "page_methods": doc["page_methods"]
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
