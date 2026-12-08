@echo off
chcp 65001 >nul
title Okul Kart Olusturucu - EXE Derleme
cd /d "%~dp0"

echo ============================================
echo   Okul Kart Olusturucu - Tek dosya EXE yap
echo ============================================
echo.

rem --- Gerekli dosyalar var mi?
if not exist "launcher.py"              ( echo HATA: launcher.py bulunamadi.& goto hata )
if not exist "app_icon.ico"             ( echo HATA: app_icon.ico bulunamadi.& goto hata )
if not exist "assets\DejaVuSans.ttf"    ( echo HATA: assets\DejaVuSans.ttf bulunamadi.& goto hata )
if not exist "assets\DejaVuSans-Bold.ttf" ( echo HATA: assets\DejaVuSans-Bold.ttf bulunamadi.& goto hata )
if not exist "assets\meb_logo.png"      ( echo HATA: assets\meb_logo.png bulunamadi.& goto hata )

echo [1/3] Kutuphaneler yukleniyor...
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto hata

echo.
echo [2/3] EXE derleniyor (birkac dakika surebilir)...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "Okul_Kart_Olusturucu" ^
  --icon "app_icon.ico" ^
  --add-data "assets;assets" ^
  --add-data "app_icon.ico;." ^
  --add-data "README.md;." ^
  --hidden-import openpyxl --hidden-import xlrd --hidden-import qrcode.image.pil ^
  --exclude-module matplotlib --exclude-module scipy --exclude-module IPython ^
  --exclude-module jinja2 --exclude-module lxml --exclude-module pytest ^
  --exclude-module sqlalchemy --exclude-module numba ^
  launcher.py
if errorlevel 1 goto hata

echo.
echo [3/3] Gecici dosyalar temizleniyor...
if exist build rmdir /s /q build
if exist Okul_Kart_Olusturucu.spec del /q Okul_Kart_Olusturucu.spec

echo.
echo ============================================
echo   TAMAM:  dist\Okul_Kart_Olusturucu.exe
echo ============================================
pause
exit /b 0

:hata
echo.
echo Derleme basarisiz oldu. Yukaridaki hata mesajini kontrol edin.
pause
exit /b 1
