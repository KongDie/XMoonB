"""Every binary in these scenarios is built from the named sources in a fresh directory."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import modkit as mk

passed=0
def ok(label, condition):
    global passed
    if not condition:
        raise AssertionError(label)
    passed+=1
    print("PASS", label, flush=True)

def run(*flags, lines="", code=0):
    result=subprocess.run([str(app), *flags], input=lines, cwd=other, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=15)
    log=result.stdout+result.stderr
    if result.returncode!=code:
        raise AssertionError("exit "+str(result.returncode)+"\n"+log)
    return log

def expect(label,log,*snippets):
    for s in snippets:
        if s not in log:
            raise AssertionError(label+" missing "+s+"\n"+log)
    ok(label,True)

def fixture(name,deps="",body="",version="1.0.0",extra=""):
    file=other/(name+".cpp")
    file.write_text('#include <nxe/mod.hpp>\n#include <orchard.h>\n#include <api/trade.h>\n'
                    'struct Test: nxe::Mod { void onLoad(nxe::Context& c) override { (void)c; '
                    +body+' }\n'+extra+'\n};\nNXE_MOD(Test,"'+name+'","test","'+version+'","'+deps+'")\n',
                    encoding="utf-8")
    return mk.mod(file,out)

def sdk(*args,fail=False):
    r=subprocess.run([sys.executable, "modkit.py", *args], cwd=kit, text=True, capture_output=True,
                     encoding="utf-8", errors="replace",timeout=90)
    if (r.returncode!=0)!=fail:
        raise AssertionError(r.stdout+r.stderr)

with TemporaryDirectory(prefix="xmoonb tests ",dir=ROOT) as tmp:
    base=Path(tmp)
    other=base/"unrelated"
    other.mkdir()
    out=base/"game"
    app=out/mk.EXE
    plugin=out/"plugin"
    config=out/"config"
    mk.compile_sources([ROOT/"example/main.cpp",ROOT/"core/runtime.cpp"],app,False)
    mk.runtime(out)
    original=app.read_bytes()
    run("--vanilla")
    ok("vanilla skips discovery",not plugin.exists() and not config.exists())
    run("--check")
    ok("first run creates directories next to executable",plugin.is_dir() and config.is_dir() and not (other/"plugin").exists())
    for name in ("orchard.trade","orchard.cherry","tools.explorer","tools.inspector"):
        mk.mod(ROOT/"mods"/(name+".cpp"),out)
    script="harvest apple\nharvest cherry\nobjects\ninspect cherry\nstatus\nquit\n"
    expect("vanilla ignores installed DLLs",run("--vanilla",lines=script),
           "harvest apple +5","unknown crop: cherry","unknown command: objects")
    expect("no inspector nor object API",run("--disable","tools.explorer","--disable","tools.inspector","--no-object-api",lines=script),
           "harvest apple +10","harvest cherry +14","unknown command: objects","wallet=24 apple=10 cherry=14")
    log=run(lines=script)
    expect("explorer is just another module",log,"farm / cherry (Fruit)","price = 14","sold = 1","wallet=24 apple=10 cherry=14")
    ok("reverse unload undoes catalog edits",log.strip().endswith("after unload: wallet=24 apple=5"))
    expect("viewer failure leaves gameplay active",run("--no-object-api","--no-game-api","--check",code=2),
           "missing service nxe.objects","orchard.cherry 1.0.0 active")
    expect("Explorer consumes the game service without the legacy service",
           run("--no-object-api",lines="inspect farm/apple\n"),"price = 10","call int64 quote(int64)")
    expect("disabled provider blocks consumer",run("--disable","orchard.trade","--check",code=2),
           "blocked by orchard.trade","wallet=0 apple=5")
    expect("configuration and cross-mod events",run(lines="rate 3\nstatus\nrate 99\nstatus\nquit\n"),
           "usage: rate","apple=15 cherry=21")
    settings=config/"mod.orchard.trade.ini"
    ok("settings persisted in private file",settings.read_bytes()==b"multiplier=3\n")
    expect("restart restores configuration",run("--check"),"apple=15 cherry=21")
    settings.write_bytes(b"multiplier=2\nmultiplier=4\n")
    expect("malformed config rejected",run("--check",code=2),"invalid or duplicate config key")
    settings.unlink()
    # Only SDK headers, template and build tools are present here. No runtime or executable.
    kit=base/"author"
    for folder in ("sdk","example/api","mods/api","template","samples"):
        shutil.copytree(ROOT/folder,kit/folder)
    shutil.copy2(ROOT/"modkit.py",kit)
    sdk("new","my.hello")
    sdk("new","my.hello",fail=True)
    sdk("new","../escape",fail=True)
    sdk("mod","mods/my.hello.cpp")
    sdk("mod","samples/community.day.cpp")
    sdk("mod","samples/community.ping.c")
    for mid in ("my.hello","community.day","community.ping"):
        sdk("pack",mid)
        with zipfile.ZipFile(kit/"out/dist"/(mid+mk.SUFFIX+".zip")) as z:
            member="plugin/"+mid+mk.SUFFIX
            ok("standalone package "+mid,z.namelist()==[member] and z.testzip() is None)
            (out/member).write_bytes(z.read(member))
    expect("C++ template and C11 plugin",run(lines="hello\nping\nquit\n"),"Hello, host!","Hello, updates=1","pong","Goodbye")
    day="harvest apple\nharvest cherry\nharvest apple\nharvest apple\nnextday\nharvest cherry\ninspect farm\nquit\n"
    log=run(lines=day)
    expect("new rule can modify and cancel a transaction",log,
           "harvest apple +13","harvest cancelled","harvest cherry +17 wallet=54","wallet = 54")
    ok("game binary unchanged by community builds",app.read_bytes()==original)
    expect("standalone rule without any other mods",run("--disable","tools.explorer","--disable","tools.inspector","--disable","orchard.trade",
           "--disable","orchard.cherry","--disable","my.hello","--disable","community.ping","--no-object-api",
           lines="harvest apple\n"),"harvest apple +8 wallet=8")
    # Windows keeps a loaded ctypes DLL open for the process lifetime.
    # Run the binding smoke test in a child so cleanup can remove the DLL.
    script = """
