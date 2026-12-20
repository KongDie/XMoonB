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
    check(set(app.modules)=={"demo.move","demo.panel"} and len(app.panels)==1, "only supplied mods mounted")
    check(any(r[1:4]==("button","Move +1","demo.panel move") for r in trace),"custom commands")
    app.execute("demo.panel move")
    check(marker.moves==1 and marker.position[0]==4.5,"custom form shares host objects")
    app.stop()
    check(not app.panels,"unmount")
    app.start(disabled=["demo.panel"])
    check(not app.panels and app.active("demo.move"),"disable one plugin")
    app.stop()
    app.start(vanilla=True)
    check(not app.modules and not app.host.commands(),"vanilla")
    app.stop()
    (plugin/("demo.panel"+mk.SUFFIX)).rename(directory/("demo.panel"+mk.SUFFIX))
    app.start()
    check(app.execute("demo.move scene/marker") and marker.moves==2,"standalone mod")
    app.stop()
    move.rename(legacy)
    app.start()
    check(app.active("demo.move") and app.execute("demo.move scene/marker") and marker.moves==3,"legacy suffix")
    app.stop()
    shutil.copyfile(legacy,move)
    app.start()
    check(app.modules["demo.move"]["status"]=="duplicate module ID" and not app.host.commands(),"duplicate files")
    app.stop()
    legacy.unlink()
    app.objects.reset()
    scene(app.objects)
    check(not app.selected(),"no stale selection")
    app.start()
    app.tick(.016)
    check(not app.execute("unknown.command"),"unknown command")
print("bootstrap checks passed",passed,flush=True)
