"""Build a source-integrated XMoonB host, or just one community library. Python 3.9+."""
from pathlib import Path
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
WIN = os.name == "nt"
if WIN and not shutil.which("cl.exe") and not shutil.which("g++.exe"):
    # The portable kit can live next to the numbered source directories.
    kit = ROOT.parent.parent / "w64devkit" / "bin"
    if (kit / "g++.exe").is_file():
        os.environ["PATH"] = str(kit) + os.pathsep + os.environ.get("PATH", "")
MSVC = WIN and bool(shutil.which("cl.exe"))
SUFFIX = ".xmb.dll" if WIN else ".xmb.so"
NATIVE = "XMoonB.exe" if WIN else "XMoonB"
EXE = "Orchard.exe" if WIN else "Orchard"
RUNTIME = "XMoonB.Runtime.dll" if WIN else "libXMoonB.Runtime.so"
FULL = (ROOT / "core/runtime.cpp").is_file()


def validate(name):
    if (not re.fullmatch("[a-z][a-z0-9._-]{0,63}", name) or name in ("host", "core")
            or re.fullmatch("con|prn|aux|nul|com[1-9]|lpt[1-9]", name.split(".")[0])):
        raise ValueError("Use a portable lowercase mod ID, e.g. studio.mymod")
    return name


def template_code(name, game, panel=False):
    code = (ROOT / "template" / ("panel.cpp" if panel else "live.cpp" if game else "hello.cpp")).read_text(encoding="utf-8")
    return code.replace("community.hello", name)


def new(name,game=False,panel=False):
    validate(name)
    target = ROOT / "mods" / (name + ".cpp")
    target.parent.mkdir(exist_ok=True)
    code = template_code(name, game, panel)
    with target.open("x", encoding="utf-8") as f:
        f.write(code)
    print("Created", target)


def compile_sources(files, target, library=True, extra=()):
    files = [Path(p).resolve(strict=True) for p in files]
    c = all(p.suffix == ".c" for p in files)
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    includes = [ROOT / folder for folder in ("sdk", "example/api", "mods")]
    if not library:
        includes.append(ROOT / "core")
    if MSVC:
        args = ["cl.exe", "/nologo", "/W4", "/utf-8", "/O2", "/MT",
                "/DNOMINMAX", "/DWIN32_LEAN_AND_MEAN"]
        args.extend(["/std:c11"] if c else ["/std:c++17", "/EHsc"])
        args.extend("/I" + str(d) for d in includes)
        if library:
            args.append("/LD")
    elif WIN or sys.platform.startswith("linux"):
        args = ["gcc", "-std=c11"] if c else ["g++", "-std=c++17"]
        args += ["-Wall", "-Wextra", "-Wpedantic", "-O2"]
        args.extend("-I" + str(d) for d in includes)
        if WIN:
            args += ["-DNOMINMAX", "-DWIN32_LEAN_AND_MEAN", "-static", "-s"]
            if library:
                args.append("-shared")
        elif library:
            args += ["-shared", "-fPIC", "-fvisibility=hidden"]
    else:
        raise ValueError("Expected MSVC or MinGW-w64 on Windows, or GCC on Linux")
    if not shutil.which(args[0]):
        raise ValueError("Compiler not found: " + args[0] + ". On Windows run build.cmd from the kit.")
    args.extend(str(f) for f in files)
    args.extend(extra)
    print("Building", target.name, flush=True)
    # Only replace the current output after a successful link.
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        tmp = Path(staging) / target.name
        if MSVC:
            args.extend(["/Fe" + str(tmp)])
            if target.name == "version.dll":
                args.extend(["/link", "/DEF:" + str(ROOT/"neox/version.def")])
            if library and target.name == RUNTIME:
                args.extend(["/link", "/IMPLIB:" + str(tmp.with_suffix(".lib"))])
        else:
            args.extend(["-o", str(tmp)])
            if WIN and library and target.name == RUNTIME:
                args.append("-Wl,--out-implib," + str(tmp.with_suffix(".lib")))
            if not WIN and not library:
                args.append("-ldl")
        subprocess.run(args, cwd=staging, check=True)
        tmp.replace(target)
        if WIN and target.name == RUNTIME:
            tmp.with_suffix(".lib").replace(target.with_suffix(".lib"))


