"""Independent minimal host. The C mod changes the actual Python dictionary."""
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root / "bindings"))
app_directory=root / "out-box"
from xmoonb import Host
from xmoonb import INT

props = {"level": 1}

def set_level(v):
    if not 1 <= v <= 100:
        return False
    props["level"] = v
    return True

def advance():
    props["level"] += 1
    return props["level"]

with Host(app_directory) as mods:
    objects = mods.game()
    box = objects.add("box", "Block")
    box.field("level", INT, lambda: props["level"], set_level)
    box.method("advance", INT, [], advance)
    mods.start()
    mods.publish("host.started")
    # This host does not need a command console.
    mods.stop()
    box.remove()

print("Host level",props["level"])
if props["level"]!=42:
    raise SystemExit("Build samples/change.box.c into out-box and check the load log")
