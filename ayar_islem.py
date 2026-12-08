import json
import os
import sys

# EXE'nin çalıştığı gerçek klasörü bul
if getattr(sys, 'frozen', False):
    UYGULAMA_DIZINI = os.path.dirname(sys.executable)
else:
    UYGULAMA_DIZINI = os.path.dirname(os.path.abspath(__file__))

AYAR_DOSYASI = os.path.join(UYGULAMA_DIZINI, "ayarlar.json")

def varsayilan_ayarlar():
    return {
        "okul_adi": "Hasandede İlkokulu",
        "mudur_adi": "Orhan ALKAN",
        "yil": "2026-2027",
        "saat": "12.00 - 13.00",
        "renk": "İlkokul (Açık Mavi)",
        "okul_logo_yolu": "",
        "foto_klasoru": "",
        "qr_ekle": False,
        "son_ziyaretci_no": 0
    }

def ayarlari_yukle():
    """ayarlar.json varsa okur; eksik anahtarları varsayılanlarla tamamlar."""
    ayarlar = varsayilan_ayarlar()
    if os.path.exists(AYAR_DOSYASI):
        try:
            with open(AYAR_DOSYASI, "r", encoding="utf-8") as f:
                kayitli = json.load(f)
            if isinstance(kayitli, dict):
                ayarlar.update(kayitli)
        except Exception:
            pass
    return ayarlar

def ayarlari_kaydet(ayarlar):
    """Ayarları JSON dosyasına yazar."""
    with open(AYAR_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(ayarlar, f, ensure_ascii=False, indent=4)