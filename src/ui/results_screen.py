"""Results screen – score, section breakdown, wrong answers."""
from __future__ import annotations
import customtkinter as ctk
from src.ui import theme as T
from src.core.quiz_engine import QuizSession, SECTIONS
from src.ui.utils import enable_scroll


class ResultsScreen(ctk.CTkFrame):
    def __init__(self, parent, app, session: QuizSession):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app     = app
        self.session = session
        self._build()

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build(self):
        self._scroll = ctk.CTkScrollableFrame(self, fg_color=T.BG,
                                              scrollbar_button_color=T.BORDER)
        self._scroll.pack(fill="both", expand=True)

        wrap = ctk.CTkFrame(self._scroll, fg_color=T.BG)
        wrap.pack(fill="x", padx=40, pady=30)

        self._hero(wrap)
        self._section_card(wrap)

        wrong = self.session.wrong_cards()
        if wrong:
            self._wrong_card(wrap, wrong)

        flagged = self.session.flagged_cards()
        if flagged and self.session.mode == "exam":
            self._flagged_card(wrap, flagged)

        self._buttons(wrap)

        self.after(50, lambda: enable_scroll(self._scroll, self.app))

    # ── Hero ─────────────────────────────────────────────────────────────────

    def _hero(self, parent):
        score  = self.session.score
        total  = self.session.total
        pct    = round(score / total * 100) if total else 0
        passed = self.session.passed

        if self.session.mode == "exam":
            if passed:
                emoji, grade_text, grade_color = "🏆", "Bestanden!", T.GREEN
            else:
                emoji, grade_text, grade_color = "📚", "Nicht bestanden", T.RED
        else:
            if pct >= 80:
                emoji, grade_text, grade_color = "🏆", "Ausgezeichnet!", T.GREEN
            elif pct >= 60:
                emoji, grade_text, grade_color = "📖", "Gute Arbeit!", T.ORANGE
            else:
                emoji, grade_text, grade_color = "🔄", "Weiter üben!", T.RED

        ctk.CTkLabel(parent, text=emoji, font=("", 56)).pack(pady=(0, 6))
        ctk.CTkLabel(parent, text=grade_text,
                     font=("Helvetica", 24, "bold"),
                     text_color=grade_color).pack()
        ctk.CTkLabel(parent, text=f"{pct} %",
                     font=("Helvetica", 52, "bold"),
                     text_color=grade_color).pack(pady=(4, 0))
        ctk.CTkLabel(parent, text=f"{score} von {total} richtig",
                     font=T.F_BODY, text_color=T.MUTED).pack(pady=(0, 6))

        if self.session.mode == "exam":
            mins  = int(self.session.elapsed) // 60
            secs  = int(self.session.elapsed) % 60
            limit = self.session.timer_minutes
            ctk.CTkLabel(parent, text=f"Zeit: {mins:02d}:{secs:02d} / {limit:02d}:00",
                         font=T.F_SMALL, text_color=T.MUTED).pack()
            thresh_color = T.GREEN if passed else T.RED
            ctk.CTkLabel(parent,
                         text=f"Bestehensgrenze: 70 %  ({'✓ erreicht' if passed else '✗ nicht erreicht'})",
                         font=T.F_SMALL, text_color=thresh_color).pack(pady=(2, 18))
        else:
            ctk.CTkFrame(parent, fg_color="transparent", height=18).pack()

    # ── Section breakdown ─────────────────────────────────────────────────────

    def _section_card(self, parent):
        stats = self.session.section_stats()

        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.BORDER, border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(f, text="ERGEBNIS NACH SECTION",
                     font=("Helvetica", 10, "bold"),
                     text_color=T.BLUE).pack(anchor="w", padx=18, pady=(14, 10))

        section_colors = {
            "OOP":           T.BLUE,
            "Diverses":      T.ORANGE,
            "Strings":       T.GREEN,
            "Exceptions":    T.RED,
            "Module/Pakete": T.MUTED,
        }

        any_data = False
        for sec in SECTIONS:
            d = stats.get(sec, {"correct": 0, "total": 0})
            if d["total"] == 0:
                continue
            any_data = True
            ok, tot = d["correct"], d["total"]
            ratio = ok / tot if tot else 0
            color = section_colors.get(sec, T.BLUE)

            row = ctk.CTkFrame(f, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=4)

            ctk.CTkLabel(row, text=sec, font=T.F_SMALL,
                         text_color=T.TEXT, width=130, anchor="w").pack(side="left")

            bar_bg = ctk.CTkFrame(row, fg_color=T.BG, height=8,
                                  corner_radius=4)
            bar_bg.pack(side="left", fill="x", expand=True, padx=(6, 10))
            bar_bg.update_idletasks()
            fill = ctk.CTkFrame(bar_bg, fg_color=color, height=8,
                                corner_radius=4)
            fill.place(relx=0, rely=0, relwidth=max(ratio, 0.02), relheight=1)

            score_color = T.GREEN if ratio >= 0.7 else T.ORANGE if ratio >= 0.5 else T.RED
            ctk.CTkLabel(row, text=f"{ok}/{tot}",
                         font=("Helvetica", 12, "bold"),
                         text_color=score_color, width=40).pack(side="right")

        if not any_data:
            ctk.CTkLabel(f, text="Keine Daten vorhanden.",
                         font=T.F_SMALL, text_color=T.MUTED).pack(padx=18, pady=8)

        ctk.CTkFrame(f, fg_color="transparent", height=8).pack()

    # ── Wrong answers ─────────────────────────────────────────────────────────

    def _wrong_card(self, parent, wrong_cards):
        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.RED, border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(f, text=f"❌  FALSCH BEANTWORTET  ({len(wrong_cards)})",
                     font=("Helvetica", 10, "bold"),
                     text_color=T.RED).pack(anchor="w", padx=18, pady=(14, 6))

        for card in wrong_cards[:10]:   # show max 10
            ans = self.session.get_answer(card.question_id)
            selected = ans["selected"] if ans else "–"

            row = ctk.CTkFrame(f, fg_color=T.RED_DIM,
                               corner_radius=8)
            row.pack(fill="x", padx=18, pady=3)

            # Question snippet
            first_line = card.text.split("\n")[0][:80]
            ctk.CTkLabel(row, text=f"Q{card.q_number}  {first_line}…",
                         font=T.F_SMALL, text_color=T.TEXT,
                         anchor="w", justify="left",
                         wraplength=500).pack(fill="x", padx=12, pady=(6, 2))

            detail = ctk.CTkFrame(row, fg_color="transparent")
            detail.pack(fill="x", padx=12, pady=(0, 6))
            correct_str = ",".join(sorted(card.correct_letters))
            ctk.CTkLabel(detail,
                         text=f"Gewählt: {selected or '–'}   Richtig: {correct_str}",
                         font=T.F_CODE_S, text_color=T.MUTED).pack(side="left")
            ctk.CTkLabel(detail, text=card.section,
                         font=T.F_SMALL, text_color=T.ORANGE).pack(side="right")

        if len(wrong_cards) > 10:
            ctk.CTkLabel(f,
                         text=f"… und {len(wrong_cards)-10} weitere Fragen",
                         font=T.F_SMALL, text_color=T.MUTED).pack(padx=18, pady=(0, 6))

        ctk.CTkFrame(f, fg_color="transparent", height=4).pack()

    # ── Flagged ───────────────────────────────────────────────────────────────

    def _flagged_card(self, parent, flagged):
        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.ORANGE, border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(f, text=f"🚩  MARKIERTE FRAGEN  ({len(flagged)})",
                     font=("Helvetica", 10, "bold"),
                     text_color=T.ORANGE).pack(anchor="w", padx=18, pady=(14, 6))
        for card in flagged:
            first_line = card.text.split("\n")[0][:80]
            row = ctk.CTkFrame(f, fg_color="#1A1500", corner_radius=8)
            row.pack(fill="x", padx=18, pady=3)
            ctk.CTkLabel(row, text=f"Q{card.q_number}  {first_line}…",
                         font=T.F_SMALL, text_color=T.TEXT,
                         anchor="w", wraplength=500).pack(fill="x", padx=12, pady=6)
        ctk.CTkFrame(f, fg_color="transparent", height=4).pack()

    # ── Buttons ───────────────────────────────────────────────────────────────

    def _buttons(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(8, 0))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)

        ctk.CTkButton(row, text="← Zurück",
                      height=46, corner_radius=10,
                      fg_color=T.SURFACE,
                      border_color=T.BORDER, border_width=1,
                      text_color=T.TEXT, hover_color=T.BORDER,
                      font=("Helvetica", 14, "bold"),
                      command=self.app.show_home).grid(
            row=0, column=0, padx=(0, 6), sticky="ew")

        mode = self.session.mode
        ctk.CTkButton(row, text="Nochmal 🔄",
                      height=46, corner_radius=10,
                      fg_color=T.BLUE,
                      hover_color="#3A80D4",
                      text_color=T.BG,
                      font=("Helvetica", 14, "bold"),
                      command=lambda: self.app.show_quiz(
                          mode, self.session.timer_minutes)
                      ).grid(row=0, column=1, padx=(6, 0), sticky="ew")

        if self.session.wrong_cards():
            ctk.CTkButton(parent, text="❌ Falsch-Stapel üben",
                          height=42, corner_radius=10,
                          fg_color=T.RED_DIM,
                          border_color=T.RED, border_width=1,
                          text_color=T.RED, hover_color="#3D0A0A",
                          font=("Helvetica", 13, "bold"),
                          command=lambda: self.app.show_quiz("wrong_stack")
                          ).pack(fill="x", pady=(10, 0))
