"""Windows-only NeoX smoke tests. Never load a live game's DLLs or settings."""
import ctypes as C
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import types
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import modkit as mk


def wait_for(lib, expected):
    deadline = time.monotonic()+5
    while time.monotonic()<deadline:
        if lib.XMoonB_Status()==expected:
            return
        time.sleep(.01)
    raise AssertionError((lib.XMoonB_Status(),expected))


def child(game, case):
    lib=C.CDLL(str(game/"version.dll"))
    if case=="exports":
        buf=C.create_unicode_buffer(32768)
        assert C.windll.kernel32.GetSystemDirectoryW(buf,len(buf))
        win=Path(buf.value)
        original=C.WinDLL(str(win/"version.dll"))
        names="""GetFileVersionInfoA GetFileVersionInfoByHandle GetFileVersionInfoExA
                 GetFileVersionInfoExW GetFileVersionInfoSizeA GetFileVersionInfoSizeExA
                 GetFileVersionInfoSizeExW GetFileVersionInfoSizeW GetFileVersionInfoW
                 VerFindFileA VerFindFileW VerInstallFileA VerInstallFileW
                 VerLanguageNameA VerLanguageNameW VerQueryValueA VerQueryValueW""".split()
        for i,name in enumerate(names,1):
            assert C.cast(lib[i],C.c_void_p).value == C.cast(getattr(lib,name),C.c_void_p).value, name
        path=str(win/"kernel32.dll")
        for arg,fn in [(path,"GetFileVersionInfoSizeW"),(path.encode("mbcs"),"GetFileVersionInfoSizeA")]:
            size=getattr(lib,fn)(arg,None)
            assert size>0 and size==getattr(original,fn)(arg,None)
        wait_for(lib,2)
        return
    engine=C.CDLL(str(game/"neox_engine.dll"))
    if case in ("disabled","wrong-exe"):
        wait_for(lib,2)
        return
    if case in ("absent","missing-python","missing-ready","invalid"):
        wait_for(lib,-1)
        return
    if case=="python":
        for _ in range(20):
            time.sleep(.01)
        assert lib.XMoonB_Status()==0
        sys.modules["mock_kernel"]=types.ModuleType("mock_kernel")
    if case=="stalled":
        # Do not pump CPython pending calls until the native fallback has run.
        time.sleep(.55)
    wait_for(lib,1)
    if case=="python":
        time.sleep(.45)
        assert lib.XMoonB_Status()==1
    if case=="bundle":
        assert lib.XMoonB_PostCommand(b"inspect neox")==1
        time.sleep(.20)
    assert lib.XMoonB_PostCommand(b"neox.hello" if case=="bundle" else b"hello")==1
    time.sleep(.12)
    lib.XMoonB_RequestStop()
    wait_for(lib,2)
    log=(game/"XMoonB/LogOutput.log").read_text(encoding="utf-8")
    if case=="python":
        assert "starting on Python main thread" in log
        assert "owner="+str(C.windll.kernel32.GetCurrentThreadId()) in log
    if case=="stalled":
        assert "using native worker" in log
    assert engine


