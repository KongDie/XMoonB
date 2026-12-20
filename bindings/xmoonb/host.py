"""Explicit XMoonB embedding for an application you control. Use Host as a context manager."""
import ctypes as ct
from pathlib import Path
import os
import threading

ptr, chars, u32, number = ct.c_void_p, ct.c_char_p, ct.c_uint32, ct.c_int
LOG = ct.CFUNCTYPE(None, ptr, chars)
REPORT = ct.CFUNCTYPE(None, ptr, chars, chars, chars, number)
LIB = "XMoonB.Runtime.dll" if os.name == "nt" else "libXMoonB.Runtime.so"


def _utf8(value):
    raw = value.encode("utf-8")
    if b"\x00" in raw:
        raise ValueError("Embedded NUL")
    return raw


def _text(data):
    return data.decode("utf-8", "replace")


class Host:
    def __init__(self, directory, logger=print):
        root = Path(directory).resolve(strict=True)
        self._thread = threading.current_thread()
        self._lib = lib = ct.CDLL(str(root / LIB))
        self._services = []
        self._game = None
        self._actions = {}
        self._inside = False
        self._log = LOG(lambda _, text: logger(_text(text)))
        for key, args in {
            "create": [chars, LOG, ptr], "destroy": [ptr],
            "reserve": [ptr, chars],
            "service": [ptr, chars, u32, u32, ptr], "action": [ptr, chars, u32, u32],
            "start": [ptr, ct.POINTER(chars), u32, number], "report": [ptr, REPORT, ptr],
            "commands": [ptr, LOG, ptr],
            "apply": [ptr, chars, u32, u32, ptr], "execute": [ptr, chars],
            "publish": [ptr, chars, chars], "update": [ptr, ct.c_double], "stop": [ptr],
        }.items():
            fn = getattr(lib, "nx_host_v2_" + key)
            fn.argtypes = args
            fn.restype = {"create": ptr, "destroy": None}.get(key, number)
        self._handle = lib.nx_host_v2_create(_utf8(str(root)), self._log, None)
        if not self._handle:
            raise RuntimeError("Cannot create XMoonB runtime")

    def _call(self, name, *args):
        if not self._handle or self._inside or threading.current_thread() is not self._thread:
            raise RuntimeError("Closed, reentrant or wrong-thread XMoonB host call")
        self._inside = True
        try:
            rc = getattr(self._lib, "nx_host_v2_" + name)(self._handle, *args)
        finally:
            self._inside = False
        if rc == -1:
            raise RuntimeError("XMoonB host call failed: " + name)
        return bool(rc)

    def game(self):
        if self._game is None:
            if __package__:
                from .game import GameRegistry
            else:
                from xmoonb.game import GameRegistry
            GameRegistry(self)
        self._game._check()
        return self._game

    def service(self, name, table, version=1):
        if not isinstance(table, ct.Structure):
            raise TypeError("A ctypes service table is required")
        self._call("service", _utf8(name), version, ct.sizeof(table), ct.byref(table))
        self._services.append(table)

    def reserve(self, command):
        self._call("reserve", _utf8(command))

    def action(self, name, struct, version=1):
        if not issubclass(struct, ct.Structure):
            raise TypeError("A ctypes action type is required")
        self._call("action", _utf8(name), version, ct.sizeof(struct))
        self._actions[name] = (struct, version)

    def apply(self, name, record):
        struct, version = self._actions[name]
        if type(record) is not struct:
            raise TypeError("Action type mismatch")
        draft = struct.from_buffer_copy(record)
        if self._call("apply", _utf8(name), version, ct.sizeof(draft), ct.byref(draft)):
            return draft
        return None

    def start(self, disabled=(), vanilla=False):
        ids = tuple(_utf8(name) for name in disabled)
        self._call("start", (chars * len(ids))(*ids), len(ids), int(vanilla))

    def commands(self):
        lines = []
        self._call("commands", LOG(lambda _, msg: lines.append(_text(msg))), None)
        return lines

    def modules(self):
        result = {}
        def receive(_, key, version, status, active):
            result[_text(key)] = dict(version=_text(version), status=_text(status), active=bool(active))
        self._call("report", REPORT(receive), None)
        return result

    def update(self, seconds):
        self._call("update", seconds)

    def publish(self, topic, payload=""):
        return self._call("publish", _utf8(topic), _utf8(payload))

    def execute(self, line):
        return self._call("execute", _utf8(line))

    def stop(self):
        self._call("stop")

    def close(self):
        if self._handle:
            self._call("destroy")
            self._handle = None
            self._services.clear()
            if self._game is not None:
                self._game._release()
                self._game = None

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        self.close()
