"""Per-client XMoonB requests for Python UIs. No worker evaluates object operations."""
import json
import threading
from collections import deque

if __package__:
    from . import objects as api
else:
    from xmoonb import objects as api


class ObjectSession:
    """A bounded in-process inbox and reply list. The owning thread drives pump()."""
    def __init__(self, objects, capacity=256):
        objects._check()
        if type(capacity) is not int or not 1 <= capacity <= 4096:
            raise ValueError("Invalid session capacity")
        self._store = objects
        self._capacity = capacity
        self._in_queue = deque()
        self._out_list = []
        self._ids = set()
        self._lock = threading.Lock()
        self._pumping = False
        self._closed = False

    def nxe_submit(self, req_id, action, payload_json=""):
        """Submit immutable JSON from any thread. IDs remain reserved until poll."""
        if (type(req_id) not in (str, int) or len(str(req_id)) > 128
                or not isinstance(action, str) or len(action) > 32
                or not isinstance(payload_json, str) or len(payload_json) > 65536):
            raise api.ObjectError(api.INVALID)
        with self._lock:
            if self._closed or self._store._closed:
                raise api.ObjectError(api.STALE)
            if req_id in self._ids:
                raise api.ObjectError(api.CONFLICT, "pending request ID")
            if len(self._ids) >= self._capacity:
                raise api.ObjectError(api.REJECTED, "poll previous replies first")
            self._in_queue.append((req_id, action, payload_json))
            self._ids.add(req_id)
        return 0

    def pump(self, limit=30):
        """Process at most one batch on the owner thread. Never replay a mutation."""
        self._store._check()
        if self._pumping or type(limit) is not int or not 1 <= limit <= 4096:
            raise api.ObjectError(api.INVALID)
        self._pumping = True
        completed = 0
        try:
            with self._lock:
                if self._closed:
                    raise api.ObjectError(api.STALE)
                count = min(limit, len(self._in_queue))
            for _ in range(count):
                with self._lock:
                    req_id, action, payload = self._in_queue.popleft()
                reply = {"id":req_id, "action":action}
                try:
                    data = self._store.request(action, json.loads(payload) if payload else {})
                    reply.update(ok=True, data=data)
                except api.ObjectError as exc:
                    reply.update(ok=False, code=exc.code, error=str(exc))
                except (TypeError, ValueError, RecursionError):
                    reply.update(ok=False, code=api.INVALID, error="invalid payload")
                except Exception:
                    reply.update(ok=False, code=api.ERROR, error="host callback failed")
                with self._lock:
                    self._out_list.append(reply)
                completed += 1
            return completed
        finally:
            self._pumping = False

    def nxe_poll(self):
        with self._lock:
            if not self._out_list:
                return ""
            result = json.dumps(self._out_list, ensure_ascii=False, allow_nan=False)
            for reply in self._out_list:
                self._ids.remove(reply["id"])
            self._out_list.clear()
            return result

    def close(self):
        self._store._check()
        if self._pumping:
            raise api.ObjectError(api.INVALID, "during dispatch")
        with self._lock:
            self._closed = True
            self._in_queue.clear()
            self._out_list.clear()
            self._ids.clear()
