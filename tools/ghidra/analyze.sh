#!/usr/bin/env bash
# analyze.sh - analyse one program with Ghidra (no window) and export study files.
#
#   bash tools/ghidra/analyze.sh PROGRAM PROJECT_NAME [extra AnalyzeHeadless options]
#   REPROCESS=1 bash tools/ghidra/analyze.sh ...   re-open the existing project instead of
#                                                  importing again (keeps earlier work)
#
# Examples (pristine PC executable from the CD image):
#   bash tools/ghidra/analyze.sh work/win_iso/disc/fs/DATA/NC.EXE nc_pc
#   REPROCESS=1 bash tools/ghidra/analyze.sh work/win_iso/disc/fs/DATA/NC.EXE nc_pc \
#        -preScript ApplyCoffSymbols.java "E:\...\work\ghidra\nc_pc\coff_symbols.tsv"
#
# PS1 programs (ghidra_psx_ldr add-on). Japan's Sony library is stamped 4.0 and gets its
# routine names by itself; Europe, Germany and USA are stamped 3.6, which the add-on has no
# signature folder for, so give them the 3.6 set by hand (SetProgramOptions.java explains):
#   bash tools/ghidra/analyze.sh work/ps1_jpn/disc/fs/PSX2.EXE ps1_jpn
#   bash tools/ghidra/analyze.sh work/ps1_eur/disc/fs/PSX2.EXE ps1_eur \
#        -preScript SetProgramOptions.java "Program Information:PsyQ Version=3611"
#
# The Ghidra project goes to work/ghidra/<PROJECT_NAME>/ and the exports
# (functions.tsv, strings.tsv, decompiled.c) to work/ghidra/<PROJECT_NAME>/export/.
#
# Why this does not call Ghidra's analyzeHeadless.bat:
#  * Ghidra 12 needs Java 25+; we use the portable JDK from tools/setup/get_third_party.sh.
#  * Under the Claude desktop app, Windows redirects writes to %APPDATA% into the app's
#    package storage. Java 25 sees that folder as a link, and Ghidra's script system
#    (Apache Felix) then refuses its cache ("The data file must be inside the data dir").
#    So Ghidra's settings/cache/temp folders are moved into work/ghidra/_user/.
#  * Those settings need absolute paths, and the project path contains spaces, which the
#    .bat launcher splits apart. Starting Java directly passes every argument intact.
# The command below is the one launch.bat builds: launch.properties options (printed by
# Ghidra's LaunchSupport), user.home, heap size, class path and main class.
set -euo pipefail

PROGRAM=$1
NAME=$2
shift 2
ROOT="$(pwd)"
GH_UNIX="$ROOT/tools/third_party/ghidra_12.2_PUBLIC"
GH="$(cygpath -w "$GH_UNIX")"
JAVA="$(ls -d "$ROOT"/tools/third_party/jdk/jdk-25* | head -1)/bin/java.exe"
USERDIR="$(cygpath -w "$ROOT/work/ghidra/_user")"
mkdir -p "work/ghidra/$NAME" work/ghidra/_user/settings work/ghidra/_user/cache work/ghidra/_user/temp

mapfile -t VMARGS < <("$JAVA" -cp "$GH\\support\\LaunchSupport.jar" LaunchSupport "$GH" -vmargs | tr -d '\r')
if [ "${REPROCESS:-0}" = "1" ]; then
    SOURCE=(-process "$(basename "$PROGRAM")")
else
    SOURCE=(-import "$(cygpath -w "$ROOT/$PROGRAM")" -overwrite)
fi

export MSYS2_ARG_CONV_EXCL="*"          # pass Windows paths to Java untouched
"$JAVA" "${VMARGS[@]}" \
    -Duser.home="$USERPROFILE" -Xmx4G -XX:ParallelGCThreads=2 -XX:CICompilerCount=2 \
    -Dapplication.settingsdir="$USERDIR\\settings" \
    -Dapplication.cachedir="$USERDIR\\cache" \
    -Dapplication.tempdir="$USERDIR\\temp" \
    -cp "$GH\\Ghidra\\Framework\\Utility\\lib\\Utility.jar" \
    ghidra.Ghidra ghidra.app.util.headless.AnalyzeHeadless \
    "$(cygpath -w "$ROOT/work/ghidra/$NAME")" "$NAME" \
    "${SOURCE[@]}" \
    -scriptPath "$(cygpath -w "$ROOT/tools/ghidra")" \
    -postScript ExportForStudy.java "$(cygpath -w "$ROOT/work/ghidra/$NAME/export")" \
    "$@"
