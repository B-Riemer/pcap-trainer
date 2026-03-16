"""SQLite database layer for PCAP Trainer."""
from __future__ import annotations
import sqlite3
import json
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent.parent.parent / "data" / "pcap.db"


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist; run safe migrations."""
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS questions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                q_number    INTEGER UNIQUE NOT NULL,
                q_id        INTEGER,
                text        TEXT NOT NULL,
                section     TEXT NOT NULL DEFAULT 'Diverses',
                answers_json TEXT NOT NULL,   -- JSON: [{"letter":"A","text":"..."}]
                correct     TEXT NOT NULL,    -- comma-sep: "A" or "C,D"
                multi       INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                mode        TEXT NOT NULL,    -- 'exam' | 'learn' | 'wrong_stack' | 'flagged'
                started_at  TEXT NOT NULL,
                finished_at TEXT,
                score       INTEGER,
                total       INTEGER,
                passed      INTEGER           -- 1/0/NULL
            );

            CREATE TABLE IF NOT EXISTS session_answers (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id  INTEGER NOT NULL REFERENCES sessions(id),
                question_id INTEGER NOT NULL REFERENCES questions(id),
                selected    TEXT,             -- comma-sep letters
                is_correct  INTEGER NOT NULL DEFAULT 0,
                flagged     INTEGER NOT NULL DEFAULT 0,
                section     TEXT
            );

            CREATE TABLE IF NOT EXISTS wrong_stack (
                question_id    INTEGER PRIMARY KEY REFERENCES questions(id),
                times_wrong    INTEGER NOT NULL DEFAULT 1,
                correct_streak INTEGER NOT NULL DEFAULT 0,
                last_seen      TEXT
            );

            CREATE TABLE IF NOT EXISTS flagged_stack (
                question_id INTEGER PRIMARY KEY REFERENCES questions(id),
                added_at    TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_sa_session ON session_answers(session_id);
            CREATE INDEX IF NOT EXISTS idx_q_section  ON questions(section);
        """)

        # Safe migration: add correct_streak column if missing (existing DB)
        try:
            conn.execute("ALTER TABLE wrong_stack ADD COLUMN correct_streak INTEGER NOT NULL DEFAULT 0")
        except sqlite3.OperationalError:
            pass  # column already exists


# ── Questions ────────────────────────────────────────────────────────────────

def insert_question(q_number: int, q_id: Optional[int], text: str, section: str,
                    answers: list[dict], correct: str, multi: bool) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            """INSERT OR REPLACE INTO questions
               (q_number, q_id, text, section, answers_json, correct, multi)
               VALUES (?,?,?,?,?,?,?)""",
            (q_number, q_id, text, section,
             json.dumps(answers, ensure_ascii=False), correct, int(multi))
        )
        return cur.lastrowid


def question_count() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]


def get_all_questions() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute("SELECT * FROM questions ORDER BY q_number").fetchall()


def get_questions_for_exam(n: int = 40) -> list[sqlite3.Row]:
    """Random sample of n questions."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM questions ORDER BY RANDOM() LIMIT ?", (n,)
        ).fetchall()


def get_wrong_stack() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute("""
            SELECT q.* FROM questions q
            JOIN wrong_stack ws ON ws.question_id = q.id
            ORDER BY ws.times_wrong DESC, RANDOM()
        """).fetchall()


# ── Wrong Stack ───────────────────────────────────────────────────────────────

def mark_wrong(question_id: int):
    """Add/increment wrong entry, reset correct_streak to 0."""
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO wrong_stack(question_id, times_wrong, correct_streak, last_seen)
            VALUES (?, 1, 0, datetime('now'))
            ON CONFLICT(question_id) DO UPDATE SET
                times_wrong    = times_wrong + 1,
                correct_streak = 0,
                last_seen      = datetime('now')
        """, (question_id,))


def increment_correct_streak(question_id: int) -> bool:
    """
    Increment correct_streak for an entry in the wrong stack.
    Returns True if the streak has reached 2 (question should be removed).
    Does nothing if question is not in wrong_stack.
    """
    with get_connection() as conn:
        conn.execute("""
            UPDATE wrong_stack
               SET correct_streak = correct_streak + 1,
                   last_seen      = datetime('now')
             WHERE question_id = ?
        """, (question_id,))
        row = conn.execute(
            "SELECT correct_streak FROM wrong_stack WHERE question_id=?",
            (question_id,)
        ).fetchone()
        if row is None:
            return False
        return row["correct_streak"] >= 2


def remove_from_wrong_stack(question_id: int):
    with get_connection() as conn:
        conn.execute("DELETE FROM wrong_stack WHERE question_id=?", (question_id,))


def reset_wrong_stack():
    """Delete all wrong-stack entries."""
    with get_connection() as conn:
        conn.execute("DELETE FROM wrong_stack")


def wrong_stack_count() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM wrong_stack").fetchone()[0]


# ── Flagged Stack ─────────────────────────────────────────────────────────────

def add_to_flagged(question_id: int):
    with get_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO flagged_stack(question_id, added_at)
            VALUES (?, datetime('now'))
        """, (question_id,))


def remove_from_flagged(question_id: int):
    with get_connection() as conn:
        conn.execute("DELETE FROM flagged_stack WHERE question_id=?", (question_id,))


def flagged_count() -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM flagged_stack").fetchone()[0]


def get_flagged_stack() -> list[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute("""
            SELECT q.* FROM questions q
            JOIN flagged_stack fs ON fs.question_id = q.id
            ORDER BY fs.added_at DESC
        """).fetchall()


def is_flagged(question_id: int) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM flagged_stack WHERE question_id=?", (question_id,)
        ).fetchone()
        return row is not None


# ── Sessions ──────────────────────────────────────────────────────────────────

def create_session(mode: str) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO sessions(mode, started_at) VALUES (?, datetime('now'))",
            (mode,)
        )
        return cur.lastrowid


def finish_session(session_id: int, score: int, total: int, passed: Optional[bool]):
    with get_connection() as conn:
        conn.execute(
            """UPDATE sessions SET finished_at=datetime('now'),
               score=?, total=?, passed=? WHERE id=?""",
            (score, total, int(passed) if passed is not None else None, session_id)
        )


def log_answer(session_id: int, question_id: int, selected: str,
               is_correct: bool, flagged: bool, section: str):
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO session_answers
               (session_id, question_id, selected, is_correct, flagged, section)
               VALUES (?,?,?,?,?,?)""",
            (session_id, question_id, selected,
             int(is_correct), int(flagged), section)
        )


def get_section_stats(session_id: int) -> dict:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT section,
                   SUM(is_correct) AS correct,
                   COUNT(*)        AS total
            FROM session_answers
            WHERE session_id=?
            GROUP BY section
        """, (session_id,)).fetchall()
        return {r["section"]: {"correct": r["correct"], "total": r["total"]}
                for r in rows}


# ── Per-question stats (for progress boxes) ───────────────────────────────────

def get_question_stats(question_id: int) -> dict:
    """
    Return lifetime correct/wrong counts for a question across all sessions.
    Result: {"correct": int, "wrong": int}
    """
    with get_connection() as conn:
        row = conn.execute("""
            SELECT
                SUM(CASE WHEN is_correct=1 THEN 1 ELSE 0 END) AS correct,
                SUM(CASE WHEN is_correct=0 THEN 1 ELSE 0 END) AS wrong
            FROM session_answers
            WHERE question_id=?
        """, (question_id,)).fetchone()
        if row:
            return {"correct": row["correct"] or 0, "wrong": row["wrong"] or 0}
        return {"correct": 0, "wrong": 0}
