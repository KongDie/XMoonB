"""Run only on a disposable directory created by tests/run.py."""
import sys
import shutil
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from launcher import Application, scene
import modkit as mk

directory = Path(sys.argv[1])
plugin = directory/'plugin'
move = plugin/('demo.move'+mk.SUFFIX)
legacy = plugin/('demo.move.nxmod'+mk.SUFFIX[4:])
if not (directory/'.test-only').exists():
    sys.exit('Use modkit.py test with a fresh fixture directory.')
passed = 0


def check(condition, message):
    global passed
    if not condition:
        raise AssertionError(message)
    passed += 1
    print('PASS',message,flush=True)


trace = []
messages = []
with Application(directory, logger=messages.append,sink=lambda *args:trace.append(args)) as app:
    marker = scene(app.objects)
    app.start()
    check(all(app.active(k) for k in mk.BUILTINS) and len(app.panels)==6,
          'six tools and independent form mounted')
    check(any(r[1:4]==('button','Move +1','demo.panel move') for r in trace),
          'custom DLL can create its own controls')
    app.execute('demo.panel move')
    check(marker.moves==1 and marker.position[0]==4.5,'custom native form shares the host instance')
    app.execute('select #2')
    check(app.selected().path=='scene/marker' and any(r[1:4]==('row','edit','position') for r in trace),
          'tree selection reaches inspector')
    app.execute('inspect scene/cameras')
    app.execute('back')
    check(app.selected().oid=='2','back navigation')
    app.execute('forward')
    check(app.selected().path=='scene/cameras','forward navigation')
    app.execute('py 2+2')
    check('disabled' in messages[-1],'developer console off by default')
    check(app.execute('plugins.toggle tools.explorer') and app.active('tools.explorer'),
          'settings are deferred until restart')
    app.stop()
    check(not app.panels,'native unmount cleans up all views')
    app.start()
    check(not app.active('tools.explorer') and not app.execute('objects') and app.execute('inspect #2'),
          'persistent disable with independent inspector')
    app.execute('plugins.toggle tools.explorer')
    app.stop()
    app.start(disabled=['tools.inspector'])
    check(not app.execute('inspect #2') and app.execute('select #2') and app.selected().oid=='2',
          'independent hierarchy with inspector disabled')
    app.stop()
    app.start(vanilla=True)
    check(not app.panels and not app.modules and not app.host.commands(),'vanilla skips loading')
    app.stop()
    for key in (*mk.BUILTINS,'demo.panel'):
        (plugin/(key+mk.SUFFIX)).rename(directory/(key+mk.SUFFIX))
    app.start()
    check(set(app.modules)=={'demo.move'} and not app.panels and app.execute('demo.move scene/marker')
          and marker.moves==2,'physically remove all tool plugins and keep gameplay')
    app.stop()
    move.rename(legacy)
    app.start()
    check(app.active('demo.move') and app.execute('demo.move scene/marker') and marker.moves==3,
          'ABI 2 legacy suffix')
    app.stop()
    shutil.copyfile(legacy,move)
    app.start()
    check(app.modules['demo.move']['status']=='duplicate module ID' and not app.host.commands(),
          'duplicate binaries rejected before either can run')
    app.stop()
    legacy.unlink()
    for key in (*mk.BUILTINS,'demo.panel'):
        (directory/(key+mk.SUFFIX)).rename(plugin/(key+mk.SUFFIX))

with Application(directory, python=True, logger=None,sink=lambda *args:trace.append(args)) as app:
    marker = scene(app.objects)
    app.start()
    app.execute('select scene/marker')
    app.execute('py sel.set("label", "hello moon")')
    check(marker.label=='hello moon','Python service and C++ share selection')
    trace.clear()
    app.execute('py print("A\\nB")')
    rows = [r[4] for r in trace if r[:2]==('tools.log','row')]
    check(rows==['A','B'],'split multiline log without echo')
    app.execute('py 1/0')
    check(any(r[1]=='output' and r[4]=='error' for r in trace),'developer exception reporting')
    app.execute('logs.clear')
    trace.clear()
    app.execute('logs')
    check(not any(r[1]=='row' for r in trace),'log clear')
    app.objects.reset()
    scene(app.objects)
    app.scene_changed('scene')
    check(app.selected() is None,'scene transition clears stale handles')
    app.execute('edit #2 label danger')
    check(app.objects.find('scene/marker').get('label')=='Spawn point','stale handle cannot write')
    app.tick(0.016)
    app.stop()
print('bootstrap checks passed',passed,flush=True)
