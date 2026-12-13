"""Known-game routes, store discovery, online warnings, and win helper tests."""
import hashlib
import io
from pathlib import Path

import pytest

from _helpers import _named_game, _pe, make
from um import scan


def test_kenshi_loaders_and_route(tmp_path):
    d = tmp_path / "Kenshi"
    make(d, {
        "kenshi_x64.exe": _pe(False, arch=0x8664, pad=40000),
        "forgotten construction set.exe": _pe(),
        "OgreMain_x64.dll": b"MZ",
        "RE_Kenshi.dll": b"MZ", "KenshiLib.dll": b"MZ",
        "KenshiModTool.exe": _pe(False, arch=0x8664, pad=100),
        "mods/readme.txt": "x",
    })
    r = scan.scan(str(d))
    assert r["engine"]["key"] == "native"
    assert "RE_Kenshi (Kenshi OGRE plugin)" in r["mod_loaders_installed"]
    assert "Kenshi Mod Manager" in r["mod_loaders_installed"]
    assert r["routes"][0]["why"] == "known game" and r["routes"][0]["playbook"] == "native.md"
    # a generic root masterlist.json is not a Kenshi Mod Manager install
    make(tmp_path / "Other", {"Game.exe": _pe(False), "masterlist.json": "[]"})
    assert "Kenshi Mod Manager" not in scan.scan(str(tmp_path / "Other"))["mod_loaders_installed"]


@pytest.mark.parametrize("name", ["Dwarf Fortress", "df_53_16"])
def test_dwarf_fortress_route_and_dfhack(tmp_path, name):
    # DF is native with no engine signature: the raws route must outrank the proxy-DLL one, also in a renamed folder
    r = _named_game(tmp_path, name, {"dwarfort": b"\x7fELF", "data/vanilla/vanilla_creatures_graphics/info.txt": "[ID:x]",
                                     "libdfhooks_dfhack.so": b"\x7fELF"})
    assert r["routes"][0]["route"] == scan.KNOWN["dwarf fortress"][0] and r["routes"][0]["why"] == "known game"
    assert "DFHack" in r["mod_loaders_installed"]


@pytest.mark.parametrize("name", ["Mindustry", "mdt"])
def test_mindustry_route(tmp_path, name):
    # the packaged game (Mindustry.exe + jre/desktop.jar) scans as Java; its own mod API comes first, not jar patching
    r = _named_game(tmp_path, name, {"Mindustry.exe": _pe(False), "Mindustry.json": "{}", "jre/desktop.jar": b"PK"})
    assert r["engine"]["key"] == "java"
    assert r["routes"][0]["route"] == scan.KNOWN["mindustry"][0] and "mod.hjson" in r["routes"][0]["route"]
    assert all(rt["route"] != scan.ENGINES["java"][2] for rt in r["routes"])


@pytest.mark.parametrize("name", ["The Binding of Isaac Rebirth", "isaac"])
def test_isaac_route(tmp_path, name):
    # the Steam folder has no colon, so the Lua route must come from isaac-ng.exe, ahead of the native proxy-DLL one
    r = _named_game(tmp_path, name, {"isaac-ng.exe": _pe(False), "resources/packed/graphics.a": b"x"})
    assert r["routes"][0]["route"] == scan.KNOWN["the binding of isaac: rebirth"][0]
    assert r["routes"][0]["playbook"] == "isaac.md" and r["routes"][0]["why"] == "known game"


def test_vdf():
    d = scan._vdf('"AppState" { "appid" "105600" "name" "Terraria" "installdir" "Terraria" }')
    assert d["AppState"]["installdir"] == "Terraria"


