"""Optional Qt renderer. Native plugins publish view records and own commands."""
from functools import partial
from pathlib import Path
import time

from PyQt5 import QtWidgets as W, QtGui as G, QtCore as C
from PyQt5.QtCore import Qt


def button(label, action, name=''):
    b = W.QPushButton(label)
    b.setObjectName(name)
    b.clicked.connect(lambda _=False: action())
    return b


def label(text, name=''):
    w = W.QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    return w


def line(placeholder):
    w = W.QLineEdit()
    w.setPlaceholderText(placeholder)
    w.setClearButtonEnabled(True)
    return w


def row(box, *items):
    r = W.QHBoxLayout()
    r.setSpacing(5)
    for w in items:
        if w is None:
            r.addStretch(1)
        else:
            r.addWidget(w)
    box.addLayout(r)
    return r


def shortcut(w, keys, action):
    s = W.QShortcut(G.QKeySequence(keys), w)
    s.setContext(Qt.WidgetWithChildrenShortcut)
    s.activated.connect(action)


class Panel(W.QFrame):
    def __init__(self, shell, title, command):
        super().__init__()
        self.setObjectName('panel')
        self.setMinimumWidth(235)
        self.shell = shell
        self.send = shell.command
        self.refresh = command
        self.box = W.QVBoxLayout(self)
        self.box.setContentsMargins(10,9,10,10)
        self.box.setSpacing(7)
        self.badge = label('', 'hint')
        row(self.box, label(title, 'title'), self.badge, None, button('−', self.hide_view,'minimal'))

    def hide_view(self):
        self.shell.hide_view(self)


class Form(Panel):
    """A plugin-defined panel made of data and explicit user actions."""
    def __init__(self,*args):
        super().__init__(*args)
        self.scroll = W.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.box.addWidget(self.scroll)
        self.content = None

    def receive(self, op, a, b, c, d):
        if op=='begin':
            # Keep an originating button alive until its signal returns.
            old = self.scroll.takeWidget()
            if old:
                old.deleteLater()
            page = W.QWidget()
            self.content = W.QVBoxLayout(page)
            self.scroll.setWidget(page)
        elif self.content is not None:
            if op=='text':
                info = label(a)
                info.setWordWrap(True)
                info.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.content.addWidget(info)
            elif op=='value':
                row(self.content,label(a,'hint'),None,label(b,'accent'))
            elif op=='button':
                self.content.addWidget(button(a,partial(self.send,b)))
            elif op=='end':
                self.content.addStretch()
                self.content = None


VIEWS = {"form":Form}


class Window(W.QWidget):
    def __init__(self, app):
        super().__init__()
        self.setWindowTitle('XMoonB   /   Local workspace')
        self.resize(1440,865)
        self.app = app
        self.views = {}
        self.buttons = {}
        self.kinds = {}
        self.titles = {}
        self.menu = W.QHBoxLayout()
        self.menu.setSpacing(5)
        self.menu.setContentsMargins(8,4,8,4)
        self.menu.addWidget(label('◐  XMoonB','brand'))
        self.menu.addWidget(label('3.0    ','hint'))
        self.more = W.QToolButton()
        self.more.setText('More')
        self.more.setPopupMode(W.QToolButton.InstantPopup)
        self.extra = W.QMenu(self.more)
        self.more.setMenu(self.extra)
        self.more.hide()
        self.menu.addWidget(self.more)
        self.menu.addStretch()
        self.menu.addWidget(button('Reset layout', self.reset))
        self.body = W.QSplitter(Qt.Horizontal)
        self.body.setChildrenCollapsible(False)
        self.tabs = W.QTabWidget()
        self.body.addWidget(self.tabs)
        self.empty = label('No open panels. Enable a plugin or use the toolbar to reopen its view.', 'hint')
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.hide()
        self.cmd = line('Enter command    /    help lists available commands')
        self.cmd.returnPressed.connect(self.submit)
        self.counter = label('', 'accent')
        self.box = W.QVBoxLayout(self)
        self.box.setContentsMargins(10,6,10,9)
        self.box.setSpacing(8)
        self.box.addLayout(self.menu)
        self.box.addWidget(self.body,1)
        self.box.addWidget(self.empty,1)
        row(self.box,label('   >_  ', 'accent'),self.cmd,button('Run',self.submit),
            button('Help',lambda:self.command('help')),label('   LOCAL   /','hint'),self.counter)
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        shortcut(self,'Ctrl+L',self.cmd.setFocus)
        self.app.sink = self.receive

    def tick(self):
        now = time.monotonic()
        dt, self.last = now-self.last, now
        self.app.tick(dt)

    def submit(self):
        text = self.cmd.text().strip()
        if text:
            self.cmd.clear()
            self.command(text)

    def command(self, text):
        if not self.app.running:
            return
        self.app.execute(text)
        if text=='help':
            W.QMessageBox.information(self,'Available commands','\n'.join(self.app.host.commands()))

    def hide_view(self, view):
        for key,w in self.views.items():
            if view is w:
                self.buttons[key].setChecked(False)
                return

    def visible(self, name, show):
        view = self.views[name]
        index = self.tabs.indexOf(view)
        if index>=0:
            self.tabs.setTabVisible(index,show)
            if show:
                self.tabs.setCurrentWidget(view)
                self.body.show()
        self.layout_state()

    def layout_state(self):
        self.empty.setVisible(not any(b.isChecked() for b in self.buttons.values()))
        if self.empty.isVisible():
            self.body.hide()

    def reset(self):
        for b in self.buttons.values():
            b.setChecked(True)
        self.body.show()
        self.layout_state()

    def ready(self, selection=None):
        active = sum(m['active'] for m in self.app.modules.values())
        self.counter.setText(str(active)+' plugins active  ')
        self.show()
        self.reset()
        self.last = time.monotonic()
        self.timer.start(33)

    def receive(self, owner, op, a, b, c, d):
        if op=='mount' and a in VIEWS and owner not in self.views:
            w = VIEWS[a](self,b,c)
            self.views[owner] = w
            self.kinds[owner] = a
            self.titles[owner] = b
            self.tabs.addTab(w,b)
            toggle = self.extra.addAction(b)
            self.more.show()
            toggle.setCheckable(True)
            toggle.setChecked(True)
            toggle.toggled.connect(partial(self.visible,owner))
            self.buttons[owner] = toggle
            self.layout_state()
        elif op=='unmount' and owner in self.views:
            w = self.views.pop(owner)
            self.tabs.removeTab(self.tabs.indexOf(w))
            w.deleteLater()
            self.buttons.pop(owner).deleteLater()
            self.kinds.pop(owner)
            self.titles.pop(owner)
            self.more.setVisible(bool(self.views))
            self.layout_state()
        elif owner in self.views:
            self.views[owner].receive(op,a,b,c,d)


def create(app):
    qt = W.QApplication.instance() or W.QApplication(['XMoonB'])
    qt.setStyle('Fusion')
    qt.setStyleSheet(Path(__file__).with_name('desktop.qss').read_text('utf-8'))
    return qt, Window(app)
