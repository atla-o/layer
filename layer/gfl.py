#!/usr/bin/env python3
"""Media Files: one console-style front end for games, films and audio on this machine."""
import json, os, sys, time, uuid, struct, re, shutil, glob
from pathlib import Path

from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl, QProcess, QTimer, Qt
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import QApplication, QFileDialog
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtNetwork import QLocalServer, QLocalSocket

HERE = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME / ".config" / "atla" / "games.json"
COVERS = HERE / "covers"
G = "/home/devon/.local/share/atla-games"
FP = ["/usr/bin/flatpak", "run", "--branch=stable", "--arch=aarch64"]
CORES = str(HOME / ".var/app/org.libretro.RetroArch/config/retroarch/cores")
SOCK = f"game-file-launchers-{os.getuid()}"
APP_NAME = "Layer"
APPS_DIR = HOME / ".local" / "share" / "applications"
MEDIA_DRAWER = HOME / ".local" / "share" / "atla-launchers" / "media"
# 2026-12-06: individual game/film pins moved out of the top-bar drawer into here; Media Files is their launcher
PIN_STORE = HOME / ".local" / "share" / "game-file-launchers" / "pins"
VLC = "/usr/bin/vlc"
GIO = "/usr/bin/gio"

MEDIA_FILE_ROOTS = [
    HOME / "linux" / "media",
    Path("/home/devon/Local Files/Media"),
    HOME / "linux" / "media" / "films",
    Path("/home/devon/Local Files/Media/films"),
    HOME / "Media Library" / "Films and Video" / "Movies",
    Path("/home/devon/Local Files/Media Library/Films and Video/Movies"),
]
AUDIO_ROOTS = [
    HOME / "Media Library" / "Music",
    Path("/home/devon/Local Files/Media Library/Music"),
    HOME / "linux" / "media" / "Music",
    Path("/home/devon/Local Files/Media/Music"),
    HOME / "Music",
    Path("/home/devon/Music"),
]
VIDEO_EXTS = {"mp4", "mkv", "avi", "mov", "webm", "ogv", "mpeg", "mpg", "m4v", "wmv", "ts", "m2ts", "vob"}
AUDIO_EXTS = {"mp3", "flac", "wav", "aac", "ogg", "oga", "m4a", "opus", "wma", "aiff", "aif", "alac", "ape", "wv"}
GAME_DIR_NAMES = {
    "3d", "Apotris", "Assassins Creed", "Battlespire", "Fallout", "Fallout 2", "Fallout 3", "Fallout 4",
    "Fallout New Vegas", "Fallout Tactics", "Freedoom", "Mafia Definitive Edition",
    "Mafia II Definitive Edition", "Mafia III Definitive Edition", "Morrowind", "Oblivion",
    "Redguard", "ROMs", "ScummVM", "Skyrim Special Edition", "Terraria-Linux",
}
SKIP_DRAWER_DESKTOPS = {
    "game-file-launchers.desktop",
    "atla-quit-game.desktop",
    "steam.desktop",
    "heroic.desktop",
}


def fp(app, *args, command=None):
    base = FP + ([f"--command={command}"] if command else []) + [app]
    return base + list(args)


# ── emulators: id, name, icon, accent colour, command that opens the emulator by itself ──
EMULATORS = [
    dict(id="pc", name="PC Games (Proton)", icon="xboxone", color="#3a5a3a", open=["/usr/local/bin/atla-pc-open"]),
    dict(id="retroarch", name="RetroArch", icon="retroarch", color="#2b3a4a", open=fp("org.libretro.RetroArch")),
    dict(id="mgba", name="mGBA", icon="gba", color="#3b3f6b", open=fp("io.mgba.mGBA", command="mgba-qt")),
    dict(id="melonds", name="melonDS", icon="nds", color="#3d4a63", open=fp("net.kuribo64.melonDS")),
    dict(id="rmg", name="RMG (Nintendo 64)", icon="n64", color="#4b3d5e", open=fp("com.github.Rosalie241.RMG", command="RMG")),
    dict(id="dolphin", name="Dolphin", icon="gamecube", color="#2f4a6b", open=fp("org.DolphinEmu.dolphin-emu", command="/app/bin/dolphin-emu-wrapper")),
    dict(id="azahar", name="Azahar (3DS)", icon="3ds", color="#5a3b3b", open=fp("org.azahar_emu.Azahar", command="azahar-launcher")),
    dict(id="duckstation", name="DuckStation", icon="ps1", color="#34506a", open=fp("org.duckstation.DuckStation", command="duckstation-qt")),
    dict(id="armsx2", name="ARMSX2 (PS2)", icon="ps2", color="#2c3f78", open=[f"{G}/emulators/ARMSX2.AppImage"]),
    dict(id="ppsspp", name="PPSSPP", icon="psp", color="#2e5060", open=fp("org.ppsspp.PPSSPP", command="PPSSPPSDL")),
    dict(id="rpcs3", name="RPCS3 (PS3)", icon="ps3", color="#2a3b66", open=[f"{G}/emulators/rpcs3.AppImage"]),
    dict(id="xemu", name="xemu (Xbox)", icon="xbox", color="#2f5a35", open=[f"{G}/xbox/bin/xemu-xbox"]),
    dict(id="xenia", name="Xenia (Xbox 360)", icon="xbox360", color="#35603a", open=["/usr/local/bin/atla-play", "--native", f"{G}/xbox360/bin/xenia360"]),
]
EMU = {e["id"]: e for e in EMULATORS}


def retro(core):
    return lambda p: fp("org.libretro.RetroArch", "-f", "-L", f"{CORES}/{core}_libretro.so", p)


