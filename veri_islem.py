# veri_islem.py
import pandas as pd
import re
from config import TASIMALI_BEKLEYEN

SUTUNLAR = ["okul_no", "ad_soyad", "sinif", "tasimali_durum"]


class VeriHatasi(Exception):
    pass


def _tr_buyuk(metin):
    """Türkçe kurallı büyük harf (i -> İ, ı -> I)."""
    return str(metin).replace("i", "İ").replace("ı", "I").upper()


def sinif_formatla(sinif_str):
    """'3/a', '3-A', '3 a' -> '3. Sınıf / A Şubesi'. Zaten uzun yazılmışsa dokunmaz."""
    s = str(sinif_str).strip()
    if not s or s.lower() == "nan":
        return ""
    buyuk = _tr_buyuk(s)
    if "SINIF" in buyuk and "ŞUBE" in buyuk:
        return s
    m = re.match(r"^(\d+)\s*[-/. ]?\s*([A-Za-zÇĞİIıÖŞÜçğöşü])$", s)
    if m:
        return f"{m.group(1)}. Sınıf / {_tr_buyuk(m.group(2))} Şubesi"
    if s.isdigit():
        return f"{s}. Sınıf"
    return s

# ---------------------------------------------------------------
# 1) TAŞIMALI EĞİTİM LİSTESİ (Artık Tümünü Alıyor, Taşımalıları İşaretliyor)
# ---------------------------------------------------------------
def tasimali_oku(dosya) -> pd.DataFrame:
    """Taşımalı Eğitim modülünden alınan Excel'i okur.
    Tüm öğrencileri döndürür ancak 'Aktif Taşınan' = 'Evet' olanları işaretler."""
    df = pd.read_excel(dosya, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    eksik = [c for c in TASIMALI_BEKLEYEN if c not in df.columns]
    if eksik:
        raise VeriHatasi(
            f"Dosyada şu sütun(lar) bulunamadı: {', '.join(eksik)}. "
            "Lütfen Taşımalı Eğitim modülünden alınan standart dosyayı yükleyin."
        )
    
    # Filtreleme İPTAL EDİLDİ, tüm liste alınıyor.
    # df = df[df["Aktif Taşınan"].str.strip().str.lower() == "evet"].copy()
    
    df["okul_no"] = df["Öğrenci Numarası"].astype(str).str.strip()
    df["ad_soyad"] = df["Öğrenci Adı"].astype(str).str.strip()
    df["sinif"] = df["Mevcut Şubesi"].astype(str).map(sinif_formatla)
    
    # Taşımalı durumunu belirten yeni sütun
    df["tasimali_durum"] = df["Aktif Taşınan"].apply(
        lambda x: "Evet" if str(x).strip().lower() == "evet" else "Hayır"
    )

    # Okul No boş olanları at
    df = df[df["okul_no"].str.match(r"^\d+$")]
    return df[["okul_no", "ad_soyad", "sinif", "tasimali_durum"]].reset_index(drop=True)

# ---------------------------------------------------------------
# 2) E-OKUL SINIF LİSTESİ (IOG...)
# ---------------------------------------------------------------
def eokul_oku(dosya) -> pd.DataFrame:
    """E-Okul 'Sınıf Listesi' dosyasını (IOG...) satır satır tarayarak
    gerçek öğrenci satırlarını ayıklar. Özet satırlarını atlar."""
    # .xls / .xlsx fark etmez; header=None ile ham okuma
    df = pd.read_excel(dosya, header=None, dtype=str)
    df = df.fillna("")

    kayitlar = []
    aktif_sinif = ""

    for _, satir in df.iterrows():
        hucreler = [str(x).strip() for x in satir.tolist()]

        # --- Sınıf bilgisini yakala: "... Sınıf / A Şubesi Sınıf Listesi" ---
        for h in hucreler:
            m = re.search(r"(\d+\.\s*Sınıf.*?Şubesi)", h)
            if m and "Sınıf Listesi" in h:
                aktif_sinif = m.group(1).strip()

        # --- Özet satırlarını atla ---
        birlesik = " ".join(hucreler).lower()
        if "öğrenci sayısı" in birlesik:
            continue

        # --- Öğrenci satırı mı? A=sayı (S.No), C=sayı (Okul No) ---
        a = hucreler[0] if len(hucreler) > 0 else ""
        c = hucreler[2] if len(hucreler) > 2 else ""
        f = hucreler[5] if len(hucreler) > 5 else ""   # Adı
        j = hucreler[9] if len(hucreler) > 9 else ""   # Soyadı

        if a.isdigit() and c.isdigit() and f and j:
            kayitlar.append({
                "okul_no": c,
                "ad_soyad": f"{f} {j}".strip(),
                "sinif": aktif_sinif or "-",
            })

    if not kayitlar:
        raise VeriHatasi(
            "E-Okul dosyasında öğrenci satırı bulunamadı. "
            "Lütfen E-Okul'dan alınan standart 'Sınıf Listesi' (IOG...) dosyasını yükleyin."
        )
    return pd.DataFrame(kayitlar).drop_duplicates(subset="okul_no").reset_index(drop=True)

# ---------------------------------------------------------------
# 3) LİSTELERİ BİRLEŞTİRME (mevcut liste + yeni yüklenen liste)
# ---------------------------------------------------------------
def _tamamla(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for sutun in SUTUNLAR:
        if sutun not in df.columns:
            df[sutun] = ""
    return df[SUTUNLAR].fillna("").astype(str)


def listeleri_birlestir(mevcut: pd.DataFrame, yeni: pd.DataFrame) -> pd.DataFrame:
    """Okul No'ya göre birleştirir. Yeni listedeki DOLU değerler eskisinin üzerine yazar,
    BOŞ değerler eskisini silmez. (Örn. E-Okul listesi yüklenince 'Taşımalı' bilgisi kaybolmaz.)"""
    yeni = _tamamla(yeni)
    if mevcut is None or mevcut.empty:
        return yeni.drop_duplicates(subset="okul_no", keep="last").reset_index(drop=True)
    tum = pd.concat([_tamamla(mevcut), yeni], ignore_index=True).replace("", pd.NA)
    sonuc = tum.groupby("okul_no", sort=False, as_index=False).last()
    return sonuc[SUTUNLAR].fillna("").reset_index(drop=True)
