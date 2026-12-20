"""Run with 'python modkit.py shared --demo', then 'python example/shared.py'."""
from pathlib import Path
import argparse
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"bindings"))
from xmoonb import Host
from xmoonb import VEC3, TEXT, INT, public_field, public_method, Rejected


class Marker:
    def __init__(self):
        self._position = (0.0, 0.0, 0.0)
        self._moves = 0
        self._label = "Origin"

    @property
    @public_field(VEC3)
    def position(self):
        return self._position

    @position.setter
    def position(self, xyz):
        if any(abs(n) > 10000 for n in xyz):
            raise Rejected()
        self._position = xyz

    @property
    @public_field(TEXT)
    def label(self):
        return self._label

    @label.setter
    def label(self, value):
        self._label = value

    @property
    @public_field(INT)
    def moves(self):
        return self._moves

    @public_method(VEC3, VEC3, name="moveBy")
    def move(self, delta):
        self.position = tuple(a+b for a, b in zip(self.position, delta))
        self._moves += 1
        return self.position


def attach(objects):
    root = objects.add("scene", "Scene")
    marker = Marker()
    return marker, objects.expose("marker", marker, root)


def run(directory, interactive=False):
    with Host(directory) as host:
        objects = host.game()
        marker, node = attach(objects)
        for name in ("quit", "reset", "state"):
            host.reserve(name)
        host.start()
        host.publish("host.started", "shared")
        if interactive:
            print("Commands: objects, children scene, inspect scene/marker, state, reset, quit")
            print("Try: edit scene/marker position 5 2 1")
            print("Then: demo.move scene/marker")
            last = time.monotonic()
            for line in sys.stdin:
                line = line.strip()
                if line == "quit":
                    break
                now = time.monotonic()
                host.update(now-last)
                last = now
                if line == "reset":
                    objects.reset()
                    marker, node = attach(objects)
                    host.publish("game.scene", "scene")
                    print("New marker #"+node.oid)
                elif line == "state":
                    print("Python", node.oid, marker.position, marker.label, marker.moves)
                elif line and not host.execute(line):
                    print("Unknown command:",line)
        else:
            for cmd in ("objects", "edit scene/marker position 5 2 1",
                        "demo.move scene/marker", "inspect scene/marker"):
                print(">", cmd, flush=True)
                if not host.execute(cmd):
                    raise RuntimeError("Missing command. Build shared --demo and check the mod log.")
            info = objects.request("inspect", {"oid":node.oid})
            values = {f["name"]: f["value"] for f in info["attrs"]}
            print("Python", node.oid, marker.position, marker.moves)
            if values["position"] != marker.position or marker.position != (6,2,1) or marker.moves != 1:
                raise AssertionError("Shared object did not update")
            print("PASS shared object")
        host.publish("host.stopping")
        host.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT/"out-shared")
    parser.add_argument("--interactive", action="store_true")
    opts = parser.parse_args()
    run(opts.out, opts.interactive)
