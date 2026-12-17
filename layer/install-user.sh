#!/bin/bash
# Per-user install of Media Files: .desktop, icons, mime defaults, hide old emulator openers, swap the bar pins.
set -e
U=$(id -un); H=$HOME
APP="$H/.local/share/game-file-launchers"; APPS="$H/.local/share/applications"
BK="$H/.local/state/asahi-backups/games-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$BK" "$H/.config/atla" "$H/.local/share/icons/hicolor/256x256/apps" "$H/.local/share/icons/hicolor/scalable/apps" "$APPS"
cp -a "$H/.config/mimeapps.list" "$BK/" 2>/dev/null || true
cp -a "$APP/icons/game-file-launchers.svg" "$H/.local/share/icons/hicolor/scalable/apps/game-file-launchers.svg"
cp -a "$APP/icons/gfl-256.png" "$H/.local/share/icons/hicolor/256x256/apps/game-file-launchers.png"
MIMES="application/vnd.nintendo.snes.rom;application/x-agb-rom;application/x-gameboy-advance-rom;application/x-gameboy-color-rom;application/x-gameboy-rom;application/x-gba-rom;application/x-gamecube-rom;application/x-wii-rom;application/x-genesis-rom;application/x-genesis-32x-rom;application/x-sms-rom;application/x-gamegear-rom;application/x-n64-rom;application/x-nes-rom;application/x-nintendo-ds-rom;application/x-nintendo-3ds-rom;application/x-ctr-3dsx;application/x-ctr-cci;application/x-ctr-cia;application/x-ctr-cxi;application/x-ps3-eboot;application/x-ps3-game;application/x-ps3-pkg;application/x-xbox-executable;application/x-xbox360-executable;application/x-cso;application/x-compressed-iso;application/x-xbox-iso;application/x-ps3-iso;application/x-mame-chd;"
GENERIC="application/x-iso9660-image;application/x-cd-image;application/x-ms-dos-executable;application/x-msdownload;application/vnd.microsoft.portable-executable;application/x-msi;"
AV="video/mp4;video/x-matroska;video/webm;video/x-msvideo;video/quicktime;video/mpeg;video/ogg;video/x-ogv;audio/mpeg;audio/flac;audio/ogg;audio/x-wav;audio/mp4;audio/aac;audio/x-ms-wma;audio/opus;"
cat > "$APPS/game-file-launchers.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=Media Files
GenericName=Media launcher
Comment=One place to open games, films and audio
Exec=$H/bin/game-file-launchers %F
Icon=game-file-launchers
Terminal=false
Categories=Game;Emulator;AudioVideo;Player;
MimeType=$MIMES$GENERIC$AV
Keywords=games;emulator;rom;iso;launcher;xbox;playstation;nintendo;film;movie;video;music;audio;media;
StartupWMClass=game-file-launchers
StartupNotify=false
X-Atla-Id=applications:game-file-launchers.desktop
EOF
chmod +x "$APPS/game-file-launchers.desktop"
# default handler for the specific game file types (not generic disc/exe types, those stay in Open With)
python3 - "$H" "$MIMES" <<'PY'
import sys,re
h,m=sys.argv[1],[x for x in sys.argv[2].split(';') if x]
p=h+'/.config/mimeapps.list'
try: t=open(p).read()
except FileNotFoundError: t=''
if '[Default Applications]' not in t: t+='\n[Default Applications]\n'
lines=t.split('\n'); out=[]; sec=None; seen=set()
for l in lines:
    if l.startswith('['): sec=l
    if sec=='[Default Applications]' and '=' in l and l.split('=')[0] in m:
        seen.add(l.split('=')[0]); l=l.split('=')[0]+'=game-file-launchers.desktop;'
    out.append(l)
t='\n'.join(out)
add=''.join(f'{x}=game-file-launchers.desktop;\n' for x in m if x not in seen)
t=t.replace('[Default Applications]\n','[Default Applications]\n'+add,1)
open(p,'w').write(t)
PY
# hide the old per-emulator opener entries (nothing is uninstalled)
for id in org.libretro.RetroArch io.mgba.mGBA net.kuribo64.melonDS com.github.Rosalie241.RMG org.DolphinEmu.dolphin-emu org.azahar_emu.Azahar org.duckstation.DuckStation net.armsx2.ARMSX2 org.ppsspp.PPSSPP net.rpcs3.RPCS3 app.xemu.xemu xenia360 xbox-one-pc; do
  f="$APPS/$id.desktop"
  if [ -e "$f" ] && [ ! -L "$f" ]; then
    cp -a "$f" "$BK/"
    python3 - "$f" <<'PY'
import sys
p=sys.argv[1]; L=open(p).read().split('\n'); out=[]; sec=None; done=False
for l in L:
    if l.startswith('['):
        if sec=='[Desktop Entry]' and not done: out.append('NoDisplay=true'); done=True
        sec=l
    if sec=='[Desktop Entry]' and l.startswith('NoDisplay='):
        if not done: out.append('NoDisplay=true'); done=True
        continue
    out.append(l)
if sec=='[Desktop Entry]' and not done: out.insert(len(out)-1 if out and out[-1]=='' else len(out),'NoDisplay=true')
open(p,'w').write('\n'.join(out))
PY
  fi
done
# bar pins: park the old opener links, put one Media Files pin where they were
F="$H/.local/share/atla-launchers/media"
if [ -d "$F" ]; then
  mkdir -p "$BK/bar-media"
  for l in "$F"/*; do
    case "$(basename "$l")" in *org.libretro.RetroArch.desktop|*io.mgba.mGBA.desktop|*net.kuribo64.melonDS.desktop|*com.github.Rosalie241.RMG.desktop|*org.DolphinEmu.dolphin-emu.desktop|*org.azahar_emu.Azahar.desktop|*org.duckstation.DuckStation.desktop|*net.armsx2.ARMSX2.desktop|*org.ppsspp.PPSSPP.desktop|*net.rpcs3.RPCS3.desktop|*app.xemu.xemu.desktop|*xenia360.desktop|*xbox-one-pc.desktop) mv "$l" "$BK/bar-media/";; esac
  done
  rm -f "$F"/*game-file-launchers.desktop
  ln -s "$APPS/game-file-launchers.desktop" "$F/3034 - game-file-launchers.desktop"
fi
update-desktop-database "$APPS" 2>/dev/null || true
kbuildsycoca6 >/dev/null 2>&1 || true
echo "installed for $U (backup: $BK)"
