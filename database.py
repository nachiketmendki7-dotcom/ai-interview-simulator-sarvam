"""Local SQLite database for AI Interview Simulator (no external DB or paid subscription required)."""

from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

DB_PATH = Path(os.getenv("INTERVIEW_DB_PATH", Path(__file__).resolve().parent / "interview_history.db"))


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create tables if they do not already exist."""
    with _get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS interview_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                industry TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'in_progress',
                created_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS interview_qa (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                question_number INTEGER NOT NULL,
                question_text TEXT NOT NULL,
                answer_text TEXT NOT NULL,
                clarity_score INTEGER,
                confidence_score INTEGER,
                relevance_score INTEGER,
                emotion TEXT DEFAULT 'neutral',
                feedback TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES interview_sessions(id)
            );

            CREATE TABLE IF NOT EXISTS session_scores (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                avg_clarity REAL,
                avg_confidence REAL,
                avg_relevance REAL,
                overall_score REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES interview_sessions(id)
            );
            """
        )


init_db()


def get_or_create_user(name: str, email: str) -> str:
    email_clean = email.strip().lower()
    name_clean = name.strip()
    with _get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE email = ?", (email_clean,)).fetchone()
        if row:
            return row["id"]
        user_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO users (id, name, email, created_at) VALUES (?, ?, ?, ?)",
            (user_id, name_clean, email_clean, datetime.now().isoformat()),
        )
        return user_id


def create_session(user_id: str, industry: str, difficulty: str) -> str:
    session_id = str(uuid.uuid4())
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO interview_sessions (id, user_id, industry, difficulty, status, created_at)
            VALUES (?, ?, ?, ?, 'in_progress', ?)
            """,
            (session_id, user_id, industry, difficulty, datetime.now().isoformat()),
        )
    return session_id


def complete_session(session_id: str) -> None:
    with _get_conn() as conn:
        conn.execute(
            "UPDATE interview_sessions SET status = 'completed', completed_at = ? WHERE id = ?",
            (datetime.now().isoformat(), session_id),
        )


def save_qa(
    session_id: str,
    question_number: int,
    question: str,
    answer: str,
    clarity: int,
    confidence: int,
    relevance: int,
    feedback: str,
    emotion: str = "neutral",
) -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO interview_qa (
                id, session_id, question_number, question_text, answer_text,
                clarity_score, confidence_score, relevance_score, emotion, feedback, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                session_id,
                question_number,
                question,
                answer,
                clarity,
                confidence,
                relevance,
                emotion,
                feedback,
                datetime.now().isoformat(),
            ),
        )


def save_final_scores(session_id: str, scores: list[dict]) -> None:
    if not scores:
        return
    avg_clarity = sum(s.get("clarity", 5) for s in scores) / len(scores)
    avg_confidence = sum(s.get("confidence", 5) for s in scores) / len(scores)
    avg_relevance = sum(s.get("relevance", 5) for s in scores) / len(scores)
    overall = (avg_clarity + avg_confidence + avg_relevance) / 3

    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO session_scores (
                id, session_id, avg_clarity, avg_confidence, avg_relevance, overall_score, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                session_id,
                round(avg_clarity, 2),
                round(avg_confidence, 2),
                round(avg_relevance, 2),
                round(overall, 2),
                datetime.now().isoformat(),
            ),
        )


def get_user_history(user_id: str) -> list[dict]:
    with _get_conn() as conn:
        sessions = conn.execute(
            """
            SELECT * FROM interview_sessions
            WHERE user_id = ? AND status = 'completed'
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()

        results = []
        for s in sessions:
            session_dict = dict(s)
            score_rows = conn.execute(
                "SELECT * FROM session_scores WHERE session_id = ? ORDER BY created_at DESC",
                (s["id"],),
            ).fetchall()
            session_dict["session_scores"] = [dict(r) for r in score_rows]
            results.append(session_dict)
        return results


def get_session_qa(session_id: str) -> list[dict]:
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM interview_qa WHERE session_id = ? ORDER BY question_number ASC",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]