def run(release=False):
    if not mk.WIN:
        raise RuntimeError("Windows x64 required")
    with tempfile.TemporaryDirectory(prefix="NeoX test ",dir=ROOT) as tmp:
        base=Path(tmp)
        game=base/"游戏 test"
        root=game/"XMoonB"
        plugin=root/"plugin"
        plugin.mkdir(parents=True)
        (root/"config").mkdir()
        unrelated=base/"elsewhere"
        unrelated.mkdir()
        # Compile in an ASCII staging directory, then deploy to a Unicode path.
        if release:
            # Explicit opt-in only. Use freshly built, trusted local packages.
            dist=ROOT/"out/dist"
            with zipfile.ZipFile(dist/"XMoonB-NeoX-win-x64.zip") as z:
                expected={"version.dll","XMoonB/README.md","XMoonB/loader.ini","XMoonB/LICENSE"}
                if not mk.MSVC:
                    expected.add("XMoonB/COPYING.MinGW-w64-runtime.txt")
                expected.update("XMoonB/plugin/"+name+mk.SUFFIX for name in mk.BUILTINS)
                assert set(z.namelist())==expected and len(z.namelist())==len(expected)
                assert z.testzip() is None
                z.extractall(game)
        else:
            mk.neox_loader(base)
            shutil.copy2(base/"version.dll",game)
        engine=base/"engine.c"
        engine.write_text("__declspec(dllexport) int fixture(void){return 1;}\n",encoding="ascii")
        mk.compile_sources([engine],base/"neox_engine.dll")
        shutil.copy2(base/"neox_engine.dll",game)
        mk.compile_sources([ROOT/"tests/neox_host.c"],base/"host.exe",False,
                           ["version.lib" if mk.MSVC else "-lversion"])
        shutil.copy2(base/"host.exe",game)
        if release:
            logpath=root/"LogOutput.log"
            subprocess.run([game/"host.exe"],cwd=unrelated,check=True,timeout=15)
            log=logpath.read_text(encoding="utf-8")
            assert "[boot] ready 6/6" in log and "[boot] stopped" in log,log
            for name in mk.BUILTINS:
                assert f"[plugin] {name} 3.0.0 active" in log,log
            print("PASS NeoX packaged defaults and six tools",flush=True)
            with zipfile.ZipFile(dist/"neox.hello.xmb.dll.zip") as z:
                expected=["plugin/neox.hello.xmb.dll","licenses/LICENSE"]
                if not mk.MSVC:
                    expected.append("licenses/COPYING.MinGW-w64-runtime.txt")
                assert z.namelist()==expected
                assert z.testzip() is None
                z.extractall(root)
            subprocess.run([sys.executable,"-B",__file__,game,"bundle"],cwd=unrelated,check=True,timeout=15)
            log=logpath.read_text(encoding="utf-8")
            for key in ("ready 7/7","[neox.hello] ready: neox_engine.dll","[neox.hello] first update",
                        "[neox.hello] neox_engine.dll / worker","[neox.hello] unloaded","[tools.inspector] engine ="):
                assert key in log,(key,log)
            print(log,flush=True)
            print("PASS NeoX packaged demo and commands",flush=True)
            for dll in plugin.glob("*.dll"):
                dll.unlink()
        mod=base/"probe.cpp"
        mod.write_text(r'''
#include <xmoonb/game.hpp>
#include <windows.h>
struct Probe:xmoonb::Mod {
    int updates=0;
    DWORD owner=0;
    void onLoad(xmoonb::Context& c) override {
        owner=GetCurrentThreadId();
        auto engine=xmoonb::Game(c).find("neox");
        if(engine.get<int64_t>("threadId")!=owner) throw std::runtime_error("thread mismatch");
        c.log("owner="+std::to_string(owner));
        c.command("hello","check");
        c.listen("host.started");
        c.listen("neox.ready");
    }
    void onReady(xmoonb::Context& c) override {c.log("ready callback");}
    void onEvent(xmoonb::Context& c,const std::string&,const std::string& name,const std::string& data) override {
        c.log(name+"="+data);
    }
    void onUpdate(xmoonb::Context&,double) override {
        if(GetCurrentThreadId()!=owner) throw std::runtime_error("wrong update thread");
        ++updates;
    }
    void onCommand(xmoonb::Context& c,const std::string&,const std::string&) override {c.log("command reached");}
    void onUnload(xmoonb::Context& c) override {
        if(owner==GetCurrentThreadId() && updates>0) c.log("clean unload");
    }
};
XMOONB_MOD(Probe,"probe","NeoX smoke","1.0.0","")
''',encoding="ascii")
        binary=mk.mod(mod,base)
        (root/"config/disabled.txt").write_text("disabled\n",encoding="ascii")
        (plugin/"disabled.xmb.dll").write_bytes(b"bad")
        (plugin/"ignored.dll").write_bytes(b"not a plugin")
        (plugin/"broken.xmb.dll").write_bytes(b"not a library")
        python_dll=f"python{sys.version_info.major}{sys.version_info.minor}.dll"
        for case in ("exports","disabled","wrong-exe","absent","missing-python","missing-ready","invalid",
                     "native","legacy","plain","duplicate","python","stalled"):
            opts=dict(Enabled=1,EngineModules="neox_engine.dll",TickMs=15,SettleMs=30,
                      PendingMs=200,TimeoutMs=1200,Python="auto")
            if case in ("exports","disabled"):
                opts["Enabled"]=0
            if case=="wrong-exe":
                opts["Executable"]="other.exe"
            if case=="absent":
                opts.update(EngineModules="another_neox.dll",TimeoutMs=200)
            if case=="invalid":
                opts.update(TickMs=-1)
            if case=="missing-python":
                opts.update(Python="required",TimeoutMs=200)
            if case in ("missing-ready","python","stalled"):
                opts["PythonModule"]=python_dll
            if case in ("missing-ready","python"):
                opts.update(ReadyModules="sys,mock_kernel",TimeoutMs=600)
            for old in plugin.glob("probe.*"):
                old.unlink()
            if case in ("legacy","duplicate"):
                shutil.copy2(binary,plugin/"probe.nxmod.dll")
            if case=="plain":
                (root/"config/plain-dll.txt").write_text("probe\n",encoding="ascii")
                shutil.copy2(binary,plugin/"probe.dll")
            elif case!="legacy":
                shutil.copy2(binary,plugin/"probe.xmb.dll")
            (root/"loader.ini").write_text("[NeoX]\n"+"".join(f"{k}={v}\n" for k,v in opts.items()),encoding="ascii")
            logpath=root/"LogOutput.log"
            logpath.unlink(missing_ok=True)
            cmd=[game/"host.exe"] if case=="native" else [sys.executable,"-B",__file__,game,case]
            result=subprocess.run(cmd,cwd=unrelated,timeout=12)
            log=logpath.read_text(encoding="utf-8") if logpath.exists() else ""
            if result.returncode:
                raise AssertionError(f"{case}: {result.returncode}\n{log}")
            if case in ("disabled","exports","wrong-exe"):
                assert not log
            elif case in ("absent","missing-python","missing-ready","invalid"):
                assert "[error]" in log and "owner=" not in log,log
            elif case=="duplicate":
                assert "duplicate module ID" in log and "owner=" not in log,log
            else:
                for key in ("owner=","ready callback","host.started=neox","neox.ready=neox_engine.dll",
                            "command reached","clean unload","[broken] skipped","[plugin] disabled  disabled"):
                    assert log.count(key)==1,(case,key,log)
                assert "ignored" not in log and "[disabled] skipped" not in log
            assert not (unrelated/"XMoonB").exists()
            print("PASS NeoX",case,flush=True)


if __name__=="__main__":
    if len(sys.argv)==3:
        child(Path(sys.argv[1]),sys.argv[2])
    else:
        run(sys.argv[1:]==["--release"])