# ── systems: how each is detected and launched (fullscreen / batch flags where the emulator has them) ──
SYSTEMS = [
    dict(id="nes", name="NES / Famicom", emu="retroarch", exts="nes fds unf", cmd=retro("nestopia")),
    dict(id="snes", name="Super Nintendo", emu="retroarch", exts="sfc smc swc fig", cmd=retro("snes9x")),
    dict(id="genesis", name="Genesis / Master System / Game Gear", emu="retroarch", exts="md gen smd sms gg", cmd=retro("genesis_plus_gx")),
    dict(id="gb", name="Game Boy / Game Boy Color", emu="mgba", exts="gb gbc", cmd=lambda p: fp("io.mgba.mGBA", "-f", p, command="mgba-qt")),
    dict(id="gba", name="Game Boy Advance", emu="mgba", exts="gba", cmd=lambda p: fp("io.mgba.mGBA", "-f", p, command="mgba-qt")),
    dict(id="nds", name="Nintendo DS / DSi", emu="melonds", exts="nds dsi", cmd=lambda p: fp("net.kuribo64.melonDS", "-f", p)),
    dict(id="n64", name="Nintendo 64", emu="rmg", exts="z64 n64 v64", cmd=lambda p: fp("com.github.Rosalie241.RMG", "-f", p, command="RMG")),
    dict(id="gcwii", name="GameCube / Wii", emu="dolphin", exts="gcm rvz wbfs wad gcz ciso wia tgc dol",
         cmd=lambda p: fp("org.DolphinEmu.dolphin-emu", "-b", "-e", p, command="/app/bin/dolphin-emu-wrapper")),
    dict(id="3ds", name="Nintendo 3DS", emu="azahar", exts="3ds cia 3dsx cci cxi", cmd=lambda p: fp("org.azahar_emu.Azahar", "-f", p, command="azahar")),
    dict(id="ps1", name="PlayStation", emu="duckstation", exts="cue pbp m3u ecm",
         cmd=lambda p: fp("org.duckstation.DuckStation", "-batch", "-fullscreen", "--", p, command="duckstation-qt")),
    dict(id="ps2", name="PlayStation 2", emu="armsx2", exts="", cmd=lambda p: [f"{G}/emulators/ARMSX2.AppImage", "-batch", "-fullscreen", "--", p]),
    dict(id="psp", name="PSP", emu="ppsspp", exts="cso", cmd=lambda p: fp("org.ppsspp.PPSSPP", "--fullscreen", p, command="PPSSPPSDL")),
    dict(id="ps3", name="PlayStation 3", emu="rpcs3", exts="pkg", cmd=lambda p: [f"{G}/emulators/rpcs3.AppImage"] + (["--installpkg", p] if p.lower().endswith(".pkg") else ["--no-gui", p])),
    dict(id="xbox", name="Xbox (original)", emu="xemu", exts="xiso", cmd=lambda p: [f"{G}/xbox/bin/xemu-xbox", "-full-screen", p]),
    dict(id="xbox360", name="Xbox 360", emu="xenia", exts="xex", cmd=lambda p: ["/usr/local/bin/atla-play", "--native", f"{G}/xbox360/bin/xenia360", "--fullscreen=true", p]),
    dict(id="pc", name="Windows PC (Proton)", emu="pc", exts="exe msi bat cmd", cmd=lambda p: ["/usr/local/bin/atla-pc-open", p]),
]
SYS = {s["id"]: s for s in SYSTEMS}
EXT = {}
for _s in SYSTEMS:
    for _e in _s["exts"].split():
        EXT[_e] = _s["id"]
AMBIGUOUS = {"iso": None, "chd": "ps1", "bin": "ps1", "img": "ps1", "mdf": "ps1", "pbp": "psp", "rvz": "gcwii", "cso": "psp"}
GAME_EXTS = sorted(set(EXT) | set(AMBIGUOUS))


