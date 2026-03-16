"""Quiz screen – handles Exam, Learn and Wrong-Stack modes."""
from __future__ import annotations
import customtkinter as ctk
from src.ui import theme as T
from src.core.quiz_engine import QuizSession
from src.ui.utils import enable_scroll
from src.db import database as db


# ── Answer button widget ──────────────────────────────────────────────────────

class AnswerBtn(ctk.CTkFrame):
    """Clickable answer option with circle badge + text, fully colour-aware."""

    def __init__(self, parent, letter: str, text: str, on_click, **kw):
        super().__init__(parent,
                         fg_color=T.SURFACE,
                         border_color=T.BORDER, border_width=1,
                         corner_radius=10, cursor="hand2", **kw)
        self._on_click = on_click
        self._selected = False
        self._locked   = False

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=12, pady=10)

        # Circle badge
        self._badge = ctk.CTkLabel(inner, text=letter,
                                   font=("Helvetica", 11, "bold"),
                                   text_color=T.MUTED,
                                   fg_color=T.BG,
                                   corner_radius=12,
                                   width=26, height=26)
        self._badge.pack(side="left", padx=(0, 10))

        # Answer text (multi-line aware)
        self._label = ctk.CTkLabel(inner, text=text,
                                   font=T.F_BODY,
                                   text_color=T.TEXT,
                                   justify="left",
                                   anchor="w",
                                   wraplength=480)
        self._label.pack(side="left", fill="x", expand=True)

        # Bind clicks on frame and all children
        for w in (self, inner, self._badge, self._label):
            w.bind("<Button-1>", self._click)
        self.bind("<Enter>", self._hover_on)
        self.bind("<Leave>", self._hover_off)

    # ── Interaction ───────────────────────────────────────────────────────────

    def _click(self, _=None):
        if not self._locked:
            self._on_click()

    def _hover_on(self, _=None):
        if not self._locked and not self._selected:
            self.configure(fg_color="#1A2030")

    def _hover_off(self, _=None):
        if not self._locked and not self._selected:
            self.configure(fg_color=T.SURFACE)

    # ── State ─────────────────────────────────────────────────────────────────

    def set_selected(self, on: bool):
        self._selected = on
        if on:
            self.configure(fg_color=T.BLUE_DIM, border_color=T.BLUE)
            self._label.configure(text_color=T.BLUE)
            self._badge.configure(text_color=T.BLUE, fg_color="#0D2040")
        else:
            self.configure(fg_color=T.SURFACE, border_color=T.BORDER)
            self._label.configure(text_color=T.TEXT)
            self._badge.configure(text_color=T.MUTED, fg_color=T.BG)

    def set_correct(self):
        self._locked = True
        self.configure(fg_color=T.GREEN_DIM, border_color=T.GREEN, cursor="arrow")
        self._label.configure(text_color=T.GREEN)
        self._badge.configure(text="✓", text_color=T.GREEN, fg_color="#0A2010")

    def set_wrong(self):
        self._locked = True
        self.configure(fg_color=T.RED_DIM, border_color=T.RED, cursor="arrow")
        self._label.configure(text_color=T.RED)
        self._badge.configure(text="✗", text_color=T.RED, fg_color="#2A0A0A")

    def set_neutral(self):
        self._locked = True
        self.configure(fg_color=T.SURFACE, border_color=T.BORDER, cursor="arrow")
        self._label.configure(text_color=T.MUTED)
        self._badge.configure(text_color="#444C56", fg_color=T.BG)

    def lock(self):
        self._locked = True
        self.configure(cursor="arrow")


# ── Progress boxes widget ─────────────────────────────────────────────────────

