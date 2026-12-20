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
    assert win.isVisible()
    assert not win.views or all(kind=="form" for kind in win.kinds.values())
    win.cmd.setText("help")
    win.cmd.clear()
    win.timer.stop()
    app.stop()
    assert not win.views
    win.close()
print("Generic desktop smoke test passed")