from python_game import Orchard,Host
import sys
with Host(sys.argv[1]) as host:
    host.reserve("quit")
    Orchard().play(host)
    host.start(vanilla=True)
    print("no mods",not host.modules())
    host.stop()
"""
    t=subprocess.run([sys.executable,"-c",script,str(out)],cwd=ROOT/"example",
                     text=True, capture_output=True, timeout=20)
    expect("Python host uses same native gameplay binaries",t.stdout+t.stderr,
           "Live prices {b'apple': 10, b'cherry': 14}","cancelled","Python wallet 37","Restored {b'apple': 5}")
    ok("restart via C host API without mods",t.returncode==0 and "no mods True" in t.stdout)
    for mid in ("my.hello","community.day","community.ping"):
        (plugin/(mid+mk.SUFFIX)).unlink()
    regtest=out/("registry.exe" if mk.WIN else "registry")
    mk.compile_sources([ROOT/"tests/game_api.cpp"],regtest,False,extra=() if mk.WIN else ("-pthread",))
    result=subprocess.run([str(regtest)],text=True,capture_output=True,timeout=30,check=True)
    expect("typed registry, tree, thread, lifetime and signatures",result.stdout,"typed registry checks passed")
    # Build and install the object mod without including the host implementation.
    shutil.copy2(ROOT/"mods/orchard.live.cpp",kit/"samples")
    sdk("mod","samples/orchard.live.cpp")
    binary="orchard.live"+mk.SUFFIX
    shutil.copy2(kit/"out/plugin"/binary,plugin)
    flags=("--disable","tools.explorer","--no-object-api")
    output=run(*flags,lines="fruit select apple\nfruit price 23\nfruit move 5 -2 1\nfruit quote 3\nharvest apple\nfruit show\nfruit active 0\nharvest apple\nquit\n")
    expect("live access without Explorer",output,"quote=69","harvest apple +23 wallet=23",
           "price=23 sold=1 active=1 pos=5,-2,1","inactive crop: apple")
    output=run(lines="fruit select apple\nfruit price 23\ninspect apple\nrate 4\nfruit show\nquit\n")
    expect("same state for game, other mods and independent viewer",output,"price = 23","price=20 sold=0")
    output=run(*flags,lines="fruit create pear 24\nfruit select pear\nfruit remove pear\nfruit create pear 17\nfruit price 33\nfruit select pear\nfruit price 1001\nreload\nfruit move 1 2 3\nfruit select pear\nquit\n")
    ok("destroy and reload both invalidate old handles",output.count("stale object")==2)
    expect("rejected writes preserve replacement object",output,"rejected by host","price=17 sold=0 active=1 pos=0,0,0")
    output=run("--no-game-api",lines="fruit list\nobjects\nstatus\n")
    expect("independent opt-out of live API",output,"Game API unavailable","unknown command: fruit list","farm / apple")
    settings.unlink()
    result=subprocess.run([sys.executable,str(ROOT/"tests/game_host.py"),str(out)],text=True,
                          capture_output=True,timeout=30,errors="replace")
    expect("identical binary on Python instance",result.stdout+result.stderr,"Python binding checks passed")
    ok("independent game module leaves host binary unchanged",result.returncode==0 and app.read_bytes()==original)
    mk.mod(ROOT/"mods/tools.schema.cpp",out)
    sdk("new","test.nudge","--game")
    sdk("mod","mods/test.nudge.cpp")
    shutil.copy2(kit/"out/plugin"/("test.nudge"+mk.SUFFIX),plugin)
    output=run(*flags,lines="gameapi farm/apple\ntest.nudge farm/apple\nfruit select apple\n")
    expect("discover contract and run author template",output,"get/set int64 price","call Vec3 moveBy(Vec3)",
           "get int64 sold","x=0.000000 -> 1.000000","pos=1,0,0")
    shared=subprocess.run([sys.executable,"-B",str(ROOT/"tests/shared.py"),str(out)],
                          text=True,capture_output=True,timeout=45,errors="replace")
    if shared.returncode:
        raise AssertionError(shared.stdout+shared.stderr)
    expect("Python and native clients share one store",shared.stdout,"shared checks passed")
    boot=base/"bootstrap"
    (boot/"plugin").mkdir(parents=True)
    (boot/".test-only").touch()
    shutil.copy2(out/mk.RUNTIME,boot)
    for name in mk.BUILTINS:
        file=plugin/(name+mk.SUFFIX)
        if file.is_file():
            shutil.copy2(file,boot/"plugin")
        else:
            mk.mod(ROOT/"mods"/(name+".cpp"),boot)
    for key,style in (("demo.move","--game"),("demo.panel","--panel")):
        sdk("new",key,style)
        sdk("mod","mods/"+key+".cpp")
        shutil.copy2(kit/"out/plugin"/(key+mk.SUFFIX),boot/"plugin")
    if mk.WIN:
        shutil.copy2(out/"XMoonB.Runtime.lib",boot)
    mk.native(boot)
    native=subprocess.run([str(boot/mk.NATIVE)],input="demo.move scene/marker\ninspect scene/marker\nquit\n",
                          text=True,capture_output=True,cwd=other,timeout=20,check=True)
    expect("native launcher calls the same plugin on a C++ object", native.stdout,
           "x=3.500000 -> 4.500000","position = 4.5,1,-2","moves = 1")
    disabled=boot/"config"/"disabled.txt"
    disabled.write_text("tools.explorer\n",encoding="utf-8")
    native=subprocess.run([str(boot/mk.NATIVE),"--check"],text=True,capture_output=True,
                          cwd=other,timeout=20,check=True)
    expect("native launcher reads desktop settings",native.stdout,
           "tools.explorer  disabled","tools.inspector 3.0.0 active")
    disabled.unlink()
    bootrun=subprocess.run([sys.executable,"-B",str(ROOT/"tests/bootstrap.py"),str(boot)],
                          text=True,capture_output=True,timeout=45,errors="replace")
    if bootrun.returncode:
        raise AssertionError(bootrun.stdout+bootrun.stderr)
    print(bootrun.stdout,flush=True)
    passed+=int(bootrun.stdout.split()[-1])
    (plugin/("test.nudge"+mk.SUFFIX)).unlink()
    (plugin/("tools.schema"+mk.SUFFIX)).unlink()
    (plugin/binary).unlink()
    fixture("bad.missing","absent@1.0.0")
    fixture("cycle.left","cycle.right@1.0.0")
    fixture("cycle.right","cycle.left@1.0.0")
    fixture("check.version",version="1.10.0")
    fixture("check.valid","check.version@1.9.0")
    fixture("check.invalid","check.version@1.11.0")
    fixture("check.broken",body='c.command("rollback",""); c.emit("test.spurious"); throw std::runtime_error("broken on purpose");')
    fixture("check.rollback",body='c.command("rollback",""); c.listen("test.spurious");',
            extra='void onEvent(nxe::Context& c,const std::string&,const std::string&,const std::string&) override {c.log("leaked event");}')
    fixture("check.collision",body='c.command("status","conflict");')
    fixture("check.schema",body='c.before<OrchardRewardV1>(ORCHARD_REWARD,[](auto&){return true;},99);')
    fixture("z.access",body='if(c.find<TradeV1>("trade.pricing") || c.find<OrchardV1>(ORCHARD_SERVICE,2)) throw std::runtime_error("unexpected service");')
    fixture("fault.provider",body='c.command("fault","");',extra='''
      void onCommand(nxe::Context&,const std::string&,const std::string&) override {throw std::runtime_error("oops");}
      void onUnload(nxe::Context& c) override {c.log("closing provider");}''')
    fixture("fault.consumer","fault.provider@1.0.0",body='c.command("lost","");',
            extra='void onUnload(nxe::Context& c) override {c.log("closing consumer");}')
    fixture("fault.action",body='c.before<OrchardRewardV1>(ORCHARD_REWARD,[](auto& r)->bool {r.coins=42; throw std::runtime_error("failed action");});')
    fixture("check.loop",body='c.listen("try.loop");c.emit("try.loop");',
            extra='void onEvent(nxe::Context& c,const std::string&,const std::string&,const std::string&) override {c.emit("try.loop");}')
    fake=plugin/("broken.file"+mk.SUFFIX)
    fake.write_bytes(b"not a library")
    shutil.copyfile(plugin/("tools.explorer"+mk.SUFFIX),plugin/("file.mismatch"+mk.SUFFIX))
    log=run("--check",code=2)
    expect("missing, cycles and numeric version checks",log,"missing absent",
           "cycle.left 1.0.0 dependency cycle","cycle.right 1.0.0 dependency cycle",
           "check.valid 1.0.0 active","requires check.version >= 1.11.0")
    expect("schema, command and service isolation",log,"action registration failed",
           "command unavailable: status","z.access 1.0.0 active")
    expect("load rollback and bounded event loop",log,"check.rollback 1.0.0 active","event limit reached")
    ok("failed load cannot leak pending event","leaked event" not in log)
    expect("bad libraries isolated",log,"[broken.file] skipped","filename and ID differ","orchard.cherry 1.0.0 active")
    log=run(lines="fault\nlost\nharvest apple\nharvest apple\nquit\n")
    expect("failed rules cancel only current action",log,"harvest cancelled","harvest apple +10 wallet=10")
    expect("callback failure removes dependents and commands",log,"provider stopped: fault.provider","unknown command: lost")
    ok("dependent unloads before provider",log.index("closing consumer")<log.index("closing provider"))
    log=run("--disable","broken.file","--check",code=2)
    ok("disabled library skipped before native load","[broken.file] skipped" not in log)
print("PASS: %d checks" % passed,flush=True)
