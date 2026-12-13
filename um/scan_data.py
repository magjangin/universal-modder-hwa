"""Knowledge tables and game/engine metadata for `um.scan`."""
from __future__ import annotations

import re

ANTI_CHEAT = [
    ("EasyAntiCheat", ("easyanticheat/*", "*easyanticheat*", "start_protected_game.exe", "eac_launcher.exe")),
    ("BattlEye", ("battleye/*", "*beservice*", "*_be.exe")),
    ("EA Javelin anticheat", ("eaanticheat*", "*/eaanticheat*")),
    ("nProtect GameGuard", ("gameguard/*", "*gamemon*.des")),
    ("XIGNCODE3", ("xigncode/*", "*x3.xem")),
    ("Tencent ACE", ("*ace-base*", "*sgguard*", "*/ace/*.sys")),
    ("mhyprot", ("*mhypbase.dll", "*mhyprot*")),
    ("PunkBuster", ("pb/pbsvc*", "pb/pbcl*")),
    ("Ricochet", ("*randgrid.sys",)),
]

LOADERS = [
    ("BepInEx", ("bepinex/core/*", "doorstop_config.ini", ".doorstop_version")),
    ("MelonLoader", ("melonloader/*",)),
    ("UE4SS", ("*ue4ss.dll", "*ue4ss-settings.ini", "*/ue4ss/*")),
    ("tModLoader", ("tmodloader.dll",)),
    ("SMAPI", ("stardewmodapi*", "smapi-internal/*")),
    ("Everest (Celeste)", ("celeste.mod.mm.dll", "everest*")),
    ("ModEngine2", ("*modengine2_launcher.exe", "*config_eldenring.toml")),
    ("REFramework", ("reframework/*",)),
    ("Script Extender (Bethesda)", ("skse64_loader.exe", "skse_loader.exe", "f4se_loader.exe", "nvse_loader.exe", "sfse_loader.exe", "obse64_loader.exe", "obse_loader.exe")),
    ("ScriptHookV", ("scripthookv.dll", "scripthookrdr2.dll")),
    ("ASI loader", ("*.asi",)),
    ("Cyber Engine Tweaks", ("bin/x64/plugins/cyber_engine_tweaks/*",)),
    ("RED4ext", ("red4ext/*",)),
    ("REDmod", ("tools/redmod/*",)),
    ("ReShade", ("*reshade.ini", "*reshade*.log")),
    ("Fabric/Forge profile", ("*fabric-loader*", "*neoforge*", "*forge-*.jar")),
    ("Steamodded (Balatro)", ("*steamodded*",)),
    ("Hollow Knight Modding API", ("*modding api*", "*/managed/mods/*")),
    ("RE_Kenshi (Kenshi OGRE plugin)", ("re_kenshi.dll", "kenshilib.dll")),
    ("Kenshi Mod Manager", ("kenshimodtool.exe",)),
    ("DFHack", ("dfhooks*.dll", "libdfhooks*.so")),
]

# folders whose exes/jars belong to installers and runtimes, not the game (matched with leading "_" stripped,
# so GOG's __redist/__support, EA's __installer and Steam's _CommonRedist count)
SKIP_DIRS = {"redist", "commonredist", "vcredist", "directx", "installer", "installers", "support"}


def _in_skip_dir(rel: str) -> bool:
    return any(part.lstrip("_") in SKIP_DIRS for part in rel.split("/")[:-1])


MOD_DIRS = ["mods", "mod", "addons", "plugins", "custom", "workshop", "usermods", "~mods", "content/paks/~mods", "data/scripts", "bepinex/plugins"]

# known games: better routes than the engine default
BANNERLORD_ROUTE = ("official module system: Modules/<id>/SubModule.xml + ModuleData XML/XSLT and C# MBSubModuleBase; "
                    "optional Bannerlord.Harmony for managed patches; inspect the installed TaleWorlds DLLs")
