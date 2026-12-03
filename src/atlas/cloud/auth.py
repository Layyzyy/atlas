"""Shared-secret authentication and bounded login attempts for an owner-operated web app."""

import hashlib
import hmac
import re
import threading
import time


class LoginLimiter:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.failures: dict[str, list[float]] = {}

    def allowed(self, identity: str) -> bool:
        with self.lock:
            now = time.monotonic()
            recent = [stamp for stamp in self.failures.get(identity, []) if now - stamp < 60]
            self.failures[identity] = recent
            return len(recent) < 5

    def record_failure(self, identity: str) -> None:
        with self.lock:
            self.failures.setdefault(identity, []).append(time.monotonic())
            if len(self.failures) > 1000:
                self.failures.clear()


def verify_password(password: str, expected: str) -> bool:
    if not re.fullmatch(r"[a-f0-9]{64}", expected):
        return False
    return hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(), expected)