def mod(source, out):
    source = Path(source)
    if source.suffix not in (".cpp", ".c"):
        raise ValueError("Expected a .cpp or .c translation unit")
    dest = out / "plugin" / (validate(source.stem) + SUFFIX)
    compile_sources([source], dest)
    return dest


def runtime(out):
    compile_sources([ROOT/"core/runtime.cpp",ROOT/"core/host.cpp"], out/RUNTIME)
    print("Embedded library:",out/RUNTIME)


BUILTINS=("tools.explorer","tools.inspector","tools.schema","tools.log","tools.console","tools.plugins")


def native(out):
    # Link the host to the public import library. Mods themselves don't link it.
    extra = ([str(out/"XMoonB.Runtime.lib")] if WIN else
             ["-L"+str(out), "-lXMoonB.Runtime", "-Wl,-rpath,$ORIGIN"])
    compile_sources([ROOT/"example/native.cpp"],out/NATIVE,False,extra)


def shared(out, demo):
    runtime(out)
    for name in BUILTINS:
        mod(ROOT / "mods" / (name+".cpp"), out)
    if demo:
        with tempfile.TemporaryDirectory(dir=out) as folder:
            source = Path(folder)/"demo.move.cpp"
            source.write_text(template_code("demo.move", True), encoding="utf-8")
            mod(source, out)
    print("Output:", out)


def build(out):
    if FULL:
        runtime(out)
        native(out)
    sources = sorted(f for f in (ROOT/"mods").glob("*") if f.suffix in (".cpp", ".c"))
    if not sources and not FULL:
        print("Create your first module with: python modkit.py new studio.hello")
    for path in sources:
        if path.stem.startswith("orchard."):
            continue
        mod(path, out)
    print("Output:", out)


def neox_loader(out):
    if not WIN:
        raise ValueError("The NeoX version.dll host requires Windows x64")
    extra = ["/DNX_STATIC_RUNTIME"] if MSVC else ["-DNX_STATIC_RUNTIME", str(ROOT/"neox/version.def")]
    compile_sources([ROOT/"neox/version.cpp", ROOT/"neox/loader.cpp",
                     ROOT/"core/host.cpp", ROOT/"core/runtime.cpp"], out/"version.dll", extra=extra)


def add_notices(archive, prefix="", project=True):
    """Ship project and runtime notices alongside the relevant binaries."""
    if project:
        archive.write(ROOT/"LICENSE", prefix+"LICENSE")
    runtime_notice = ROOT/"COPYING.MinGW-w64-runtime.txt"
    if WIN and not MSVC and (FULL or runtime_notice.is_file()):
        archive.write(runtime_notice, prefix+runtime_notice.name)


def neox(out):
    """Package a clean NeoX host. Never overwrite the user's live configuration."""
    destination = out/"dist"
    destination.mkdir(parents=True, exist_ok=True)
    target = destination/"XMoonB-NeoX-win-x64.zip"
    with tempfile.TemporaryDirectory(dir=destination) as folder:
        stage = Path(folder)/"game"
        root = stage/"XMoonB"
        root.mkdir(parents=True)
        neox_loader(stage)
        shutil.copy2(ROOT/"neox/loader.ini", root)
        for name in BUILTINS:
            mod(ROOT/"mods"/(name+".cpp"),root)
        shutil.copy2(ROOT/"neox/README.md",root)
        archive = Path(folder)/target.name
        with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
            add_notices(z, "XMoonB/")
            for item in sorted(stage.rglob("*")):
                if item.is_file():
                    z.write(item,item.relative_to(stage))
        archive.replace(target)
    print("NeoX release",target)


