"""Per-user creative brief catalog. Each operation owns its SQLite connection."""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from uuid import uuid4

from aiohttp import web


class BriefError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _text(value, limit, field):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise BriefError(f"Provide a non-empty {field}.")
    try:
        if len(value.encode("utf-16-le")) > limit * 2:
            raise BriefError(f"The {field} exceeds {limit} characters.")
    except UnicodeError:
        raise BriefError(f"Invalid Unicode in {field}.") from None
    return value


def _list(db, params):
    try:
        limit = int(params.get("limit", 25))
        offset = int(params.get("offset", 0))
        if not 1 <= limit <= 100 or not 0 <= offset < 2**63:
            raise ValueError
    except ValueError:
        raise BriefError("Use limit 1–100 and a non-negative offset.") from None
    order = {"recent": "updated_at DESC", "name": "name_key"}.get(params.get("sort", "recent"))
    if not order:
        raise BriefError("Sort by recent or name.")
    query = params.get("q", "").strip()
    terms = _text(query, 256, "query").casefold().split() if query else []
    # Literal, Unicode-aware matches. Only scan bodies when a search is active.
    db.create_function("fold", 1, str.casefold)
    where = " AND ".join(["(instr(name_key, ?) OR instr(fold(creative_brief), ?))"] * len(terms)) or "1"
    values = [value for term in terms for value in (term, term)]
    db.execute("BEGIN")
    total = db.execute(f"SELECT count(*) FROM briefs WHERE {where}", values).fetchone()[0]
    rows = db.execute(
        f"SELECT id, name, revision, updated_at, substr(creative_brief,1,120) AS preview "
        f"FROM briefs WHERE {where} ORDER BY {order}, id LIMIT ? OFFSET ?", (*values, limit, offset)
    )
    return {"items": list(map(dict, rows)), "total": total, "limit": limit, "offset": offset}


def _run(path, action, key, data):
    with closing(sqlite3.connect(path)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS briefs (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, name_key TEXT UNIQUE NOT NULL,
            creative_brief TEXT NOT NULL, revision INTEGER NOT NULL, updated_at TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS recent ON briefs(updated_at DESC, id)")
        if action == "list":
            return _list(db, data)
        if action != "read":
            db.execute("BEGIN IMMEDIATE")
        if action == "create":
            key = uuid4().hex
            revision = 1
        else:
            row = db.execute("SELECT * FROM briefs WHERE id=?", (key,)).fetchone()
            if row is None:
                raise BriefError("Saved brief not found.", 404)
            if action != "read" or "revision" in data:
                if type(data.get("revision")) is not int or data["revision"] != row["revision"]:
                    raise BriefError("Brief changed or revision missing. Reload before continuing.", 409)
            if action == "read":
                return {k: row[k] for k in row.keys() if k != "name_key"}
            if action == "delete":
                db.execute("DELETE FROM briefs WHERE id=?", (key,))
                return {"id": key}
            revision = row["revision"] + 1
        name = _text(data.get("name"), 160, "name").strip()
        body = _text(data.get("creative_brief"), 8000, "creative brief")
        now = datetime.now(timezone.utc).isoformat()
        try:
            db.execute("""INSERT INTO briefs VALUES (?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, name_key=excluded.name_key,
                creative_brief=excluded.creative_brief, revision=excluded.revision, updated_at=excluded.updated_at""",
                (key, name, name.casefold(), body, revision, now))
        except sqlite3.IntegrityError:
            raise BriefError("A brief with that name already exists.", 409) from None
        return {"id": key, "name": name, "revision": revision, "updated_at": now}


async def access(request, action, key=None, data=None):
    from server import PromptServer

    try:
        path = PromptServer.instance.user_manager.get_request_user_filepath(request, "h3studio/briefs.sqlite3")
        if not path:
            raise BriefError("No user library available.", 403)
        return await asyncio.to_thread(_run, path, action, key, data or {})
    except KeyError:
        raise BriefError("Unknown ComfyUI user.", 403) from None
    except (OSError, sqlite3.Error):
        logging.exception("Cannot access creative brief library")
        raise BriefError("Cannot access the creative brief library.", 503) from None


async def resolve(request, body):
    if "brief_id" not in body:
        if "brief_revision" in body:
            raise BriefError("brief_revision requires brief_id.")
        return
    if "creative_brief" in body or body.get("mode") == "Music3":
        raise BriefError("Use brief_id alone for a video brief.")
    key = _text(body["brief_id"], 32, "brief ID")
    pin = {"revision": body["brief_revision"]} if "brief_revision" in body else {}
    body["creative_brief"] = (await access(request, "read", key, pin))["creative_brief"]


def register(routes, prefix):
    path = prefix + "/briefs"

    @routes.get(path)
    @routes.get(path + "/{id}")
    @routes.post(path)
    @routes.post(path + "/{id}")
    @routes.delete(path + "/{id}")
    async def library(request):
        key = request.match_info.get("id")
        try:
            if request.method in ("GET", "HEAD"):
                action, data = ("read" if key else "list"), request.query if not key else {}
            else:
                if request.content_type != "application/json":
                    raise BriefError("Expected application/json.")
                try:
                    data = await request.json()
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    raise BriefError("Expected a JSON object.")
                action = "delete" if request.method == "DELETE" else "update" if key else "create"
            result = await access(request, action, key, data)
            return web.json_response(result, headers={"Cache-Control": "no-store"})
        except BriefError as error:
            return web.json_response({"error": {"code": "BRIEF_ERROR", "message": str(error)}}, status=error.status)
