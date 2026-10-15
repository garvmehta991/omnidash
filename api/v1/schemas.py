"""
OmniDash API Request Schemas and Validation Helpers.
Lightweight validation and rate-limiting utilities for API routes.
"""

from datetime import datetime
from functools import wraps
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
from flask import jsonify, request


def require_json_dict() -> Tuple[Optional[dict], Optional[Tuple[Any, int]]]:
    """Helper to safely extract JSON dict payload or return a 400 JSON error."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({"status": "error", "message": "Payload must be a JSON object"}), 400)
    return data, None


def validate_deadline_payload(data: Any) -> Tuple[bool, Optional[str]]:
    """Validates payload for a single deadline or deadline list."""
    if not isinstance(data, dict):
        return False, "Payload must be a JSON object"
    title = str(data.get("title", "")).strip()
    course = str(data.get("course", "")).strip()
    due_date = str(data.get("due_date", "")).strip()

    if not title:
        return False, "Deadline title is required"
    if len(title) > 200:
        return False, "Deadline title exceeds 200 characters"
    if not course:
        return False, "Course code is required"
    if len(course) > 50:
        return False, "Course code exceeds 50 characters"
    if not due_date:
        return False, "Due date is required"

    try:
        datetime.fromisoformat(due_date.replace("Z", "+00:00"))
    except Exception:
        return False, f"Invalid ISO 8601 due_date: '{due_date}'"

    return True, None


def validate_timer_payload(data: Any) -> Tuple[bool, Optional[str]]:
    """Validates payload for adding a timer session."""
    if not isinstance(data, dict):
        return False, "Payload must be a JSON object"

    duration_ms = data.get("duration_ms")
    if duration_ms is None:
        return False, "duration_ms is required"
    try:
        dur = int(duration_ms)
        if dur <= 0:
            return False, "duration_ms must be positive"
        if dur > 86400 * 1000:  # 24 hours
            return False, "duration_ms exceeds 24 hour upper bound"
    except (ValueError, TypeError):
        return False, "duration_ms must be an integer"

    label = data.get("label", "")
    if label and len(str(label)) > 100:
        return False, "label exceeds 100 characters"

    return True, None


def validate_typing_snippet_payload(data: Any) -> Tuple[bool, Optional[str]]:
    """Validates payload for adding a new typing practice snippet."""
    if not isinstance(data, dict):
        return False, "Payload must be a JSON object"

    code_val = data.get("code")
    if code_val is None or not isinstance(code_val, str) or not code_val.strip():
        return False, "Snippet code cannot be empty and must be a string"

    title_val = data.get("title")
    if title_val is None or not isinstance(title_val, str) or not title_val.strip():
        return False, "Snippet title is required and must be a string"
    if len(title_val.strip()) > 200:
        return False, "Snippet title exceeds 200 characters"

    category_val = data.get("category")
    if category_val is None or not isinstance(category_val, str) or not category_val.strip():
        return False, "Snippet category is required and must be a string"

    return True, None



class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter per client IP."""

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: Dict[str, List[float]] = {}
        self._lock = threading.Lock()

    def is_allowed(self, client_id: str) -> bool:
        now = time.time()
        with self._lock:
            timestamps = self._requests.get(client_id, [])
            cutoff = now - self.window_seconds
            valid = [t for t in timestamps if t > cutoff]
            if len(valid) >= self.max_requests:
                self._requests[client_id] = valid
                return False
            valid.append(now)
            self._requests[client_id] = valid
            return True


def rate_limit(max_requests: int = 30, window_seconds: float = 60.0):
    """Decorator to rate limit an endpoint by remote IP address."""
    limiter = InMemoryRateLimiter(max_requests=max_requests, window_seconds=window_seconds)

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            client_ip = request.remote_addr or "127.0.0.1"
            if not limiter.is_allowed(client_ip):
                return jsonify({
                    "status": "error",
                    "message": "Rate limit exceeded. Please wait a moment."
                }), 429
            return fn(*args, **kwargs)
        return wrapper
    return decorator