BANNERLORD_BIN_DIRS = ("win64_shipping_client", "gaming.desktop.x64_shipping_client", "win64_shipping_weditor")
KNOWN = {
    "mount & blade ii: bannerlord": (BANNERLORD_ROUTE, "bannerlord.md"),
    "mount & blade ii bannerlord": (BANNERLORD_ROUTE, "bannerlord.md"),
    "terraria": ("tModLoader (free Steam app 1281930): C# ModItem/ModNPC/ModProjectile/ModSystem, hot reload from ModSources", "dotnet-xna.md"),
    "stardew valley": ("SMAPI + Content Patcher (JSON content packs) or C# SMAPI mods with Harmony", "dotnet-xna.md"),
    "celeste": ("Everest + Olympus; C# code mods with MonoMod hooks, maps with Lönn/Ahorn", "dotnet-xna.md"),
    "rimworld": ("XML Defs + C# with Harmony; drop mods in Mods/ (or Workshop)", "unity.md"),
    "age of empires ii: definitive edition": ("data mods (.dat via genieutils-py), UI/graphics mods, scenarios (AoE2ScenarioParser), SLD sprites", "genie-aoe2.md"),
    "the elder scrolls v: skyrim special edition": ("ESP/ESL plugins (xEdit, Creation Kit), Papyrus, SKSE + CommonLibSSE-NG native plugins, MO2", "bethesda.md"),
    "fallout 4": ("ESP plugins (FO4Edit, Creation Kit), Papyrus, F4SE plugins, MO2", "bethesda.md"),
    "starfield": ("Creation Kit plugins, SFSE", "bethesda.md"),
    "elden ring": ("ModEngine2 (offline, EAC disabled) + Smithbox/DSMapStudio param/map edits; never online", "big-frameworks.md"),
    "grand theft auto v": ("Story mode only: ScriptHookV + ASI loader, OpenIV/CodeWalker; BattlEye guards GTA Online - never mod online", "big-frameworks.md"),
    "grand theft auto v enhanced": ("Story mode only: ScriptHookV (enhanced build) + ASI loader; BattlEye guards GTA Online - never mod online", "big-frameworks.md"),
    "cyberpunk 2077": ("REDmod / Cyber Engine Tweaks (Lua) / RED4ext / ArchiveXL, WolvenKit for assets", "big-frameworks.md"),
    "baldur's gate 3": ("Script Extender (Lua) + LSLib/Multitool for .pak, official mod.io toolkit", "big-frameworks.md"),
    "valheim": ("BepInEx 5 + Jotunn, HarmonyX patches", "unity.md"),
    "lethal company": ("BepInEx 5 + HarmonyX (Thunderstore)", "unity.md"),
    "risk of rain 2": ("BepInEx 5 + R2API (Thunderstore)", "unity.md"),
    "hollow knight": ("Hollow Knight Modding API (Lumafly installer), C# mods", "unity.md"),
    "slay the spire": ("ModTheSpire + BaseMod (Java, SpirePatch)", "misc-engines.md"),
    "slay the spire 2": ("the game's own mod loader: C# .dll + Godot .pck + .json manifest in mods/; BaseLib (NuGet Alchyr.Sts2.BaseLib) for cards, relics and characters", "godot.md"),
    "balatro": ("Steamodded + lovely (Lua injection into the LÖVE game)", "misc-engines.md"),
    "kenshi": ("FCS .mod data mods + asset overrides in mods/<name>/ mirroring data/ (load order in the launcher or KMM); code via RE_Kenshi + KenshiLib C++ plugins (VS2010 v100 x64, GPLv3, listed in the mod's RE_Kenshi.json) - the game exe is native, no CLR", "native.md"),
    "factorio": ("official Lua modding API (mods/ folder, data.lua + control.lua)", "misc-engines.md"),
    "mindustry": ("the built-in mod loader, no patching: mod.hjson/mod.json + content/<type>/*.hjson|json (blocks, units, items...), "
                  "sprites/ (sprites-override/ replaces vanilla), scripts/main.js; Java mods are jars from Anuken/MindustryJavaModTemplate. "
                  "Mods go in %APPDATA%/Mindustry/mods, ~/.local/share/Mindustry/mods, or <install>/saves/mods on Steam", "misc-engines.md"),
    "dwarf fortress": ("raws, no exe patching (v50+): mods/<name>/ with info.txt (ID, NUMERIC_VERSION) + objects/ and graphics/ raws, in the "
                       "user folder (Bay 12 Games/Dwarf Fortress under %APPDATA% or ~/.local/share; the install in portable mode) or the "
                       "Workshop. Mods are picked and ordered at world creation and copied to data/installed_mods (bump NUMERIC_VERSION after "
                       "edits); graphics replacements declare [REQUIRES_ID_AFTER_ME:vanilla_creatures_graphics]. DFHack (Lua) for scripting",
                       "misc-engines.md"),
    "counter-strike 2": ("Workshop maps / Source 2 tools; local -insecure only. VAC: never inject on official servers", "source.md"),
    "portal 2": ("VScript (Squirrel) + Puzzle Maker/Hammer, Workshop", "source.md"),
    "half-life 2": ("Source SDK 2013 mods (C++), maps with Hammer", "source.md"),
    "doom": ("WAD/PK3 mods with a source port (GZDoom/UZDoom)", "misc-engines.md"),
    "the binding of isaac: rebirth": ("Lua mod in <install>/mods/<name>/ (main.lua, content/*.xml, resources/ overrides), IsaacDocs API; "
                                      "EnableMods=1 + EnableDebugConsole=1 in options.ini; vanilla assets via tools/ResourceExtractor",
                                      "isaac.md"),
    "minecraft": ("Fabric (Mixin) or NeoForge", "minecraft.md"),
}

