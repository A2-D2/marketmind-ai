import base64
import hashlib
import io
import re
from contextlib import closing

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader

from marketmind.db import connect


class Document(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=150)
    source: str = Field(min_length=1, max_length=200)
    filename: str | None = Field(default=None, max_length=255)
    text: str = Field("", max_length=500000)
    pdf: str = Field(default="", max_length=2800000)


def read_pdf(encoded: str) -> str:
    try:
        pdf = PdfReader(io.BytesIO(base64.b64decode(encoded, validate=True)))
        if pdf.is_encrypted or len(pdf.pages) > 150:
            raise ValueError
        pages: list[str] = []
        size = 0
        for page in pdf.pages:
            body = page.extract_text()
            size += len(body)
            if size > 500000:
                raise ValueError
            pages.append(body)
        return " ".join(pages)
    except Exception as exc:
        raise HTTPException(422, "Use a readable, unlocked PDF up to 150 pages and 500k characters.") from exc


def ingest(doc: Document) -> dict:
    if doc.pdf and doc.text:
        raise HTTPException(422, "Choose one document at a time.")
    body = " ".join((read_pdf(doc.pdf) if doc.pdf else doc.text).split())
    if not body or "\x00" in body:
        raise HTTPException(422, "No readable text. Scans need OCR before import.")
    digest = hashlib.sha256(body.encode()).hexdigest()
    parts: list[str] = []
    while len(body) > 900:
        end = body.rfind(" ", 600, 900)
        end = end if end > 0 else 900
        parts.append(body[:end])
        body = body[end - 80 :]
    parts.append(body)
    with closing(connect()) as db, db:
        row = db.execute(
            """INSERT INTO documents(digest,title,source,filename,parts) VALUES(?,?,?,?,?)
               ON CONFLICT(digest) DO NOTHING RETURNING id""",
            (digest, doc.title, doc.source, doc.filename, len(parts)),
        ).fetchone()
        if not row:
            existing = db.execute("SELECT id,title,parts FROM documents WHERE digest=?", (digest,)).fetchone()
            return dict(existing) | {"duplicate": True}
        db.executemany(
            "INSERT INTO passages(doc,part,title,body) VALUES(?,?,?,?)",
            [(row[0], i, doc.title, chunk) for i, chunk in enumerate(parts, 1)],
        )
        return {"id": row[0], "title": doc.title, "duplicate": False, "parts": len(parts)}


def search(query: str, limit: int = 20, offset: int = 0, *, body_only: bool = False) -> list[dict]:
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", query.lower())))[:32]
    if not words:
        return []
    match = " OR ".join(f'"{word}"' for word in words)
    if body_only:
        match = f"body : ({match})"
    with closing(connect()) as db:
        return [
            dict(row)
            for row in db.execute(
                """SELECT d.id,d.title,d.source,d.filename,p.part,p.body FROM passages p
               JOIN documents d ON d.id=p.doc WHERE passages MATCH ?
               ORDER BY bm25(passages,0,0,2,1),p.rowid LIMIT ? OFFSET ?""",
                (match, limit, offset),
            )
        ]
