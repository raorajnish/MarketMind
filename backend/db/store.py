"""SQLite persistence for campaign runs and their event streams.

Thread-safe via a re-entrant lock; uses stdlib sqlite3 with
check_same_thread=False. Writes are tiny and infrequent (tens of events per
run), so direct calls are fine at hackathon demo scale. Swap for
aiosqlite/Postgres for production use.

Schema:
  runs(run_id, brief_json, status, snapshot_json, created_at)
  events(id, run_id, type, node, mode, ts, data_json)
  shares(token, run_id, created_at)
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(os.path.dirname(_HERE), "data", "campaigns.db")
DB_PATH = os.path.expanduser(os.environ.get("CAMPAIGN_DB", DEFAULT_DB_PATH))

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    brief_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    snapshot_json TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    type TEXT NOT NULL,
    node TEXT,
    mode TEXT NOT NULL DEFAULT 'demo',
    ts TEXT NOT NULL,
    data_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_run ON events (run_id, id);
CREATE TABLE IF NOT EXISTS shares (
    token TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_shares_run ON shares (run_id);
CREATE TABLE IF NOT EXISTS company_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    profile_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    meta_json TEXT NOT NULL DEFAULT '{}',
    ts TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_run ON chat_messages (run_id, id);
"""

TERMINAL_STATUSES = ("completed", "failed")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str = DB_PATH):
        self.path = path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def _ensure(self) -> sqlite3.Connection:
        with self._lock:
            if self._conn is None:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                self._conn = sqlite3.connect(self.path, check_same_thread=False)
                self._conn.row_factory = sqlite3.Row
                self._conn.executescript(SCHEMA)
            return self._conn

    # ---- runs -----------------------------------------------------------
    def create_run(self, run_id: str, brief: dict, status: str = "queued",
                   created_at: str | None = None) -> None:
        conn = self._ensure()
        with self._lock:
            conn.execute(
                "INSERT INTO runs (run_id, brief_json, status, created_at)"
                " VALUES (?,?,?,?)",
                (run_id, json.dumps(brief), status, created_at or utcnow()),
            )
            conn.commit()

    def set_status(self, run_id: str, status: str) -> None:
        conn = self._ensure()
        with self._lock:
            conn.execute("UPDATE runs SET status=? WHERE run_id=?", (status, run_id))
            conn.commit()

    def fail_interrupted_runs(self) -> None:
        conn = self._ensure()
        with self._lock, conn:
            conn.execute(
                "INSERT INTO events (run_id, type, ts, data_json)"
                " SELECT run_id, 'run_failed', ?, ? FROM runs"
                " WHERE status IN ('queued', 'running')",
                (utcnow(), json.dumps({"error": "Backend stopped before the campaign finished"})),
            )
            conn.execute("UPDATE runs SET status='failed' WHERE status IN ('queued', 'running')")

    def save_snapshot(self, run_id: str, snapshot: dict) -> None:
        conn = self._ensure()
        with self._lock:
            conn.execute(
                "UPDATE runs SET snapshot_json=? WHERE run_id=?",
                (json.dumps(snapshot), run_id),
            )
            conn.commit()

    def update_snapshot(self, run_id: str, merge) -> None:
        conn = self._ensure()
        with self._lock, conn:
            conn.execute("BEGIN IMMEDIATE")
            snapshot = self.get_snapshot(run_id)
            if snapshot is None:
                raise LookupError(run_id)
            conn.execute(
                "UPDATE runs SET snapshot_json=? WHERE run_id=?",
                (json.dumps(merge(snapshot)), run_id),
            )

    def get_run(self, run_id: str) -> dict | None:
        conn = self._ensure()
        with self._lock:
            row = conn.execute(
                "SELECT run_id, brief_json, status, created_at,"
                " snapshot_json IS NOT NULL AS has_snapshot"
                " FROM runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row["run_id"],
            "brief": json.loads(row["brief_json"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "has_snapshot": bool(row["has_snapshot"]),
        }

    def list_runs(self) -> list[dict]:
        conn = self._ensure()
        with self._lock:
            rows = conn.execute(
                "SELECT run_id, brief_json, status, created_at FROM runs"
                " ORDER BY created_at DESC"
            ).fetchall()
        out = []
        for r in rows:
            brief = json.loads(r["brief_json"])
            out.append({
                "run_id": r["run_id"],
                "product_name": brief.get("product_name", ""),
                "status": r["status"],
                "created_at": r["created_at"],
            })
        return out

    def count_runs_since(self, since: str) -> int:
        conn = self._ensure()
        with self._lock:
            return conn.execute(
                "SELECT COUNT(*) FROM runs WHERE created_at>=?", (since,)
            ).fetchone()[0]

    def get_company_profile(self) -> dict:
        conn = self._ensure()
        with self._lock:
            row = conn.execute("SELECT profile_json FROM company_profile WHERE id=1").fetchone()
        return json.loads(row["profile_json"]) if row else {}

    def save_company_profile(self, profile: dict) -> None:
        conn = self._ensure()
        with self._lock, conn:
            conn.execute(
                "INSERT INTO company_profile (id, profile_json) VALUES (1, ?)"
                " ON CONFLICT(id) DO UPDATE SET profile_json=excluded.profile_json",
                (json.dumps(profile),),
            )

    # ---- events ---------------------------------------------------------
    def append_event(self, run_id: str, event: dict) -> None:
        conn = self._ensure()
        with self._lock, conn:
            conn.execute(
                "INSERT INTO events (run_id, type, node, mode, ts, data_json)"
                " VALUES (?,?,?,?,?,?)",
                (
                    run_id,
                    event.get("type", "unknown"),
                    event.get("node"),
                    event.get("mode", "demo"),
                    event.get("ts") or utcnow(),
                    json.dumps(event.get("data") or {}, default=str),
                ),
            )
            event_type = event.get("type")
            if event_type in ("run_completed", "run_failed"):
                status = "completed" if event_type == "run_completed" else "failed"
                snapshot = (event.get("data") or {}).get("snapshot")
                conn.execute(
                    "UPDATE runs SET status=?, snapshot_json=COALESCE(?, snapshot_json)"
                    " WHERE run_id=?",
                    (status, json.dumps(snapshot) if isinstance(snapshot, dict) else None, run_id),
                )

    def get_events(self, run_id: str, *, after_id: int | None = None) -> list[dict]:
        conn = self._ensure()
        with self._lock:
            rows = conn.execute(
                "SELECT id, run_id, type, node, mode, ts, data_json FROM events"
                " WHERE run_id=? AND id>? ORDER BY id ASC",
                (run_id, after_id or 0),
            ).fetchall()
        return [
            {
                **({"id": r["id"]} if after_id is not None else {}),
                "run_id": r["run_id"],
                "type": r["type"],
                "node": r["node"],
                "mode": r["mode"],
                "ts": r["ts"],
                "data": json.loads(r["data_json"]),
            }
            for r in rows
        ]

    # ---- shares ---------------------------------------------------------
    def create_share(self, run_id: str) -> dict:
        """Create a share token for a run. Tokens are random and unguessable."""
        token = secrets.token_urlsafe(24)
        ts = utcnow()
        conn = self._ensure()
        with self._lock:
            conn.execute(
                "INSERT INTO shares (token, run_id, created_at) VALUES (?,?,?)",
                (token, run_id, ts),
            )
            conn.commit()
        return {"token": token, "run_id": run_id, "created_at": ts}

    def get_share(self, token: str) -> dict | None:
        conn = self._ensure()
        with self._lock:
            row = conn.execute(
                "SELECT token, run_id, created_at FROM shares WHERE token=?",
                (token,),
            ).fetchone()
        if row is None:
            return None
        return {"token": row["token"], "run_id": row["run_id"],
                "created_at": row["created_at"]}

    def revoke_share(self, run_id: str) -> bool:
        """Delete all share tokens for a run. Returns True if any existed."""
        conn = self._ensure()
        with self._lock:
            cur = conn.execute("DELETE FROM shares WHERE run_id=?", (run_id,))
            conn.commit()
            return cur.rowcount > 0

    # ---- snapshot -------------------------------------------------------
    def get_snapshot(self, run_id: str) -> dict | None:
        """Authoritative snapshot: cached run_completed payload, else best-effort
        reassembly from the event stream (for in-progress runs)."""
        conn = self._ensure()
        with self._lock:
            row = conn.execute(
                "SELECT brief_json, status, snapshot_json FROM runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        brief = json.loads(row["brief_json"])
        status = row["status"]
        if row["snapshot_json"]:
            snap = json.loads(row["snapshot_json"])
            snap["status"] = status
            snap.setdefault("brief", brief)
            return snap
        return self._reassemble(run_id, brief, status)

    def _reassemble(self, run_id: str, brief: dict, status: str) -> dict:
        events = self.get_events(run_id)
        assets: list[dict] = []
        critiques: list[dict] = []
        keyword_network = None
        timing_grid: list[dict] = []
        escalations: list[dict] = []
        for e in events:
            etype, data = e["type"], e["data"]
            if etype == "artifact_written" and data.get("kind") == "asset":
                asset = data.get("asset") or {"id": data.get("id")}
                # keep latest version per asset id
                assets = [a for a in assets if a.get("id") != asset.get("id")]
                assets.append(asset)
            elif etype == "critique_scored":
                critiques.append({
                    "asset_id": data.get("asset_id"),
                    "version": data.get("version", 1),
                    "scores": data.get("scores", {}),
                    "verdict": data.get("verdict"),
                    "feedback": data.get("feedback", ""),
                })
                if data.get("verdict") == "escalate":
                    escalations.append({
                        "asset_id": data.get("asset_id"),
                        "version": data.get("version", 1),
                        "scores": data.get("scores", {}),
                    })
            elif etype == "deterministic_computed":
                node = data.get("node") or e.get("node") or ""
                payload = data.get("output") or data.get("network") or data.get("grid")
                if "keyword" in node and payload is not None:
                    keyword_network = payload
                elif "timing" in node and payload is not None:
                    timing_grid = payload if isinstance(payload, list) else []
        return {
            "brief": brief,
            "assets": assets,
            "critiques": critiques,
            "keyword_network": keyword_network,
            "timing_grid": timing_grid,
            "escalations": escalations,
            "status": status,
        }

    # ---- chat history ---------------------------------------------------
    def append_chat_message(
        self, run_id: str, role: str, text: str, meta: dict | None = None
    ) -> dict:
        conn = self._ensure()
        ts = utcnow()
        meta_obj = meta or {}
        with self._lock:
            cur = conn.execute(
                "INSERT INTO chat_messages (run_id, role, text, meta_json, ts) VALUES (?,?,?,?,?)",
                (run_id, role, text, json.dumps(meta_obj), ts),
            )
            conn.commit()
            msg_id = cur.lastrowid
        return {"id": msg_id, "run_id": run_id, "role": role, "text": text, "meta": meta_obj, "ts": ts}

    def get_chat_messages(self, run_id: str, limit: int = 200) -> list[dict]:
        conn = self._ensure()
        with self._lock:
            rows = conn.execute(
                "SELECT id, run_id, role, text, meta_json, ts FROM chat_messages"
                " WHERE run_id=? ORDER BY id ASC LIMIT ?",
                (run_id, limit),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "run_id": r["run_id"],
                "role": r["role"],
                "text": r["text"],
                "meta": json.loads(r["meta_json"] or "{}"),
                "ts": r["ts"],
            }
            for r in rows
        ]


class AsyncStore:
    """Async facade over Store so callers can swap in aiosqlite/Postgres later."""

    def __init__(self, store: Store):
        self._store = store

    async def aget_run(self, run_id: str) -> dict | None:
        import asyncio
        return await asyncio.to_thread(self._store.get_run, run_id)

    async def aget_snapshot(self, run_id: str) -> dict | None:
        import asyncio
        return await asyncio.to_thread(self._store.get_snapshot, run_id)

    async def asave_snapshot(self, run_id: str, snapshot: dict) -> None:
        import asyncio
        await asyncio.to_thread(self._store.save_snapshot, run_id, snapshot)

    async def aupdate_snapshot(self, run_id: str, merge) -> None:
        import asyncio
        await asyncio.to_thread(self._store.update_snapshot, run_id, merge)

    async def aappend_event(self, run_id: str, event: dict) -> int:
        import asyncio
        return await asyncio.to_thread(self._store.append_event, run_id, event)

    async def aappend_chat_message(
        self, run_id: str, role: str, text: str, meta: dict | None = None
    ) -> dict:
        import asyncio
        return await asyncio.to_thread(self._store.append_chat_message, run_id, role, text, meta)

    async def aget_chat_messages(self, run_id: str, limit: int = 200) -> list[dict]:
        import asyncio
        return await asyncio.to_thread(self._store.get_chat_messages, run_id, limit)
