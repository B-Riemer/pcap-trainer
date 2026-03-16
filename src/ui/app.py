"""Main application window and screen manager."""
from __future__ import annotations
import platform
import customtkinter as ctk
from src.ui import theme as T

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

_IS_MAC = platform.system() == "Darwin"


class PCAPApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PCAP-31-03 Trainer")
        self.geometry("720x820")
        self.minsize(640, 720)
        self.configure(fg_color=T.BG)
        self._screen = None
        self._active_scroll_canvas = None

        # Belt-and-suspenders: bind_all on root window as initial fallback.
        # enable_scroll() in utils.py will re-register with a canvas-aware
        # closure after each screen is created.
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self.bind_all("<Button-4>", lambda e: self._do_scroll(-1))
        self.bind_all("<Button-5>", lambda e: self._do_scroll( 1))

        self.show_home()

    # ── Scroll handling ───────────────────────────────────────────────────────

    def set_active_scroll(self, canvas) -> None:
        self._active_scroll_canvas = canvas

    def _on_mousewheel(self, event):
        canvas = self._find_scroll_canvas(event.widget)
        if canvas is None:
            canvas = self._active_scroll_canvas
        if canvas is None:
            return

        try:
            d = float(event.delta)
        except (TypeError, ValueError, AttributeError):
            return

        if _IS_MAC:
            scaled = int(-d)
            units = scaled if scaled != 0 else (-1 if d > 0 else 1 if d < 0 else 0)
        else:
            units = int(-d / 120)

        if units == 0:
            return
        try:
            canvas.yview_scroll(units, "units")
        except Exception:
            pass

    def _do_scroll(self, direction: int):
        if self._active_scroll_canvas:
            try:
                self._active_scroll_canvas.yview_scroll(direction, "units")
            except Exception:
                pass

    @staticmethod
    def _find_scroll_canvas(widget):
        """Walk widget hierarchy upward to find the nearest CTkScrollableFrame's canvas."""
        w = widget
        while w is not None:
            try:
                if hasattr(w, "_parent_canvas"):
                    return w._parent_canvas
                w = w.master
            except Exception:
                break
        return None

    # ── Screen switching ──────────────────────────────────────────────────────

    def _swap(self, widget):
        if self._screen:
            self._screen.destroy()
        self._screen = widget
        widget.pack(fill="both", expand=True)

    def show_home(self):
        from src.ui.home_screen import HomeScreen
        self._swap(HomeScreen(self, app=self))

    def show_quiz(self, mode: str, timer_minutes: int = 65, n_questions: int = 40):
        from src.ui.quiz_screen import QuizScreen
        from src.core import quiz_engine as qe
        if mode == "exam":
            session = qe.new_exam(timer_minutes)
        elif mode == "quicktest":
            session = qe.new_quicktest(n_questions, timer_minutes)
        elif mode == "learn":
            session = qe.new_learn()
        elif mode == "flagged":
            session = qe.new_flagged()
        else:
            session = qe.new_wrong_stack()
        self._swap(QuizScreen(self, app=self, session=session))

    def show_results(self, session):
        from src.ui.results_screen import ResultsScreen
        self._swap(ResultsScreen(self, app=self, session=session))