@pytest.mark.parametrize("library_name,install_name,game_name", [
    ("SteamLibrary", "ExampleGame", "Example Game"),
    ("SteamLibrary", "ExampleGame", "Example Game\u2122"),
    ("SteamLibrary", "Jeu\u00e9", "Example Game"),
    ("Biblioth\u00e8que", "ExampleGame", "Example Game"),
])
def test_steam_games_utf8(tmp_path, monkeypatch, library_name, install_name, game_name):
    root = tmp_path / "Steam"
    library = tmp_path / library_name
    apps = library / "steamapps"
    game_path = apps / "common" / install_name
    game_path.mkdir(parents=True)
    (root / "steamapps").mkdir(parents=True)
    (root / "steamapps/libraryfolders.vdf").write_text(
        '"libraryfolders" { "0" { "path" "' + library.as_posix() + '" } }', encoding="utf-8",
    )
    (apps / "appmanifest_123.acf").write_text(
        f'"AppState" {{ "appid" "123" "name" "{game_name}" "installdir" "{install_name}" }}',
        encoding="utf-8",
    )
    monkeypatch.setattr(scan, "steam_roots", lambda: [root])

    # Emulate a non-UTF-8 Windows default on every test platform, using real files.
    original_read_text = Path.read_text

    def read_text(path, encoding=None, errors=None, **kwargs):
        return original_read_text(path, encoding=encoding or "cp1252", errors=errors, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    assert scan.steam_games() == [{
        "store": "steam", "appid": "123", "name": game_name,
        "path": str(game_path), "workshop": None,
    }]


def test_steam_root_from_registry(tmp_path, monkeypatch):
    # Steam installed outside Program Files (e.g. C:\Steam): its libraryfolders.vdf, and every library in it, was never read
    root = tmp_path / "Steam"
    (root / "steamapps").mkdir(parents=True)
    monkeypatch.setattr(scan, "steam_registry_root", lambda: root)
    assert root.resolve() in scan.steam_roots()


def test_known_game_longest_key_wins(tmp_path):
    # "grand theft auto v" is a substring of "grand theft auto v enhanced";
    # the more specific entry must win, not whichever lands first in the dict
    d = tmp_path / "Grand Theft Auto V Enhanced"
    d.mkdir()
    for i in range(6):
        (d / f"f{i}.txt").write_text("x")
    r = scan.scan(str(d))
    assert r["routes"][0]["route"] == scan.KNOWN["grand theft auto v enhanced"][0]


def test_record_encodes_and_tags_bt709(tmp_path, monkeypatch):
    # RGB frames -> yuv420p used the BT.601 matrix untagged; browsers read HD video as BT.709 and shift colours
    from um import win
    seen = {}
    monkeypatch.setattr(win, "is_wsl", lambda: False)   # under WSL, Recorder calls wslpath through the patched Popen

    class FakePopen:
        def __init__(self, cmd, **kw):
            seen["cmd"] = cmd
    monkeypatch.setattr(win, "ffmpeg_win", lambda *a, **k: "ffmpeg")
    monkeypatch.setattr(win, "encoder", lambda: "libx264")
    monkeypatch.setattr(win.subprocess, "Popen", FakePopen)
    win.Recorder(exe="Game.exe", out=str(tmp_path / "take"), audio=False).start()
    cmd = seen["cmd"]
    assert "out_color_matrix=bt709" in cmd[cmd.index("-vf") + 1]
    assert cmd[cmd.index("-colorspace") + 1] == "bt709" and cmd[cmd.index("-color_range") + 1] == "tv"


def test_auto_hdr_detection(monkeypatch):
    # Auto HDR on an HDR display washes out captures of SDR games; um warns from the registry setting
    from um import win
    prefs = {"DirectXUserGlobalSettings": "AutoHDREnable=0;SwapEffectUpgradeEnable=1;",
             r"E:\Games\Foo\Foo.exe": "AppStatus=1;AutoHDREnable=2097;",
             r"E:\Games\Bar\Bar.exe": "AppStatus=1;AutoHDREnable=2096;"}
    monkeypatch.setattr(win, "_gpu_prefs", lambda: prefs)
    assert win.auto_hdr_on("Foo.exe") and win.auto_hdr_on("foo")
    assert not win.auto_hdr_on("Bar.exe") and not win.auto_hdr_on("Other.exe") and not win.auto_hdr_on()
    prefs["DirectXUserGlobalSettings"] = "AutoHDREnable=1;"
    assert win.auto_hdr_on("Other.exe") and not win.auto_hdr_on("Bar.exe")


def test_slay_the_spire_2_is_not_sts1(tmp_path):
    # StS2 is Godot + C#; the StS1 entry (ModTheSpire, Java) must not match it
    d = tmp_path / "Slay the Spire 2"
    d.mkdir()
    for i in range(6):
        (d / f"f{i}.txt").write_text("x")
    route = scan.scan(str(d))["routes"][0]["route"]
    assert route == scan.KNOWN["slay the spire 2"][0] and "ModTheSpire" not in route


def test_online_only_matches_whole_names():
    # a substring test told agents to stop on single-player games: Rusty Lake ("rust"), Battlefield 1942, MW2 (2009)
    for offline in ["Rusty Lake Paradise", "Rusted Warfare", "Battlefield 1942", "Call of Duty: Modern Warfare 2 (2009)",
                    "Deadlock: Planetary Conquest", "The Final Station", "Trusty Rusty"]:
        assert scan.online_only(offline) is None, offline
    for online in ["Rust", "Counter-Strike 2", "Call of Duty®", "Tom Clancy's Rainbow Six® Siege", "PUBG: BATTLEGROUNDS",
                   "Overwatch® 2", "Deadlock", "NARAKA: BLADEPOINT"]:
        assert scan.online_only(online), online


def test_scan_warns_only_for_online_games(tmp_path):
    for name, warned in [("Rust", True), ("Rusty Lake Paradise", False)]:
        d = tmp_path / name
        d.mkdir()
        for i in range(6):
            (d / f"f{i}.txt").write_text("x")
        assert any("online competitive" in w for w in scan.scan(str(d))["warnings"]) == warned, name


def test_ffmpeg_download_is_checksummed(tmp_path, monkeypatch):
    from um import win
    payload = b"PK fake ffmpeg zip"
    good = hashlib.sha256(payload).hexdigest()
    sums = f"{'0' * 64}  ffmpeg-other.zip\n{good}  ffmpeg-master-latest-win64-gpl.zip\n".encode()
    monkeypatch.delenv("UM_FFMPEG_SHA256", raising=False)
    monkeypatch.setattr(win.urllib.request, "urlopen", lambda url, timeout=None: io.BytesIO(sums))
    assert win.ffmpeg_sha256() == good
    monkeypatch.setattr(win.urllib.request, "urlretrieve", lambda url, dst: Path(dst).write_bytes(payload))
    z = tmp_path / "ffmpeg.zip"
    win.download_ffmpeg(z)
    assert z.read_bytes() == payload
    monkeypatch.setenv("UM_FFMPEG_SHA256", "ab" * 32)        # a pin wins over the published sum
    with pytest.raises(SystemExit):
        win.download_ffmpeg(z)
    assert not z.exists()                                      # a bad download is deleted, never extracted
