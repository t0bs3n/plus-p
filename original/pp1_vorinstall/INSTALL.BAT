cls
echo PLUS-P Installation
echo off
choice Pfade fÅr Sicherungskopien installieren 
if errorlevel 2 goto inst

a:inst_si -d
:inst
a:inst_pp -d
a:inst_exe -d

bwcc.dll in windows\system reinkopieren