def _iso_probe(path):
    """Look inside a disc image and say which console it is for (None when it can't tell)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(0x40)
            if head[0x18:0x1C] == bytes.fromhex("5D1C9EA3") or head[0x1C:0x20] == bytes.fromhex("C2339F3D"):
                return "gcwii"
            for off, sid in ((0x10000, "xbox"), (0x18310000, "xbox"), (0xFD90000, "xbox360"), (0x2080000, "xbox360"),
                             (0x2090000, "xbox360"), (0x91DA000, "xbox360")):
                if size > off + 20:
                    f.seek(off)
                    if f.read(20) == b"MICROSOFT*XBOX*MEDIA":
                        return sid
            f.seek(0x8000)
            pvd = f.read(2048)
            if pvd[1:6] != b"CD001":
                return None
            ext, ln = struct.unpack("<I", pvd[158:162])[0], struct.unpack("<I", pvd[166:170])[0]
            f.seek(ext * 2048)
            root = f.read(min(ln, 65536))
            names, i = {}, 0
            while i < len(root):
                n = root[i]
                if n == 0:
                    i = (i // 2048 + 1) * 2048
                    continue
                nl = root[i + 32]
                name = root[i + 33:i + 33 + nl].decode("latin1").split(";")[0].upper()
                names[name] = (struct.unpack("<I", root[i + 2:i + 6])[0], struct.unpack("<I", root[i + 10:i + 14])[0])
                i += n
            if "PSP_GAME" in names:
                return "psp"
            if "PS3_GAME" in names:
                return "ps3"
            if "DEFAULT.XBE" in names:
                return "xbox"
            if "DEFAULT.XEX" in names:
                return "xbox360"
            if "SYSTEM.CNF" in names:
                lba, ln2 = names["SYSTEM.CNF"]
                f.seek(lba * 2048)
                cnf = f.read(min(ln2, 2048)).upper()
                return "ps2" if b"BOOT2" in cnf else "ps1"
    except Exception:
        return None
    return None


def detect_file(path):
    """-> (system id or None, sure?)"""
    ext = Path(path).suffix.lower().lstrip(".")
    if ext in EXT:
        return EXT[ext], ext not in ("pbp", "cso")
    if ext in ("iso", "bin", "img", "mdf", "chd", "cue"):
        s = _iso_probe(path) if ext in ("iso", "img", "bin") else None
        if s:
            return s, True
        if ext in ("iso", "chd", "bin"):
            try:
                big = os.path.getsize(path) > 800 * 1024 * 1024
            except OSError:
                big = False
            return ("ps2" if big else "ps1"), False
    if ext == "xex":
        return "xbox360", True
    return None, False


def detect_path(path):
    """-> (system, sure, launch target). Folders are looked into."""
    p = Path(path)
    if p.is_dir():
        if (p / "PS3_GAME").is_dir() or (p / "USRDIR" / "EBOOT.BIN").exists():
            return "ps3", True, str(p)
        xex = next((x for x in sorted(p.rglob("default.xex"))[:1]), None)
        if xex:
            return "xbox360", True, str(xex)
        for sub in sorted(p.rglob("*"))[:4000]:
            if sub.is_file() and sub.suffix.lower().lstrip(".") in set(GAME_EXTS) - {"bin"}:
                s, sure = detect_file(str(sub))
                if s and s != "pc":
                    return s, sure, str(sub)
        exes = [x for x in p.rglob("*.exe") if not re.search(r"setup|install|unins|redist|crash|launcherhelper", x.name, re.I)]
        if exes:
            exe = max(exes, key=lambda x: x.stat().st_size)
            return "pc", True, str(exe)
        return None, False, str(p)
    s, sure = detect_file(path)
    return s, sure, str(p)


def nice_name(path):
    p = Path(path)
    base = p.name if p.is_dir() else p.stem
    base = re.sub(r"[_]+", " ", base)
    base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", base).strip(" -.") or p.stem
    return base


def media_name(path):
    """Clean filename for films/audio: keep a year in parentheses, drop release-group junk."""
    p = Path(path)
    base = p.stem
    base = re.sub(r"[._]+", " ", base)
    year = None
    m = re.search(r"(?:^|[\s\.\-_\(\[])((?:19|20)\d{2})(?:$|[\s\.\-_\(\)\]])", base)
    if m:
        year = m.group(1)
    # strip bracketed release tags and codec/source junk
    base = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", base)
    junk = r"(1080p|2160p|720p|480p|4k|uhd|hdr10plus|hdr10|hdr|dv|webrip|web-dl|web|bluray|blu-ray|amzn|nf|hdtv|x265|x264|h265|h264|hevc|avc|10bit|10bits|8bit|ddp5 1|ddp|aac5 1|aac|dd5 1|5 1|6ch|dts|truehd|atmos|yts|rarbg|galaxyrg|psa|bone|neonoir|rapta|s91|joy|directors cut|director s cut)"
    base = re.sub(junk, " ", base, flags=re.I)
    base = re.sub(r"\s{2,}", " ", base).strip(" -._")
    if year and year not in base:
        base = f"{base} ({year})"
    return base or p.stem


def parse_desktop(path):
    data, section = {}, None
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            continue
        if section not in (None, "Desktop Entry"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            data.setdefault(k.strip(), v.strip())
    return data


def resolve_icon(icon):
    """Return a local image path for a desktop Icon= value, or ''."""
    if not icon:
        return ""
    if icon.startswith("/") and os.path.isfile(icon):
        return icon
    if os.path.isfile(icon):
        return os.path.abspath(icon)
    name = Path(icon).name
    stem = Path(name).stem
    roots = [
        HOME / ".local/share/icons/hicolor",
        HOME / ".local/share/icons/atla-media",
        HOME / ".local/share/flatpak/exports/share/icons/hicolor",
        Path("/var/lib/flatpak/exports/share/icons/hicolor"),
        Path("/usr/share/icons/hicolor"),
        Path("/usr/share/pixmaps"),
    ]
    sizes = ["256x256", "128x128", "64x64", "48x48", "512x512", "scalable"]
    exts = (".png", ".svg", ".xpm", ".jpg", ".jpeg", ".webp")
    # direct folder of atla-media pngs
    for folder in (HOME / ".local/share/icons/atla-media", Path("/usr/share/pixmaps")):
        for ext in exts:
            cand = folder / f"{stem}{ext}"
            if cand.is_file():
                return str(cand)
    for root in roots:
        if not root.exists():
            continue
        if root.name == "pixmaps" or root.name == "atla-media":
            continue
        for size in sizes:
            for kind in ("apps", "mimetypes"):
                for ext in exts:
                    cand = root / size / kind / f"{stem}{ext}"
                    if cand.is_file():
                        return str(cand)
    return ""


def resolve_media_path(path):
    """Prefer the official path; if it's missing, look for the same filename in the media folders."""
    if path and os.path.exists(path):
        return path
    name = Path(path).name if path else ""
    if not name:
        return path
    seen = set()
    for root in MEDIA_FILE_ROOTS:
        try:
            root = root.resolve() if root.exists() else root
        except OSError:
            continue
        key = str(root)
        if key in seen:
            continue
        seen.add(key)
        cand = root / name
        if cand.is_file():
            return str(cand)
    return path


def _unique_roots(paths):
    out, seen = [], set()
    for p in paths:
        try:
            if not p.exists():
                continue
            key = str(p.resolve())
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(Path(key))
    return out


def scan_films():
    items = []
    desks = sorted(APPS_DIR.glob("atla-film-*.desktop"))
    for desk in desks:
        d = parse_desktop(desk)
        name = d.get("Name") or media_name(desk.stem)
        exec_line = d.get("Exec") or ""
        m = re.search(r'"([^"]+)"', exec_line)
        official = m.group(1) if m else ""
        path = resolve_media_path(official)
        icon = resolve_icon(d.get("Icon", ""))
        items.append(dict(
            id=f"film:{desk.name}",
            name=name,
            path=path,
            official=official,
            desktop=str(desk),
            system="film",
            systemName="Film",
            emu="",
            icon=icon,
            source="film",
            added=0,
            lastPlayed=0,
        ))
    items.sort(key=lambda x: x["name"].lower())
    return items


