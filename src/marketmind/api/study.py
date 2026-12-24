import json
from contextlib import closing
from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from marketmind.db import connect
from marketmind.study.course import COURSE, Lesson
from marketmind.study.ideas import Update, save_updates, verified_idea
from marketmind.study.library import Document, ingest, search
from marketmind.study.tutor import Question, teach


def local_only(request: Request):
    if request.headers.get("origin") or request.url.hostname not in (
        "127.0.0.1",
        "localhost",
        "::1",
    ):
        raise HTTPException(403, "Use the local app.")


router = APIRouter(prefix="/study", dependencies=[Depends(local_only)])


def find_lesson(key: str) -> Lesson:
    for lesson in COURSE:
        if lesson.key == key:
            return lesson
    raise HTTPException(404, "Unknown lesson.")


@router.get("/course")
def course() -> list[dict]:
    with closing(connect()) as db:
        saved = {r["lesson"]: r for r in db.execute("SELECT * FROM progress")}
    return [
        asdict(item)
        | {
            "answer": saved[item.key]["answer"] if item.key in saved else "",
            "complete": item.key in saved and bool(saved[item.key]["complete"]),
        }
        for item in COURSE
    ]


class Progress(BaseModel):
    lesson: str
    answer: str = Field(max_length=5000)
    complete: bool


@router.post("/progress")
def save(body: Progress) -> Progress:
    find_lesson(body.lesson)
    if body.complete and not body.answer.strip():
        raise HTTPException(422, "Write a response before completing the exercise.")
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO progress VALUES(?,?,?)", (body.lesson, body.answer, body.complete))
    return body


@router.post("/documents")
def add_document(body: Document) -> dict:
    return ingest(body)


@router.get("/documents")
def documents(q: str = Query("", max_length=300), offset: int = Query(0, ge=0, le=10000000)) -> dict:
    if q.strip():
        rows = search(q, 21, offset)
    else:
        with closing(connect()) as db:
            rows = [
                dict(r)
                for r in db.execute(
                    "SELECT id,title,source,filename,imported,parts FROM documents ORDER BY id DESC LIMIT 21 OFFSET ?",
                    (offset,),
                )
            ]
    return {"items": rows[:20], "more": len(rows) > 20}


@router.post("/ideas")
def add_ideas(body: Update) -> dict:
    return save_updates(body)


@router.get("/ideas")
def ideas(before: int | None = Query(None, ge=1, le=2**63 - 1)) -> dict:
    with closing(connect()) as db:
        rows = db.execute(
            "SELECT * FROM ideas WHERE id<? ORDER BY id DESC LIMIT 21", (before or 2**63 - 1,)
        ).fetchall()
    items = []
    for row in rows[:20]:
        idea = verified_idea(row["original"], row["details"])
        items.append(
            dict(row)
            | {
                "details": idea.model_dump() if idea else None,
                "outcome": json.loads(row["outcome"]) if idea and row["outcome"] else None,
            }
        )
    return {"items": items, "more": len(rows) > 20}


@router.post("/tutor")
async def tutor(body: Question) -> dict:
    return await teach(body, find_lesson(body.lesson))
