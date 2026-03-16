"""Quiz session logic: shuffling, scoring, timer, wrong stack, flagged stack."""
from __future__ import annotations
import json
import random
import time
from dataclasses import dataclass, field
from typing import Optional

from src.db import database as db

SECTIONS = ["Module/Pakete", "Exceptions", "Strings", "OOP", "Diverses"]
EXAM_N   = 40
PASS_PCT = 0.70


@dataclass
class QuestionCard:
    question_id: int
    q_number: int
    text: str
    section: str
    answers: list[dict]          # shuffled: [{"letter": orig, "text": "..."}]
    correct_letters: set[str]    # original correct letters {"A"} or {"C","D"}
    multi: bool

    def is_correct(self, selected: set[str]) -> bool:
        return selected == self.correct_letters


@dataclass
class QuizSession:
    mode: str                    # 'exam' | 'learn' | 'wrong_stack' | 'flagged'
    cards: list[QuestionCard]
    session_id: int
    timer_minutes: int = 65

    current_index: int = 0
    _answers: dict = field(default_factory=dict)   # question_id -> answer dict
    _start_time: float = field(default_factory=time.time)

    # ── Navigation ──────────────────────────────────────────────────────────

    @property
    def current_card(self) -> Optional[QuestionCard]:
        if self.current_index < len(self.cards):
            return self.cards[self.current_index]
        return None

    @property
    def total(self) -> int:
        return len(self.cards)

    @property
    def answered(self) -> int:
        return len(self._answers)

    def next_question(self):
        self.current_index += 1

    # ── Timer ────────────────────────────────────────────────────────────────

    @property
    def elapsed(self) -> float:
        return time.time() - self._start_time

    @property
    def remaining(self) -> float:
        return max(0.0, self.timer_minutes * 60 - self.elapsed)

    @property
    def time_up(self) -> bool:
        return self.mode == "exam" and self.remaining <= 0

    # ── Scoring ──────────────────────────────────────────────────────────────

    @property
    def score(self) -> int:
        return sum(1 for a in self._answers.values() if a["correct"])

    @property
    def passed(self) -> Optional[bool]:
        if self.mode != "exam":
            return None
        return self.score / self.total >= PASS_PCT if self.total else False

    def section_stats(self) -> dict[str, dict]:
        stats = {s: {"correct": 0, "total": 0} for s in SECTIONS}
        for a in self._answers.values():
            s = a.get("section", "Diverses")
            if s in stats:
                stats[s]["total"] += 1
                if a["correct"]:
                    stats[s]["correct"] += 1
        return stats

    # ── Submitting answers ────────────────────────────────────────────────────

    def submit(self, selected: set[str], flagged: bool = False):
        card = self.current_card
        if not card:
            return
        ok = card.is_correct(selected)
        sel_str = ",".join(sorted(selected)) if selected else ""
        self._answers[card.question_id] = {
            "selected": sel_str,
            "correct": ok,
            "flagged": flagged,
            "section": card.section,
        }
        db.log_answer(self.session_id, card.question_id,
                      sel_str, ok, flagged, card.section)

        # ── Wrong-stack logic ──────────────────────────────────────────────
        if ok:
            # Increment streak; only remove from wrong_stack after 2 correct
            should_remove = db.increment_correct_streak(card.question_id)
            if should_remove:
                db.remove_from_wrong_stack(card.question_id)
        else:
            db.mark_wrong(card.question_id)

        # ── Flagged-stack persistence ─────────────────────────────────────
        if flagged:
            db.add_to_flagged(card.question_id)
        # Note: unflagging is handled explicitly via _toggle_flag in quiz_screen

    def get_answer(self, question_id: int) -> Optional[dict]:
        return self._answers.get(question_id)

    def flagged_cards(self) -> list[QuestionCard]:
        return [c for c in self.cards
                if self._answers.get(c.question_id, {}).get("flagged")]

    def wrong_cards(self) -> list[QuestionCard]:
        return [c for c in self.cards
                if not self._answers.get(c.question_id, {}).get("correct", True)
                and c.question_id in self._answers]

    def finish(self):
        db.finish_session(self.session_id, self.score, self.total, self.passed)


# ── Factory helpers ───────────────────────────────────────────────────────────

def _make_card(row) -> QuestionCard:
    answers = json.loads(row["answers_json"])
    random.shuffle(answers)
    return QuestionCard(
        question_id=row["id"],
        q_number=row["q_number"],
        text=row["text"],
        section=row["section"],
        answers=answers,
        correct_letters=set(row["correct"].split(",")),
        multi=bool(row["multi"]),
    )


def new_exam(timer_minutes: int = 65) -> QuizSession:
    rows = db.get_questions_for_exam(EXAM_N)
    cards = [_make_card(r) for r in rows]
    random.shuffle(cards)
    return QuizSession(
        mode="exam", cards=cards,
        session_id=db.create_session("exam"),
        timer_minutes=timer_minutes,
    )


def new_learn() -> QuizSession:
    rows = db.get_all_questions()
    cards = [_make_card(r) for r in rows]
    random.shuffle(cards)
    return QuizSession(
        mode="learn", cards=cards,
        session_id=db.create_session("learn"),
    )


def new_wrong_stack() -> QuizSession:
    rows = db.get_wrong_stack()
    cards = [_make_card(r) for r in rows]
    return QuizSession(
        mode="wrong_stack", cards=cards,
        session_id=db.create_session("wrong_stack"),
    )


def new_quicktest(n: int = 15, timer_minutes: int = 20) -> QuizSession:
    """Short timed session from random pool – same flow as exam mode."""
    rows = db.get_questions_for_exam(n)
    cards = [_make_card(r) for r in rows]
    random.shuffle(cards)
    return QuizSession(
        mode="exam",   # reuses exam behaviour (timer, no feedback, results)
        cards=cards,
        session_id=db.create_session("exam"),
        timer_minutes=timer_minutes,
    )


def new_flagged() -> QuizSession:
    rows = db.get_flagged_stack()
    cards = [_make_card(r) for r in rows]
    return QuizSession(
        mode="flagged", cards=cards,
        session_id=db.create_session("flagged"),
    )