def scan_audio():
    items = []
    seen = set()
    for root in _unique_roots(AUDIO_ROOTS):
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [n for n in dirnames if not n.startswith(".")]
            rel = os.path.relpath(dirpath, root)
            if rel != "." and rel.count(os.sep) > 6:
                dirnames[:] = []
                continue
            for fn in sorted(filenames):
                ext = Path(fn).suffix.lower().lstrip(".")
                if ext not in AUDIO_EXTS:
                    continue
                path = os.path.join(dirpath, fn)
                key = os.path.realpath(path)
                if key in seen:
                    continue
                seen.add(key)
                parent = Path(path).parent.name
                items.append(dict(
                    id=f"audio:{key}",
                    name=media_name(path),
                    path=path,
                    official=path,
                    desktop="",
                    system="audio",
                    systemName=parent if parent.lower() not in ("music", "audio") else "Audio",
                    emu="",
                    icon="",
                    source="audio",
                    added=0,
                    lastPlayed=0,
                ))
    # standalone consumer audio sitting in Media/, but never game-folder sfx
    for root in _unique_roots([HOME / "linux" / "media", Path("/home/devon/Local Files/Media")]):
        try:
            entries = list(root.iterdir())
        except OSError:
            continue
        for p in entries:
            if not p.is_file():
                continue
            if p.suffix.lower().lstrip(".") not in AUDIO_EXTS:
                continue
            key = str(p.resolve())
            if key in seen:
                continue
            seen.add(key)
            items.append(dict(
                id=f"audio:{key}",
                name=media_name(str(p)),
                path=str(p),
                official=str(p),
                desktop="",
                system="audio",
                systemName="Audio",
                emu="",
                icon="",
                source="audio",
                added=0,
                lastPlayed=0,
            ))
    items.sort(key=lambda x: x["name"].lower())
    return items


def _exec_mentions_path(exec_line, path):
    if not path:
        return False
    return os.path.abspath(path) in exec_line or path in exec_line


def infer_desktop_system(name, exec_line, desktop_name):
    lower = f"{name} {exec_line} {desktop_name}".lower()
    if "xenia360" in lower or "xbox360" in lower or desktop_name.startswith("atla-game-xsdk"):
        return "xbox360", "Xbox 360", "xenia"
    if "atla-play" in exec_line or "atla-pc-open" in exec_line or ".exe" in exec_line.lower():
        return "pc", "Windows PC (Proton)", "pc"
    return "app", "Game", ""


def scan_desktop_games(library_paths, library_names):
    """atla-game-* entries and installed game apps pinned in the Media drawer."""
    items, seen_files = [], set()

    def consider(desk: Path):
        desk = desk.resolve() if desk.exists() else desk
        key = str(desk)
        if key in seen_files or not desk.is_file():
            return
        if desk.name in SKIP_DRAWER_DESKTOPS:
            return
        seen_files.add(key)
        d = parse_desktop(desk)
        name = d.get("Name") or nice_name(desk.stem)
        exec_line = d.get("Exec") or ""
        # skip if this desktop already launches a library ROM / file
        if any(_exec_mentions_path(exec_line, p) for p in library_paths):
            return
        if name.strip().lower() in library_names:
            return
        system, system_name, emu = infer_desktop_system(name, exec_line, desk.name)
        icon = resolve_icon(d.get("Icon", ""))
        items.append(dict(
            id=f"desk:{desk.name}",
            name=name,
            path=str(desk),
            official=str(desk),
            desktop=str(desk),
            system=system,
            systemName=system_name,
            emu=emu,
            icon=icon,
            source="desktop",
            added=0,
            lastPlayed=0,
        ))

    for desk in sorted(APPS_DIR.glob("atla-game-*.desktop")):
        consider(desk)
    for _dir in (MEDIA_DRAWER, PIN_STORE):
      if not _dir.is_dir():
        continue
      for link in sorted(_dir.glob("3*.desktop")):
            # 30xx game pins; skip 4xxx/5xxx/6xxx media and work apps
            prefix = link.name.split(" ", 1)[0]
            if not prefix.isdigit() or not (3000 <= int(prefix) <= 3999):
                continue
            target = link
            if link.is_symlink():
                try:
                    target = Path(os.path.realpath(link))
                except OSError:
                    continue
            consider(target)
    # stable order: proton / console first, then other installed games, by name
    rank = {"pc": 0, "xbox360": 1, "xbox": 2, "app": 3}
    items.sort(key=lambda x: (rank.get(x["system"], 9), x["name"].lower()))
    return items


# ── 16 Dec 2026: Linux and Logic categories ──
LINUX_ICONS = HOME / "linux" / "icons"
DRAWERS = HOME / ".local" / "share" / "atla-launchers"
WORKFLOW = HOME / "linux" / "workflow"
REASONING = HOME / "bin" / "reasoning"
LINUX_SKIP = {
    "game-file-launchers.desktop", "atla-quit-game.desktop", "steam.desktop", "heroic.desktop",
    "atla-reasoning.desktop", "atlas-window.desktop",   # reasoning lives in the Logic category
    "atla-link-router.desktop",                          # a link handler, not an app to open
    "atla-minecraft.desktop",
}
THEME_ICONS = HERE / "icons" / "theme"


def theme_icon(name):
    """Render an icon-theme name (e.g. org.kde.dolphin) to a cached PNG and return its path."""
    if not name:
        return ""
    THEME_ICONS.mkdir(parents=True, exist_ok=True)
    dst = THEME_ICONS / (re.sub(r"[^A-Za-z0-9_.-]", "_", name) + ".png")
    if dst.is_file():
        return str(dst)
    ic = QIcon.fromTheme(name)
    if ic.isNull():
        ic = QIcon.fromTheme("application-x-executable")
    if ic.isNull():
        return ""
    pm = ic.pixmap(256, 256)
    if pm.isNull():
        return ""
    pm.save(str(dst))
    return str(dst)


def _desk_target(link):
    try:
        r = Path(os.path.realpath(link))
    except OSError:
        return None
    return r if r.is_file() else None


def _linux_item(desk, group):
    d = parse_desktop(desk)
    if d.get("Type", "Application") != "Application" or d.get("NoDisplay", "").lower() == "true":
        return None
    if d.get("Hidden", "").lower() == "true":
        return None
    cats = set(c for c in d.get("Categories", "").split(";") if c)
    if "Game" in cats and not desk.name.startswith("atla-") and desk.name != "roleplay.desktop":
        return None
    name = d.get("Name") or nice_name(desk.stem)
    icon = resolve_icon(d.get("Icon", "")) or theme_icon(d.get("Icon", "")) or theme_icon("application-x-executable")
    return dict(
        id=f"linux:{desk.name}", name=name, path=str(desk), official=str(desk), desktop=str(desk),
        system="linux", systemName=group, emu="", icon=icon, source="linux", added=0, lastPlayed=0,
    )


def scan_linux():
    """Every Linux application / UI launcher we keep: Atla's own Linux tools, the workflow app
    launchers, and the top-bar drawer apps (productivity, system, server, media). Games and films
    stay in their own categories; reasoning is the Logic category."""
    groups = []
    seen_files, seen_names = set(), set()

    def add(group_items, desk, group):
        desk = _desk_target(desk)
        if not desk or desk.name in LINUX_SKIP or any(desk.name.endswith(s) for s in LINUX_SKIP):
            return
        key = str(desk)
        if key in seen_files:
            return
        it = _linux_item(desk, group)
        if not it:
            return
        nk = it["name"].strip().lower()
        if nk in seen_names:
            return
        seen_files.add(key)
        seen_names.add(nk)
        group_items.append(it)

    # 1. Atla's own Linux tools and UIs
    g = []
    if LINUX_ICONS.is_dir():
        for desk in sorted(LINUX_ICONS.glob("*.desktop")):
            n = desk.name
            if n.startswith(("atla-film-", "atla-game-")) or n.startswith("atla-media-"):
                continue
            if n.startswith(("atla-", "atlas-")) or n in ("roleplay.desktop", "grab-text.desktop"):
                add(g, desk, "Atla Linux")
    groups.append(("Atla Linux tools and UIs", g))

    # 2. workflow app launchers
    for sub, label in (("logistics", "Workflow · Logistics"), ("code", "Workflow · Code"),
                       ("make", "Workflow · Make"), ("lab", "Workflow · Bio Lab"),
                       ("publishing", "Workflow · Publishing")):
        g = []
        d = WORKFLOW / sub
        if d.is_dir():
            for desk in sorted(d.glob("*.desktop")):
                add(g, desk, label)
        groups.append((label, g))

    # 3. top-bar drawers
    for sub, label in (("productivity", "Productivity apps"), ("system", "System apps"),
                       ("server", "Self-host and server"), ("media", "Media apps")):
        g = []
        d = DRAWERS / sub
        if d.is_dir():
            links = sorted(d.glob("*.desktop"))
            for link in links:
                tgt = _desk_target(link)
                if tgt and tgt.name.startswith(("atla-film-", "atla-game-")):
                    continue
                if tgt and tgt.name.startswith("atla-media-"):
                    continue
                add(g, link, label)
        groups.append((label, g))
    return [dict(title=t, items=its) for t, its in groups if its]


