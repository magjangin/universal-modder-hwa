"""File indexing, binary sniffing, and engine detection for `um.scan`."""
from __future__ import annotations

import fnmatch
import os
import re
import struct
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from um.scan_data import BANNERLORD_BIN_DIRS, TOOL_EXE_RE, _in_skip_dir

MAX_ENTRIES = 80_000
MAX_DEPTH = 6


# --------------------------------------------------------------------------- the file index


class Index:
    """Lower-cased relative paths of a game folder (bounded walk)."""

    def __init__(self, root: Path):
        self.root = root
        self.files: list[str] = []
        self.dirs: set[str] = set()
        self.truncated = False
        base = len(str(root)) + 1
        for dirpath, dirnames, filenames in os.walk(root):
            rel = dirpath[base:].replace("\\", "/")
            depth = rel.count("/") + 1 if rel else 0
            if depth >= MAX_DEPTH:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if d.lower() not in ("__pycache__", ".git", "shadercache")]
            for d in dirnames:
                self.dirs.add((rel + "/" + d if rel else d).lower())
            for f in filenames:
                self.files.append((rel + "/" + f if rel else f).lower())
            if len(self.files) > MAX_ENTRIES:
                self.truncated = True
                break

    def find(self, *patterns: str) -> list[str]:
        return [f for f in self.files if any(fnmatch.fnmatch(f, p) for p in patterns)]

    def has(self, *patterns: str) -> bool:
        return any(fnmatch.fnmatch(f, p) for p in patterns for f in self.files)

    def has_dir(self, *patterns: str) -> bool:
        return any(fnmatch.fnmatch(d, p) for p in patterns for d in self.dirs)

    def path(self, rel_lower: str) -> Path:
        """Case-insensitive rel path -> real path."""
        cur = self.root
        for part in rel_lower.split("/"):
            try:
                cur = next(c for c in cur.iterdir() if c.name.lower() == part)
            except (StopIteration, OSError):
                return self.root / rel_lower
        return cur


# --------------------------------------------------------------------------- binary sniffing


def pe_info(path: Path) -> dict | None:
    """Machine type and whether a PE file is a managed (.NET) assembly."""
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
    except OSError:
        return None
    if head[:2] != b"MZ" or len(head) < 0x40:
        return None
    off = struct.unpack_from("<I", head, 0x3C)[0]
    if off + 0x100 > len(head) or head[off:off + 4] != b"PE\0\0":
        return None
    machine = struct.unpack_from("<H", head, off + 4)[0]
    opt = off + 24
    magic = struct.unpack_from("<H", head, opt)[0]
    dd = opt + (96 if magic == 0x10B else 112)
    # the CLR header is directory 14, so it only exists if NumberOfRvaAndSizes counts it; past the
    # declared directories comes the section table, and its bytes would read as a CLR RVA (#441)
    num_dirs = struct.unpack_from("<I", head, opt + (92 if magic == 0x10B else 108))[0]
    clr_rva = 0
    if num_dirs > 14 and dd + 15 * 8 <= len(head):
        clr_rva = struct.unpack_from("<I", head, dd + 14 * 8)[0]
    return dict(arch={0x14C: "x86", 0x8664: "x64", 0xAA64: "arm64"}.get(machine, hex(machine)), managed=clr_rva != 0)


def grep_file(path: Path, patterns: list[bytes], limit_mb: int = 400, budget_s: float = 6.0) -> dict[bytes, bytes]:
    """First match of each regex in a (big) binary, read in chunks, bounded by size and time."""
    found, t0, tail = {}, time.time(), b""
    try:
        with open(path, "rb") as f:
            read = 0
            while len(found) < len(patterns) and read < limit_mb << 20 and time.time() - t0 < budget_s:
                chunk = f.read(16 << 20)
                if not chunk:
                    break
                read += len(chunk)
                buf = tail + chunk
                for p in patterns:
                    if p not in found:
                        m = re.search(p, buf)
                        if m:
                            found[p] = m.group(0)
                tail = buf[-256:]
    except OSError:
        pass
    return found