class ProgressBoxes(ctk.CTkFrame):
    """
    Row of small coloured squares showing lifetime correct / wrong history.
      Left side:  up to MAX_OK  green  squares (correct answers)
      Right side: up to MAX_ERR red    squares (wrong answers)
    Only shown in learn / wrong_stack / flagged modes.
    """
    MAX_OK  = 3
    MAX_ERR = 5
    SIZE    = 10   # px per square
    GAP     = 3    # px gap between squares

    def __init__(self, parent, **kw):
        super().__init__(parent, fg_color="transparent", **kw)
        self._ok_boxes:  list[ctk.CTkFrame] = []
        self._err_boxes: list[ctk.CTkFrame] = []
        self._build()

    def _build(self):
        # Green boxes (left)
        for _ in range(self.MAX_OK):
            b = ctk.CTkFrame(self, fg_color=T.BORDER,
                             width=self.SIZE, height=self.SIZE,
                             corner_radius=2)
            b.pack(side="left", padx=(0, self.GAP))
            b.pack_propagate(False)
            self._ok_boxes.append(b)

        # Small spacer between sides
        ctk.CTkFrame(self, fg_color="transparent",
                     width=6, height=self.SIZE).pack(side="left")

        # Red boxes (right)
        for _ in range(self.MAX_ERR):
            b = ctk.CTkFrame(self, fg_color=T.BORDER,
                             width=self.SIZE, height=self.SIZE,
                             corner_radius=2)
            b.pack(side="left", padx=(0, self.GAP))
            b.pack_propagate(False)
            self._err_boxes.append(b)

    def update_stats(self, correct: int, wrong: int):
        """Fill boxes based on lifetime correct/wrong counts."""
        for i, box in enumerate(self._ok_boxes):
            box.configure(fg_color=T.GREEN if i < correct else T.BORDER)
        for i, box in enumerate(self._err_boxes):
            box.configure(fg_color=T.RED if i < wrong else T.BORDER)


# ── Quiz screen ───────────────────────────────────────────────────────────────

