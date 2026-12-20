"""XMoonB's engine-independent object layer. One store per application thread.
Identity, preview, paging and expired-node handling originate in neox_explorer_core.py.
Only members deliberately bound by the application participate in this protocol.
"""
from dataclasses import dataclass
import math
import threading

VOID, BOOL, INT, NUMBER, TEXT, VEC3 = range(6)
GET, SET, CALL = 1, 2, 4
OK, MISSING, STALE, UNKNOWN, READ_ONLY, BAD_TYPE, REJECTED, WRONG_THREAD, INVALID, ERROR, CONFLICT = range(11)
KINDS = ("void", "bool", "int64", "double", "string", "Vec3")
MESSAGES = ("ok", "object not found", "stale object", "unknown member", "read only",
            "type mismatch", "rejected by host", "wrong thread", "invalid argument",
            "host callback failed", "duplicate binding")


class ObjectError(RuntimeError):
    def __init__(self, code, detail=""):
        self.code = code
        super().__init__(MESSAGES[code] + (" - " + detail if detail else ""))


class Rejected(ValueError):
    """A game rule rejected the requested operation."""


_CONTAINERS = (dict, list, tuple, set, frozenset)
_PAGE_SIZE = 100


def safe_repr(obj, limit=180):
    try:
        s = repr(obj)
    except Exception as e:
        s = f"<repr error: {e}>"
    if len(s) > limit:
        s = s[:limit] + "..."
    return s


def _preview(obj, limit=180):
    # Do not materialize the entire repr of a large or cyclic container.
    if isinstance(obj, _CONTAINERS) and len(obj):
        # Small numeric tuples/lists (e.g. coordinates) are legible inline.
        if type(obj) in (list, tuple) and 2 <= len(obj) <= 4 and all(
                type(component) in (int, float) for component in obj):
            return safe_repr(obj, limit)
        return f"{type(obj).__name__} ({len(obj)} items)"
    if isinstance(obj, (str, bytes)) and len(obj) > limit:
        return safe_repr(obj[:limit], limit)
    return safe_repr(obj, limit)


