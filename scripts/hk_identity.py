"""Shared helpers for HK master runner identity imports."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any


UA = "ATM-HK-Master-Seed/1.0 (local registry import; respectful)"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def norm_latin(name: str) -> str:
    name = name.casefold().replace("’", "'").replace("‘", "'")
    name = re.sub(r"[^a-z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def norm_cjk(name: str) -> str:
    return re.sub(r"\s+", "", (name or "").strip())


def split_latin_cjk(blob: str) -> tuple[str, str]:
    """Split 'CHONG See Yeung 莊司暘' into latin + cjk."""
    blob = (blob or "").strip()
    if not blob:
        return "", ""
    cjk = "".join(re.findall(r"[\u4e00-\u9fff]+", blob))
    latin = re.sub(r"[\u4e00-\u9fff]+", " ", blob)
    latin = re.sub(r"\s+", " ", latin).strip(" -|,")
    return latin, cjk


def extract_wa_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(r"worldathletics\.org/athletes/[^/\s]+/[^/\s]*?-(\d+)\b", url, re.I)
    if m:
        return m.group(1)
    m = re.search(r"worldathletics\.org/athletes/[^/\s]+/(\d+)\b", url, re.I)
    return m.group(1) if m else None


def find_person_by_account(
    conn: sqlite3.Connection, source: str, external_id: str
) -> int | None:
    row = conn.execute(
        """
        SELECT il.person_id
        FROM source_account sa
        JOIN identity_link il ON il.account_id = sa.id
        WHERE sa.source=? AND sa.external_id=?
          AND il.status IN ('accepted', 'proposed')
        ORDER BY CASE il.status WHEN 'accepted' THEN 0 ELSE 1 END
        LIMIT 1
        """,
        (source, external_id),
    ).fetchone()
    return int(row["person_id"]) if row else None


def find_person_id(
    conn: sqlite3.Connection,
    latin: str = "",
    cjk: str = "",
) -> int | None:
    if cjk:
        row = conn.execute(
            """
            SELECT person_id FROM person_name_variant
            WHERE script='cjk' AND normalized=?
            LIMIT 1
            """,
            (norm_cjk(cjk),),
        ).fetchone()
        if row:
            return int(row["person_id"])
    if latin:
        n = norm_latin(latin)
        if n:
            row = conn.execute(
                """
                SELECT person_id FROM person_name_variant
                WHERE script='latin' AND normalized=?
                LIMIT 1
                """,
                (n,),
            ).fetchone()
            if row:
                return int(row["person_id"])
    return None


def ensure_person(
    conn: sqlite3.Connection,
    *,
    display_name: str,
    display_name_cjk: str | None = None,
    gender: str | None = None,
    notes: str | None = None,
) -> int:
    latin = display_name.strip()
    cjk = (display_name_cjk or "").strip() or None
    existing = find_person_id(conn, latin, cjk or "")
    ts = now_iso()
    if existing:
        # enrich blanks
        row = conn.execute("SELECT * FROM person WHERE id=?", (existing,)).fetchone()
        updates = []
        params: list[Any] = []
        if cjk and not row["display_name_cjk"]:
            updates.append("display_name_cjk=?")
            params.append(cjk)
        if gender and not row["gender"]:
            updates.append("gender=?")
            params.append(gender)
        if updates:
            updates.append("updated_at=?")
            params.append(ts)
            params.append(existing)
            conn.execute(
                f"UPDATE person SET {', '.join(updates)} WHERE id=?",
                params,
            )
        add_name_variant(conn, existing, latin, "latin", source="merge")
        if cjk:
            add_name_variant(conn, existing, cjk, "cjk", source="merge")
        return existing

    cur = conn.execute(
        """
        INSERT INTO person (
          display_name, display_name_cjk, gender, home_region, notes, created_at, updated_at
        ) VALUES (?, ?, ?, 'HKG', ?, ?, ?)
        """,
        (latin or (cjk or "Unknown"), cjk, gender, notes, ts, ts),
    )
    pid = int(cur.lastrowid)
    if latin:
        add_name_variant(conn, pid, latin, "latin", source="create")
    if cjk:
        add_name_variant(conn, pid, cjk, "cjk", source="create")
    return pid


def add_name_variant(
    conn: sqlite3.Connection,
    person_id: int,
    name: str,
    script: str,
    source: str | None = None,
) -> None:
    name = (name or "").strip()
    if not name:
        return
    normalized = norm_cjk(name) if script == "cjk" else norm_latin(name)
    if not normalized:
        return
    conn.execute(
        """
        INSERT OR IGNORE INTO person_name_variant
          (person_id, name, script, normalized, source)
        VALUES (?, ?, ?, ?, ?)
        """,
        (person_id, name, script, normalized, source),
    )


def upsert_account(
    conn: sqlite3.Connection,
    *,
    source: str,
    external_id: str,
    profile_url: str | None = None,
    raw_name: str | None = None,
    raw_name_cjk: str | None = None,
    raw_extra: dict | None = None,
) -> int:
    ts = now_iso()
    extra = json.dumps(raw_extra, ensure_ascii=False) if raw_extra else None
    row = conn.execute(
        "SELECT id FROM source_account WHERE source=? AND external_id=?",
        (source, external_id),
    ).fetchone()
    if row:
        conn.execute(
            """
            UPDATE source_account
            SET profile_url=COALESCE(?, profile_url),
                raw_name=COALESCE(?, raw_name),
                raw_name_cjk=COALESCE(?, raw_name_cjk),
                raw_extra=COALESCE(?, raw_extra),
                updated_at=?
            WHERE id=?
            """,
            (profile_url, raw_name, raw_name_cjk, extra, ts, row["id"]),
        )
        return int(row["id"])
    cur = conn.execute(
        """
        INSERT INTO source_account (
          source, external_id, profile_url, raw_name, raw_name_cjk, raw_extra,
          created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (source, external_id, profile_url, raw_name, raw_name_cjk, extra, ts, ts),
    )
    return int(cur.lastrowid)


