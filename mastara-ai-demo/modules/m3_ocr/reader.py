from datetime import date
from hashlib import sha256
from io import BytesIO
import time
from typing import Literal

import fitz
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from .engine import recognize
from .text import classify, fields, script_hint, normalize

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 16_000_000
MAX_PAGES = 12


class Page(BaseModel):
    page: int
    method: Literal["native","ocr","native+ocr","none"] = "none"
    text: str = ""
    script: str | None = None
    language: str | None = None
    confidence: float | None = Field(default=None,ge=0,le=100)
    rotation_ccw: int = 0
    candidates: list[str] = Field(default_factory=list)
    document_id: str | None = None
    fields: dict[str,str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    review_required: bool = True


class Result(BaseModel):
    pages: list[Page] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    possible_starts: list[int] = Field(default_factory=list)
    duplicate_of: int | None = None
    review_required: bool = True


def evaluate(p, reference):
    p.script = script_hint(p.text.replace("DOCUMENT FICTIF - TEST",""))
    if p.script=="ara":
        p.language = "ara"
    elif p.script=="latin" and any(x in normalize(p.text) for x in
            ("carte nationale", "carte de sejour", "certificat de residence", "date de delivrance")):
        p.language = "fra"
    p.candidates = classify(p.text)
    if len(p.candidates)>1:
        p.warnings.append("ambiguous_content")
    elif not p.candidates:
        p.warnings.append("unknown_type" if p.text.strip() else "no_readable_text")
    elif not p.errors and "low_confidence" not in p.warnings:
        p.document_id = p.candidates[0]
    if len(p.candidates)<=1:
        p.fields,alerts = fields(p.text)
        p.warnings.extend(alerts)
    if p.document_id in ("carte_identite","carte_sejour","passeport") and not p.fields.get("expires_on"):
        p.warnings.append("expiry_unknown")
    if "expires_on" in p.fields and p.fields.get("issued_on","") > p.fields["expires_on"]:
        p.warnings.append("date_conflict")
    if reference and p.fields.get("expires_on") and date.fromisoformat(p.fields["expires_on"]) < reference:
        p.warnings.append("expired_on_reference")
    p.warnings = list(dict.fromkeys(p.warnings))
    p.review_required = bool(p.errors or set(p.warnings)-{"rotation_applied"} or not p.document_id)
    return p


def read_image(p, img, deadline):
    rotated = img.getexif().get(274,1)!=1
    img = ImageOps.exif_transpose(img)
    if rotated:
        p.warnings.append("exif_applied")
    if "A" in img.getbands() or "transparency" in img.info:
        rgba = img.convert("RGBA")
        img = Image.new("RGB",img.size,"white")
        img.paste(rgba,mask=rgba.getchannel("A"))
    text,score,angle,warnings,errors = recognize(img,deadline)
    p.method = "native+ocr" if p.text else "ocr"
    if text:
        p.text = (p.text+"\n"+text).strip()
    p.confidence,p.rotation_ccw = score,angle
    p.warnings.extend(warnings)
    p.errors.extend(errors)


def read_pdf(data, deadline):
    result = Result()
    with fitz.open(stream=data,filetype="pdf") as doc:
        if doc.needs_pass:
            return Result(errors=["encrypted_pdf"])
        if not 1<=len(doc)<=MAX_PAGES:
            return Result(errors=["page_limit"])
        for i in range(len(doc)):
            p = Page(page=i+1)
            result.pages.append(p)
            if time.monotonic()>=deadline:
                p.errors.append("timeout")
                continue
            try:
                page = doc[i]
                if page.rect.is_empty or page.rect.is_infinite:
                    p.errors.append("invalid_page")
                    continue
                text = page.get_text("text").strip()
                if len(text)>100_000:
                    p.errors.append("text_limit")
                    continue
                native = len(normalize(text).replace(" ",""))
                if native and text.count("\ufffd")<max(1,len(text)*0.05):
                    p.method,p.text = "native",text
                    if native>=50 or (not page.get_images() and native>=3):
                        continue
                if any(im[2]*im[3]>MAX_PIXELS for im in page.get_images()):
                    p.errors.append("pixel_limit")
                    continue
                scale = min(300/72,2600/max(page.rect.width,page.rect.height))
                pix = page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY,alpha=False)
                read_image(p, Image.frombytes("L",(pix.width,pix.height),pix.samples),deadline)
            except Exception:
                p.errors.append("page_failed")
    return result


def analyze(data: bytes, *, reference_date: date | None = None) -> Result:
    """Ne jamais se fier à l'extension. Les dates sont évaluées sur demande."""
    if not isinstance(data,bytes) or not data:
        return Result(errors=["empty_or_invalid"])
    if len(data)>MAX_BYTES:
        return Result(errors=["size_limit"])
    deadline = time.monotonic()+60
    if data.startswith(b"%PDF-"):
        try:
            result = read_pdf(data,deadline)
        except Exception:
            return Result(errors=["invalid_pdf"])
    elif data.startswith((b"\xff\xd8\xff",b"\x89PNG\r\n\x1a\n")):
        try:
            with Image.open(BytesIO(data),formats=["PNG","JPEG"]) as image:
                if image.width*image.height>MAX_PIXELS or getattr(image,"n_frames",1)!=1:
                    return Result(errors=["pixel_or_frame_limit"])
                result = Result(pages=[Page(page=1)])
                read_image(result.pages[0],image,deadline)
        except Exception:
            return Result(errors=["invalid_image"])
    else:
        return Result(errors=["unsupported_format"])
    last = None
    seen = set()
    for p in result.pages:
        evaluate(p, reference_date)
        token = normalize(p.text)
        if len(token)>30 and token in seen:
            p.warnings.append("possible_repeated_page")
            p.review_required = True
        seen.add(token)
        if p.document_id and last and p.document_id!=last:
            result.possible_starts.append(p.page)
        last = p.document_id or last
    if result.possible_starts:
        result.warnings.append("possible_multiple_documents")
    result.review_required = bool(result.errors or result.warnings or any(p.review_required for p in result.pages))
    return result


def analyze_batch(files, *, reference_date=None):
    """Positions de doublon à partir de 1, empreintes limitées au lot en mémoire."""
    seen, results = {}, []
    for pos,data in enumerate(files,1):
        if pos>20:
            raise ValueError("batch_limit")
        if not isinstance(data,bytes) or len(data)>MAX_BYTES or not data:
            results.append(analyze(data,reference_date=reference_date))
            continue
        token = sha256(data).digest()
        if token in seen:
            results.append(Result(duplicate_of=seen[token],warnings=["duplicate_file"]))
        else:
            seen[token] = pos
            results.append(analyze(data,reference_date=reference_date))
    return results