def release(out):
    """Build only the six bundled DLLs, never collect local plugins or settings."""
    destination = out / "dist"
    destination.mkdir(parents=True, exist_ok=True)
    platform = "win-x64" if WIN else "linux-"+os.uname().machine
    target = destination / ("XMoonB-3.0-preview-"+platform+".zip")
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        stage = Path(tmp) / "XMoonB"
        binaries = stage / "out"
        shared(binaries, False)
        native(binaries)
        if WIN:
            (binaries/"XMoonB.Runtime.lib").unlink()
        files = ["launcher.py", "requirements-gui.txt", "example/shared.py",
                 "README.md", "SDK.md", "XMoonB-AI-Guide.md"]
        if WIN:
            files.append("start.cmd")
        for item in files:
            (stage/item).parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(ROOT/item,stage/item)
        shutil.copytree(ROOT/"bindings/xmoonb", stage/"bindings/xmoonb",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        archive = Path(tmp)/target.name
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            add_notices(z, "XMoonB/")
            for item in sorted(stage.rglob("*")):
                if item.is_file():
                    z.write(item, item.relative_to(tmp))
        archive.replace(target)
    print("Release", target)


def pack(name, out):
    # Never bundle the application, configs, or unrelated libraries.
    file = out / "plugin" / (validate(name) + SUFFIX)
    if not file.is_file() or file.is_symlink():
        raise ValueError("Build the mod first: " + str(file))
    target = out / "dist" / (file.name + ".zip")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as staging:
        tmp = Path(staging)/target.name
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.write(file, "plugin/" + file.name)
            add_notices(z, "licenses/", project=FULL and (name in BUILTINS or name=="neox.hello"))
        tmp.replace(target)
    print("Packaged", target)
    return target


def main():
    base = argparse.ArgumentParser(add_help=False)
    base.add_argument("--out", type=Path, default=ROOT/"out", help="output directory")
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action")
    sub.add_parser("build", parents=[base], help="build bundled sources")
    create = sub.add_parser("new", help="create mods/<id>.cpp without replacing an existing file")
    create.add_argument("id")
    style = create.add_mutually_exclusive_group()
    style.add_argument("--panel", action="store_true",help="create a standalone native panel")
    style.add_argument("--game",action="store_true",help="start from the live-object API example")
    sub.add_parser("mod", parents=[base], help="compile one standalone .cpp or .c").add_argument("source")
    sub.add_parser("pack", parents=[base], help="zip one compiled library").add_argument("id")
    if FULL:
        sub.add_parser("neox",parents=[base],help="package the NeoX version.dll host for Windows x64")
        sub.add_parser("neox-test",help="exercise version.dll with isolated test hosts")
        common = sub.add_parser("shared", help="build runtime and object tools only")
        common.add_argument("--out", type=Path, default=ROOT/"out-shared")
        common.add_argument("--demo", action="store_true", help="also build the standalone move mod")
        sub.add_parser("release", parents=[base], help="build a clean redistributable runtime ZIP")
        sub.add_parser("native",parents=[base],help="build just the native console and runtime")
        sub.add_parser("orchard", parents=[base], help="build the optional C++ host and gameplay examples")
        sub.add_parser("runtime", parents=[base], help="build the host library alone")
        sub.add_parser("test", help="compile and run only bundled test fixtures in a fresh directory")
    args = cli.parse_args()
    out = getattr(args, "out", ROOT/"out").resolve()
    if args.action == "new":
        new(args.id,args.game,args.panel)
    elif args.action == "mod":
        print(mod(args.source, out))
    elif args.action == "pack":
        pack(args.id, out)
    elif args.action == "shared":
        shared(out, args.demo)
    elif args.action == "orchard":
        shared(out,False)
        compile_sources([ROOT/"example/main.cpp", ROOT/"core/runtime.cpp"],out/EXE,False)
        for src in sorted((ROOT/"mods").glob("orchard.*.cpp")):
            mod(src,out)
    elif args.action == "release":
        release(out)
    elif args.action == "neox":
        neox(out)
    elif args.action == "neox-test":
        subprocess.run([sys.executable, str(ROOT/"tests/neox.py")], cwd=ROOT, check=True)
    elif args.action == "native":
        runtime(out)
        native(out)
    elif args.action == "runtime":
        runtime(out)
    elif args.action == "test":
        subprocess.run([sys.executable, str(ROOT/"tests/run.py")], cwd=ROOT, check=True)
    else:
        build(out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit("Build failed: " + str(exc))
