#!/bin/sh
# ncport.sh: starts the patched Nightmare Creatures on Linux, through Wine (plan step 7).
#
# Usage:  ncport.sh [--software] [--desktop WxH] [GAME_FOLDER]
#
# GAME_FOLDER is your own installed copy of the game with the port's files in it (NC.EXE 1.0, our
# WINMM.dll and ncport.ini, the films and MUSIC folders: see docs/PROXY.md). Default: the folder
# this script is in.
#
# What it does:
#   * Wine prefix: $WINEPREFIX if set, else ~/.wine-ncport (made on first start). The game's
#     settings go into that prefix's registry, its saves into the prefix user's "Saved Games".
#   * WINEDLLOVERRIDES="winmm=n,b;ddraw=b;d3dimm=b":
#       - winmm=n,b   our WINMM.dll in the game folder first (Wine prefers its own otherwise);
#       - ddraw=b, d3dimm=b   Wine's own DirectDraw and Direct3D, never a Windows wrapper the
#                     folder may hold (dgVoodoo2 crashes at start under Wine 10).
#   * --software: the game's own software renderer (registry HAL\EnableHAL = 0 in the prefix),
#     for systems without hardware OpenGL (Wine's Direct3D then runs on Mesa's llvmpipe at about
#     3 frames a second). Without --software that value is removed, so the port's
#     direct3d_default chooses Direct3D.
#   * --desktop WxH (default 800x600): the game runs in a Wine virtual desktop window of that
#     size, so its screen-mode changes stay inside one window. --desktop off: no virtual desktop.
#
# Needs: wine (Wine 10 runs 32-bit programs without 32-bit Linux libraries, "wow64").
set -e

software=0
desktop=800x600
folder=$(cd "$(dirname "$0")" && pwd)
while [ $# -gt 0 ]; do
    case "$1" in
        --software) software=1 ;;
        --desktop) shift; desktop="$1" ;;
        -h|--help) sed -n '2,27p' "$0"; exit 0 ;;
        *) folder="$1" ;;
    esac
    shift
done

if [ ! -f "$folder/NC.EXE" ] || [ ! -f "$folder/WINMM.dll" ]; then
    echo "ncport.sh: $folder has no NC.EXE and WINMM.dll (see docs/PROXY.md)" >&2
    exit 1
fi
command -v wine >/dev/null || { echo "ncport.sh: wine is not installed" >&2; exit 1; }

export WINEPREFIX="${WINEPREFIX:-$HOME/.wine-ncport}"
export WINEDLLOVERRIDES="winmm=n,b;ddraw=b;d3dimm=b"
export WINEDEBUG="${WINEDEBUG:--all}"

key='HKCU\Software\Activision\Nightmare Creatures\HAL'
if [ "$software" = 1 ]; then
    wine reg add "$key" /v EnableHAL /t REG_DWORD /d 0 /f >/dev/null
else
    wine reg delete "$key" /v EnableHAL /f >/dev/null 2>&1 || true
fi

cd "$folder"
if [ "$desktop" = off ]; then
    exec wine NC.EXE
fi
exec wine explorer "/desktop=NC,$desktop" NC.EXE
