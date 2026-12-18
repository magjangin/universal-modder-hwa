"""Find installed games and fingerprint one: engine, scripting runtime, anti-cheat, mod loaders, saves.

    um scan --list                 # Steam / Epic / Xbox installs on this machine (Windows, WSL, Linux, macOS)
    um scan terraria               # fuzzy name or a path; prints the report
    um scan "C:\\Games\\Foo" --json  # machine-readable, for agents

The report ends with ranked modding routes and the playbook to read next
(skills/mod-any-game/references/engines/*.md). Everything here is read-only.

The report starts with `host:`, the machine `um` runs on: OS and version, CPU (named like the exes' `[x64]`,
`[x86]`, `[arm64]`) and WSL. Compare them to know whether the game is native here. It warns when the exes are
Windows builds and the host is neither Windows nor WSL.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

from um.common import PS_UTF8, die, is_mac, is_windows, is_wsl, ps_exe, text_utf8, to_posix
from um.scan_data import (
    ANTI_CHEAT,
    BANNERLORD_BIN_DIRS,
    BANNERLORD_ROUTE,
    ENGINES,
    KNOWN,
    KNOWN_FILES,
    KNOWN_SAVES,
    LOADERS,
    MOD_DIRS,
    ONLINE_ONLY,
    SKIP_DIRS,
    TOOL_EXE_RE,
    _in_skip_dir,
    _plain,
    online_only,
)
from um.scan_detect import (
    MAX_DEPTH,
    MAX_ENTRIES,
    Index,
    detect,
    godot_pck,
    grep_file,
    pe_info,
    unity_version,
)

# --------------------------------------------------------------------------- installed games


def _vdf(text: str) -> dict:
    """Minimal Valve KeyValues parser (libraryfolders.vdf, appmanifest_*.acf)."""
    tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text)
    stack, cur, key = [], {}, None
    for s, brace in tokens:
        if brace == "{":
            new = {}
            cur[key] = new
            stack.append(cur)
            cur, key = new, None
        elif brace == "}":
            cur = stack.pop() if stack else cur
        elif key is None:
            key = s
        else:
            cur[key] = s.replace("\\\\", "\\")
            key = None
    return cur


def win_folders() -> dict:
    """The user's Windows shell folders (Documents is often redirected into OneDrive), also from WSL."""
    if not (is_windows() or is_wsl()):
        return {}
    cache = win_folders.__dict__
    if "v" not in cache:
        ps = (PS_UTF8 + "$f=[Environment]; "
              "@($f::GetFolderPath('UserProfile'),$f::GetFolderPath('MyDocuments'),$f::GetFolderPath('ApplicationData'),"
              "$f::GetFolderPath('LocalApplicationData')) -join '|'")
        exe = ps_exe()
        try:
            out = subprocess.run([exe, "-NoProfile", "-Command", ps], capture_output=True, **text_utf8(), timeout=30,
                                 cwd="/mnt/c" if is_wsl() else None).stdout.strip()
            prof, docs, roaming, local = (out.split("|") + ["", "", "", ""])[:4]
            cache["v"] = {k: to_posix(v) for k, v in dict(profile=prof, documents=docs, appdata=roaming, localappdata=local).items() if v}
        except (OSError, subprocess.TimeoutExpired):
            cache["v"] = {}
    return cache["v"]


