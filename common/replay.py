"""Small in-memory anti-replay cache."""

import threading
import time


class ReplayCache:
    def __init__(self, window: int = 300):
        self.window = window
        self._seen = {}
        self._lock = threading.Lock()

    def check_and_store(self, key) -> bool:
        """Return False if the key was already seen within the window."""
        current = time.time()
        with self._lock:
            for old_key, seen_at in list(self._seen.items()):
                if current - seen_at > self.window:
                    del self._seen[old_key]
            if key in self._seen:
                return False
            self._seen[key] = current
            return True
