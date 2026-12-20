"""Standalone local XMoonB host with an editable sample scene."""
import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/'bindings'))
from xmoonb import Application
from xmoonb.host import LIB
from example.shared import Marker, attach


def scene(objects):
    marker, node = attach(objects)
    marker.label = 'Spawn point'
    marker.position = (3.5, 1.0, -2.0)
    root = objects.find('scene')
    for group, kind, children in (
        ('cameras', 'CameraRig', ('main', 'preview')),
        ('lighting', 'Environment', ('sun', 'fill')),
        ('waypoints', 'Route', ('north', 'east', 'south', 'west')),
    ):
        parent = objects.add(group, kind, root)
        for index, name in enumerate(children):
            point = Marker()
            point.label = name.capitalize()
            point.position = (index*5., 2., -index*3.)
            objects.expose(name, point, parent)
    return marker


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, default=ROOT/'out')
    cli.add_argument('--disable', action='append', default=[], metavar='ID')
    cli.add_argument('--ignore-disabled', action='store_true')
    cli.add_argument('--vanilla', action='store_true')
    cli.add_argument('--python', action='store_true', help='enable trusted, local Python execution')
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='load plugins and report status')
    mode.add_argument('--gui', action='store_true')
    opt = cli.parse_args()
    if not (opt.out/LIB).is_file():
        cli.error('Missing '+str(opt.out/LIB)+'. Build the runtime with python modkit.py build.')
    if opt.gui:
        try:
            from xmoonb.desktop import create
        except ImportError as e:
            cli.error(str(e)+'. Install the optional desktop dependencies from requirements-gui.txt.')
    with Application(opt.out, python=opt.python) as app:
        scene(app.objects)
        if opt.gui:
            qt, window = create(app)
        app.start(opt.disable, opt.vanilla, opt.ignore_disabled)
        if opt.check:
            for name, row in app.modules.items():
                print(name, row['version'], row['status'])
            print('XMoonB 3.0  /', sum(m['active'] for m in app.modules.values()), 'active')
            return 2 if any(row['status'] not in ('active','disabled') for row in app.modules.values()) else 0
        if opt.gui:
            window.ready('scene/marker')
            try:
                return qt.exec_()
            finally:
                window.timer.stop()
                app.sink = None
        print('XMoonB 3.0  /  local scene  /  help lists commands, quit exits')
        last = time.monotonic()
        while True:
            try:
                line = input('xmb> ' if sys.stdin.isatty() else '').strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line == 'quit':
                break
            now = time.monotonic()
            app.tick(now-last)
            last = now
            if line:
                app.execute(line)
    return 0


if __name__ == '__main__':
    sys.exit(main())
