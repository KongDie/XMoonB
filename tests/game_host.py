"""The same compiled mod must manipulate live Python objects without an Inspector."""
import sys
import gc
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"example"))
from python_game import Host, Orchard

log=[]
def check(value):
    if not value:
        raise AssertionError(log)
with Host(sys.argv[1],logger=log.append) as host:
    orchard=Orchard()
    orchard.attach(host)
    host.start(disabled=["tools.explorer"])
    gc.collect()
    def command(line):
        check(host.execute("fruit "+line))
    command("select apple")
    command("price 23")
    command("move 5 -2 1")
    command("quote 3")
    check("quote=69" in log[-1])
    item=orchard.fruits[b"apple"]
    check(item.price==23 and item.position==(5,-2,1))
    check(orchard.harvest(host,b"apple") and orchard.wallet==23)
    command("show")
    check("sold=1" in log[-1])
    command("price 1001")
    check("rejected by host" in log[-1] and item.price==23)
    command("active 0")
    check(not orchard.harvest(host,b"apple") and not item.active)
    command("create pear 11")
    command("select pear")
    command("remove pear")
    command("create pear 12")
    gc.collect()
    command("price 111")
    check("stale object" in log[-1] and orchard.prices[b"pear"]==12)
    command("select pear")
    orchard.load_scene()
    command("move 1 1 1")
    check("stale object" in log[-1] and orchard.fruits[b"pear"].position==(0,0,0))
    command("select pear")
    command("quote 0")
    check("rejected by host" in log[-1])
    old=orchard.root
    host.stop()
try:
    old.remove()
except RuntimeError:
    print("Python binding checks passed")
else:
    raise AssertionError("closed registry was reusable")