def unity_version(ix: Index, data_dir: str) -> str | None:
    for name in ("globalgamemanagers", "data.unity3d", "maindata", "resources.assets"):
        rel = f"{data_dir}/{name}"
        if rel in ix.files:
            try:
                with open(ix.path(rel), "rb") as f:
                    head = f.read(1 << 16)
            except OSError:
                continue
            m = re.search(rb"(?:20\d\d|6000|[45])\.\d+\.\d+[abfpx]\d+", head)
            if m:
                return m.group(0).decode()
    return None


def godot_pck(path: Path) -> str | None:
    try:
        with open(path, "rb") as f:
            head = f.read(20)
            if head[:4] == b"GDPC":
                fmt, major, minor, patch = struct.unpack_from("<4I", head, 4)
                return f"{major}.{minor}.{patch} (pack format {fmt})"
            f.seek(-12, os.SEEK_END)
            tail = f.read(12)
            if tail[8:] == b"GDPC":   # pck appended to the executable
                size = struct.unpack_from("<Q", tail, 0)[0]
                f.seek(-12 - size, os.SEEK_END)
                head = f.read(20)
                if head[:4] == b"GDPC":
                    fmt, major, minor, patch = struct.unpack_from("<4I", head, 4)
                    return f"{major}.{minor}.{patch} (embedded in exe)"
    except (OSError, struct.error):
        pass
    return None


# --------------------------------------------------------------------------- detection