def upsert_link(
    conn: sqlite3.Connection,
    *,
    person_id: int,
    account_id: int,
    confidence: str,
    method: str,
    status: str,
    evidence: dict | None = None,
) -> None:
    ts = now_iso()
    ev = json.dumps(evidence, ensure_ascii=False) if evidence else None
    row = conn.execute(
        "SELECT id, status FROM identity_link WHERE person_id=? AND account_id=?",
        (person_id, account_id),
    ).fetchone()
    if row:
        # do not clobber rejected
        if row["status"] == "rejected":
            return
        conn.execute(
            """
            UPDATE identity_link
            SET confidence=?, method=?, status=?, evidence=COALESCE(?, evidence),
                updated_at=?
            WHERE id=?
            """,
            (confidence, method, status, ev, ts, row["id"]),
        )
        return
    conn.execute(
        """
        INSERT INTO identity_link (
          person_id, account_id, confidence, method, status, evidence,
          created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (person_id, account_id, confidence, method, status, ev, ts, ts),
    )


def summarize(conn: sqlite3.Connection) -> dict[str, Any]:
    people = conn.execute("SELECT COUNT(*) AS n FROM person").fetchone()["n"]
    accounts = {
        r["source"]: r["n"]
        for r in conn.execute(
            "SELECT source, COUNT(*) AS n FROM source_account GROUP BY source ORDER BY source"
        )
    }
    links = {
        r["status"]: r["n"]
        for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM identity_link GROUP BY status ORDER BY status"
        )
    }
    variants = conn.execute("SELECT COUNT(*) AS n FROM person_name_variant").fetchone()["n"]
    return {
        "people": people,
        "name_variants": variants,
        "accounts_by_source": accounts,
        "links_by_status": links,
    }