def _page_start(payload, total):
    requested = max(0, int(payload.get("offset", 0)))
    # A live collection can shrink between clicks.
    return (min(requested, max(0, total - 1)) // _PAGE_SIZE) * _PAGE_SIZE


def _expired_node(exc):
    # Other RuntimeErrors must retain their original diagnostics.
    return isinstance(exc, ReferenceError) or (
        isinstance(exc, RuntimeError) and "self==null" in "".join(str(exc).lower().split()))


def _text(s, limit=63, allow_empty=False):
    if (not isinstance(s, str) or (not s and not allow_empty) or "\0" in s
            or len(s.encode("utf-8")) > limit):
        raise ObjectError(INVALID, "invalid name or text length")
    return s


def _number(v):
    if type(v) not in (float, int):
        raise ObjectError(BAD_TYPE)
    try:
        if math.isfinite(v):
            return float(v)
    except OverflowError:
        pass
    raise ObjectError(INVALID, "expected finite number")


def _value(kind, v):
    if kind == VOID and v is None:
        return None
    if kind == BOOL and type(v) is bool:
        return v
    if kind == INT and type(v) is int:
        if -(1 << 63) <= v < (1 << 63):
            return v
        raise ObjectError(INVALID, "integer out of range")
    if kind == NUMBER:
        return _number(v)
    if kind == VEC3 and type(v) in (tuple, list) and len(v) == 3:
        return tuple(_number(x) for x in v)
    if kind == TEXT and type(v) is str:
        return _text(v, 255, True)
    raise ObjectError(BAD_TYPE)


@dataclass(frozen=True)
class Member:
    name: str
    flags: int
    kind: int
    args: tuple
    fn: object
    setter: object = None


def public_field(kind, *, name=None):
    """Place below @property. A property with a setter becomes writable."""
    def decorate(fn):
        getter = fn.fget if isinstance(fn, property) else fn
        getter.__nxe_field__ = (kind, name)
        return fn
    return decorate


def public_method(result, *args, name=None):
    def decorate(fn):
        fn.__nxe_method__ = (result, args, name)
        return fn
    return decorate


class Node:
    def __init__(self, game, key, path, type_name, parent):
        self._game = game
        self.id, self.path, self.type, self.parent = key, path, type_name, parent
        self._members = {}
        self._children = {}

    @property
    def oid(self):
        return str(self.id)

    @property
    def alive(self):
        self._game._check()
        return self._game._nodes.get(self.id) is self

    def _bind(self, member):
        self._game._validate(self)
        key = _text(member.name)
        if key in self._members:
            raise ObjectError(CONFLICT, key)
        if (not callable(member.fn) or (member.setter is not None and not callable(member.setter))
                or type(member.kind) is not int or member.kind not in range(6)
                or (member.kind == VOID and member.flags != CALL) or len(member.args) > 8
                or any(type(t) is not int or t not in range(1, 6) for t in member.args)):
            raise ObjectError(INVALID, "invalid member signature")
        self._members[key] = member
        return self

    def field(self, name, kind, get, setter=None):
        return self._bind(Member(name, GET if setter is None else GET | SET, kind, (), get, setter))

    def method(self, name, kind, args, fn):
        return self._bind(Member(name, CALL, kind, tuple(args), fn))

    def get(self, key):
        return self._game.access(self, GET, key)

    def set(self, key, value):
        return self._game.access(self, SET, key, (value,))

    def call(self, key, *args):
        return self._game.access(self, CALL, key, args)

    def remove(self):
        self._game.remove(self)


class ObjectStore:
    def __init__(self):
        self._thread = threading.current_thread()
        self._nodes, self._roots, self._paths = {}, {}, {}
        self._obj_map, self._id_map, self._next_oid = {}, {}, 1
        self._closed = False

    def _check(self):
        if threading.current_thread() is not self._thread:
            raise ObjectError(WRONG_THREAD)
        if self._closed:
            raise ObjectError(STALE, "closed object store")

    def _validate(self, node):
        self._check()
        if not isinstance(node, Node) or self._nodes.get(node.id) is not node:
            raise ObjectError(STALE)
        return node

    def resolve(self, oid):
        self._check()
        if isinstance(oid, str) and oid.isascii() and oid.isdecimal() and len(oid) <= 20:
            oid = int(oid)
        if type(oid) is not int or oid not in self._nodes:
            raise ObjectError(STALE)
        return self._nodes[oid]

    def find(self, path):
        self._check()
        _text(path, 255)
        node = self._paths.get(path)
        if node is None:
            raise ObjectError(MISSING)
        return node

    def reg_obj(self, obj, name, type_name, parent=None):
        """XMoonB identity cache, scoped to this store. No id(obj) is exported."""
        self._check()
        if parent is not None:
            self._validate(parent)
        _text(name, 255)
        _text(type_name)
        if "/" in name or name in (".", ".."):
            raise ObjectError(INVALID, "invalid node name")
        path = _text((parent.path + "/" if parent else "") + name, 255)
        py_id = id(obj)
        oid = self._id_map.get(py_id)
        if oid is not None and self._obj_map.get(oid) is obj:
            existing = self.resolve(oid)
            if existing.path == path and existing.type == type_name:
                return existing
            raise ObjectError(CONFLICT, existing.path)
        if path in self._paths:
            raise ObjectError(CONFLICT, path)
        if self._next_oid >= 1 << 64:
            raise ObjectError(ERROR, "ID capacity reached")
        oid = self._next_oid
        self._next_oid += 1
        node = Node(self, oid, path, type_name, parent)
        self._obj_map[oid] = obj
        self._id_map[py_id] = oid
        self._nodes[oid] = self._paths[path] = node
        (parent._children if parent else self._roots)[oid] = node
        return node

    def add(self, name, type_name, parent=None):
        """Manual 2.1-style binding for synthetic nodes and external classes."""
        return self.reg_obj(object(), name, type_name, parent)

    def expose(self, name, obj, parent=None, type_name=None):
        """Register an instance and bind only its explicitly marked descriptors."""
        self._check()
        if obj is None or isinstance(obj, (str, int, float, bytes, type) + _CONTAINERS):
            raise ObjectError(INVALID, "expose a class instance")
        old = self._next_oid
        node = self.reg_obj(obj, name, type_name or type(obj).__name__, parent)
        if node.id < old:
            return node
        try:
            descriptors = {}
            for base in reversed(type(obj).__mro__):
                descriptors.update(vars(base))
            for key, desc in descriptors.items():
                if isinstance(desc, property) and hasattr(desc.fget, "__nxe_field__"):
                    kind, alias = desc.fget.__nxe_field__
                    def getter(d=desc):
                        return d.fget(obj)
                    def setter(v, d=desc):
                        result = d.fset(obj, v)
                        return result is None or result is True
                    node.field(alias or key, kind, getter, setter if desc.fset else None)
                elif callable(desc) and hasattr(desc, "__nxe_method__"):
                    kind, args, alias = desc.__nxe_method__
                    node.method(alias or key, kind, args, desc.__get__(obj, type(obj)))
        except BaseException:
            self.remove(node)
            raise
        return node

    def members(self, node):
        return tuple(self._validate(node)._members.values())

    def children(self, parent=None):
        self._check()
        return tuple((self._validate(parent)._children if parent else self._roots).values())

    def access(self, node, op, key, args=(), *, kinds=None, expected=None):
        """Single dispatch point shared by the XMoonB action layer and native ABI."""
        self._validate(node)
        _text(key)
        m = node._members.get(key)
        if m is None:
            raise ObjectError(UNKNOWN, str(key))
        if op == SET and m.flags == GET:
            raise ObjectError(READ_ONLY, key)
        if op not in (GET, SET, CALL) or not m.flags & op:
            raise ObjectError(BAD_TYPE, key)
        signature = (m.kind,) if op == SET else m.args
        result = VOID if op == SET else m.kind
        if (len(args) != len(signature) or (kinds is not None and tuple(kinds) != signature)
                or (expected is not None and result != expected)):
            raise ObjectError(BAD_TYPE, key)
        args = tuple(_value(t, v) for t, v in zip(signature, args))
        try:
            if op == SET:
                if m.setter(args[0]) is not True:
                    raise Rejected()
                return None
            value = m.fn(*args)
        except Rejected as exc:
            raise ObjectError(REJECTED, key) from exc
        except Exception as exc:
            if _expired_node(exc):
                if node.alive:
                    self.remove(node)
                raise ObjectError(STALE, node.path) from exc
            raise ObjectError(ERROR, key) from exc
        try:
            return _value(result, value)
        except (ObjectError, ValueError) as exc:
            raise ObjectError(ERROR, "invalid result for " + key) from exc

    def _forget_node(self, node):
        obj = self._obj_map.pop(node.id)
        if self._id_map.get(id(obj)) == node.id:
            del self._id_map[id(obj)]
        del self._nodes[node.id]
        del self._paths[node.path]
        node._members.clear()
        node._children.clear()

    def remove(self, node):
        self._validate(node)
        del (node.parent._children if node.parent else self._roots)[node.id]
        todo = [node]
        for item in todo:
            todo.extend(item._children.values())
        for item in reversed(todo):
            self._forget_node(item)

    def reset(self):
        self._check()
        for root in self.children():
            self.remove(root)

    def _release(self):
        self.reset()
        self._closed = True

    @staticmethod
    def _row(node):
        n = len(node._children)
        return dict(oid=node.oid, label=node.path.rsplit("/", 1)[-1], path=node.path,
                    type=node.type, has_children=bool(n), child_count=n, collection=False,
                    has_vis=False, vis=True)

    def _inspect(self, node):
        info = dict(self._row(node), name=node.path, attrs=[], methods=[])
        for m in self.members(node):
            if m.flags == CALL:
                info["methods"].append(dict(name=m.name, result=KINDS[m.kind],
                                            args=[KINDS[t] for t in m.args]))
                continue
            attr = dict(name=m.name, type=KINDS[m.kind], editable=bool(m.flags & SET))
            try:
                value = node.get(m.name)
                attr.update(value=value, val=_preview(value))
            except ObjectError as exc:
                if exc.code == STALE:
                    raise
                attr.update(error=str(exc), val="<unavailable>")
            info["attrs"].append(attr)
        self._validate(node)
        return info

    def session(self, capacity=256):
        if __package__:
            from .session import ObjectSession
        else:
            from xmoonb.session import ObjectSession
        return ObjectSession(self, capacity)

    def request(self, action, payload=None):
        """Synchronous NXE-style action facade. No selection or console dependency."""
        self._check()
        p = {} if payload is None else payload
        if not isinstance(p, dict):
            raise ObjectError(INVALID)
        if action == "roots":
            return {"roots": [self._row(x) for x in self.children()]}
        if action == "search":
            q = str(p.get("query", "")).strip().casefold()
            nodes = [n for n in self._nodes.values() if q in n.path.casefold() or q in n.type.casefold()]
        else:
            node = self.resolve(p.get("oid"))
            if action == "inspect":
                return self._inspect(node)
            if action == "set" and p.get("op") == "invoke":
                action = "invoke"
            if action == "set":
                if p.get("op", "setattr") != "setattr" or "val" not in p:
                    raise ObjectError(INVALID)
                node.set(p.get("attr"), p["val"])
                return {"ok": True, "refresh_oid": node.oid}
            if action == "invoke":
                args = p.get("args", [])
                if not isinstance(args, (list, tuple)):
                    raise ObjectError(INVALID)
                return {"result": node.call(p.get("attr"), *args)}
            if action != "children":
                raise ObjectError(INVALID, "unknown action")
            nodes = self.children(node)
        total = len(nodes)
        if type(p.get("offset", 0)) is not int:
            raise ObjectError(INVALID, "offset must be an integer")
        start = _page_start(p, total)
        rows = [self._row(x) for x in nodes[start:start + _PAGE_SIZE]]
        result = dict(total=total, offset=start, page_size=_PAGE_SIZE)
        if action == "search":
            result["results"] = rows
        else:
            result.update(oid=node.oid, items=rows)
        return result
