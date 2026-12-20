"""Optional evaluator for a trusted local developer, with full process privileges."""
import contextlib
import ctypes as ct
import io
import traceback

OUT = ct.CFUNCTYPE(None, ct.c_void_p, ct.c_char_p)
RUN = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_char_p, OUT, ct.c_void_p)


class PythonService(ct.Structure):
    _fields_ = [('self', ct.c_void_p), ('run', RUN)]


class Capture(io.StringIO):
    def write(self, s):
        remain = 32768-self.tell()
        if remain > 0:
            super().write(s[:remain])
            if len(s) > remain:
                super().write('\n[output truncated]')
        return len(s)


def install(app):
    namespace = {'__name__': '__console__'}

    def run(_, code, output, arg):
        buf = Capture()
        ok = 1
        try:
            namespace.update(objects=app.objects, sel=app.selected())
            source = code.decode('utf-8')
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    expr = compile(source, '<XMoonB>', 'eval')
                except SyntaxError:
                    exec(compile(source, '<XMoonB>', 'exec'), namespace)
                else:
                    value = eval(expr, namespace)
                    if value is not None:
                        print(repr(value))
        except BaseException:
            ok = 0
            traceback.print_exc(file=buf)
        result = buf.getvalue().rstrip('\n').replace('\0', '\\0')
        output(arg, result.encode('utf-8', errors='replace'))
        return ok

    app.host.service('xmoonb.python', PythonService(None, RUN(run)))
