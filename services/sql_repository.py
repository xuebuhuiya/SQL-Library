from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from config import DEFAULT_DB_PATH


JsonDict = dict[str, Any]


class SQLRepository:
    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sql_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_type TEXT NOT NULL CHECK (item_type IN ('snippet', 'chain')),
                    title TEXT NOT NULL,
                    description TEXT,
                    tags TEXT,
                    database_type TEXT,
                    risk_level TEXT,
                    scenario TEXT,
                    params TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sql_snippets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER NOT NULL UNIQUE,
                    sql_text TEXT NOT NULL,
                    normalized_sql TEXT,
                    sql_type TEXT,
                    tables_used TEXT,
                    fields_used TEXT,
                    notes TEXT,
                    FOREIGN KEY (item_id) REFERENCES sql_items(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sql_chains (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id INTEGER NOT NULL UNIQUE,
                    chain_type TEXT,
                    requires_transaction INTEGER,
                    requires_manual_confirm INTEGER,
                    rollback_sql TEXT,
                    notes TEXT,
                    FOREIGN KEY (item_id) REFERENCES sql_items(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sql_chain_steps (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chain_id INTEGER NOT NULL,
                    step_no INTEGER NOT NULL,
                    name TEXT,
                    sql_type TEXT,
                    sql_text TEXT NOT NULL,
                    purpose TEXT,
                    depends_on TEXT,
                    FOREIGN KEY (chain_id) REFERENCES sql_chains(id) ON DELETE CASCADE
                );
                """
            )

    def save_analysis(self, analysis: JsonDict) -> int:
        item_type = analysis.get("item_type", "snippet")
        if item_type not in {"snippet", "chain"}:
            raise ValueError("item_type must be 'snippet' or 'chain'")

        now = datetime.now().isoformat(timespec="seconds")
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sql_items (
                    item_type, title, description, tags, database_type,
                    risk_level, scenario, params, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item_type,
                    analysis.get("title") or "未命名 SQL",
                    analysis.get("description", ""),
                    _to_json(analysis.get("tags", [])),
                    analysis.get("database_type", "Unknown"),
                    analysis.get("risk_level", "低"),
                    analysis.get("scenario", ""),
                    _to_json(analysis.get("params", [])),
                    now,
                    now,
                ),
            )
            item_id = int(cursor.lastrowid)

            if item_type == "snippet":
                conn.execute(
                    """
                    INSERT INTO sql_snippets (
                        item_id, sql_text, normalized_sql, sql_type,
                        tables_used, fields_used, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        analysis.get("sql_text", ""),
                        analysis.get("normalized_sql", analysis.get("sql_text", "")),
                        analysis.get("sql_type", "UNKNOWN"),
                        _to_json(analysis.get("tables", [])),
                        _to_json(analysis.get("fields", [])),
                        analysis.get("notes", ""),
                    ),
                )
            else:
                chain_cursor = conn.execute(
                    """
                    INSERT INTO sql_chains (
                        item_id, chain_type, requires_transaction,
                        requires_manual_confirm, rollback_sql, notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        analysis.get("chain_type", "maintenance_script"),
                        int(bool(analysis.get("requires_transaction", False))),
                        int(bool(analysis.get("requires_manual_confirm", False))),
                        analysis.get("rollback_sql", ""),
                        analysis.get("notes", ""),
                    ),
                )
                chain_id = int(chain_cursor.lastrowid)
                for step in analysis.get("steps", []):
                    conn.execute(
                        """
                        INSERT INTO sql_chain_steps (
                            chain_id, step_no, name, sql_type,
                            sql_text, purpose, depends_on
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            chain_id,
                            step.get("step_no"),
                            step.get("name", ""),
                            step.get("sql_type", "UNKNOWN"),
                            step.get("sql", ""),
                            step.get("purpose", ""),
                            _to_json(step.get("depends_on", [])),
                        ),
                    )

            return item_id

    def list_items(self, keyword: str = "", tags: list[str] | None = None) -> list[JsonDict]:
        keyword = keyword.strip()
        selected_tags = set(tags or [])
        like = f"%{keyword}%"

        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    i.*,
                    s.sql_text AS snippet_sql,
                    c.rollback_sql AS chain_rollback
                FROM sql_items i
                LEFT JOIN sql_snippets s ON s.item_id = i.id
                LEFT JOIN sql_chains c ON c.item_id = i.id
                WHERE
                    ? = ''
                    OR i.title LIKE ?
                    OR i.description LIKE ?
                    OR i.tags LIKE ?
                    OR i.params LIKE ?
                    OR COALESCE(s.sql_text, '') LIKE ?
                    OR COALESCE(c.rollback_sql, '') LIKE ?
                ORDER BY i.updated_at DESC, i.id DESC
                """,
                (keyword, like, like, like, like, like, like),
            ).fetchall()

        items = [_row_to_item(row) for row in rows]
        if selected_tags:
            items = [
                item
                for item in items
                if selected_tags.issubset(set(item.get("tags", [])))
            ]
        return items

    def get_item(self, item_id: int) -> JsonDict | None:
        with self.connect() as conn:
            item_row = conn.execute(
                "SELECT * FROM sql_items WHERE id = ?",
                (item_id,),
            ).fetchone()
            if item_row is None:
                return None

            item = _row_to_item(item_row)
            if item["item_type"] == "snippet":
                snippet = conn.execute(
                    "SELECT * FROM sql_snippets WHERE item_id = ?",
                    (item_id,),
                ).fetchone()
                if snippet:
                    item.update(
                        {
                            "sql_text": snippet["sql_text"],
                            "normalized_sql": snippet["normalized_sql"],
                            "sql_type": snippet["sql_type"],
                            "tables": _from_json(snippet["tables_used"]),
                            "fields": _from_json(snippet["fields_used"]),
                            "notes": snippet["notes"],
                        }
                    )
            else:
                chain = conn.execute(
                    "SELECT * FROM sql_chains WHERE item_id = ?",
                    (item_id,),
                ).fetchone()
                if chain:
                    steps = conn.execute(
                        """
                        SELECT * FROM sql_chain_steps
                        WHERE chain_id = ?
                        ORDER BY step_no ASC
                        """,
                        (chain["id"],),
                    ).fetchall()
                    item.update(
                        {
                            "chain_type": chain["chain_type"],
                            "requires_transaction": bool(chain["requires_transaction"]),
                            "requires_manual_confirm": bool(chain["requires_manual_confirm"]),
                            "rollback_sql": chain["rollback_sql"],
                            "notes": chain["notes"],
                            "steps": [
                                {
                                    "step_no": step["step_no"],
                                    "name": step["name"],
                                    "sql_type": step["sql_type"],
                                    "sql": step["sql_text"],
                                    "purpose": step["purpose"],
                                    "depends_on": _from_json(step["depends_on"]),
                                }
                                for step in steps
                            ],
                        }
                    )

            return item

    def delete_item(self, item_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM sql_items WHERE id = ?", (item_id,))

    def all_tags(self) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute("SELECT tags FROM sql_items").fetchall()

        tags: set[str] = set()
        for row in rows:
            tags.update(_from_json(row["tags"]))
        return sorted(tags)


def _to_json(value: Any) -> str:
    return json.dumps(value or [], ensure_ascii=False)


def _from_json(value: str | None) -> Any:
    if not value:
        return []
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return []


def _row_to_item(row: sqlite3.Row) -> JsonDict:
    return {
        "id": row["id"],
        "item_type": row["item_type"],
        "title": row["title"],
        "description": row["description"],
        "tags": _from_json(row["tags"]),
        "database_type": row["database_type"],
        "risk_level": row["risk_level"],
        "scenario": row["scenario"],
        "params": _from_json(row["params"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }

