from reportlab.lib.units import mm

# --- Kart ölçüleri (CR80 / banka kartı boyutu) ---
KART_UZUN = 85.6 * mm
KART_KISA = 54.0 * mm

# Dikey (portre): kimlik ve ziyaretçi kartı   |   Yatay (peyzaj): izin kartı
DIKEY_GENISLIK, DIKEY_YUKSEKLIK = KART_KISA, KART_UZUN
YATAY_GENISLIK, YATAY_YUKSEKLIK = KART_UZUN, KART_KISA

# Eski isimler (ziyaretçi kartı için)
KART_GENISLIK = DIKEY_GENISLIK
KART_YUKSEKLIK = DIKEY_YUKSEKLIK

# --- A4 yerleşimi (sütun/satır sayısı kart ölçüsünden otomatik hesaplanır) ---
#   Yatay kart  -> 2 sütun x 5 satır = 10 kart / sayfa
#   Dikey kart  -> 3 sütun x 3 satır =  9 kart / sayfa
A4_GENISLIK = 210 * mm
A4_YUKSEKLIK = 297 * mm
KART_ARALIK = 2.5 * mm
SAYFA_KENAR = 8 * mm

# --- Varsayılan Metinler ---
VARSAYILAN_OKUL = "Hasandede İlkokulu"
VARSAYILAN_YIL = "2026-2027"
VARSAYILAN_SAAT = "12.00 - 13.00"
VARSAYILAN_BASLIK = "ÖĞLE ARASI ÇIKIŞ İZİN KARTI"
VARSAYILAN_ALT_YAZI = "Velisinin izniyle öğle arasında okuldan çıkabilir."

# --- Renk Paleti ---
RENK_PALETI = {
    "Yeşil":   "#2E8B57",
    "Mavi":    "#1E5AA8",
    "Kırmızı": "#C0392B",
    "Turuncu": "#E67E22",
    "Mor":     "#6C3483",
    "Gri":     "#5D6D7E",
}

# --- Beklenen Sütunlar (Taşımalı) ---
TASIMALI_BEKLEYEN = ["Öğrenci Adı", "Öğrenci Numarası", "Mevcut Şubesi", "Aktif Taşınan"]
