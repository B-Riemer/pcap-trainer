"""UI utility helpers."""
from __future__ import annotations
import platform

_IS_MAC = platform.system() == "Darwin"


def enable_scroll(scrollable, app) -> None:
    """
    Set up reliable trackpad/mousewheel scrolling for a CTkScrollableFrame.

    Tries four approaches in combination so that at least one works on
    macOS Sequoia + Tk 9.0:

    1. Re-register bind_all (in case CTkScrollableFrame replaced it in __init__)
    2. Bind directly on _parent_canvas (fires when cursor over empty canvas area)
    3. Give the canvas keyboard focus so macOS dispatches scroll events to it
    4. Re-focus canvas on <Enter> so focus is restored after clicking elsewhere
    """
    canvas = getattr(scrollable, "_parent_canvas", None)
    if canvas is None:
        return

    # Register with app (fallback used by app._on_mousewheel)
    app.set_active_scroll(canvas)

    def _do_scroll(event):
        try:
            d = float(event.delta)
        except (TypeError, ValueError, AttributeError):
            return

        if _IS_MAC:
            # Preserve gesture velocity; ensure at least 1 unit when delta is
            # a tiny float (Tk 9.0 on macOS can give fractional values)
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

    def _do_scroll_up(_=None):
        try:
            canvas.yview_scroll(-1, "units")
        except Exception:
            pass

    def _do_scroll_down(_=None):
        try:
            canvas.yview_scroll(1, "units")
        except Exception:
            pass

    if _IS_MAC:
        # 1. Direct canvas binding (cursor over empty canvas space)
        canvas.bind("<MouseWheel>", _do_scroll, add=True)

        # 2. Re-register bind_all so child-widget scroll events are caught
        #    even if CTkScrollableFrame replaced it during its __init__
        scrollable.bind_all("<MouseWheel>", _do_scroll)

        # 3. Give canvas focus immediately → macOS sends scroll events here
        canvas.focus_set()

        # 4. Re-focus canvas whenever cursor enters the scrollable area
        scrollable.bind("<Enter>", lambda e: canvas.focus_set(), add=True)

    else:
        # Linux Button-4/5
        canvas.bind("<Button-4>", _do_scroll_up, add=True)
        canvas.bind("<Button-5>", _do_scroll_down, add=True)
        scrollable.bind_all("<Button-4>", _do_scroll_up)
        scrollable.bind_all("<Button-5>", _do_scroll_down)
        # Windows
        canvas.bind("<MouseWheel>", _do_scroll, add=True)
        scrollable.bind_all("<MouseWheel>", _do_scroll)
