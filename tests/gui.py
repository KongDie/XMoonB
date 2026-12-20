"""Offscreen smoke test with real native modules, widgets, keyboard and clipboard."""
from pathlib import Path
import os
import sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launcher import scene, Application
from xmoonb.desktop import create, Qt, W
from PyQt5.QtTest import QTest

with Application(sys.argv[1], python=True, logger=None) as app:
    marker = scene(app.objects)
    qt, win = create(app)
    app.start()
    win.ready()
    qt.processEvents()
    tree = win.views['tools.explorer']
    prop = win.views['tools.inspector']
    log = win.views['tools.log']
    editor = win.views['tools.console']
    assert len(tree.nodes)==13, len(tree.nodes)
    tree.tree.setCurrentItem(tree.nodes['2'])
    assert app.selected().path=='scene/marker'
    assert prop.oid=='#2' and prop.fields.rowCount()==3 and prop.calls.rowCount()==1
    tree.filter.setText('north')
    assert len(tree.nodes)==1
    tree.filter.clear()
    assert len(tree.nodes)==13
    app.execute('invoke #2 moveBy 1 0 0')
    assert marker.moves==1
    editor.input.setPlainText("print(sel.path)\nprint(sel.get('position'))")
    editor.input.setFocus()
    QTest.keyClick(editor.input,Qt.Key_Return,Qt.ControlModifier)
    qt.processEvents()
    assert 'scene/marker' in editor.output.toPlainText()
    assert log.list.count()>=3
    if len(sys.argv)>2:
        win.grab().save(sys.argv[2])
    log.list.setFocus()
    log.filter.setText('tools.console')
    qt.processEvents()
    QTest.keyClick(log.list,Qt.Key_A,Qt.ControlModifier)
    QTest.keyClick(log.list,Qt.Key_C,Qt.ControlModifier)
    assert 'scene/marker' in qt.clipboard().text(), qt.clipboard().text()
    log.list.setCurrentRow(log.list.count()-1)
    log.copy()
    assert '4.5' in qt.clipboard().text() and '\n' not in qt.clipboard().text()
    app.execute('logs.clear')
    assert log.list.count()==0
    for key, kind in win.kinds.items():
        if kind=='form' and key in ('community.hello','demo.panel'):
            form = win.views[key]
            win.columns[2].setCurrentWidget(form)
            qt.processEvents()
            control = next(b for b in form.findChildren(W.QPushButton) if b.text()=='Move +1')
            QTest.mouseClick(control,Qt.LeftButton)
            qt.processEvents()
            assert marker.moves==2
    win.buttons['tools.inspector'].click()
    assert prop.isHidden()
    win.reset()
    assert not prop.isHidden()
    win.timer.stop()
    app.stop()
    qt.processEvents()
    assert not win.views
    win.close()
print('PASS Qt panels, selection, filtering, console, keyboard, clipboard and shutdown')
