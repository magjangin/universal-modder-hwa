"""Engine detection tests for `um.scan`."""
import struct

import pytest

from _helpers import _named_game, _pe, engine_of, make
from um import scan


def test_unity_mono_and_version(tmp_path):
    key, det = engine_of(tmp_path, {
        "UnityPlayer.dll": b"MZ", "Game_Data/Managed/Assembly-CSharp.dll": b"MZ",
        "Game_Data/globalgamemanagers": b"\0" * 20 + b"2022.3.21f1\0" + b"\0" * 100,
        "Game_Data/app.info": "Studio\nCoolGame",
    })
    assert key == "unity-mono"
    assert det["version"] == "2022.3.21f1" and det["product"] == "CoolGame"


def test_unity_il2cpp(tmp_path):
    key, _ = engine_of(tmp_path, {"UnityPlayer.dll": b"MZ", "GameAssembly.dll": b"MZ",
                                  "Game_Data/il2cpp_data/Metadata/global-metadata.dat": b"\xaf\x1b\xb1\xfa"})
    assert key == "unity-il2cpp"


def test_unreal_version_from_exe(tmp_path):
    exe = b"MZ" + b"\0" * 5000 + "++UE5+Release-5.3".encode("utf-16-le") + b"\0" * 100
    key, det = engine_of(tmp_path, {"Proj/Binaries/Win64/Proj-Win64-Shipping.exe": exe, "Proj/Content/Paks/Proj-Windows.pak": b"x",
                                    "Proj/Content/Paks/Proj-Windows.utoc": b"x"})
    assert key == "unreal" and det["engine_version"] == "UE5+Release-5.3" and det["iostore"]


def test_godot_pck(tmp_path):
    key, det = engine_of(tmp_path, {"game.exe": b"MZ", "game.pck": b"GDPC" + struct.pack("<4I", 2, 4, 2, 1)})
    assert key == "godot" and det["version"].startswith("4.2.1")


def test_gamemaker_and_rpgmaker(tmp_path):
    assert engine_of(tmp_path / "a", {"data.win": b"FORM\0\0\0\0GEN8\0\0\0\0\0\x11"})[0] == "gamemaker"
    assert engine_of(tmp_path / "b", {"www/js/rpg_core.js": "//", "Game.exe": b"MZ"})[0] == "rpgmaker-mvmz"


def test_managed_pe(tmp_path):
    p = tmp_path / "Game.exe"
    p.write_bytes(_pe())
    assert scan.pe_info(p) == {"arch": "x86", "managed": True}


def test_short_data_directory_pe_is_not_managed(tmp_path):
    # NumberOfRvaAndSizes may be fewer than 16; the section table then follows, and its
    # bytes must not read as a CLR directory RVA - a native exe took the .NET route (#441).
    # Bytes where the 15th slot would sit are section-table data, deliberately nonzero.
    pe = bytearray(_pe(managed=False, arch=0x8664, dirs=6))
    opt = 0x80 + 24
    struct.pack_into("<I", pe, opt + 112 + 14 * 8, 0xDEADBEEF)  # section bytes, not a CLR RVA
    p = tmp_path / "Game.exe"
    p.write_bytes(bytes(pe))
    assert scan.pe_info(p) == {"arch": "x64", "managed": False}


@pytest.mark.parametrize("bin_dir", ["Win64_Shipping_Client", "Gaming.Desktop.x64_Shipping_Client"])
@pytest.mark.parametrize("name", ["Mount & Blade II Bannerlord", "RenamedGame"])
def test_bannerlord_route_and_live_version(tmp_path, bin_dir, name):
    # Identify the module layout even when the folder is renamed; don't send it to generic .NET/native loaders.
    r = _named_game(tmp_path, name, {
        f"bin/{bin_dir}/Bannerlord.exe": _pe(arch=0x8664),
        f"bin/{bin_dir}/TaleWorlds.MountAndBlade.dll": _pe(arch=0x8664),
        f"bin/{bin_dir}/Version.xml": '<Version><Singleplayer Value="v1.4.8"/></Version>',
        "Modules/Native/SubModule.xml": '<Module><Id value="Native"/></Module>',
    })
    assert r["engine"]["key"] == "bannerlord" and r["engine"]["version"] == "v1.4.8"
    assert r["engine"]["version_file"] == f"bin/{bin_dir.lower()}/version.xml"
    assert r["routes"][0]["route"] == scan.BANNERLORD_ROUTE
    assert r["playbook"].endswith("bannerlord.md") and "modules" in r["mod_folders"]
    assert all(rt["playbook"] == "bannerlord.md" for rt in r["routes"])


