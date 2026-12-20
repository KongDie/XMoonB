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


def table(headers, stretch):
    t = W.QTableWidget(0,len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(W.QAbstractItemView.SelectRows)
    t.setSelectionMode(W.QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.setHorizontalScrollMode(W.QAbstractItemView.ScrollPerPixel)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(36)
    h = t.horizontalHeader()
    h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    h.setSectionResizeMode(W.QHeaderView.ResizeToContents)
    h.setSectionResizeMode(stretch, W.QHeaderView.Stretch)
    return t


def put(t, *items):
    i = t.rowCount()
    t.insertRow(i)
    for j, item in enumerate(items):
        if isinstance(item, W.QWidget):
            t.setCellWidget(i,j,item)
        else:
            cell = W.QTableWidgetItem(item)
            cell.setToolTip(item)
            t.setItem(i,j,cell)
    return i


def shortcut(w, keys, action):
    s = W.QShortcut(G.QKeySequence(keys), w)
    s.setContext(Qt.WidgetWithChildrenShortcut)
    s.activated.connect(action)


def copy(text):
    W.QApplication.clipboard().setText(text)


def quote(value):
    return '"'+value.replace('\\','\\\\').replace('"','\\"')+'"'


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


class Tree(Panel):
    def __init__(self, *args):
        super().__init__(*args)
        self.filter = line('Search names or types')
        self.filter.textChanged.connect(self.reload)
        row(self.box, self.filter, button('Refresh',self.reload))
        self.tree = W.QTreeWidget()
        self.tree.setHeaderLabels(['Object','Type'])
        self.tree.setIndentation(16)
        self.tree.setRootIsDecorated(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0,W.QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1,W.QHeaderView.ResizeToContents)
        self.tree.currentItemChanged.connect(self.select)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context)
        self.box.addWidget(self.tree)
        row(self.box, button('Expand all',self.tree.expandAll),
            button('Collapse all',self.tree.collapseAll),None)
        self.nodes = {}
        self.folded = set()
        self.query = ''

    def reload(self, *_):
        self.send(self.refresh+' '+self.filter.text())

    def context(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        menu = W.QMenu(self)
        menu.addAction('Copy path', lambda: copy(item.toolTip(0)))
        menu.addAction('Copy ID', lambda: copy(item.data(0, Qt.UserRole)))
        menu.exec_(self.tree.viewport().mapToGlobal(pos))

    def select(self, item, prev):
        if item:
            self.send('select '+item.data(0, Qt.UserRole))

    def focus(self, value):
        with C.QSignalBlocker(self.tree):
            self.tree.setCurrentItem(self.nodes.get(value.lstrip('#')))

    def receive(self, op, a, b, c, d):
        if op=='begin':
            if not self.query:
                self.folded = {k for k,v in self.nodes.items() if v.childCount() and not v.isExpanded()}
            self.query = a
            with C.QSignalBlocker(self.filter):
                self.filter.setText(a)
            self.tree.blockSignals(True)
            self.tree.setUpdatesEnabled(False)
            self.tree.clear()
            self.nodes.clear()
        elif op=='row':
            parent = self.nodes.get(b, self.tree)
            item = W.QTreeWidgetItem(parent,[c.split('/')[-1] if b=='0' or b in self.nodes else c,d])
            item.setData(0, Qt.UserRole,'#'+a)
            item.setToolTip(0,c)
            item.setForeground(1,G.QBrush(G.QColor('#91a8ab')))
            self.nodes[a] = item
        elif op=='end':
            for key,item in self.nodes.items():
                item.setExpanded(bool(self.query) or key not in self.folded)
            self.badge.setText(str(len(self.nodes)))
            self.tree.setUpdatesEnabled(True)
            self.tree.blockSignals(False)
            self.focus(self.shell.app.selection)


class Fields(Panel):
    def __init__(self, *args):
        super().__init__(*args)
        self.setMinimumWidth(370)
        self.oid = ''
        self.path = line('Enter path or #id')
        self.path.returnPressed.connect(lambda:self.send('inspect '+quote(self.path.text())))
        self.prev = button('‹',lambda:self.send('back'),'small')
        self.next = button('›',lambda:self.send('forward'),'small')
        self.prev.setEnabled(False)
        self.next.setEnabled(False)
        row(self.box,self.prev,self.next,self.path,button('Copy path',lambda:copy(self.path.text())),
            button('Refresh',lambda:self.send(self.refresh)))
        self.description = label('Select an object or enter its path', 'accent')
        self.box.addWidget(self.description)
        self.filter = line('Filter properties and methods')
        self.filter.textChanged.connect(self.filter_fields)
        self.box.addWidget(self.filter)
        self.tabs = W.QTabWidget()
        self.fields = table(['Name','Type','Value','Action'],2)
        self.calls = table(['Method','Returns','Signature','Action'],2)
        self.tabs.addTab(self.fields,'Properties')
        self.tabs.addTab(self.calls,'Methods')
        self.box.addWidget(self.tabs)
        self.fields.cellDoubleClicked.connect(self.edit)

    def filter_fields(self):
        for t in (self.fields, self.calls):
            for i in range(t.rowCount()):
                text = ' '.join(t.item(i,j).text() for j in range(3))
                t.setRowHidden(i,self.filter.text().casefold() not in text.casefold())

    def edit(self, i, _column=0):
        if self.fields.cellWidget(i,3):
            self.fields.cellWidget(i,3).click()

    def prompt(self, oid, op, key, kind, value):
        if op=='call':
            text = ''
            if '()' not in value:
                text, ok = W.QInputDialog.getText(self, key, value+'\nSpace-separated arguments, quote strings')
                if not ok:
                    return
            self.send('invoke '+oid+' '+quote(key)+' '+text)
        else:
            before = value.replace(',',' ') if kind=='Vec3' else value
            tip = '  (x y z)' if kind=='Vec3' else ''
            text, ok = W.QInputDialog.getText(self, key, kind+tip, text=before)
            if ok:
                self.send('edit '+oid+' '+quote(key)+' '+(quote(text) if kind=='string' else text))

    def receive(self, op, a, b, c, d):
        if op=='begin':
            if self.oid!=a:
                self.tabs.setCurrentIndex(0)
            self.oid = a
            self.path.setText(b if a else '')
            self.description.setText(c+'    '+a if a else b)
            self.fields.setRowCount(0)
            self.calls.setRowCount(0)
        elif op=='row':
            t = self.calls if a=='call' else self.fields
            action = 'Read only'
            if a in ('edit','call'):
                action = button('Edit' if a=='edit' else 'Invoke',
                                partial(self.prompt,self.oid,a,b,c,d),'inline')
            put(t,b,c,d,action)
        elif op=='end':
            self.prev.setEnabled(a=='1')
            self.next.setEnabled(b=='1')
            self.tabs.setTabText(0, 'Properties  '+str(self.fields.rowCount()))
            self.tabs.setTabText(1, 'Methods  '+str(self.calls.rowCount()))
            self.filter_fields()


class Lines(Panel):
    def __init__(self,*args):
        super().__init__(*args)
        self.filter = line('Filter by message or plugin')
        self.filter.textChanged.connect(lambda text:self.send(self.refresh+' '+text))
        self.box.addWidget(self.filter)
        self.list = W.QListWidget()
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        self.list.setResizeMode(W.QListView.Adjust)
        self.list.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
        self.list.setAlternatingRowColors(True)
        self.list.itemSelectionChanged.connect(self.count)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.menu)
        shortcut(self.list,'Ctrl+C',self.copy)
        row(self.box,button('Select all',self.list.selectAll),button('Copy',self.copy),
            button('Copy all',lambda:self.copy(True)),None)
        self.box.addWidget(self.list)
        self.follow = W.QCheckBox('Follow')
        self.follow.setChecked(True)
        row(self.box,button('Clear',lambda:self.send('logs.clear')),self.follow,None,
            button('Newest',self.list.scrollToBottom))
        self.batch = False

    def count(self):
        n = len(self.list.selectedItems())
        self.badge.setText((str(n)+' / ' if n else '')+str(self.list.count()))

    def copy(self, all_rows=False):
        rows = (self.list.item(i) for i in range(self.list.count()))
        selected = [item.data(Qt.UserRole) for item in rows if all_rows or item.isSelected()]
        if selected:
            copy('\n'.join(selected))

    def menu(self, pos):
        actions = W.QMenu(self)
        actions.addAction('Copy',self.copy)
        actions.addAction('Select all',self.list.selectAll)
        actions.addAction('Copy all',lambda:self.copy(True))
        actions.exec_(self.list.viewport().mapToGlobal(pos))

    def receive(self, op, a, b, c, d):
        if op=='begin':
            self.batch = True
            self.list.clear()
            with C.QSignalBlocker(self.filter):
                self.filter.setText(a)
        elif op=='expire':
            if self.list.count() and self.list.item(0).data(Qt.UserRole+1)==a:
                self.list.takeItem(0)
        elif op=='row':
            if self.list.count()>=2000:
                self.list.takeItem(0)
            msg = '['+b+'] '+c
            item = W.QListWidgetItem(a.rjust(3)+'   '+msg)
            item.setData(Qt.UserRole,msg)
            item.setData(Qt.UserRole+1,a)
            item.setToolTip(msg)
            if any(k in c.lower() for k in ('error','failed','skipped','unknown','unavailable','stale')):
                item.setForeground(G.QColor('#f2be73'))
            self.list.addItem(item)
        elif op=='end':
            self.batch = False
        if not self.batch:
            self.count()
            if self.follow.isChecked():
                self.list.scrollToBottom()


class Modules(Panel):
    def __init__(self,*args):
        super().__init__(*args)
        self.modules = table(['Module','Status','Next start'],0)
        self.box.addWidget(self.modules)
        info = label('Changes take effect after restart.','hint')
        info.setWordWrap(True)
        self.box.addWidget(info)

    def toggle(self, key):
        self.send('plugins.toggle '+key)

    def receive(self, op, a, b, c, d):
        if op=='begin':
            self.modules.setRowCount(0)
        elif op=='row':
            box = W.QCheckBox('Enabled' if d=='0' else 'Off')
            box.setChecked(d=='0')
            box.clicked.connect(lambda checked:self.toggle(a))
            i = put(self.modules,a,c,box)
            self.modules.item(i,0).setToolTip(a+'  '+b)
        elif op=='end':
            self.badge.setText(str(self.modules.rowCount()))


class Editor(Panel):
    def __init__(self,*args):
        super().__init__(*args)
        self.run = button('Execute',self.execute,'primary')
        self.snippets = W.QComboBox()
        self.snippets.addItem('Snippets')
        self.snippets.activated.connect(self.insert)
        self.status = label('Ctrl + Enter','hint')
        row(self.box,self.run,button('Clear output',lambda:self.send('console.clear')),
            self.snippets,None,self.status)
        self.input = W.QPlainTextEdit()
        self.input.setPlaceholderText('Choose a snippet or enter Python')
        self.output = W.QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.document().setMaximumBlockCount(2000)
        self.output.setPlaceholderText('Output')
        for w in (self.input,self.output):
            w.setFont(G.QFontDatabase.systemFont(G.QFontDatabase.FixedFont))
            w.setMinimumHeight(42)
        self.box.addWidget(self.input,3)
        row(self.box,label('Output','hint'),None,button('Copy',lambda:copy(self.output.toPlainText()),'inline'))
        self.box.addWidget(self.output,2)
        for key in ('Ctrl+Return','Ctrl+Enter'):
            shortcut(self.input,key,self.run.click)

    def insert(self, index):
        if index:
            self.input.setPlainText(self.snippets.itemData(index))
            self.snippets.setCurrentIndex(0)

    def execute(self):
        if self.input.toPlainText().strip():
            self.send('py '+self.input.toPlainText())
            if self.shell.app.active('tools.inspector'):
                self.send('inspector.refresh')

    def receive(self, op, a, b, c, d):
        if op=='snippet':
            self.snippets.addItem(a,b)
            if self.snippets.count()==2:
                self.input.setPlainText(b)
        elif op=='state':
            self.run.setEnabled(a=='enabled')
            if a!='enabled':
                self.status.setText('Enable with --python')
        elif op=='output':
            self.output.appendPlainText(b or ('OK' if c=='ok' else 'Error'))
        elif op=='clear':
            self.output.clear()


VIEWS = {'tree':Tree, 'fields':Fields, 'lines':Lines, 'modules':Modules, 'editor':Editor, 'form':Form}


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
        self.menu.addWidget(button('F7', self.toggle,'small'))
        self.body = W.QSplitter(Qt.Horizontal)
        self.body.setChildrenCollapsible(False)
        self.columns = [W.QSplitter(Qt.Vertical), W.QSplitter(Qt.Vertical), W.QTabWidget()]
        self.columns[1].setChildrenCollapsible(False)
        self.columns[2].setObjectName('side')
        for w in self.columns:
            self.body.addWidget(w)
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
        shortcut(self,'F7',self.toggle)
        shortcut(self,'Ctrl+L',self.cmd.setFocus)
        self.app.sink = self.receive

    def tick(self):
        now = time.monotonic()
        dt, self.last = now-self.last, now
        self.app.tick(dt)

    def toggle(self):
        self.body.setVisible(self.body.isHidden())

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
        tabs = self.columns[2]
        index = tabs.indexOf(view)
        if index>=0:
            tabs.setTabVisible(index,show)
            if show:
                tabs.setCurrentWidget(view)
        else:
            view.setVisible(show)
        if show:
            self.body.show()
        self.layout_state()

    def layout_state(self):
        kinds = {self.kinds[k] for k,b in self.buttons.items() if b.isChecked()}
        self.columns[0].setVisible('tree' in kinds)
        self.columns[1].setVisible(bool(kinds & {'fields','editor'}))
        self.columns[2].setVisible(bool(kinds & {'modules','lines'}))
        self.empty.setVisible(not kinds)
        if not kinds:
            self.body.hide()

    def reset(self):
        for b in self.buttons.values():
            b.setChecked(True)
        self.body.show()
        self.layout_state()
        self.body.setSizes([345,620,400])
        self.columns[1].setSizes([410,346])
        if 'tools.log' in self.views:
            self.columns[2].setCurrentWidget(self.views['tools.log'])
        else:
            self.columns[2].setCurrentIndex(0)

    def ready(self, selection=None):
        active = sum(m['active'] for m in self.app.modules.values())
        self.counter.setText(str(active)+' plugins active  ')
        self.reset()
        self.show()
        self.body.setSizes([345,620,400])
        self.columns[1].setSizes([410,346])
        if self.app.active('tools.explorer') and self.app.objects.children():
            self.command('select '+(selection or '#'+self.app.objects.children()[0].oid))
        self.last = time.monotonic()
        self.timer.start(33)

    def receive(self, owner, op, a, b, c, d):
        if op=='mount' and a in VIEWS and owner not in self.views:
            w = VIEWS[a](self,b,c)
            self.views[owner] = w
            self.kinds[owner] = a
            self.titles[owner] = b
            column = 0 if a=='tree' else (1 if a in ('fields','editor') else 2)
            if column==2:
                self.columns[2].addTab(w,b)
            elif a=='fields':
                self.columns[1].insertWidget(0,w)
            else:
                self.columns[column].addWidget(w)
            toggle = self.extra.addAction(b) if a=='form' else W.QPushButton(b)
            if a=='form':
                self.more.show()
            toggle.setCheckable(True)
            toggle.setChecked(True)
            toggle.toggled.connect(partial(self.visible,owner))
            self.buttons[owner] = toggle
            order = ['tree','fields','editor','lines','modules','form']
            index = sum(order.index(k)<order.index(a) for k in self.kinds.values())
            if a!='form':
                self.menu.insertWidget(2+index,toggle)
        elif op=='unmount' and owner in self.views:
            w = self.views.pop(owner)
            if self.columns[2].indexOf(w)>=0:
                self.columns[2].removeTab(self.columns[2].indexOf(w))
            w.deleteLater()
            self.buttons.pop(owner).deleteLater()
            self.kinds.pop(owner)
            self.titles.pop(owner)
            self.more.setVisible('form' in self.kinds.values())
            self.layout_state()
        elif op=='focus':
            for w in self.views.values():
                if isinstance(w,Tree):
                    w.focus(a)
        elif owner in self.views:
            self.views[owner].receive(op,a,b,c,d)


def create(app):
    qt = W.QApplication.instance() or W.QApplication(['XMoonB'])
    qt.setStyle('Fusion')
    qt.setStyleSheet(Path(__file__).with_name('desktop.qss').read_text('utf-8'))
    return qt, Window(app)