class QuizScreen(ctk.CTkFrame):
    def __init__(self, parent, app, session: QuizSession):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app     = app
        self.session = session
        self._flagged  = False
        self._selected: set[str] = set()   # selected original letters
        self._confirmed = False
        self._timer_job = None
        self._answer_btns: list[tuple[str, AnswerBtn]] = []  # (orig_letter, widget)

        self._build()
        self._load_question()
        if session.mode == "exam":
            self._tick()

    # ── Static layout ─────────────────────────────────────────────────────────

    def _build(self):
        # ── Top bar ───────────────────────────────────────────────────────────
        topbar = ctk.CTkFrame(self, fg_color=T.SURFACE,
                              border_color=T.BORDER, border_width=0,
                              corner_radius=0, height=52)
        topbar.pack(fill="x")
        topbar.pack_propagate(False)

        tb_inner = ctk.CTkFrame(topbar, fg_color="transparent")
        tb_inner.pack(fill="both", expand=True, padx=20)

        self._q_label = ctk.CTkLabel(tb_inner, text="",
                                     font=("Helvetica", 13, "bold"),
                                     text_color=T.TEXT)
        self._q_label.pack(side="left")

        self._section_badge = ctk.CTkLabel(tb_inner, text="",
                                           font=("Helvetica", 11, "bold"),
                                           text_color=T.BLUE,
                                           fg_color=T.BLUE_DIM,
                                           corner_radius=8,
                                           padx=10, pady=3)
        self._section_badge.pack(side="left", padx=10)

        # Flag button (exam + learn)
        self._flag_btn = ctk.CTkButton(tb_inner, text="🚩 Markieren",
                                       width=120, height=32,
                                       fg_color="transparent",
                                       border_color=T.BORDER, border_width=1,
                                       text_color=T.MUTED,
                                       hover_color=T.SURFACE,
                                       font=T.F_SMALL,
                                       corner_radius=8,
                                       command=self._toggle_flag)
        self._flag_btn.pack(side="right")

        ctk.CTkButton(tb_inner, text="✕ Abbrechen",
                      width=110, height=32,
                      fg_color="transparent",
                      border_color=T.BORDER, border_width=1,
                      text_color=T.MUTED,
                      hover_color=T.SURFACE,
                      font=T.F_SMALL,
                      corner_radius=8,
                      command=self._cancel).pack(side="right", padx=(0, 6))

        # ── Progress bar ──────────────────────────────────────────────────────
        prog_frame = ctk.CTkFrame(self, fg_color=T.BG)
        prog_frame.pack(fill="x", padx=20, pady=(10, 0))

        self._prog_bar = ctk.CTkProgressBar(prog_frame,
                                            height=6,
                                            progress_color=T.BLUE,
                                            fg_color=T.SURFACE,
                                            corner_radius=3)
        self._prog_bar.set(0)
        self._prog_bar.pack(fill="x", side="left", expand=True)

        self._prog_lbl = ctk.CTkLabel(prog_frame, text="0 %",
                                      font=T.F_SMALL, text_color=T.MUTED,
                                      width=40)
        self._prog_lbl.pack(side="right", padx=(8, 0))

        # ── Timer bar (exam only) ──────────────────────────────────────────────
        self._timer_frame = ctk.CTkFrame(self, fg_color=T.BG)
        self._timer_frame.pack(fill="x", padx=20, pady=(6, 0))

        timer_row = ctk.CTkFrame(self._timer_frame, fg_color="transparent")
        timer_row.pack(fill="x")

        ctk.CTkLabel(timer_row, text="⏱", font=("", 13),
                     text_color=T.MUTED).pack(side="left", padx=(0, 6))

        self._timer_bar = ctk.CTkProgressBar(timer_row,
                                             height=6,
                                             progress_color=T.GREEN,
                                             fg_color=T.SURFACE,
                                             corner_radius=3)
        self._timer_bar.set(1.0)
        self._timer_bar.pack(fill="x", side="left", expand=True)

        self._timer_lbl = ctk.CTkLabel(timer_row, text="65:00",
                                       font=("Helvetica", 12, "bold"),
                                       text_color=T.GREEN, width=52)
        self._timer_lbl.pack(side="right", padx=(8, 0))

        if self.session.mode != "exam":
            self._timer_frame.pack_forget()

        # ── Scrollable question + answers area ────────────────────────────────
        self._scroll = ctk.CTkScrollableFrame(self, fg_color=T.BG,
                                              scrollbar_button_color=T.BORDER)
        self._scroll.pack(fill="both", expand=True, padx=20, pady=10)
        self.after(50, lambda: enable_scroll(self._scroll, self.app))

        # Question card
        self._q_card = ctk.CTkFrame(self._scroll, fg_color=T.SURFACE,
                                    border_color=T.BORDER, border_width=1,
                                    corner_radius=12)
        self._q_card.pack(fill="x", pady=(0, 12))

        self._q_hint = ctk.CTkLabel(self._q_card, text="",
                                    font=("Helvetica", 11, "bold"),
                                    text_color=T.ORANGE)
        # packed later only for multi-select questions

        self._q_text = ctk.CTkLabel(self._q_card, text="",
                                    font=T.F_BODY,
                                    text_color=T.TEXT,
                                    justify="left",
                                    anchor="nw",
                                    wraplength=580)
        self._q_text.pack(fill="x", padx=18, pady=(14, 6))

        # Code block (shown only when question has code lines)
        self._code_frame = ctk.CTkFrame(self._q_card, fg_color=T.BG,
                                        corner_radius=8)
        self._code_lbl = ctk.CTkLabel(self._code_frame, text="",
                                      font=T.F_CODE,
                                      text_color="#A9B7C6",
                                      justify="left",
                                      anchor="nw")
        self._code_lbl.pack(fill="both", padx=14, pady=10)

        # Progress boxes row (learn / wrong_stack / flagged modes only)
        self._prog_boxes_row = ctk.CTkFrame(self._q_card, fg_color="transparent")
        self._prog_boxes = ProgressBoxes(self._prog_boxes_row)
        self._prog_boxes.pack(side="left")
        if self.session.mode == "exam":
            self._prog_boxes_row.pack_forget()
        else:
            self._prog_boxes_row.pack(anchor="w", padx=18, pady=(0, 10))

        ctk.CTkFrame(self._q_card, fg_color="transparent", height=4).pack()

        # Answer container
        self._ans_frame = ctk.CTkFrame(self._scroll, fg_color="transparent")
        self._ans_frame.pack(fill="x", pady=(0, 8))

        # Feedback panel (learn mode)
        self._feedback = ctk.CTkFrame(self._scroll, fg_color=T.GREEN_DIM,
                                      border_color=T.GREEN, border_width=1,
                                      corner_radius=10)
        self._fb_text = ctk.CTkLabel(self._feedback, text="",
                                     font=T.F_SMALL,
                                     text_color=T.TEXT,
                                     justify="left",
                                     anchor="nw",
                                     wraplength=580)
        self._fb_text.pack(fill="x", padx=14, pady=12)

        # ── Bottom action bar ─────────────────────────────────────────────────
        bottom = ctk.CTkFrame(self, fg_color=T.SURFACE,
                              border_color=T.BORDER, border_width=0,
                              corner_radius=0, height=70)
        bottom.pack(fill="x", side="bottom")
        bottom.pack_propagate(False)

        btn_row = ctk.CTkFrame(bottom, fg_color="transparent")
        btn_row.pack(fill="both", expand=True, padx=20)

        self._action_btn = ctk.CTkButton(btn_row,
                                         text="Antwort bestätigen",
                                         height=44,
                                         fg_color=T.BORDER,
                                         hover_color=T.BORDER,
                                         text_color=T.MUTED,
                                         font=("Helvetica", 14, "bold"),
                                         corner_radius=10,
                                         state="disabled",
                                         command=self._on_action)
        self._action_btn.pack(fill="x", pady=13)

    # ── Question loading ──────────────────────────────────────────────────────

    def _load_question(self):
        self._confirmed = False
        self._selected  = set()

        # Clear old answer buttons
        for _, btn in self._answer_btns:
            btn.destroy()
        self._answer_btns.clear()
        self._feedback.pack_forget()

        card = self.session.current_card
        if card is None:
            self._finish()
            return

        # Pre-load persistent flag state from DB
        self._flagged = db.is_flagged(card.question_id)

        # Update progress boxes (non-exam modes)
        if self.session.mode != "exam":
            stats = db.get_question_stats(card.question_id)
            self._prog_boxes.update_stats(stats["correct"], stats["wrong"])

        n     = self.session.current_index + 1
        total = self.session.total
        pct   = (self.session.current_index) / total

        # Header
        self._q_label.configure(text=f"Frage  {n} / {total}")
        self._section_badge.configure(text=card.section)
        if self._flagged:
            self._flag_btn.configure(text="🚩 Markiert",
                                     text_color=T.ORANGE,
                                     border_color=T.ORANGE)
        else:
            self._flag_btn.configure(text="🚩 Markieren",
                                     text_color=T.MUTED,
                                     border_color=T.BORDER)
        # Progress
        self._prog_bar.set(pct)
        self._prog_lbl.configure(text=f"{int(pct*100)} %")

        # Question text vs. code split
        lines = card.text.split("\n")
        text_lines, code_lines = [], []
        code_started = False
        for line in lines:
            if not code_started:
                # Detect transition to code
                stripped = line.strip()
                is_code = (
                    stripped and
                    (stripped[0].islower() or stripped[0] in "([{\"'#") and
                    any(kw in stripped for kw in
                        ["=", "(", ":", "import ", "from ", "def ", "class ",
                         "for ", "while ", "if ", "try:", "except", "return",
                         "print(", "raise ", "pass"])
                )
                if is_code:
                    code_started = True
                    code_lines.append(line)
                else:
                    text_lines.append(line)
            else:
                code_lines.append(line)

        q_text = "\n".join(text_lines).strip()
        code   = "\n".join(code_lines).strip()

        self._q_text.configure(text=q_text or card.text)

        if code:
            self._code_frame.pack(fill="x", padx=18, pady=(0, 8))
            self._code_lbl.configure(text=code)
        else:
            self._code_frame.pack_forget()

        # Multi-select hint
        if card.multi:
            self._q_hint.configure(
                text=f"  ☑  Mehrfachauswahl – wähle {len(card.correct_letters)} Antworten")
            self._q_hint.pack(padx=18, pady=(0, 4))
        else:
            self._q_hint.pack_forget()

        # Action button
        self._action_btn.configure(text="Antwort bestätigen",
                                   fg_color=T.BORDER,
                                   hover_color=T.BORDER,
                                   text_color=T.MUTED,
                                   state="disabled")

        # Build answer buttons
        for i, ans in enumerate(card.answers):
            letter_label = chr(65 + i)   # display A/B/C/D
            orig_letter  = ans["letter"] # original letter for correctness check

            btn = AnswerBtn(self._ans_frame,
                            letter=letter_label,
                            text=ans["text"],
                            on_click=lambda ol=orig_letter: self._select(ol))
            btn.pack(fill="x", pady=3)
            self._answer_btns.append((orig_letter, btn))

    # ── Selection logic ───────────────────────────────────────────────────────

    def _select(self, orig_letter: str):
        if self._confirmed:
            return

        card = self.session.current_card
        if not card:
            return

        if card.multi:
            if orig_letter in self._selected:
                self._selected.discard(orig_letter)
            else:
                self._selected.add(orig_letter)
        else:
            self._selected = {orig_letter}

        for ol, btn in self._answer_btns:
            btn.set_selected(ol in self._selected)

        if self._selected:
            self._action_btn.configure(state="normal",
                                       fg_color=T.BLUE,
                                       hover_color="#3A80D4",
                                       text_color=T.BG)
        else:
            self._action_btn.configure(state="disabled",
                                       fg_color=T.BORDER,
                                       hover_color=T.BORDER,
                                       text_color=T.MUTED)

    # ── Confirm / Next ────────────────────────────────────────────────────────

    def _on_action(self):
        if not self._confirmed:
            self._confirm()
        else:
            self._next()

    def _confirm(self):
        card = self.session.current_card
        if not card:
            return

        self._confirmed = True
        is_correct = card.is_correct(self._selected)
        self.session.submit(self._selected, self._flagged)

        # Colour answer buttons
        for ol, btn in self._answer_btns:
            if ol in card.correct_letters:
                btn.set_correct()
            elif ol in self._selected and ol not in card.correct_letters:
                btn.set_wrong()
            else:
                btn.set_neutral()

        # Feedback panel (learn + wrong_stack modes)
        if self.session.mode != "exam":
            result_text = "✓  Richtig!" if is_correct else "✗  Falsch."
            correct_txt = ", ".join(
                next(a["text"] for a in card.answers if a["letter"] == l)
                for l in sorted(card.correct_letters)
            )
            fb_msg = f"{result_text}   Korrekte Antwort: {correct_txt}"
            self._fb_text.configure(text=fb_msg)
            self._feedback.configure(
                fg_color=T.GREEN_DIM if is_correct else T.RED_DIM,
                border_color=T.GREEN if is_correct else T.RED)
            self._feedback.pack(fill="x", pady=(0, 8))

        # Refresh progress boxes immediately after answer
        if self.session.mode != "exam":
            stats = db.get_question_stats(card.question_id)
            self._prog_boxes.update_stats(stats["correct"], stats["wrong"])

        # Update action button
        last = self.session.current_index + 1 >= self.session.total
        self._action_btn.configure(
            text="Ergebnis anzeigen →" if last else "Nächste Frage →",
            fg_color=T.GREEN if is_correct else T.ORANGE,
            hover_color=T.GREEN if is_correct else T.ORANGE,
            text_color=T.BG,
            state="normal")

    def _next(self):
        if self._timer_job:
            self.after_cancel(self._timer_job)
            self._timer_job = None

        self.session.next_question()
        if self.session.current_card is None:
            self._finish()
        else:
            self._load_question()
            if self.session.mode == "exam":
                self._tick()

    # ── Flag ─────────────────────────────────────────────────────────────────

    def _toggle_flag(self):
        card = self.session.current_card
        self._flagged = not self._flagged
        if self._flagged:
            self._flag_btn.configure(text="🚩 Markiert",
                                     text_color=T.ORANGE,
                                     border_color=T.ORANGE)
            if card:
                db.add_to_flagged(card.question_id)
        else:
            self._flag_btn.configure(text="🚩 Markieren",
                                     text_color=T.MUTED,
                                     border_color=T.BORDER)
            if card:
                db.remove_from_flagged(card.question_id)

    # ── Timer ─────────────────────────────────────────────────────────────────

    def _tick(self):
        rem = self.session.remaining
        total_secs = self.session.timer_minutes * 60
        ratio = rem / total_secs if total_secs > 0 else 0

        mins = int(rem) // 60
        secs = int(rem) % 60
        self._timer_lbl.configure(text=f"{mins:02d}:{secs:02d}")
        self._timer_bar.set(ratio)

        if ratio > 0.5:
            color = T.GREEN
        elif ratio > 0.25:
            color = T.ORANGE
        else:
            color = T.RED

        self._timer_bar.configure(progress_color=color)
        self._timer_lbl.configure(text_color=color)

        if self.session.time_up:
            self._finish()
            return

        self._timer_job = self.after(1000, self._tick)

    # ── Finish ────────────────────────────────────────────────────────────────

    def _finish(self):
        if self._timer_job:
            self.after_cancel(self._timer_job)
        self.session.finish()
        self.app.show_results(self.session)

    def _cancel(self):
        if self._timer_job:
            self.after_cancel(self._timer_job)
        self.session.finish()
        self.app.show_home()
