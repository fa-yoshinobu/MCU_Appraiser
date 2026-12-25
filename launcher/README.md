# launcher

`MCU_Appraiser.exe` は、同梱のPythonで `app/app.py` を起動するだけの小さなプログラムです。
*A small program that starts `app/app.py` with the bundled Python.*

MinGW-w64:

```
x86_64-w64-mingw32-windres launcher.rc launcher.o
x86_64-w64-mingw32-gcc -O2 -s -municode -mwindows -finput-charset=UTF-8 launcher.c launcher.o -o MCU_Appraiser.exe
```

配布フォルダの構成 / *Package layout*

```
MCU_Appraiser/
  MCU_Appraiser.exe
  app/        このリポジトリの app / the app folder of this repository
  python/     Windows版 Python 3.12 と requirements.txt のパッケージ / Python 3.12 for Windows plus the packages in requirements.txt
  licenses/   同梱部品のライセンス / licenses of the bundled components
```
