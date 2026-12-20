"""Explicit bootstrap. The host supplies storage, services and the main loop."""
from collections import deque
import ctypes as ct
import os
from pathlib import Path
import tempfile

from .host import Host
from .objects import ObjectError

POST = ct.CFUNCTYPE(None, ct.c_void_p, *([ct.c_char_p] * 6))


class Desktop(ct.Structure):
    _fields_ = [('self', ct.c_void_p), ('post', POST)]


class Application:
    def __init__(self, directory, *, logger=print, python=False, sink=None):
        self.directory = Path(directory).resolve(strict=True)
        self.path = self.directory/'config'/'disabled.txt'
        self.logger = logger
        self.sink = sink
        self.panels = {}
        self.modules = {}
        self.disabled = set()
        self.selection = ''
        self.running = False
        self._messages = deque(maxlen=4096)
        self._events = deque()
        self._sending = False
        self._printing = False
        self.host = Host(self.directory, logger=self._log)
        try:
            self.objects = self.host.game()
            self.host.service('xmoonb.desktop', Desktop(None, POST(self._post)))
            if python:
                from .developer import install
                install(self)
            for name in ('help', 'quit'):
                self.host.reserve(name)
        except BaseException:
            self.host.close()
            raise

    def _log(self, line):
        if not self._sending:
            self._messages.append(line)
        if self.logger:
            self.logger(line)

    def _post(self, _, *data):
        self._events.append(tuple((s or b'').decode('utf-8', 'replace') for s in data))

    def selected(self):
        try:
            return self.objects.resolve(self.selection.lstrip('#')) if self.selection else None
        except ObjectError:
            return None

    def active(self, name):
        return self.modules.get(name, {}).get('active', False)

    def start(self, disabled=(), vanilla=False, ignore_disabled=False):
        if self.running:
            raise RuntimeError('Application already started')
        self.disabled = set()
        if not vanilla and self.path.is_file() and not self.path.is_symlink():
            self.disabled = {line.strip() for line in self.path.read_text('utf-8-sig').splitlines()
                             if line.strip() and not line.lstrip().startswith('#')}
        skip = set(disabled) | (set() if ignore_disabled else self.disabled)
        self.host.start(sorted(skip), vanilla)
        self.running = True
        self.modules = self.host.modules()
        self._catalog()
        self.host.publish('host.started', 'xmoonb')
        self._flush()
        for view, title, refresh in list(self.panels.values()):
            if refresh and view == 'tree':
                self.execute(refresh)

    def _catalog(self):
        if self.active('tools.plugins'):
            self.host.publish('host.catalog', '')
            for name, row in self.modules.items():
                self.host.publish('host.catalog', '\t'.join(
                    (name, row['version'], str(int(name in self.disabled)), row['status'])))
            self.host.execute('plugins.refresh')

    def _toggle(self, name, disabled):
        if name not in self.modules or disabled not in ('0', '1'):
            return
        updated = self.disabled.copy()
        (updated.add if disabled == '1' else updated.discard)(name)
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                             dir=self.path.parent, delete=False) as f:
                tmp = Path(f.name)
                f.writelines(key+'\n' for key in sorted(updated))
            try:
                os.replace(tmp, self.path)
            finally:
                tmp.unlink(missing_ok=True)
            self.disabled = updated
            self._log('[host] '+name+' will be '+('disabled' if disabled == '1' else 'enabled')+' after restart.')
        except OSError as exc:
            self._log('[host] Could not update plugin settings. '+str(exc))
        self._catalog()

    def _flush(self):
        # Consume copied records after native callbacks have returned.
        while self._events:
            owner, verb, a, b, c, d = self._events.popleft()
            if verb == 'unmount':
                self.panels.pop(owner, None)
            elif not self.active(owner):
                continue
            elif verb == 'mount':
                self.panels[owner] = (a, b, c)
            elif verb == 'focus':
                self.selection = a
            elif verb == 'toggle':
                if owner == 'tools.plugins' and self.running:
                    self._toggle(a, b)
                continue
            if self._printing and owner == 'tools.log' and verb == 'row' and self.logger:
                self.logger(f'{a} [{b}] {c}')
            if self.sink:
                self.sink(owner, verb, a, b, c, d)
        if self._messages:
            logs = list(self._messages)
            self._messages.clear()
            if self.running and self.active('tools.log'):
                self._sending = True
                try:
                    for text in logs:
                        raw = text.replace('\0', '\\0').encode('utf-8')
                        if len(raw) > 16384:
                            text = raw[:16360].decode('utf-8', 'ignore')+' [truncated]'
                        self.host.publish('host.log', text)
                finally:
                    self._sending = False
                # Do not generate logs recursively in response to log events.
                if self._events:
                    self._printing = False
                    self._flush()

    def execute(self, line):
        if not line or '\0' in line:
            return False
        if line == 'help':
            self._log('[host] '+'\n'.join(self.host.commands()+['help', 'quit (terminal)']))
            ok = True
        else:
            ok = self.host.execute(line)
            if not ok:
                self._log('[host] Unknown command '+line.split(' ', 1)[0])
        self._printing = line.split(' ', 1)[0] == 'logs'
        try:
            self._flush()
        finally:
            self._printing = False
        return ok

    def scene_changed(self, name=''):
        self.selection = ''
        self.host.publish('game.scene', name)
        self._flush()
        if self.active('tools.explorer'):
            self.execute('tree.refresh')

    def tick(self, seconds):
        self.host.update(seconds)
        self._flush()

    def stop(self):
        if self.running:
            self.host.publish('host.stopping')
            self.host.stop()
            self.running = False
            self._flush()
            self.modules.clear()
            self.panels.clear()
            self.selection = ''

    def close(self):
        try:
            self.stop()
        finally:
            self.host.close()

    def __enter__(self):
        return self

    def __exit__(self, *unused):
        self.close()