# known games recognised by their files when the folder name doesn't say (renamed, portable or non-store installs)
KNOWN_FILES = [
    ("dwarf fortress", ("data/vanilla/*/info.txt", "dwarf fortress.exe", "dwarfort")),
    ("mindustry", ("mindustry.exe", "mindustry.json", "mindustry.jar", "mindustry.app/contents/resources/desktop.jar")),
    ("the binding of isaac: rebirth", ("isaac-ng.exe",)),
]

# save/profile folders that don't follow the game's name ({profile}, {documents}, {appdata}, {localappdata})
KNOWN_SAVES = {
    "age of empires ii: definitive edition": ["{profile}/Games/Age of Empires 2 DE"],
    "terraria": ["{documents}/My Games/Terraria"],
    "tmodloader": ["{documents}/My Games/Terraria/tModLoader"],
    "stardew valley": ["{appdata}/StardewValley"],
    "the elder scrolls v: skyrim special edition": ["{documents}/My Games/Skyrim Special Edition"],
    "elden ring": ["{appdata}/EldenRing"],
    "grand theft auto v": ["{documents}/Rockstar Games/GTA V"],
    "grand theft auto v legacy": ["{documents}/Rockstar Games/GTA V"],
    "cyberpunk 2077": ["{profile}/Saved Games/CD Projekt Red/Cyberpunk 2077"],
    "counter-strike 2": [],
}

# Live-service games, matched against the whole name (see online_only): a substring test flagged Rusty Lake ("rust"),
# Battlefield 1942 and the 2009 Modern Warfare 2. Older entries in a series with an online-only sibling are left to the
# anti-cheat scan, which still warns when a protected client is installed.
ONLINE_ONLY = ["valorant", "league of legends", "fortnite", "apex legends", "pubg", "pubg battlegrounds", "rainbow six siege",
               "rainbow six siege x", "tom clancy s rainbow six siege", "tom clancy s rainbow six siege x", "call of duty",
               "call of duty hq", "call of duty warzone", "destiny 2", "genshin impact", "escape from tarkov", "battlefield 2042",
               "battlefield 6", "overwatch", "overwatch 2", "counter strike 2", "dota 2", "marvel rivals", "the finals", "rust",
               "dead by daylight", "naraka bladepoint", "warframe", "deadlock"]


def _plain(name: str) -> str:
    """'Tom Clancy's Rainbow Six® Siege' -> 'tom clancy s rainbow six siege'."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", name.lower().replace("®", "").replace("™", "")).split())


def online_only(name: str) -> str | None:
    """The ONLINE_ONLY entry this game's name is, if any. Whole names only, never substrings."""
    n = _plain(name)
    return n if n in ONLINE_ONLY else None