def steam_registry_root() -> Path | None:
    """Where Steam says it lives (Windows registry); many installs aren't under Program Files (e.g. C:\\Steam)."""
    if is_windows():
        import winreg
        for hive, key, value in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                                 (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    return Path(winreg.QueryValueEx(k, value)[0])
            except OSError:
                continue
    elif is_wsl():
        try:
            out = subprocess.run(["reg.exe", "query", r"HKCU\Software\Valve\Steam", "/v", "SteamPath"], capture_output=True,
                                 **text_utf8(), timeout=15, cwd="/mnt/c").stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        m = re.search(r"SteamPath\s+REG_SZ\s+(.+)", out)
        if m:
            return Path(to_posix(m.group(1).strip()))
    return None


def steam_roots() -> list[Path]:
    cands = []
    reg = steam_registry_root()
    if reg:
        cands.append(reg)
    if is_windows():
        cands += [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam", Path(r"C:\Program Files\Steam")]
    elif is_wsl():
        cands += [Path("/mnt/c/Program Files (x86)/Steam"), Path("/mnt/c/Program Files/Steam")]
    if is_mac():
        cands.append(Path.home() / "Library/Application Support/Steam")
    if not is_windows():
        cands += [Path.home() / ".steam/steam", Path.home() / ".local/share/Steam",
                  Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam"]
    seen, out = set(), []
    for c in cands:
        try:
            r = c.resolve()
        except OSError:
            continue
        if (r / "steamapps").is_dir() and r not in seen:
            seen.add(r)
            out.append(r)
    return out


def steam_games() -> list[dict]:
    games, libs = [], []
    for root in steam_roots():
        libs.append(root)
        lf = root / "steamapps" / "libraryfolders.vdf"
        if lf.exists():
            data = _vdf(lf.read_text(encoding="utf-8", errors="replace"))
            for v in (data.get("libraryfolders") or {}).values():
                if isinstance(v, dict) and v.get("path"):
                    libs.append(Path(to_posix(v["path"])))
    seen = set()
    for lib in libs:
        apps = lib / "steamapps"
        if not apps.is_dir() or apps.resolve() in seen:
            continue
        seen.add(apps.resolve())
        for acf in apps.glob("appmanifest_*.acf"):
            st = _vdf(acf.read_text(encoding="utf-8", errors="replace")).get("AppState", {})
            path = apps / "common" / st.get("installdir", "")
            if st.get("installdir") and path.is_dir():
                games.append(dict(store="steam", appid=st.get("appid"), name=st.get("name"), path=str(path),
                                  workshop=str(apps / "workshop" / "content" / st.get("appid", "")) if (apps / "workshop" / "content" / st.get("appid", "")).is_dir() else None))
    return games


def epic_games() -> list[dict]:
    base = Path(r"C:\ProgramData") if is_windows() else Path("/mnt/c/ProgramData") if is_wsl() else None
    out = []
    if base:
        for item in (base / "Epic/EpicGamesLauncher/Data/Manifests").glob("*.item"):
            try:
                d = json.loads(item.read_text(encoding="utf-8", errors="replace"))
            except (json.JSONDecodeError, OSError):
                continue
            p = to_posix(d.get("InstallLocation", ""))
            if p and Path(p).is_dir():
                out.append(dict(store="epic", appid=d.get("AppName"), name=d.get("DisplayName"), path=p))
    return out


def xbox_games() -> list[dict]:
    out = []
    for drive in ("c", "d", "e", "f"):
        root = Path(f"{drive.upper()}:/XboxGames") if is_windows() else Path(f"/mnt/{drive}/XboxGames") if is_wsl() else None
        if root and root.is_dir():
            for g in root.iterdir():
                if g.is_dir():
                    out.append(dict(store="xbox", appid=None, name=g.name, path=str(g / "Content" if (g / "Content").is_dir() else g)))
    return out


def all_games() -> list[dict]:
    return steam_games() + epic_games() + xbox_games()


def resolve_game(query: str) -> dict:
    p = Path(to_posix(query)).expanduser()
    if p.is_dir():
        target = p.resolve()
        for g in all_games():
            if Path(g["path"]).resolve() == target:
                return g
        return dict(store=None, appid=None, name=p.name, path=str(p))
    q = re.sub(r"[^a-z0-9]", "", query.lower())
    games = all_games()
    exact = [g for g in games if re.sub(r"[^a-z0-9]", "", (g["name"] or "").lower()) == q or g.get("appid") == query]
    hits = exact or [g for g in games if q and q in re.sub(r"[^a-z0-9]", "", (g["name"] or "").lower() + Path(g["path"]).name.lower())]
    if not hits:
        die(f"no installed game matches {query!r}; pass the install folder instead (`um scan --list` shows what was found)")
    if len(hits) > 1:
        hits.sort(key=lambda g: len(g["name"] or ""))
    return hits[0]


# --------------------------------------------------------------------------- saves, host & report


def save_hints(name: str, det: dict) -> list[str]:
    """Existing folders where this game probably keeps saves/config (Windows side)."""
    wf = win_folders()
    prof, docs = wf.get("profile"), wf.get("documents")
    appdata, local = wf.get("appdata"), wf.get("localappdata")
    base = re.sub(r"[:®™]", "", name or "")
    names = {n for n in (name, base, base.split(" - ")[0], re.sub(r"\s*(definitive edition|legacy|enhanced|remastered)$", "", base, flags=re.I),
                         det.get("product"), det.get("project")) if n}
    cands = [Path(t.format(**wf)) for t in KNOWN_SAVES.get((name or "").lower(), []) if all(k in wf for k in re.findall(r"{(\w+)}", t))]
    if det.get("company") and det.get("product") and prof:
        cands.append(Path(prof) / "AppData/LocalLow" / det["company"] / det["product"])
    for n in names:
        for d in {docs, prof and str(Path(prof) / "Documents")} - {None}:
            cands += [Path(d) / "My Games" / n, Path(d) / n]
        if prof:
            cands += [Path(prof) / "Saved Games" / n, Path(prof) / "Games" / n]
        if appdata:
            cands.append(Path(appdata) / n)
        if local:
            cands += [Path(local) / n, Path(local) / n / "Saved"]
    if is_mac():
        cands += [Path.home() / "Library/Application Support" / n for n in names]
    if not is_windows() and not is_wsl():
        cands += [Path.home() / ".local/share" / n for n in names] + [Path.home() / ".config" / n for n in names]
    out, seen = [], set()
    for c in cands:
        try:
            if c.is_dir() and str(c) not in seen:
                seen.add(str(c))
                out.append(str(c))
        except OSError:
            pass
    return out


def host_info() -> dict:
    """The machine `um` runs on. `arch` uses the names of an exe's `arch` (x86, x64, arm64) so the two compare directly."""
    import platform
    # Windows asks WMI for the CPU from Python 3.12 on; before that, an x64 Python emulated on Windows on Arm
    # reads its own process architecture and reports x64
    machine = platform.machine().lower()
    arch = {"x86_64": "x64", "amd64": "x64", "x86": "x86", "i386": "x86", "i686": "x86",
            "arm64": "arm64", "aarch64": "arm64"}.get(machine, machine)
    translated = False
    if is_mac() and arch == "x64":
        # an x86_64 Python on an Apple Silicon Mac runs under Rosetta; the hardware is arm64
        try:
            out = subprocess.run(["sysctl", "-n", "sysctl.proc_translated"], capture_output=True, **text_utf8(),
                                 timeout=5).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        if out == "1":
            arch, translated = "arm64", True
    if is_mac():
        os_name, version = "macos", platform.mac_ver()[0]
    elif is_windows():
        os_name, version = "windows", platform.version()
    else:
        os_name = "linux"
        try:
            version = platform.freedesktop_os_release().get("PRETTY_NAME") or platform.release()
        except OSError:
            version = platform.release()
    # the same keys on every host, so `--json` readers never meet a missing field
    return dict(os=os_name, os_version=version or "unknown", arch=arch, wsl=is_wsl(), translated=translated)


def host_line(h: dict) -> str:
    if h["wsl"]:
        base = f"Windows via WSL ({h['os_version']})"
    elif h["os"] == "linux" and not h["os_version"][:1].isdigit():
        base = h["os_version"]                      # a distro name, for example "Ubuntu 24.04.1 LTS"
    else:
        base = {"macos": "macOS", "windows": "Windows", "linux": "Linux"}.get(h["os"], h["os"]) + " " + h["os_version"]
    return f"{base}, {h['arch']}" + (" (Python runs under Rosetta)" if h.get("translated") else "")


def scan(query: str) -> dict:
    game = resolve_game(query)
    root = Path(game["path"])
    ix = Index(root)
    hits, facts = detect(ix)
    key, score, ev, det = hits[0]
    label, playbook, route = ENGINES[key]
    anti = [n for n, pats in ANTI_CHEAT if ix.has(*pats) or ix.has_dir(*[p.rstrip("/*") for p in pats if p.endswith("/*")])]
    loaders = [n for n, pats in LOADERS if ix.has(*pats) or ix.has_dir(*[p.rstrip("/*") for p in pats if p.endswith("/*")])]
    moddirs = [d for d in MOD_DIRS if d in ix.dirs]
    if key == "bannerlord" and "modules" in ix.dirs:
        moddirs.append("modules")
    name = (game.get("name") or root.name)
    lname = name.lower()
    known = next((v for k, v in sorted(KNOWN.items(), key=lambda kv: -len(kv[0])) if k == lname or (k in lname and len(k) > 5)), None) \
        or next((KNOWN[k] for k, pats in KNOWN_FILES if ix.has(*pats)), None)
    online = online_only(name)
    routes = []
    if known:
        routes.append(dict(route=known[0], playbook=known[1], why="known game"))
    if not known or known[1] != playbook or key == "native":
        routes.append(dict(route=route, playbook=playbook, why=f"engine: {label}"))
    if key not in ("native", "bannerlord"):
        routes.append(dict(route=ENGINES["native"][2], playbook="native.md", why="fallback when no loader reaches what you need"))
    host = host_info()
    warnings = []
    if len(ix.files) < 5:
        warnings.append("the install folder is (nearly) empty: the game is not fully installed, or lives elsewhere")
    if anti:
        warnings.append(f"anti-cheat present ({', '.join(anti)}): offline/single-player only, never inject into online play; "
                        "many titles need the anti-cheat disabled via an official offline launch option - do not bypass it")
    if online:
        warnings.append(f"'{online}' is an online competitive game: modding its client breaks the ToS and gets accounts banned - stop, or use official tools only (Workshop/creative modes)")
    if any(l == "ScriptHookV" for l in loaders) and "rage" in key:
        warnings.append("ScriptHookV only works in story mode; launch GTA offline")
    if facts.get("executables") and host["os"] != "windows" and not host["wsl"]:
        warnings.append(f"the exes are Windows (PE) builds but this host is {host_line(host)}: not native, so it needs a compatibility "
                        "layer (unless the folder also holds a build for this OS); read skills/game-recon/references/compatibility.md")
    report = dict(
        name=name, store=game.get("store"), appid=game.get("appid"), path=str(root),
        engine=dict(key=key, label=label, confidence=score, evidence=ev, **{k: v for k, v in det.items() if v not in (None, "")}),
        other_engine_signals=[dict(key=h[0], evidence=h[2]) for h in hits[1:4]],
        anti_cheat=anti, mod_loaders_installed=loaders, mod_folders=moddirs,
        workshop=game.get("workshop"), saves=save_hints(name, det),
        executables=facts.get("executables", {}), routes=routes, warnings=warnings,
        playbook=f"skills/mod-any-game/references/engines/{routes[0]['playbook']}",
        files_indexed=len(ix.files), index_truncated=ix.truncated, host=host,
    )
    return report


def format_report(r: dict) -> str:
    e = r["engine"]
    lines = [f"{r['name']}" + (f"  ({r['store']} {r['appid']})" if r.get("store") else ""),
             f"  path:      {r['path']}"]
    if r.get("host"):
        lines.append(f"  host:      {host_line(r['host'])}")
    lines += [f"  engine:    {e['label']}  [{e['confidence']}%]  evidence: {', '.join(map(str, e['evidence']))}"]
    extra = {k: v for k, v in e.items() if k not in ("key", "label", "confidence", "evidence")}
    if extra:
        lines.append("             " + ", ".join(f"{k}={v}" for k, v in extra.items()))
    if r["other_engine_signals"]:
        lines.append("  also:      " + "; ".join(f"{o['key']} ({', '.join(map(str, o['evidence'][:1]))})" for o in r["other_engine_signals"]))
    ex = r.get("executables") or {}
    if ex:
        lines.append("  exes:      " + ", ".join(f"{k} [{v['arch']}{', .NET' if v['managed'] else ''}]" for k, v in list(ex.items())[:5]))
    lines.append(f"  anti-cheat: {', '.join(r['anti_cheat']) or 'none found'}")
    lines.append(f"  loaders:   {', '.join(r['mod_loaders_installed']) or 'none installed'}")
    if r["mod_folders"]:
        lines.append(f"  mod dirs:  {', '.join(r['mod_folders'])}")
    if r.get("workshop"):
        lines.append(f"  workshop:  {r['workshop']}")
    if r["saves"]:
        lines.append("  saves:     " + "\n             ".join(r["saves"]))
    lines.append("  routes:")
    for i, rt in enumerate(r["routes"], 1):
        lines.append(f"    {i}. {rt['route']}  ({rt['why']}; read references/engines/{rt['playbook']})")
    for w in r["warnings"]:
        lines.append(f"  WARNING:   {w}")
    if r.get("index_truncated"):
        lines.append("  note:      file index truncated (huge install); pass a subfolder for detail")
    return "\n".join(lines)


def main(args):
    if args.list:
        games = all_games()
        if args.json:
            print(json.dumps(games, indent=2))
        elif not games:
            print("no Steam/Epic/Xbox installs found; pass a game folder to `um scan <path>`")
        else:
            for g in sorted(games, key=lambda g: (g["name"] or "").lower()):
                print(f"{g['store']:6} {str(g.get('appid') or ''):>10}  {g['name']}  ->  {g['path']}")
        return
    if not args.game:
        die("give a game name or folder, or --list")
    r = scan(args.game)
    print(json.dumps(r, indent=2) if args.json else format_report(r))


def register(sub):
    p = sub.add_parser("scan", help="find installed games; fingerprint engine, anti-cheat, loaders, saves, routes",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("game", nargs="?", help="name (fuzzy) or install folder")
    p.add_argument("--list", action="store_true", help="list installed games (Steam, Epic, Xbox)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=main)