@pytest.mark.parametrize("version_xml", [
    None, "<Version>", "<Version><Singleplayer/></Version>",
    '<?xml version="1.0" encoding="not-real"?><Version><Singleplayer Value="v1.4.8"/></Version>',
    '<?xml version="1.0" encoding="UTF-32"?><Version><Singleplayer Value="v1.4.8"/></Version>',
])
def test_bannerlord_missing_or_invalid_version(tmp_path, version_xml):
    files = {
        "bin/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(arch=0x8664),
        "Modules/Native/SubModule.xml": "<Module/>",
    }
    if version_xml is not None:
        files["bin/Win64_Shipping_Client/Version.xml"] = version_xml
    key, det = engine_of(tmp_path, files)
    assert key == "bannerlord" and not det.get("version")


@pytest.mark.parametrize("bin_dir", ["Win64_Shipping_Client", "Gaming.Desktop.x64_Shipping_Client"])
def test_bannerlord_prefers_client_version_over_editor(tmp_path, bin_dir):
    key, det = engine_of(tmp_path, {
        f"bin/{bin_dir}/TaleWorlds.MountAndBlade.dll": _pe(),
        f"bin/{bin_dir}/Version.xml": '<Version><Singleplayer Value="v1.5.4"/></Version>',
        "bin/Win64_Shipping_wEditor/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/Win64_Shipping_wEditor/Version.xml": '<Version><Singleplayer Value="v1.4.8"/></Version>',
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    assert key == "bannerlord" and det["version"] == "v1.5.4"


@pytest.mark.parametrize("bin_dir", ["Win64_Shipping_Client", "Gaming.Desktop.x64_Shipping_Client"])
def test_bannerlord_ignores_backup_binaries(tmp_path, bin_dir):
    key, det = engine_of(tmp_path, {
        f"bin/{bin_dir}/TaleWorlds.MountAndBlade.dll": _pe(),
        f"bin/{bin_dir}/Version.xml": '<Version><Singleplayer Value="v1.4.8"/></Version>',
        "bin/backup/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/backup/Win64_Shipping_Client/Version.xml": '<Version><Singleplayer Value="v1.0.0"/></Version>',
        "bin/backup/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/backup/Version.xml": '<Version><Singleplayer Value="v1.0.0"/></Version>',
        "bin/backup_Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/backup_Win64_Shipping_Client/Version.xml": '<Version><Singleplayer Value="v1.0.0"/></Version>',
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    assert key == "bannerlord" and det["version"] == "v1.4.8"
    assert det["version_file"] == f"bin/{bin_dir.lower()}/version.xml"


def test_copied_taleworlds_dll_is_not_a_bannerlord_install(tmp_path):
    key, _ = engine_of(tmp_path, {
        "Game.exe": _pe(),
        "bin/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
    })
    assert key == "dotnet"


@pytest.mark.parametrize("bin_dir", ["backup", "backup_Win64_Shipping_Client", "Debug", "random"])
def test_bannerlord_copies_do_not_override_another_engine(tmp_path, bin_dir):
    key, _ = engine_of(tmp_path, {
        "UnityPlayer.dll": _pe(False),
        "Game_Data/Managed/Assembly-CSharp.dll": _pe(),
        f"bin/{bin_dir}/TaleWorlds.MountAndBlade.dll": _pe(),
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    assert key == "unity-mono"


def test_bannerlord_utf16_version(tmp_path):
    key, det = engine_of(tmp_path, {
        "bin/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/Win64_Shipping_Client/Version.xml":
            '<?xml version="1.0" encoding="UTF-16"?><Version><Singleplayer Value="v1.4.8"/></Version>'.encode("utf-16"),
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    assert key == "bannerlord" and det["version"] == "v1.4.8"


def test_bannerlord_version_on_the_root_element(tmp_path):
    # the other Version.xml shape builds have shipped: the Value sits on the root element
    key, det = engine_of(tmp_path, {
        "bin/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
        "bin/Win64_Shipping_Client/Version.xml": '<Version Value="v1.2.12"/>',
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    assert key == "bannerlord" and det["version"] == "v1.2.12"


@pytest.mark.parametrize("name", ["Mount & Blade II: Bannerlord", "Mount & Blade II Bannerlord", "RenamedGame"])
def test_bannerlord_save_folder_with_its_actual_name(tmp_path, monkeypatch, name):
    # Steam uses '&', while the real Documents folder uses 'and'; a renamed install needs the same hint.
    docs = tmp_path / "Documents"
    saves = docs / "Mount and Blade II Bannerlord" / "Game Saves"
    saves.mkdir(parents=True)
    monkeypatch.setattr(scan, "win_folders", lambda: {"documents": str(docs)})
    root = tmp_path / "install"
    # A store title can contain ':' on Windows; keep it in metadata rather than the folder name.
    monkeypatch.setattr(scan, "resolve_game", lambda query: dict(name=name, path=str(root)))
    make(root, {
        "bin/Win64_Shipping_Client/TaleWorlds.MountAndBlade.dll": _pe(),
        "Modules/Native/SubModule.xml": "<Module/>",
    })
    r = scan.scan(str(root))
    assert str(saves.parent) in r["saves"]


def test_other_engines_do_not_report_a_generic_modules_folder_as_mods(tmp_path, monkeypatch):
    monkeypatch.setattr(scan, "all_games", lambda: [])
    r = _named_game(tmp_path, "OtherGame", {
        "UnityPlayer.dll": _pe(False),
        "Game_Data/Managed/Assembly-CSharp.dll": _pe(),
        "Modules/Tool/helper.dll": _pe(),
    })
    assert "modules" not in r["mod_folders"]


def test_zengin_detected(tmp_path):
    key, _ = engine_of(tmp_path, {"system/Gothic2.exe": _pe(False), "Data/Textures.vdf": b"x"})
    assert key == "zengin"
    # volume layout alone (vdfs loader + Data/*.vdf) is enough
    key, _ = engine_of(tmp_path / "b", {"system/vdfs32g.dll": _pe(False), "Data/Worlds.vdf": b"x"})
    assert key == "zengin"


@pytest.mark.parametrize("files", [
    {"DDDA.exe": _pe(False), "nativePC/rom/game_main.arc": b"ARC\x00"},              # Dragon's Dogma: Dark Arisen
    {"RE5DX9.exe": _pe(False), "nativePC_MT/Image/Archive/s506.arc": b"ARC\x00"},    # Resident Evil 5
    {"DevilMayCry4SpecialEdition.exe": _pe(False), "nativeDX10/rom/player/costume.arc": b"ARC\x00"},
    {"DeadRising.exe": _pe(False, arch=0x8664), "nativeWin64/rom/ui.arc": b"ARC\x00"},
])
def test_mt_framework_detected(tmp_path, files):
    # the native* folder is named per port; the .arc archives under it are the signature
    key, _ = engine_of(tmp_path, files)
    assert key == "mt-framework"


def test_re_engine_natives_is_not_mt_framework(tmp_path):
    make(tmp_path, {"re2.exe": _pe(False, arch=0x8664), "re_chunk_000.pak": b"KPKA",
                    "natives/STM/streaming/x.tex.10": b"x"})
    hits, _ = scan.detect(scan.Index(tmp_path))
    assert hits[0][0] == "re-engine" and all(k != "mt-framework" for k, *_ in hits)


@pytest.mark.parametrize("files", [
    # Unleashed Recompiled: the installer copies the raw Xbox 360 files into game/ (split .ar + .arl lists)
    {"UnleashedRecomp.exe": _pe(False, arch=0x8664), "game/#ActD_Africa.ar.00": b"x", "game/#ActD_Africa.arl": b"x",
     "update/default.xexp": b"x", "patched/default.xex": b"x"},
    # Sonic Generations (Steam): the .ar archives live inside CRI .cpk packfiles, so only the exe tells
    {"SonicGenerations.exe": _pe(False), "disk/bb.cpk": b"CPK "},
    # Sonic Forces (HE2): the exe sits deep under build/
    {"build/main/projects/exec/Sonic Forces.exe": _pe(False, arch=0x8664)},
])
def test_hedgehog_detected(tmp_path, files):
    key, _ = engine_of(tmp_path, files)
    assert key == "hedgehog"


def test_lone_ar_archive_is_not_hedgehog(tmp_path):
    make(tmp_path, {"Game.exe": _pe(False), "lib/libgame.ar": b"!<arch>\n"})
    hits, _ = scan.detect(scan.Index(tmp_path))
    assert all(k != "hedgehog" for k, *_ in hits)


def test_blackrock_detected(tmp_path):
    # Split/Second layout: .shaderinst + .model assets, .ark level packs
    key, _ = engine_of(tmp_path, {"SplitSecond.exe": _pe(False),
                                  "data/docks.ark": b"x",
                                  "data/ve/car.model": b"x",
                                  "data/ve/car.shaderinst": b"x"})
    assert key == "blackrock"


def test_nested_exe_fingerprinted(tmp_path):
    # Gothic-style layout: the game exe lives one level down in system/
    make(tmp_path, {"system/Gothic2.exe": _pe(managed=False), "Data/worlds.vdf": b"x"})
    _, facts = scan.detect(scan.Index(tmp_path))
    assert facts["executables"]["system/gothic2.exe"] == {"arch": "x86", "managed": False}


def test_redist_exes_skipped(tmp_path):
    # installer/runtime folders (Steam _CommonRedist, GOG __redist/__support, EA __installer) and
    # uninstallers at any depth are not the game
    make(tmp_path, {"Game.exe": _pe(False), "_CommonRedist/vcredist/vc_redist.exe": _pe(False),
                    "__redist/dotnet/setup.exe": _pe(), "__support/app/helper.exe": _pe(),
                    "__installer/Touchup.exe": _pe(), "system/unins000.exe": _pe(),
                    "system/Gothic2.exe": _pe(False)})
    _, facts = scan.detect(scan.Index(tmp_path))
    assert list(facts["executables"]) == ["game.exe", "system/gothic2.exe"]
    assert scan._in_skip_dir("__redist/x.jar") and scan._in_skip_dir("a/_commonredist/b/x.exe")
    assert not scan._in_skip_dir("supporters/x.exe") and not scan._in_skip_dir("__redist.exe")


def test_zengin_route_only_for_classic_gothic(tmp_path):
    # classic Gothic 1/2 get the ZenGin playbook from detection, with the exe-build check in the route
    r = _named_game(tmp_path, "Gothic II", {"system/Gothic2.exe": _pe(False), "Data/Worlds.vdf": b"x"})
    assert r["engine"]["key"] == "zengin" and r["playbook"].endswith("zengin.md")
    assert "exe build" in r["routes"][0]["route"]
    # Gothic 1 Remake (UE5) and Gothic III (Genome) contain "gothic 1"/"gothic ii" but aren't ZenGin
    for name, files in (("Gothic 1 Remake", {"Gothic1Remake/Content/Paks/a.pak": b"x"}),
                        ("Gothic III", {"Gothic3.exe": _pe(False), "Data/a.pak": b"x"})):
        r = _named_game(tmp_path, name, files)
        assert all(rt["playbook"] != "zengin.md" for rt in r["routes"]), name
        assert not r["playbook"].endswith("zengin.md"), name


def test_deep_tooling_jars_not_java_engine(tmp_path):
    # a Ghidra/SDK tree inside the game folder must not mislabel a native game as Java
    make(tmp_path, {"Game.exe": _pe(False),
                    "Dev Folder/tools/thirdparty/ghidra/support/launchsupport.jar": b"x",
                    "Dev Folder/tools/thirdparty/ghidra/gradle/gradle-wrapper.jar": b"x"})
    hits, _ = scan.detect(scan.Index(tmp_path))
    assert all(k != "java" for k, *_ in hits)
    # but a jar where the game ships it (root / one level down) still detects
    key, _ = engine_of(tmp_path / "b", {"game.jar": b"x", "jre/bin/java.exe": _pe(False)})
    assert key == "java"


def test_tool_exe_does_not_set_dotnet_engine(tmp_path):
    # Kenshi shape: the only managed binary is a tool (Forgotten Construction
    # Set); the big game binary is native, so the engine must not be dotnet.
    # The mod manager bundle is deliberately bigger than the game exe: size
    # alone must not elect it as the game binary.
    make(tmp_path, {
        "kenshi_x64.exe": _pe(False, arch=0x8664, pad=40000),
        "forgotten construction set.exe": _pe(),
        "KenshiModTool.exe": _pe(False, arch=0x8664, pad=90000),
        "OgreMain_x64.dll": b"MZ",
        "Plugins_x64.cfg": "Plugin=RE_Kenshi",
    })
    hits, facts = scan.detect(scan.Index(tmp_path))
    assert hits[0][0] == "native"
    assert hits[0][2][0] == "kenshi_x64.exe"
    assert facts["executables"]["kenshi_x64.exe"] == {"arch": "x64", "managed": False}


def test_managed_game_exe_still_dotnet(tmp_path):
    # guard: a game whose own binary is managed keeps the dotnet engine even
    # when a tool-like launcher ships next to it
    assert engine_of(tmp_path, {
        "Game.exe": _pe(),
        "GameLauncher.exe": _pe(),
    })[0] == "dotnet"


def test_dotnet_apphost_game_exe_still_dotnet(tmp_path):
    # .NET 5+ shape: Game.exe is a native apphost next to Game.dll + Game.runtimeconfig.json,
    # so a small managed launcher must not demote the game to native
    key, _ = engine_of(tmp_path, {
        "Game.exe": _pe(False, arch=0x8664, pad=40000),
        "Game.dll": _pe(arch=0x8664),
        "Game.runtimeconfig.json": "{}",
        "Launcher.exe": _pe(),
    })
    assert key == "dotnet"


def test_tool_like_native_exe_never_game_binary(tmp_path):
    # when every native exe is tool-like there is no game binary to prefer: stay dotnet
    # rather than electing setup.exe
    make(tmp_path, {"Editor.exe": _pe(), "setup.exe": _pe(False, pad=40000)})
    hits, _ = scan.detect(scan.Index(tmp_path))
    assert hits[0][0] == "dotnet"
    assert all("setup.exe" not in ev for _, _, ev, _ in hits)