def detect(ix: Index) -> tuple[list[tuple[str, int, list[str], dict]], dict]:
    """-> [(engine_key, score, evidence, details)], extra facts"""
    hits: list[tuple[str, int, list[str], dict]] = []
    facts: dict = {}

    def add(key, score, ev, **det):
        hits.append((key, score, ev, det))

    # Bannerlord has its own module system; a managed launcher alone suggests the wrong generic .NET route.
    bannerlord_dlls = ix.find(*(f"bin/{d}/taleworlds.mountandblade.dll" for d in BANNERLORD_BIN_DIRS))
    if bannerlord_dlls and ix.has("modules/native/submodule.xml"):
        dll = min(bannerlord_dlls, key=lambda f: BANNERLORD_BIN_DIRS.index(f.split("/")[1]))
        version_file = dll.rsplit("/", 1)[0] + "/version.xml"
        det = dict(product="Mount and Blade II Bannerlord")
        if version_file in ix.files:
            # the two shapes builds have shipped (BUTR's Bannerlord.ReferenceAssemblies reads the same two): a Value on
            # the root, or <Singleplayer Value="v1.2.9"/> inside it. Older builds have no Version.xml on disk at all.
            try:
                root = ET.parse(ix.path(version_file)).getroot()
                sp = root.find("Singleplayer")
                version = (root.get("Value") or ((sp.get("Value") or sp.get("value")) if sp is not None else None) or "").strip()
                if version:
                    det.update(version=version, version_file=version_file)
            except (OSError, ET.ParseError, LookupError, ValueError):
                pass
        add("bannerlord", 100, [dll, "modules/native/submodule.xml"], **det)

    # Unity
    data_dirs = [d for d in {"/".join(f.split("/")[:-1]) for f in ix.find("*_data/globalgamemanagers", "*_data/data.unity3d", "*_data/maindata")}]
    if ix.has("*unityplayer.dll", "*unityplayer.so", "*unityplayer.dylib") or data_dirs:
        dd = data_dirs[0] if data_dirs else ""
        il2cpp = ix.has("*gameassembly.dll", "*gameassembly.so", "*gameassembly.dylib", "*il2cpp_data/metadata/global-metadata.dat")
        det = dict(data_dir=dd, version=unity_version(ix, dd) if dd else None)
        info = f"{dd}/app.info" if dd else None
        if info and info in ix.files:
            try:
                company, product = (ix.path(info).read_text(encoding="utf-8", errors="replace").splitlines() + ["", ""])[:2]
                det.update(company=company, product=product)
            except OSError:
                pass
        if il2cpp:
            add("unity-il2cpp", 100, ["UnityPlayer + GameAssembly / global-metadata.dat"], **det)
        else:
            add("unity-mono", 100, ["UnityPlayer + Managed/Assembly-CSharp.dll" if ix.has("*_data/managed/assembly-csharp.dll") else "UnityPlayer"], **det)

    # Unreal
    shipping = ix.find("*/binaries/win64/*-win64-shipping.exe", "*/binaries/win64/*-wingdk-shipping.exe", "*/binaries/linux/*-linux-shipping")
    paks = ix.find("*/content/paks/*.pak", "*/content/paks/*.utoc")
    if shipping or paks or ix.has_dir("engine/binaries/thirdparty"):
        det = {}
        if shipping:
            det["project"] = shipping[0].split("/")[0]
            det["exe"] = shipping[0]
            u16 = lambda t: re.escape(t.encode("utf-16-le"))  # FEngineVersion's branch name is a UTF-16 string on Windows
            pats = [rb"\+\+UE[45]\+Release-\d\.\d+", u16("++UE") + rb"[45]\x00" + u16("+Release-") + rb"\d\x00\.\x00\d\x00(?:\d\x00)?"]
            m = grep_file(ix.path(shipping[0]), pats, budget_s=8)
            for v in m.values():
                det["engine_version"] = v.replace(b"\x00", b"").decode(errors="replace").lstrip("+")
                break
        det["iostore"] = ix.has("*.utoc")
        det["paks"] = len(paks)
        add("unreal", 100 if shipping else 70, ["*-Win64-Shipping.exe" if shipping else "Content/Paks"], **det)

    # Godot
    pcks = ix.find("*.pck")
    for p in pcks[:3]:
        v = godot_pck(ix.path(p))
        if v:
            add("godot", 100, [p], version=v)
            break
    else:
        for exe in ix.find("*.exe", "*.x86_64")[:6]:
            v = godot_pck(ix.path(exe))
            if v:
                add("godot", 100, [f"{exe} (embedded pck)"], version=v)
                break

    # GameMaker
    for name in ("data.win", "game.unx", "game.ios", "game.droid", "assets/game.unx"):
        if name in ix.files:
            det = {}
            try:
                with open(ix.path(name), "rb") as f:
                    head = f.read(64)
                if head[:4] == b"FORM" and head[8:12] == b"GEN8":
                    det["bytecode_version"] = head[17]
            except OSError:
                pass
            add("gamemaker", 100, [name], **det)
            break

    # RPG Maker
    if ix.has("www/js/rpg_core.js", "js/rpg_core.js"):
        add("rpgmaker-mvmz", 100, ["rpg_core.js (MV)"], version="MV")
    elif ix.has("js/rmmz_core.js", "www/js/rmmz_core.js"):
        add("rpgmaker-mvmz", 100, ["rmmz_core.js (MZ)"], version="MZ")
    if ix.has("game.rgssad", "game.rgss2a", "game.rgss3a", "data/scripts.rxdata", "data/scripts.rvdata", "data/scripts.rvdata2"):
        add("rpgmaker-rgss", 100, ix.find("game.rgss*", "data/scripts.r*")[:2])

    # Ren'Py
    if ix.has_dir("renpy") and ix.has_dir("game"):
        add("renpy", 100, ["renpy/ + game/"], archives=len(ix.find("game/*.rpa")))

    # ZenGin (Gothic 1/2): the exe lives in system/, assets in Data/*.vdf volumes
    if ix.has("system/gothic.exe", "system/gothic1.exe", "system/gothic2.exe") or \
            (ix.has("system/vdfs32g.dll", "system/vdfs32.dll") and ix.has("data/*.vdf")):
        add("zengin", 95, ix.find("system/gothic*.exe")[:1] + ix.find("data/*.vdf")[:1])

    # XNA / FNA / MonoGame / .NET
    xna = ix.find("fna.dll", "monogame.framework.dll", "microsoft.xna.framework*.dll", "*/fna.dll")
    # shallowest first: the main exe often sits one level down (Gothic's system/, UE's binaries/)
    exes = sorted((f for f in ix.files if f.endswith(".exe") and not f.rsplit("/", 1)[-1].startswith("unins")
                   and not _in_skip_dir(f)),
                  key=lambda f: (f.count("/"), f))[:12]
    managed = []
    sizes: dict[str, int] = {}
    for e in exes:
        p = ix.path(e)
        info = pe_info(p)
        if info:
            facts.setdefault("executables", {})[e] = info
            if info["managed"]:
                managed.append(e)
        try:
            sizes[e] = p.stat().st_size
        except OSError:
            pass
    if xna or ix.has("content/*.xnb"):
        add("xna-fna", 95, (xna or ["Content/*.xnb"])[:2] + managed[:1])
    elif managed or ix.find("*.runtimeconfig.json"):
        biggest_managed = max([sizes.get(m, 0) for m in managed] + [0])
        # native candidates are non-tool binaries only: managers/bundles (e.g. Kenshi's
        # 164 MB KMM) can dwarf the actual game exe, and when every native exe is
        # tool-like (setup.exe, ...) there is no game binary to prefer
        game_like = [e for e in exes if e not in managed and not TOOL_EXE_RE.search(Path(e).stem)]
        big_native = sorted(
            (e for e in game_like if sizes.get(e, 0) > biggest_managed),
            key=lambda e: -sizes.get(e, 0),
        )
        # a .NET Core/5+ apphost is a native exe next to <stem>.dll with a sibling
        # <stem>.runtimeconfig.json / <stem>.deps.json: the game is still .NET
        apphost = bool(big_native) and any(
            big_native[0][:-4] + ext in ix.files for ext in (".runtimeconfig.json", ".deps.json"))
        if managed and big_native and not apphost and all(TOOL_EXE_RE.search(Path(e).stem) for e in managed):
            # the only managed binaries are editors/tools (e.g. Kenshi's Forgotten
            # Construction Set); the shipped game binary is native, so .NET routes
            # (Harmony/BepInEx) do not apply to the game process
            ogre = ix.find("*ogremain*.dll")[:2]
            add("native", 65, big_native[:1] + ogre,
                note=f"managed exe(s) look like tools ({', '.join(managed)}); game binary is native")
        else:
            add("dotnet", 70, (managed or ix.find("*.runtimeconfig.json"))[:2])

    # OGRE (custom native engines, e.g. Kenshi): OgreMain + plugin config.
    # Only a secondary signal here; the tool-exe demotion above (or a stronger
    # engine hit) takes precedence when it fires.
    if not any(h[0] == "native" for h in hits) and ix.has("*ogremain*.dll"):
        plug = ix.find("plugins.cfg", "plugins_*.cfg")
        add("native", 55, ix.find("*ogremain*.dll")[:2] + plug[:1],
            **({"plugin_cfg": plug[0]} if plug else {}))

    # Source / Source 2
    if ix.has("*/gameinfo.gi") or ix.has("game/bin/win64/engine2.dll"):
        add("source2", 100, ix.find("*/gameinfo.gi")[:2] or ["game/bin/win64/engine2.dll"])
    elif ix.has("*/gameinfo.txt") and (ix.has("*_dir.vpk") or ix.has("bin/engine.dll", "bin/x64/engine.dll")):
        add("source", 100, ix.find("*/gameinfo.txt")[:2])

    # Bethesda
    if ix.has("data/*.esm") and ix.has("data/*.bsa", "data/*.ba2"):
        add("creation", 100, ix.find("data/*.esm")[:3])

    # Genie (Age of Empires DE)
    if ix.has("resources/_common/dat/*.dat") and ix.has("aoe2de_s.exe", "aoede_s.exe", "aoe*_s.exe"):
        add("genie", 100, ix.find("resources/_common/dat/*.dat")[:1])

    # Paradox
    if ix.has_dir("common") and ix.has_dir("events") and ix.has("launcher-settings.json", "*/launcher-settings.json"):
        add("clausewitz", 90, ["common/ + events/ + launcher-settings.json"])

    # RE Engine
    if ix.has("re_chunk_000.pak", "re_chunk_000.pak.*"):
        add("re-engine", 100, ["re_chunk_000.pak"])

    # Capcom MT Framework: .arc archives under a native* folder whose name depends on the port: nativePC (Dragon's
    # Dogma: Dark Arisen), nativePC_MT (Resident Evil 5), nativeDX10 (Devil May Cry 4 SE), nativeWin64 (Dead Rising)
    if ix.has("native*/*.arc"):
        add("mt-framework", 95, ix.find("native*/*.arc")[:2])

    # FromSoftware
    if ix.has("eldenring.exe", "game/eldenring.exe", "darksoulsiii.exe", "game/darksoulsiii.exe", "sekiro.exe", "armoredcore6.exe", "game/armoredcore6.exe", "nightreign.exe", "game/nightreign.exe") or ix.has("*/regulation.bin", "regulation.bin"):
        add("fromsoft", 95, ix.find("*eldenring.exe", "*darksoulsiii.exe", "*sekiro.exe", "*armoredcore6.exe", "*nightreign.exe", "*regulation.bin")[:2])

    # Sonic Team's Hedgehog Engine: the exes Hedge Mod Manager looks for (HE1: Unleashed Recompiled, Generations,
    # Lost World; HE2: Forces, Frontiers, Shadow Generations), or loose HE1 split archives (#ActD_Africa.ar.00 + .arl).
    # Sonic Generations (2011) packs its .ar files into CRI bb*.cpk packfiles, so the archives alone don't catch it.
    he_exes = ix.find("unleashedrecomp.exe", "unleashedrecomp", "sonicgenerations.exe", "slw.exe", "*sonic forces.exe",
                      "sonicfrontiers.exe", "sonic_x_shadow_generations.exe")
    if he_exes or (ix.has("*.arl") and ix.has("*.ar", "*.ar.??")):
        add("hedgehog", 95, he_exes[:1] + ix.find("*.arl")[:1])

    # Black Rock Studio's engine (Split/Second): .shaderinst shader instances next to .model assets
    if ix.has("*.shaderinst") and ix.has("*.model"):
        add("blackrock", 95, ix.find("*.shaderinst")[:1] + ix.find("*.model")[:1])

    # RAGE
    if ix.has("gta5.exe", "gta5_enhanced.exe", "playgtav.exe", "rdr2.exe", "gtaiv.exe") or (ix.has("*.rpf") and ix.has("*.exe")):
        add("rage", 95, ix.find("gta5*.exe", "playgtav.exe", "rdr2.exe", "*.rpf")[:2])

    # REDengine
    if ix.has("archive/pc/content/*.archive") or ix.has("bin/x64/witcher3.exe", "content/content0/*.bundle"):
        add("redengine", 100, ix.find("archive/pc/content/*.archive", "bin/x64/witcher3.exe")[:1])

    # id Tech / Doom family
    if ix.has("*.wad", "*.pk3", "base/*.pk4", "id1/pak0.pak", "base/*.resources"):
        add("idtech", 70, ix.find("*.wad", "*.pk3", "base/*.pk4", "id1/pak0.pak", "base/*.resources")[:2])

    # CryEngine, Frostbite
    if ix.has("*crysystem.dll"):
        add("cryengine", 95, ix.find("*crysystem.dll")[:1])
    if ix.has("data/cas.cat", "*layout.toc"):
        add("frostbite", 90, ix.find("data/cas.cat", "*layout.toc")[:1])

    # Electron / NW.js / web
    if ix.has("resources/app.asar", "resources/app/package.json", "package.nw", "nw.dll", "*/nw.dll"):
        add("electron", 90, ix.find("resources/app.asar", "resources/app/package.json", "package.nw", "nw.dll")[:2],
            construct=ix.has("*c3runtime.js", "*c2runtime.js"), phaser=ix.has("*phaser*.js"))
    elif ix.has("index.html") and ix.has("*.js") and not hits:
        add("electron", 50, ["index.html + js"])

    # LÖVE, Java, Defold, Cocos, Haxe
    if ix.has("love.dll", "*.love", "lovec.exe"):
        add("love2d", 95, ix.find("love.dll", "*.love")[:1])
    # shallow jars only: a bundled Ghidra/SDK in a dev subfolder isn't the game's engine
    jars = [j for j in ix.find("*.jar") if j.count("/") <= 1 and not _in_skip_dir(j)]
    if jars and (ix.has_dir("jre", "jre/*", "jdk*", "java*") or len(jars) <= 5):
        add("java", 60, jars[:2])
    if ix.has("game.dmanifest", "game.arcd"):
        add("defold", 100, ["game.arcd"])
    if ix.has("*libcocos2d*.dll", "*cocos2d*.dll"):
        add("cocos", 90, ix.find("*libcocos2d*.dll", "*cocos2d*.dll")[:1])
    if ix.has("lime.ndll", "*lime.hdll"):
        add("haxe", 80, ix.find("lime.ndll", "*lime.hdll")[:1])

    if not hits:
        add("native", 10, ["no known engine signature"])
    hits.sort(key=lambda h: -h[1])
    return hits, facts