class Backend(QObject):
    gamesChanged = Signal()
    toast = Signal(str)
    gameStarted = Signal(str)
    gameEnded = Signal()
    addRequested = Signal(str, str, str)  # path, guessed system, name
    playingChanged = Signal()

    def __init__(self):
        super().__init__()
        self._games = []
        self._desk_games = []
        self._films = []
        self._audio = []
        self._linux = []
        self._proc = None
        self._t0 = 0
        self._playing = ""
        self._load()
        self._refresh_media()

    def _refresh_media(self):
        library_paths = {os.path.abspath(g["path"]) for g in self._games if g.get("path")}
        library_names = {g.get("name", "").strip().lower() for g in self._games}
        self._desk_games = scan_desktop_games(library_paths, library_names)
        self._films = scan_films()
        self._audio = scan_audio()
        self._linux = scan_linux()

    # ── library ──
    def _load(self):
        try:
            self._games = json.loads(CONFIG.read_text()).get("games", [])
        except Exception:
            self._games = []

    def _save(self):
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps({"games": self._games}, indent=2))
        tmp.replace(CONFIG)
        self.gamesChanged.emit()

    def _present(self, g):
        d = dict(g)
        src = g.get("source", "library")
        d["source"] = src
        d["exists"] = os.path.exists(g.get("path") or "")
        if src == "library":
            d["emu"] = SYS.get(g["system"], {}).get("emu", "")
            d["systemName"] = SYS.get(g["system"], {}).get("name", g["system"])
        else:
            d["emu"] = g.get("emu", "")
            d["systemName"] = g.get("systemName") or g.get("system", "")
        icon = g.get("icon") or ""
        d["iconUrl"] = QUrl.fromLocalFile(icon).toString() if icon else ""
        d["desktop"] = g.get("desktop", "")
        return d

    @Property("QVariantList", notify=gamesChanged)
    def games(self):
        return [self._present(g) for g in self._games] + [self._present(g) for g in self._desk_games]

    @Property("QVariantList", constant=True)
    def films(self):
        return [self._present(g) for g in self._films]

    @Property("QVariantList", constant=True)
    def audio(self):
        return [self._present(g) for g in self._audio]

    @Property("QVariantList", constant=True)
    def linux(self):
        return [dict(title=g["title"], items=[self._present(i) for i in g["items"]]) for g in self._linux]

    @Property("QVariantList", constant=True)
    def emulators(self):
        return [dict(id=e["id"], name=e["name"], color=e["color"], icon=QUrl.fromLocalFile(str(HERE / "icons" / f"{e['icon']}.png")).toString(),
                     systems=" · ".join(s["name"] for s in SYSTEMS if s["emu"] == e["id"])) for e in EMULATORS]

    @Property("QVariantList", constant=True)
    def systems(self):
        return [dict(id=s["id"], name=s["name"], emu=s["emu"], emuName=EMU[s["emu"]]["name"]) for s in SYSTEMS]

    @Property(str, notify=playingChanged)
    def playing(self):
        return self._playing

    def _store_icon(self, gid, icon):
        if not icon:
            return ""
        src = QUrl(icon).toLocalFile() if icon.startswith("file:") else icon
        if not os.path.isfile(src):
            return ""
        COVERS.mkdir(parents=True, exist_ok=True)
        if Path(src).parent == COVERS and Path(src).stem.startswith(gid):
            return src
        img = QImage(src)
        if img.isNull():
            return ""
        img = img.scaled(640, 640, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        dst = COVERS / f"{gid}-{int(time.time())}.png"
        img.save(str(dst))
        return str(dst)

    @Slot(str, result="QVariantMap")
    def guess(self, path):
        path = QUrl(path).toLocalFile() if path.startswith("file:") else path
        s, sure, target = detect_path(path)
        return dict(system=s or "", sure=sure, name=nice_name(path), path=path)

    @Slot(str, str, str, str, result=bool)
    def addGame(self, name, path, system, icon):
        if not path or system not in SYS:
            return False
        gid = uuid.uuid4().hex[:10]
        self._games.append(dict(id=gid, name=name.strip() or nice_name(path), path=path, system=system,
                                icon=self._store_icon(gid, icon), added=int(time.time()), lastPlayed=0))
        self._save()
        return True

    @Slot(str, str, str, str, str, result=bool)
    def editGame(self, gid, name, path, system, icon):
        for g in self._games:
            if g["id"] == gid:
                g.update(name=name.strip() or g["name"], path=path, system=system)
                if icon != "keep":
                    g["icon"] = self._store_icon(gid, icon)
                self._save()
                return True
        return False

    @Slot(str)
    def removeGame(self, gid):
        # Only the list entry goes; game files are never touched.
        # Desktop, film and audio entries are not stored here, so they cannot be removed.
        self._games = [g for g in self._games if g["id"] != gid]
        self._save()

    # ── pickers ──
    def _start_dir(self):
        for d in (HOME / "linux" / "media" / "games" / "ROMs", Path("/home/devon/Local Files/Media/games/ROMs"), HOME / "linux" / "media", HOME):
            if d.is_dir():
                return str(d)
        return str(HOME)

    @Slot(result=str)
    def pickFile(self):
        flt = "Game files (" + " ".join(f"*.{e}" for e in GAME_EXTS) + ");;All files (*)"
        p, _ = QFileDialog.getOpenFileName(None, "Choose a game file", self._start_dir(), flt)
        return p

    @Slot(result=str)
    def pickFolder(self):
        return QFileDialog.getExistingDirectory(None, "Choose a game folder", self._start_dir())

    @Slot(result=str)
    def pickIcon(self):
        p, _ = QFileDialog.getOpenFileName(None, "Choose an icon or cover", str(HOME / "Pictures") if (HOME / "Pictures").is_dir() else str(HOME),
                                           "Images (*.png *.jpg *.jpeg *.webp *.svg *.bmp *.ico);;All files (*)" )
        return p

    # ── launching ──
    def _start(self, argv, label):
        if self._proc is not None:
            self.toast.emit("Something is already running. Close it first.")
            return
        for a in argv[:1]:
            if not os.path.exists(a):
                self.toast.emit(f"Can't find {a}")
                return
        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.setProgram(argv[0])
        proc.setArguments(argv[1:])
        proc.finished.connect(lambda code, st, p=proc, l=label: self._done(p, code, l))
        proc.errorOccurred.connect(lambda err, p=proc, l=label: self._err(p, l) if err == QProcess.FailedToStart else None)
        self._proc, self._t0, self._playing = proc, time.time(), label
        self.playingChanged.emit()
        proc.start()
        self.gameStarted.emit(label)

    def _err(self, proc, label):
        self._done(proc, 127, label)

    def _done(self, proc, code, label):
        if proc is not self._proc:
            return
        out = bytes(proc.readAll()).decode("utf-8", "replace").strip()
        self._proc, self._playing = None, ""
        self.playingChanged.emit()
        self.gameEnded.emit()
        if code not in (0,) and time.time() - self._t0 < 8:
            tail = [l for l in out.splitlines() if l.strip()][-1:] or [""]
            self.toast.emit(f"{label} didn't start. {tail[0][:140]}".strip())

    def _find(self, gid):
        for g in self._games:
            if g["id"] == gid:
                return g
        for g in self._desk_games:
            if g["id"] == gid:
                return g
        for g in self._films:
            if g["id"] == gid:
                return g
        for g in self._audio:
            if g["id"] == gid:
                return g
        for grp in self._linux:
            for g in grp["items"]:
                if g["id"] == gid:
                    return g
        return None

    @Slot(str)
    def launch(self, gid):
        g = self._find(gid)
        if not g:
            return
        src = g.get("source", "library")
        if src in ("desktop", "linux"):
            desk = g.get("desktop") or g.get("path")
            if not desk or not os.path.exists(desk):
                self.toast.emit(f"{g['name']}: the app shortcut is missing.")
                return
            if src == "linux":
                QProcess.startDetached(GIO, ["launch", desk])
                return
            self._start([GIO, "launch", desk], g["name"])
            return
        if src in ("film", "audio"):
            path = g.get("path") or ""
            if not path or not os.path.exists(path):
                self.toast.emit(f"{g['name']}: the file moved or the drive isn't connected.")
                return
            argv = [VLC, "--fullscreen", path] if src == "film" else [VLC, path]
            self._start(argv, g["name"])
            return
        if not os.path.exists(g["path"]):
            self.toast.emit(f"{g['name']}: the file moved or the drive isn't connected.")
            return
        _s, _sure, target = detect_path(g["path"])
        if Path(g["path"]).is_dir() and not Path(target).exists():
            target = g["path"]
        if not Path(g["path"]).is_dir():
            target = g["path"]
        s = SYS[g["system"]]
        g["lastPlayed"] = int(time.time())
        self._save()
        self._start(s["cmd"](target), g["name"])

    @Slot(str)
    def launchEmulator(self, eid):
        e = EMU.get(eid)
        if e:
            self._start(list(e["open"]), e["name"])

    logicHost = None
    logicVisible = Signal(bool)

    @Slot(bool)
    def setLogicVisible(self, on):
        self.logicVisible.emit(bool(on))

    @Slot(result=str)
    def openLogic(self):
        """Logic = the Reasoning UI (local Atlas window). Starts it, or brings it forward if open."""
        if not REASONING.exists():
            self.toast.emit("Can't find the reasoning launcher.")
            return "missing"
        QProcess.startDetached("/bin/sh", ["-c", f'"{REASONING}" >/dev/null 2>&1'])
        return "ok"

    @Slot(str, result=str)
    def filmCommand(self, gid):
        """Return the exact command used to play a film (for checks)."""
        g = self._find(gid)
        if not g or g.get("source") != "film" or not g.get("path"):
            return ""
        return f"{VLC} --fullscreen {g['path']}"

    # ── files handed to us (Dolphin double-click, command line, drag and drop) ──
    @Slot("QVariantList")
    def openPaths(self, paths):
        for raw in paths:
            path = QUrl(raw).toLocalFile() if str(raw).startswith("file:") else str(raw)
            path = os.path.abspath(path)
            if not os.path.exists(path):
                continue
            ext = Path(path).suffix.lower().lstrip(".")
            if ext in VIDEO_EXTS:
                self._start([VLC, "--fullscreen", path], media_name(path))
                continue
            if ext in AUDIO_EXTS:
                self._start([VLC, path], media_name(path))
                continue
            known = next((g for g in self._games if g["path"] == path), None)
            if known:
                self.launch(known["id"])
                continue
            s, sure, _t = detect_path(path)
            if s and sure:
                self.addGame(nice_name(path), path, s, "")
                self.launch(self._games[-1]["id"])
            else:
                self.addRequested.emit(path, s or "", nice_name(path))

    @Slot()
    def raiseWindow(self):
        # Wayland refuses self-activation, so ask KWin the same way a click on the pager would.
        QProcess.startDetached("/bin/sh", ["-c", f'sleep 0.3; w=$(kdotool search --name "^{APP_NAME}$" | head -1); [ -n "$w" ] && kdotool windowactivate "$w"'])

    @Slot(str, result=str)
    def fileUrl(self, p):
        return QUrl.fromLocalFile(p).toString()


def ensure_reasoning_engines():
    """Start the local Ollama engines reasoning answers from, if they are down (same as ~/bin/reasoning)."""
    import urllib.request, subprocess
    def up(port):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2); return True
        except Exception:
            return False
    if not up(11434):
        subprocess.Popen("/bin/sh -c 'systemctl is-active -q ollama || setsid ollama serve >/dev/null 2>&1 &'", shell=False,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if not up(11435):
        subprocess.Popen(["sudo", "-n", "systemctl", "start", "ollama-next"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


# linen skin for embedded reasoning copy only
LIGHT_MAP = {
    "#111": "#f1e9d8", "#1c1c1c": "#fbfbf9", "#1a1a1a": "#e6d8bc", "#222": "#e6d8bc", "#2a2a2a": "#c4d9c9",
    "#333": "#bec3c8", "#555": "#3a3633", "#666": "#3a3633", "#777": "#3a3633",
    "#888": "#3a3633", "#8a8a8a": "#3a3633", "#9a9a9a": "#3a3633", "#9aa": "#3a3633", "#aaa": "#3a3633",
    "#ccc": "#2a2522", "#ddd": "#141110", "#eee": "#141110", "#fff": "#141110",
    "#7fa": "#1f5a3d", "#b6e3b6": "#1f5a3d", "#8fd88f": "#1f5a3d", "#cfc": "#1f5a3d",
    "#9bd": "#0b4f8a", "#cde": "#0b4f8a", "#8ab4f8": "#0b4f8a",
    "#7a2020": "#7a2a2b", "#a33": "#7a2a2b", "#d07070": "#7a2a2b", "#e08a8a": "#7a2a2b",
}
_HEX = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")


def light_text(s):
    if not s or "#" not in s:
        return s
    s = _HEX.sub(lambda m: LIGHT_MAP.get(m.group(0).lower(), m.group(0)), s)
    s = s.replace("rgba(255,255,255,0.08)", "rgba(20,17,16,0.08)")
    s = re.sub(r"border-radius:\s*\d+px", "border-radius:0px", s)
    return s


def _light_color(c):
    from PySide6.QtGui import QColor
    q = QColor(c)
    m = LIGHT_MAP.get(q.name().lower())
    return QColor(m) if m else c


def install_light_hooks():
    if getattr(install_light_hooks, "done", False):
        return
    install_light_hooks.done = True
    from PySide6.QtWidgets import QWidget, QTextEdit
    from PySide6.QtGui import QPainter, QColor, QPen
    state = {"depth": 0}

    pe = QWidget.paintEvent
    def paintEvent(self, e):
        state["depth"] += 1
        try:
            pe(self, e)
        finally:
            state["depth"] -= 1
    QWidget.paintEvent = paintEvent

    sp = QPainter.setPen
    def setPen(self, *a):
        if state["depth"] and len(a) == 1:
            x = a[0]
            try:
                if isinstance(x, QColor):
                    a = (_light_color(x),)
                elif isinstance(x, QPen):
                    pen = QPen(x); pen.setColor(_light_color(x.color())); a = (pen,)
                elif isinstance(x, str):
                    a = (_light_color(x),)
            except Exception:
                pass
        return sp(self, *a)
    QPainter.setPen = setPen

    for name in ("setHtml", "insertHtml", "append"):
        orig = getattr(QTextEdit, name)
        def mk(orig):
            def f(self, s, *rest):
                try:
                    if self.property("atlaLight"):
                        s = light_text(s)
                except Exception:
                    pass
                return orig(self, s, *rest)
            return f
        setattr(QTextEdit, name, mk(orig))


def apply_light_skin(w):
    from PySide6.QtWidgets import QWidget, QTextEdit, QApplication
    from PySide6.QtGui import QPalette, QColor
    install_light_hooks()
    pal = QPalette(QApplication.palette())
    for role, col in ((QPalette.Window, "#f1e9d8"), (QPalette.WindowText, "#141110"), (QPalette.Base, "#fbfbf9"),
                      (QPalette.AlternateBase, "#e6d8bc"), (QPalette.Text, "#141110"), (QPalette.Button, "#e6d8bc"),
                      (QPalette.ButtonText, "#141110"), (QPalette.Highlight, "#c4d9c9"), (QPalette.HighlightedText, "#141110"),
                      (QPalette.ToolTipBase, "#fbfbf9"), (QPalette.ToolTipText, "#141110"), (QPalette.PlaceholderText, "#3a3633")):
        pal.setColor(role, QColor(col))
    for c in [w] + w.findChildren(QWidget):
        c.setPalette(pal)
        ss = c.styleSheet()
        new = light_text(ss)
        if c is w and "background:#f1e9d8;color:#141110" not in new:
            new = new + " QWidget{background:#f1e9d8;color:#141110}"
        if new != ss:
            c.setStyleSheet(new)
    for te in w.findChildren(QTextEdit):
        te.setProperty("atlaLight", True)
        html = te.toHtml()
        new = light_text(html)
        if new != html:
            sb = te.verticalScrollBar(); pos = sb.value()
            te.setHtml(new)
            sb.setValue(pos)


def load_reasoning_clone():
    """Load the Reasoning UI (atlas-window) as a module and return a clone of its window widget."""
    src = os.path.realpath(str(HOME / "bin" / "atlas-window"))
    text = Path(src).read_text()
    cut = text.index("\napp = QApplication(sys.argv)")
    old_argv = sys.argv
    old_shot = os.environ.get("ATLAS_SHOT")
    os.environ["ATLAS_SHOT"] = "1"      # the clone must not re-send an in-flight prompt on startup
    sys.argv = ["atlas-window"]
    try:
        ns = {"__name__": "atlas_window_embedded", "__file__": src}
        exec(compile(text[:cut], src, "exec"), ns)
        w = ns["Win"]()
    finally:
        sys.argv = old_argv
        if old_shot is None:
            os.environ.pop("ATLAS_SHOT", None)
        else:
            os.environ["ATLAS_SHOT"] = old_shot
    w.setWindowFlags(Qt.Widget)
    apply_light_skin(w)
    w._light_timer = QTimer(w)
    w._light_timer.timeout.connect(lambda: apply_light_skin(w))
    w._light_timer.start(1500)
    w.setMinimumSize(300, 200)
    w.closeEvent = lambda e: e.ignore()
    try:
        from PySide6.QtGui import QShortcut
        for sc in w.findChildren(QShortcut):
            if sc.key().toString() == "Ctrl+Q":
                sc.setEnabled(False)
    except Exception:
        pass
    return w


from PySide6.QtWidgets import QWidget
from PySide6.QtQuickWidgets import QQuickWidget

RAIL_W = 290


class Host(QWidget):
    """Media Files window: the QML UI plus the embedded Reasoning clone shown on the Logic page."""
    def __init__(self, be):
        super().__init__()
        self.be = be
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(HERE / "icons" / "game-file-launchers.svg")))
        self.resize(1360, 860)
        self.setMinimumSize(860, 560)
        self.quick = QQuickWidget(self)
        self.quick.setResizeMode(QQuickWidget.SizeRootObjectToView)
        self.quick.rootContext().setContextProperty("lib", be)
        self.quick.rootContext().setContextProperty("appDir", QUrl.fromLocalFile(str(HERE)).toString())
        self.quick.setSource(QUrl.fromLocalFile(str(HERE / "qml" / "Main.qml")))
        self.root = self.quick.rootObject()
        self.logic = None
        self.logic_error = ""
        be.logicHost = self
        be.logicVisible.connect(self.show_logic)
        if self.root is not None:
            self.root.minimizeRequested.connect(self.showMinimized)
            self.root.restoreRequested.connect(self.showNormal)
            self.root.fullscreenToggleRequested.connect(self.toggle_fullscreen)
            self.root.pageChanged.connect(self.page_changed)

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def page_changed(self):
        if self.root is not None and self.root.property("page") != "logic" and self.logic is not None:
            self.logic.hide()

    def show_logic(self, on):
        if not on:
            if self.logic is not None:
                self.logic.hide()
            return
        if self.logic is None:
            try:
                self.logic = load_reasoning_clone()
                self.logic.setParent(self)
            except Exception as e:
                self.logic_error = str(e)
                self.be.toast.emit(f"Reasoning UI couldn't be embedded: {e}")
                return
        ensure_reasoning_engines()
        self.place_logic()
        self.logic.show()
        self.logic.raise_()
        try:
            pane = self.logic.tabs.widget(0)
            if hasattr(pane, "inp"):
                pane.inp.setFocus()
        except Exception:
            pass

    def place_logic(self):
        if self.logic is None:
            return
        rail = int(RAIL_W * 1)  # left rail width in Main.qml
        self.logic.setGeometry(rail, 0, max(100, self.width() - rail), self.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.quick.setGeometry(0, 0, self.width(), self.height())
        self.place_logic()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    sock = QLocalSocket()
    sock.connectToServer(SOCK)
    if sock.waitForConnected(250):
        sock.write(json.dumps({"files": [os.path.abspath(a) for a in args]}).encode())
        sock.waitForBytesWritten(1000)
        return 0
    app = QApplication(sys.argv[:1] + [a for a in sys.argv[1:] if a.startswith("-")])
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName("game-file-launchers")
    app.setWindowIcon(QIcon(str(HERE / "icons" / "game-file-launchers.svg")))
    QQuickStyle.setStyle("Basic")
    be = Backend()
    server = QLocalServer()
    QLocalServer.removeServer(SOCK)
    server.listen(SOCK)
    host = Host(be)
    if host.root is None:
        for err in host.quick.errors():
            print(err.toString(), file=sys.stderr)
        return 1
    win = host
    host.show()

    def on_conn():
        c = server.nextPendingConnection()

        def rd():
            try:
                files = json.loads(bytes(c.readAll()).decode()).get("files", [])
            except Exception:
                files = []
            win.show()
            be.raiseWindow()
            if files:
                be.openPaths(files)
        c.readyRead.connect(rd)
    server.newConnection.connect(on_conn)
    if args:
        QTimer.singleShot(200, lambda: be.openPaths([os.path.abspath(a) for a in args]))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
