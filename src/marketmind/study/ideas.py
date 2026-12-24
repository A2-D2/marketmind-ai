"""Parse explicit levels locally. Outcomes describe daily range touches, never simulated fills."""

import json
import re
from contextlib import closing
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from marketmind.db import connect
from marketmind.marketdata.replay import ReplayView
from marketmind.marketdata.service import MarketData
from marketmind.marketdata.sessions import session_date


class Update(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=120)
    published: date
    text: str = Field(min_length=1, max_length=10000)


class Idea(BaseModel):
    ticker: str
    side: Literal["long", "short", "unspecified"]
    entry: float | None
    stop: float | None
    targets: list[float]
    rationale: str | None


# Consume the whole plan. Never turn the first number of a range or percentage into a price.
HEADER = re.compile(
    r"^(?:(?P<side>(?i:buy|long|short|sell|ticker))\s*:?\s+)?"
    r"\$?(?P<ticker>[A-Z][A-Z0-9.-]{0,11})\b"
)
LABEL = re.compile(
    r"(?P<entry>\b(?:entry|buy|sell|above|below|at)\b|@)"
    r"|(?P<stop>\b(?:sl|stop(?:[ -]?loss)?)\b)"
    r"|(?P<target>\b(?:targets?|tgt|tp|t)\d?\b)",
    re.I,
)
PRICE = re.compile(r"[$₹]?(\d{1,9}(?:\.\d{1,6})?)")


def extract(line: str) -> Idea | None:
    pieces = re.split(
        r"\b(?:because|rationale|reason|thesis|why)\b\s*[:=-]?\s*|\s+[—–]\s+", line, 1, flags=re.I
    )
    plan = re.sub(r"^\d{4}-\d{2}-\d{2}[: ]+", "", pieces[0]).rstrip(" .")
    header = HEADER.match(plan)
    if not header or header["ticker"] in {
        "BUY",
        "SELL",
        "LONG",
        "SHORT",
        "SL",
        "STOP",
        "TARGET",
        "ENTRY",
        "TICKER",
    }:
        return None
    rest = plan[header.end() :].strip(" :,")
    rest = re.sub(r"(?i)\b(entry|buy|sell|stop|sl|target|tp)\s*@", "\\1 ", rest)
    labels = list(LABEL.finditer(rest))
    if not labels or labels[0].start():
        return None
    side = (header["side"] or "").lower()
    levels: dict[str, list[float]] = {}
    for i, label in enumerate(labels):
        kind = label.lastgroup
        if not kind or (kind != "target" and kind in levels):
            return None
        if label[0].lower() in ("buy", "sell"):
            if side and side != "ticker":
                return None
            side = label[0].lower()
        end = labels[i + 1].start() if i + 1 < len(labels) else len(rest)
        value = rest[label.end() : end].strip(" ,;:=")
        if re.search(r"\d,\d{3}\b", value):  # comma-grouped prices and target lists conflict
            return None
        values = re.split(r"\s*[/,]\s*", value) if kind == "target" else [value]
        for token in values:
            price = PRICE.fullmatch(token)
            if not price or float(price[1]) <= 0:
                return None
            levels.setdefault(kind, []).append(float(price[1]))
    return Idea(
        ticker=header["ticker"],
        side="short" if side in ("short", "sell") else "long" if side in ("long", "buy") else "unspecified",
        entry=levels["entry"][0] if "entry" in levels else None,
        stop=levels["stop"][0] if "stop" in levels else None,
        targets=levels.get("target", []),
        rationale=pieces[1].strip() if len(pieces) > 1 else None,
    )


def verified_idea(original: str, details: str) -> Idea | None:
    """Old imports may predate strict parsing. Never track or display a stale interpretation."""
    parsed = extract(original)
    saved = Idea.model_validate_json(details)
    if parsed and parsed.side == "unspecified" and saved.side == "long":
        saved.side = "unspecified"  # Older versions supplied a long default.
    return parsed if parsed == saved else None


def save_updates(update: Update) -> dict:
    if not date(1900, 1, 1) <= update.published <= date.today():
        raise HTTPException(422, "Choose a past or current publication date.")
    added = duplicates = 0
    skipped: list[int] = []
    with closing(connect()) as db, db:
        for i, line in enumerate(update.text.splitlines(), 1):
            if not line.strip():
                continue
            idea = extract(line.strip())
            if not idea:
                skipped.append(i)
                continue
            published = update.published
            prefix = re.match(r"^(\d{4}-\d{2}-\d{2})[: ]", line.strip())
            if prefix:
                try:
                    published = date.fromisoformat(prefix[1])
                except ValueError:
                    skipped.append(i)
                    continue
                if not date(1900, 1, 1) <= published <= date.today():
                    skipped.append(i)
                    continue
            cur = db.execute(
                """INSERT INTO ideas(source,published,original,details) VALUES(?,?,?,?)
                             ON CONFLICT DO NOTHING""",
                (update.source, published.isoformat(), line.strip(), idea.model_dump_json()),
            )
            added += cur.rowcount
            duplicates += 1 - cur.rowcount
    return {"added": added, "duplicates": duplicates, "skipped": skipped}


def nearest_target(idea: Idea) -> float:
    entry, stop = idea.entry, idea.stop
    if (
        not entry
        or not stop
        or not idea.targets
        or min(entry, stop, *idea.targets) <= 0
        or (idea.side == "long" and stop >= entry)
        or (idea.side == "short" and stop <= entry)
        or any((t - entry) * (entry - stop) <= 0 for t in idea.targets)
    ):
        raise HTTPException(422, "Check the entry, stop, direction and targets before tracking.")
    return min(idea.targets, key=lambda t: abs(t - entry))


def assess(idea: Idea, published: date, view: ReplayView) -> dict:
    target = nearest_target(idea)
    entry, stop = idea.entry, idea.stop
    assert entry is not None and stop is not None
    direction = 1 if stop < entry else -1
    entered = None
    status = "Waiting for data"
    through = None
    for bar in view.bars:
        day = session_date(bar.ts, view.tz)
        if day <= published:
            continue
        through = day.isoformat()
        if not entered:
            status = "Waiting for entry"
            if not bar.low <= entry <= bar.high:
                continue
            entered = through
        hit_stop = bar.low <= stop if direction == 1 else bar.high >= stop
        hit_target = bar.high >= target if direction == 1 else bar.low <= target
        status = "Entry touched"
        if hit_stop or hit_target:
            if entered == through or (hit_stop and hit_target):
                status = "Ambiguous order"
            else:
                status = "Stop reached" if hit_stop else "Target reached"
            break
    return {"status": status, "entered": entered, "through": through, "target": target}


def refresh(idea_id: int, md: MarketData) -> dict:
    with closing(connect()) as db:
        row = db.execute("SELECT published,original,details FROM ideas WHERE id=?", (idea_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown update.")
    idea = verified_idea(row["original"], row["details"])
    if idea is None:
        raise HTTPException(422, "Ambiguous update. Add a corrected line before tracking.")
    published = date.fromisoformat(row["published"])
    start = int(datetime.combine(published, datetime.min.time(), timezone.utc).timestamp())
    nearest_target(idea)  # Reject incomplete plans before sending a symbol to the provider.
    series = md.bars(idea.ticker, "1d", start)
    view = ReplayView(idea.ticker, "1d", series.tz, tuple(series.bars))
    result = assess(idea, published, view) | {"provider": series.provider, "as_of": series.fetched_at}
    with closing(connect()) as db, db:
        db.execute("UPDATE ideas SET outcome=? WHERE id=?", (json.dumps(result), idea_id))
    return result
