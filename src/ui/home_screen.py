"""Home screen – mode selection, stats, stacks."""
from __future__ import annotations
import customtkinter as ctk
from src.db import database as db
from src.ui import theme as T
from src.ui.utils import enable_scroll


class HomeScreen(ctk.CTkFrame):
    # Schnelltest defaults
    _QT_COUNTS = [10, 15, 20]
    _QT_TIMES  = [15, 20, 30]

    def __init__(self, parent, app):
        super().__init__(parent, fg_color=T.BG, corner_radius=0)
        self.app = app
        # Schnelltest selection state
        self._qt_n    = ctk.IntVar(value=15)
        self._qt_mins = ctk.IntVar(value=20)
        self._build()

    # ── Layout ────────────────────────────────────────────────────────────────

    def _build(self):
        self._scroll = ctk.CTkScrollableFrame(self, fg_color=T.BG,
                                              scrollbar_button_color=T.BORDER)
        self._scroll.pack(fill="both", expand=True)

        wrap = ctk.CTkFrame(self._scroll, fg_color=T.BG)
        wrap.pack(fill="x", padx=48, pady=32)

        self._header(wrap)
        self._mode_row(wrap)
        self._quicktest_card(wrap)
        self._wrong_stack_card(wrap)
        self._flagged_stack_card(wrap)
        self._stats_card(wrap)

        self.after(50, lambda: enable_scroll(self._scroll, self.app))

    # ── Header ────────────────────────────────────────────────────────────────

    def _header(self, parent):
        ctk.CTkLabel(parent, text="🐍", font=("", 56)).pack(pady=(0, 6))
        ctk.CTkLabel(parent, text="PCAP-31-03 Trainer",
                     font=T.F_TITLE, text_color=T.BLUE).pack()
        ctk.CTkLabel(parent, text="Python Institute · Zertifizierungsvorbereitung",
                     font=T.F_SMALL, text_color=T.MUTED).pack(pady=(4, 28))

    # ── Main mode cards ───────────────────────────────────────────────────────

    def _mode_row(self, parent):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))
        row.columnconfigure(0, weight=1)
        row.columnconfigure(1, weight=1)

        self._card(row, col=0,
                   icon="🎯", title="Prüfungsmodus",
                   lines=["40 Fragen · 65 Minuten", "70 % zum Bestehen"],
                   color=T.BLUE,
                   cmd=self._start_exam)
        self._card(row, col=1,
                   icon="📖", title="Lernmodus",
                   lines=["Alle 191 Fragen", "Kein Timer · Sofort-Feedback"],
                   color=T.GREEN,
                   cmd=lambda: self.app.show_quiz("learn"))

    def _card(self, parent, col, icon, title, lines, color, cmd):
        pad = (0, 6) if col == 0 else (6, 0)
        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.BORDER, border_width=1, corner_radius=12)
        f.grid(row=0, column=col, padx=pad, sticky="nsew")
        inner = ctk.CTkFrame(f, fg_color="transparent")
        inner.pack(padx=18, pady=18, fill="both", expand=True)
        ctk.CTkLabel(inner, text=icon, font=("", 34)).pack(pady=(0, 6))
        ctk.CTkLabel(inner, text=title, font=T.F_H2, text_color=color).pack()
        for line in lines:
            ctk.CTkLabel(inner, text=line, font=T.F_SMALL,
                         text_color=T.MUTED).pack(pady=1)
        ctk.CTkButton(inner, text="Starten →", command=cmd,
                      fg_color=color, hover_color=color,
                      text_color=T.BG, font=("Helvetica", 13, "bold"),
                      corner_radius=8, height=38).pack(fill="x", pady=(14, 0))

    def _start_exam(self):
        self.app.show_quiz("exam", timer_minutes=65)

    # ── Schnelltest card ──────────────────────────────────────────────────────

    def _quicktest_card(self, parent):
        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.BORDER, border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 10))

        inner = ctk.CTkFrame(f, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=12)

        # Title row
        title_row = ctk.CTkFrame(inner, fg_color="transparent")
        title_row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(title_row, text="⚡  Schnelltest",
                     font=T.F_H2, text_color=T.ORANGE).pack(side="left")
        ctk.CTkLabel(title_row,
                     text="Zufällige Fragen · mit Timer · wie Prüfungsmodus",
                     font=T.F_SMALL, text_color=T.MUTED).pack(side="left", padx=(12, 0))

        # Config + button row
        cfg_row = ctk.CTkFrame(inner, fg_color="transparent")
        cfg_row.pack(fill="x")

        # Fragen count toggle
        ctk.CTkLabel(cfg_row, text="Fragen:", font=T.F_SMALL,
                     text_color=T.MUTED, width=52).pack(side="left")
        self._qt_count_btns = {}
        for n in self._QT_COUNTS:
            b = ctk.CTkButton(cfg_row, text=str(n), width=38, height=28,
                              font=T.F_SMALL, corner_radius=6,
                              command=lambda v=n: self._qt_select_n(v))
            b.pack(side="left", padx=2)
            self._qt_count_btns[n] = b

        # Spacer
        ctk.CTkFrame(cfg_row, fg_color="transparent", width=16).pack(side="left")

        # Minutes toggle
        ctk.CTkLabel(cfg_row, text="Zeit:", font=T.F_SMALL,
                     text_color=T.MUTED, width=36).pack(side="left")
        self._qt_time_btns = {}
        for m in self._QT_TIMES:
            b = ctk.CTkButton(cfg_row, text=f"{m} min", width=52, height=28,
                              font=T.F_SMALL, corner_radius=6,
                              command=lambda v=m: self._qt_select_mins(v))
            b.pack(side="left", padx=2)
            self._qt_time_btns[m] = b

        # Start button (right-aligned)
        ctk.CTkButton(cfg_row, text="Start →", width=80, height=28,
                      fg_color=T.ORANGE, hover_color="#B07030",
                      text_color=T.BG, font=("Helvetica", 12, "bold"),
                      corner_radius=6,
                      command=self._start_quicktest).pack(side="right")

        # Initialise toggle states
        self._qt_select_n(self._qt_n.get())
        self._qt_select_mins(self._qt_mins.get())

    def _qt_select_n(self, value: int):
        self._qt_n.set(value)
        for n, b in self._qt_count_btns.items():
            if n == value:
                b.configure(fg_color=T.ORANGE, text_color=T.BG,
                            hover_color=T.ORANGE)
            else:
                b.configure(fg_color=T.BORDER, text_color=T.TEXT,
                            hover_color="#3A3F48")

    def _qt_select_mins(self, value: int):
        self._qt_mins.set(value)
        for m, b in self._qt_time_btns.items():
            if m == value:
                b.configure(fg_color=T.ORANGE, text_color=T.BG,
                            hover_color=T.ORANGE)
            else:
                b.configure(fg_color=T.BORDER, text_color=T.TEXT,
                            hover_color="#3A3F48")

    def _start_quicktest(self):
        self.app.show_quiz("quicktest",
                           timer_minutes=self._qt_mins.get(),
                           n_questions=self._qt_n.get())

    # ── Wrong-stack card ──────────────────────────────────────────────────────

    def _wrong_stack_card(self, parent):
        n = db.wrong_stack_count()
        active = n > 0
        color = T.RED if active else T.MUTED
        hover = "#C0392B" if active else T.BORDER

        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.RED if active else T.BORDER,
                         border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 8))

        inner = ctk.CTkFrame(f, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=14)

        left = ctk.CTkFrame(inner, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text="❌  Falsch-Stapel",
                     font=T.F_H2, text_color=color).pack(anchor="w")
        sub = (f"{n} Fragen zum Wiederholen  ·  erst nach 2× richtig entfernt"
               if active else "Noch keine falschen Antworten")
        ctk.CTkLabel(left, text=sub, font=T.F_SMALL,
                     text_color=T.MUTED).pack(anchor="w", pady=(2, 0))

        btn_col = ctk.CTkFrame(inner, fg_color="transparent")
        btn_col.pack(side="right")

        ctk.CTkButton(btn_col, text="Üben →", width=90,
                      fg_color=color, hover_color=hover,
                      text_color=T.BG if active else T.MUTED,
                      state="normal" if active else "disabled",
                      command=lambda: self.app.show_quiz("wrong_stack"),
                      corner_radius=8).pack(side="left")

        ctk.CTkButton(btn_col, text="↺", width=36,
                      fg_color="transparent",
                      border_color=T.BORDER if active else "#2A2A2A",
                      border_width=1,
                      text_color=T.MUTED if active else "#333333",
                      hover_color=T.SURFACE,
                      state="normal" if active else "disabled",
                      command=self._reset_wrong_stack,
                      font=("Helvetica", 15),
                      corner_radius=8).pack(side="left", padx=(6, 0))

    def _reset_wrong_stack(self):
        db.reset_wrong_stack()
        self.app.show_home()

    # ── Flagged-stack card ────────────────────────────────────────────────────

    def _flagged_stack_card(self, parent):
        n = db.flagged_count()
        active = n > 0
        color = T.ORANGE if active else T.MUTED
        hover = "#B07030" if active else T.BORDER

        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.ORANGE if active else T.BORDER,
                         border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 10))

        inner = ctk.CTkFrame(f, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=14)

        left = ctk.CTkFrame(inner, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text="🚩  Unsicher-Stapel",
                     font=T.F_H2, text_color=color).pack(anchor="w")
        sub = f"{n} markierte Fragen" if active else "Noch keine markierten Fragen"
        ctk.CTkLabel(left, text=sub, font=T.F_SMALL,
                     text_color=T.MUTED).pack(anchor="w", pady=(2, 0))

        ctk.CTkButton(inner, text="Üben →", width=90,
                      fg_color=color, hover_color=hover,
                      text_color=T.BG if active else T.MUTED,
                      state="normal" if active else "disabled",
                      command=lambda: self.app.show_quiz("flagged"),
                      corner_radius=8).pack(side="right")

    # ── Stats card ────────────────────────────────────────────────────────────

    def _stats_card(self, parent):
        f = ctk.CTkFrame(parent, fg_color=T.SURFACE,
                         border_color=T.BORDER, border_width=1, corner_radius=12)
        f.pack(fill="x", pady=(0, 24))
        ctk.CTkLabel(f, text="STATISTIK", font=("Helvetica", 10, "bold"),
                     text_color=T.BLUE).pack(anchor="w", padx=18, pady=(14, 6))

        stat_rows = [
            ("Fragen gesamt",      str(db.question_count())),
            ("Im Falsch-Stapel",   str(db.wrong_stack_count())),
            ("Im Unsicher-Stapel", str(db.flagged_count())),
            ("Bestehensgrenze",    "70 %"),
            ("Prüfung",            "40 Fragen · 65 Minuten"),
        ]
        for label, value in stat_rows:
            r = ctk.CTkFrame(f, fg_color="transparent")
            r.pack(fill="x", padx=18, pady=3)
            ctk.CTkLabel(r, text=label, font=T.F_BODY,
                         text_color=T.MUTED).pack(side="left")
            ctk.CTkLabel(r, text=value, font=("Helvetica", 13, "bold"),
                         text_color=T.TEXT).pack(side="right")

        # Divider
        ctk.CTkFrame(f, fg_color=T.BORDER, height=1).pack(fill="x", padx=18, pady=(8, 0))

        # Section weights
        ctk.CTkLabel(f, text="PRÜFUNGSANTEILE", font=("Helvetica", 10, "bold"),
                     text_color=T.BLUE).pack(anchor="w", padx=18, pady=(10, 6))
        sections = [
            ("OOP",           34, T.BLUE),
            ("Diverses",      22, T.ORANGE),
            ("Strings",       18, T.GREEN),
            ("Exceptions",    14, T.RED),
            ("Module/Pakete", 12, T.MUTED),
        ]
        for name, pct, color in sections:
            row = ctk.CTkFrame(f, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=2)
            ctk.CTkLabel(row, text=name, font=T.F_SMALL,
                         text_color=T.TEXT, width=120, anchor="w").pack(side="left")
            bar_bg = ctk.CTkFrame(row, fg_color=T.BG, height=6, corner_radius=3)
            bar_bg.pack(side="left", fill="x", expand=True, padx=(6, 8))
            bar_bg.update_idletasks()
            bar_fill = ctk.CTkFrame(bar_bg, fg_color=color, height=6, corner_radius=3)
            bar_fill.place(relx=0, rely=0, relwidth=pct / 100, relheight=1)
            ctk.CTkLabel(row, text=f"{pct} %", font=T.F_SMALL,
                         text_color=T.MUTED, width=36).pack(side="right")
        ctk.CTkFrame(f, fg_color="transparent", height=10).pack()
