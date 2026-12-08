#!/bin/bash
# usage: run_period.sh <src_state_dir> <work_dir>   -> runs one "Neue Periode" on a fresh copy
S=$(cd "$(dirname "$0")/.." && pwd)   # repository root
SRC=$1; W=$2
export WINEPREFIX=$S/run/prefix WINEDEBUG=-all DISPLAY=:9
pgrep -x Xvfb >/dev/null || (Xvfb :9 -screen 0 1024x768x16 &>/dev/null &) ; sleep 1
wineserver -k 2>/dev/null; sleep 0.5
rm -rf $W; mkdir -p $W; cp -r $SRC $W/game; cp ${EXE:-$S/run/LE1_test.EXE} $W/game/LE1T.EXE
cd $W/game; touch $W/stamp; sleep 1
(wine LE1T.EXE >/dev/null 2>&1 &)
for i in $(seq 1 60); do sleep 0.5; xdotool search --name 'Willkommen' >/dev/null 2>&1 && break; done
sleep 1.5
xdotool mousemove 300 191 click 1; sleep 0.3; xdotool type x; xdotool mousemove 410 250 click 1; sleep 2.5
xdotool mousemove 517 451 click 1; sleep 2
xdotool mousemove 457 41 click 1; sleep 1.5; xdotool mousemove 488 61 click 1; sleep 3
xdotool mousemove 438 333 click 1
# wait until the dialog closes / files stop changing
prev=""; for i in $(seq 1 90); do sleep 2; cur=$(find . -type f -newer $W/stamp -printf '%p %s %T@\n' | sort | md5sum); if [ "$cur" == "$prev" ] && [ $i -gt 5 ]; then break; fi; prev=$cur; done
import -window root $W/final.png
wineserver -k 2>/dev/null
find . -type f -newer $W/stamp | sort > $W/changed.txt
