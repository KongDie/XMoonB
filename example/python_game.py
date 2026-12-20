"""An independent Python application. Native mods call its live inventory methods."""
from pathlib import Path
import ctypes as ct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bindings"))
from xmoonb import Host
from xmoonb import BOOL,INT,TEXT,VEC3,Rejected

# The layout comes from example/api/orchard.h, with native alignment.
Get = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_char_p)
Put = ct.CFUNCTYPE(ct.c_int, ct.c_void_p, ct.c_char_p, ct.c_int)


class Catalog(ct.Structure):
    _fields_ = [("self", ct.c_void_p), ("price", Get), ("set_price", Put),
                ("add", Put), ("remove_added", Get)]


class Reward(ct.Structure):
    _fields_ = [("fruit", ct.c_char * 33), ("coins", ct.c_int32)]


class Fruit:
    def __init__(self,price):
        self.price=price
        self.position=(0.0,0.0,0.0)
        self.active=True
        self.sold=0
        self.node=None
        self.from_scene=False

    def set_price(self,value):
        if not 1<=value<=1000:
            return False
        self.price=value
        return True

    def set_active(self,value):
        self.active=value
        return True

    def set_position(self,value):
        if any(abs(x)>10000 for x in value):
            return False
        self.position=value
        return True

    def move(self,delta):
        if not self.set_position(tuple(x+y for x,y in zip(self.position,delta))):
            raise Rejected()
        return self.position

    def quote(self,qty):
        if not 1<=qty<=10000:
            raise Rejected()
        return self.price*qty

    def bind(self,game,parent,name):
        label=name.decode("ascii")
        self.node=game.add(label,"Fruit",parent)
        try:
            self.node.field("price",INT,lambda:self.price,self.set_price)
            self.node.field("active",BOOL,lambda:self.active,self.set_active)
            self.node.field("position",VEC3,lambda:self.position,self.set_position)
            self.node.field("sold",INT,lambda:self.sold)
            self.node.field("name",TEXT,lambda:label)
            self.node.method("moveBy",VEC3,[VEC3],self.move)
            self.node.method("quote",INT,[INT],self.quote)
        except BaseException:
            self.node.remove()
            raise


class Orchard:
    def __init__(self):
        self.fruits={b"apple":Fruit(5)}
        self.table=Catalog(None,Get(self.price),Put(self.set_price),Put(self.add),Get(self.remove))
        self.game=None
        self.wallet=0

    @property
    def prices(self):
        return {k:v.price for k,v in self.fruits.items()}

    def price(self, _, name):
        item=self.fruits.get(name)
        return item.price if item else 0

    def set_price(self, _, name, price):
        return int(name in self.fruits and self.fruits[name].set_price(price))

    def add(self, _, name, value):
        if (not name or name in self.fruits or name == b"farm" or len(name) > 32
                or name.strip(b"abcdefghijklmnopqrstuvwxyz_-") or not 1 <= value <= 1000):
            return 0
        try:
            item=Fruit(value)
            if self.game:
                item.bind(self.game,self.root,name)
            self.fruits[name]=item
            return 1
        except BaseException:
            return 0

    def remove(self, _, name):
        if name==b"apple" or name not in self.fruits:
            return 0
        try:
            item=self.fruits[name]
            if item.node:
                item.node.remove()
            del self.fruits[name]
            return 1
        except BaseException:
            return 0

    def create(self,label,price):
        name=label.encode()
        if not self.add(None,name,price):
            return False
        self.fruits[name].from_scene=True
        return True

    def delete(self,label):
        name=label.encode()
        item=self.fruits.get(name)
        return bool(item and item.from_scene and self.remove(None,name))

    def load_scene(self):
        self.game.reset()
        self.root=self.game.add("farm","Farm")
        self.root.field("wallet",INT,lambda:self.wallet)
        self.root.field("crops",INT,lambda:len(self.fruits))
        self.root.method("create",BOOL,[TEXT,INT],self.create)
        self.root.method("remove",BOOL,[TEXT],self.delete)
        for name,item in self.fruits.items():
            item.bind(self.game,self.root,name)

    def attach(self,mods):
        self.game=mods.game()
        self.load_scene()
        mods.service("orchard.catalog", self.table)
        mods.action("orchard.reward", Reward)

    def harvest(self,mods,fruit):
        item=self.fruits.get(fruit)
        if not item or not item.active:
            return False
        draft=mods.apply("orchard.reward",Reward(fruit,item.price))
        if (draft is None or not 1<=draft.coins<=10000 or
                self.fruits.get(fruit) is not item or not item.active):
            return False
        item.sold+=1
        self.wallet+=draft.coins
        mods.publish("orchard.harvested",fruit.decode("ascii"))
        return True

    def play(self, mods, demo=False):
        self.attach(mods)
        mods.start()
        mods.publish("host.started","python-orchard")
        print("Modules",mods.modules())
        print("Live prices",self.prices)
        if demo:
            for line in ("fruit select apple","fruit price 23","fruit move 5 -2 1","fruit quote 3"):
                if not mods.execute(line):
                    raise RuntimeError("Build orchard.live before --demo")
            print("Python state",self.fruits[b"apple"].price,self.fruits[b"apple"].position)
        for fruit in [b"apple",b"cherry",b"apple",b"apple"]:
            if fruit not in self.fruits:
                continue
            mods.update(1.0)
            if not self.harvest(mods,fruit):
                print("cancelled")
        print("Python wallet",self.wallet)
        if demo:
            mods.execute("fruit show")
        mods.publish("host.stopping")
        mods.stop()
        print("Restored",self.prices)


if __name__ == "__main__":
    with Host(ROOT / "out") as host:
        Orchard().play(host,"--demo" in sys.argv)
