"""NXGameV1 ABI over the XMoonB Python store. No native object mirror or per-field callbacks."""
import ctypes as ct

if __package__:
    from . import objects as api
else:
    from xmoonb import objects as api

# Keep the Python 2.1 public import surface.
VOID, BOOL, INT, NUMBER, TEXT, VEC3 = api.VOID, api.BOOL, api.INT, api.NUMBER, api.TEXT, api.VEC3
GET, SET, CALL = api.GET, api.SET, api.CALL
OK, REJECTED, ERROR = api.OK, api.REJECTED, api.ERROR
ObjectError, Rejected, Node = api.ObjectError, api.Rejected, api.Node
public_field, public_method = api.public_field, api.public_method

U32, ID, PTR = ct.c_uint32, ct.c_uint64, ct.c_void_p
String, Status, Fn = ct.c_char_p, ct.c_int, ct.CFUNCTYPE


class _Data(ct.Union):
    _fields_ = [("integer", ct.c_int64), ("number", ct.c_double),
                ("vec", ct.c_double*3), ("text", ct.c_char*256)]


class _Value(ct.Structure):
    _fields_ = [("kind", U32), ("reserved", U32), ("data", _Data)]


class _Info(ct.Structure):
    _fields_ = [("id", ID), ("parent", ID), ("path", ct.c_char*256), ("type", ct.c_char*64)]


class _Member(ct.Structure):
    _fields_ = [("name", ct.c_char*64), ("flags", U32), ("result", U32),
                ("count", U32), ("args", U32*8)]


Values = ct.POINTER(_Value)
VisitNode = Fn(Status, PTR, ct.POINTER(_Info))
VisitMember = Fn(Status, PTR, ct.POINTER(_Member))


class _Game(ct.Structure):
    _fields_ = [
        ("self", PTR),
        ("find", Fn(Status, PTR, String, ct.POINTER(ID))),
        ("info", Fn(Status, PTR, ID, ct.POINTER(_Info))),
        ("children", Fn(Status, PTR, ID, VisitNode, PTR)),
        ("members", Fn(Status, PTR, ID, VisitMember, PTR)),
        ("access", Fn(Status, PTR, ID, U32, String, Values, U32, U32, Values)),
    ]


def _guard(fn):
    def run(_, *args):
        try:
            fn(*args)
            return OK
        except ObjectError as exc:
            return exc.code
        except (UnicodeError, OverflowError):
            return api.INVALID
        except BaseException:
            return ERROR
    return run


def _expect(ok):
    if not ok:
        raise ObjectError(api.INVALID)


def _decode(v):
    if v.kind == BOOL:
        _expect(v.data.integer in (0, 1))
        return bool(v.data.integer)
    if v.kind == INT:
        return v.data.integer
    if v.kind == NUMBER:
        return v.data.number
    if v.kind == VEC3:
        return tuple(v.data.vec)
    if v.kind == TEXT:
        _expect(len(v.data.text) <= 255)
        return v.data.text.decode()
    raise ObjectError(api.BAD_TYPE)


def _write(out, kind, value):
    # The common dispatch already validated the type, range and length.
    v = _Value()
    v.kind = kind
    if kind in (BOOL, INT):
        v.data.integer = int(value)
    elif kind == NUMBER:
        v.data.number = value
    elif kind == TEXT:
        v.data.text = value.encode()
    elif kind == VEC3:
        v.data.vec[:] = value
    out[0] = v


def _info(node):
    return _Info(node.id, node.parent.id if node.parent else 0, node.path.encode(), node.type.encode())


def _table(store):
    def find(path, out):
        store._check()
        _expect(path and out)
        out[0] = store.find(path.decode()).id

    def info(oid, out):
        _expect(out)
        out[0] = _info(store.resolve(oid))

    def children(oid, visit, user):
        _expect(visit)
        for node in store.children(store.resolve(oid) if oid else None):
            if node.alive and not visit(user, ct.byref(_info(node))):
                break

    def members(oid, visit, user):
        _expect(visit)
        for m in store.members(store.resolve(oid)):
            record = _Member(m.name.encode(), m.flags, m.kind, len(m.args), (U32*8)(*m.args))
            if not visit(user, ct.byref(record)):
                break

    def access(oid, op, name, args, n, expected, out):
        store._check()
        _expect(name and out and (not n or args) and n <= 8 and op in (GET, SET, CALL))
        node = store.resolve(oid)
        kinds = tuple(args[i].kind for i in range(n))
        decoded = tuple(_decode(args[i]) for i in range(n))
        value = store.access(node, op, name.decode(), decoded, kinds=kinds, expected=expected)
        _write(out, expected, value)

    callbacks = (find, info, children, members, access)
    return _Game(None, *(spec(_guard(cb)) for (_, spec), cb in zip(_Game._fields_[1:], callbacks)))


class GameRegistry(api.ObjectStore):
    def __init__(self, host):
        super().__init__()
        if host._inside or host._game is not None:
            raise RuntimeError("Use host.game() before start")
        # Host.service holds the table (including its CFUNCTYPE callback objects)
        # until the last mod's unload handler has returned.
        host.service("nxe.game", _table(self), 1)
        host._game = self
