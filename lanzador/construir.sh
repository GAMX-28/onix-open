#!/bin/sh
# Compila Onix.exe y OnixArriba.exe desde Linux con mingw-w64 (apt install gcc-mingw-w64-x86-64).
# OnixArriba.exe es el mismo lanzador con uiAccess (la isla encima de todo). Va en git porque INSTALAR_ENCIMA.bat lo
# copia a Program Files y lo firma en tu PC; Onix.exe no va en git.
set -e
cd "$(dirname "$0")"
x86_64-w64-mingw32-windres -c 65001 onix.rc -O coff -o onix.res.o
x86_64-w64-mingw32-gcc -municode -mwindows -O2 -s -static -Wall -Wextra -Wno-unused-parameter \
    onix.c onix.res.o -o ../Onix.exe -lshell32 -luser32
x86_64-w64-mingw32-windres -c 65001 onix_arriba.rc -O coff -o onix_arriba.res.o
x86_64-w64-mingw32-gcc -municode -mwindows -O2 -s -static -Wall -Wextra -Wno-unused-parameter -DARRIBA \
    -Wl,--no-insert-timestamp onix.c onix_arriba.res.o -o OnixArriba.exe -lshell32 -luser32 -ladvapi32 -lole32
rm -f onix.res.o onix_arriba.res.o
echo "Onix.exe y lanzador/OnixArriba.exe listos"