ENGINES = {
    # key: (label, playbook, route)
    "bannerlord": ("Bannerlord (TaleWorlds native engine + managed modules)", "bannerlord.md", BANNERLORD_ROUTE),
    "unity-mono": ("Unity (Mono)", "unity.md", "BepInEx 5 (or MelonLoader) plugin in C# with HarmonyX patches; read Managed/Assembly-CSharp.dll with ILSpy; assets via AssetRipper/UABEA"),
    "unity-il2cpp": ("Unity (IL2CPP)", "unity.md", "BepInEx 6 (IL2CPP) or MelonLoader; recover types with Cpp2IL / Il2CppDumper, patch through Il2CppInterop"),
    "unreal": ("Unreal Engine", "unreal.md", "UE4SS (Lua/C++ hooks, live property viewer) and/or pak mods in Content/Paks/~mods (FModel to browse, retoc/repak to pack)"),
    "godot": ("Godot", "godot.md", "recover the project with GDRE Tools; patch scripts/scenes via a PCK overlay or Godot Mod Loader"),
    "gamemaker": ("GameMaker", "misc-engines.md", "UndertaleModTool: decompile/edit GML, sprites and rooms in data.win"),
    "rpgmaker-mvmz": ("RPG Maker MV/MZ (NW.js)", "misc-engines.md", "JS plugins in js/plugins + js/plugins.js; data/*.json for database edits"),
    "rpgmaker-rgss": ("RPG Maker XP/VX/VX Ace (RGSS Ruby)", "misc-engines.md", "extract the RGSS archive, edit Ruby in Scripts.rvdata2"),
    "renpy": ("Ren'Py", "misc-engines.md", "unrpa/unrpyc to read; add .rpy files in game/"),
    "xna-fna": ("XNA/FNA/MonoGame (.NET)", "dotnet-xna.md", "the game's loader if any (tModLoader, SMAPI, Everest), else Harmony/MonoMod patches; read the exe with ILSpy"),
    "dotnet": (".NET application", "dotnet-xna.md", "Harmony/MonoMod patches via a loader (BepInEx supports .NET games too); read with ILSpy"),
    "source": ("Source (1)", "source.md", "custom/ + addons, VScript where supported, Source SDK mods; SourceMod only on servers you run"),
    "source2": ("Source 2", "source.md", "Workshop tools / addons, VScript/Panorama; decompile assets with Source 2 Viewer (VRF)"),
    "creation": ("Bethesda Creation/Gamebryo", "bethesda.md", "ESP/ESL plugins (xEdit, Creation Kit), Papyrus scripts, script-extender plugins, MO2 profiles"),
    "genie": ("Genie (Age of Empires DE)", "genie-aoe2.md", "data mods (genieutils-py), graphics/UI mods, scenarios; SLD sprites"),
    "clausewitz": ("Paradox Clausewitz/Jomini", "misc-engines.md", "script mods (plain text) in Documents/Paradox Interactive/<game>/mod"),
    "re-engine": ("Capcom RE Engine", "big-frameworks.md", "REFramework (Lua scripts, in-game UI) + Fluffy Mod Manager for pak/natives replacements"),
    "mt-framework": ("Capcom MT Framework", "big-frameworks.md", ".arc archives under native*/ (nativePC, nativeDX10, ...): ARCtool to unpack/repack, Fluffy Mod Manager to install; DeadRisingEx for Dead Rising; native code via DLL hooks"),
    "fromsoft": ("FromSoftware (Dantelion)", "big-frameworks.md", "ModEngine2 + Smithbox/DSMapStudio, param edits; offline only"),
    "rage": ("Rockstar RAGE", "big-frameworks.md", "story mode: ScriptHookV + ASI loader, OpenIV/CodeWalker for assets; never online"),
    "hedgehog": ("Hedgehog Engine (Sonic Team)", "big-frameworks.md", "Hedge Mod Manager + its HE1/HE2 mod loaders (Generations, Lost World, Forces, Frontiers, Shadow Generations) or Unleashed Recompiled's built-in loader: mod.ini folders of loose file replacements"),
    "blackrock": ("Black Rock Studio engine (Split/Second)", "big-frameworks.md", "no community tools: .ark packs, .model/.textures assets and plaintext .params config to reverse yourself; native code via DLL hooks"),
    "redengine": ("CD Projekt REDengine", "big-frameworks.md", "REDmod, Cyber Engine Tweaks, RED4ext, WolvenKit (Cyberpunk); REDkit (Witcher 3)"),
    "idtech": ("id Tech / Doom family", "misc-engines.md", "WAD/PK3/PK4 mods, source ports"),
    "cryengine": ("CryEngine", "native.md", "pak (zip) overrides, Lua/XML where exposed; native hooks otherwise"),
    "frostbite": ("Frostbite", "native.md", "Frosty Tool Suite for supported titles, offline only; most titles have kernel anti-cheat"),
    "electron": ("Electron / NW.js / HTML5", "misc-engines.md", "extract resources/app.asar (or package.nw), patch JS, open devtools"),
    "love2d": ("LÖVE (Lua)", "misc-engines.md", "the .love/exe is a zip of Lua; patch or inject with lovely"),
    "zengin": ("ZenGin (Gothic 1/2)", "zengin.md", "Daedalus script mods first (MDK scripts -> .DAT in a .mod volume; Ikarus/LeGo, Ninja); Union plugin SDK (x86 C++ DLL in system/autorun, gothic-api headers) for engine code; GD3D11 renderer; assets in Data/*.vdf via ZenKit. Union/GD3D11 need G1 1.08k_mod or G2 NotR 2.6.0.0-rev2: check the exe build first (on Steam use the Workshop beta, don't swap the exe), see zengin.md"),
    "java": ("Java", "misc-engines.md", "decompile jars (Vineflower/CFR), patch with a mod loader or bytecode (Mixin/ASM)"),
    "defold": ("Defold", "misc-engines.md", "unpack game.arcd; Lua scripts"),
    "cocos": ("Cocos2d-x", "native.md", "Lua/JS scripts if bundled; else native hooks"),
    "haxe": ("Haxe/OpenFL/HaxeFlixel", "misc-engines.md", "assets/ overrides; hscript mod loaders where present (Polymod)"),
    "native": ("Unknown native engine", "native.md", "proxy-DLL loader + function hooks (MinHook/SafetyHook), memory reading; Ghidra/IDA + x64dbg + Cheat Engine"),
}

# exe basenames that mark a binary as an editor/tool, never the game itself
# (matched against the lower-cased stem, e.g. "forgotten construction set")
TOOL_EXE_RE = re.compile(r"construction.?set|\bfcs\b|mod.?tool|mod.?manager|\bkmm\b|launcher|editor|setup|installer")
