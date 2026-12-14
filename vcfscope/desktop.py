"""Desktop mode: VCFScope stops by itself when its browser tab is closed.

`vcfscope app` on this computer (the default; not with --address 0.0.0.0 or --keep-running) sets
VCFSCOPE_DESKTOP=1 for the server. The server then watches how many browser tabs are connected: when the last
one has been closed for GRACE seconds (long enough for a page reload), or when no browser has connected within
STARTUP_TIMEOUT seconds, it stops. The page also has a "Close VCFScope" button. Nothing is left running unseen
when VCFScope is started without a console window.
"""

from __future__ import annotations

import os
import threading
import time

GRACE = int(os.environ.get("VCFSCOPE_CLOSE_AFTER", "15"))
STARTUP_TIMEOUT = int(os.environ.get("VCFSCOPE_STARTUP_TIMEOUT", "300"))
_started = False
_lock = threading.Lock()


def enabled() -> bool:
    return os.environ.get("VCFSCOPE_DESKTOP") == "1"


def _connected_tabs() -> int | None:
    try:
        from streamlit.runtime import Runtime

        return Runtime.instance()._session_mgr.num_active_sessions()
    except Exception:  # an internal of Streamlit that may change: then the watchdog does nothing
        return None


def stop(delay: float = 0.0) -> None:
    """Stop the server (and with it the `vcfscope app` process waiting for it)."""
    def later():
        time.sleep(delay)
        try:
            from streamlit.runtime import Runtime

            Runtime.instance().stop()
        except Exception:
            pass
        time.sleep(1.5)
        os._exit(0)

    threading.Thread(target=later, daemon=True).start()


def start_watchdog() -> None:
    """Start the watchdog once per server (called on every page run; only the first call starts it)."""
    global _started
    if not enabled():
        return
    with _lock:
        if _started:
            return
        _started = True
    contact = os.environ.get("VCFSCOPE_CONTACT_FILE")
    if contact:  # tells `vcfscope app` that a browser has opened the page
        try:
            open(contact, "w").close()
        except OSError:
            pass

    def watch():
        # started by the first page run, so a tab has been connected (even if it is closed within seconds);
        # `vcfscope app` itself stops the server when no browser opens the page at all
        empty_since = None
        while True:
            time.sleep(2)
            n = _connected_tabs()
            if n is None:
                return
            if n > 0:
                empty_since = None
                continue
            empty_since = empty_since or time.time()
            if time.time() - empty_since >= GRACE:
                stop()
                return

    threading.Thread(target=watch, daemon=True, name="vcfscope-desktop-watchdog").start()
