# foto_liste.py  --  e-Okul "Fotoğraflı Liste" PDF'inden öğrenci fotoğraflarını çıkarır
import io
import os
import re

from PIL import Image, ImageOps

try:
    import pymupdf
except ImportError:                      # eski PyMuPDF sürümleri
    import fitz as pymupdf

_SAYI = re.compile(r"\d{1,8}")


class FotoListeHatasi(Exception):
    pass


def _numara_bloklari(sayfa):
    """Sayfadaki öğrenci numaralarını konumlarıyla döndürür (alt bilgi/sayfa no hariç)."""
    sinir = sayfa.rect.height * 0.9
    sonuc = []
    for x0, y0, x1, y1, metin, *_ in sayfa.get_text("blocks"):
        if y0 > sinir:
            continue
        satirlar = [s.strip() for s in metin.strip().split("\n") if s.strip()]
        if satirlar and _SAYI.fullmatch(satirlar[-1]):
            sonuc.append({"no": satirlar[-1], "x": (x0 + x1) / 2, "y": y0, "kullanildi": False})
    return sonuc


def _sinif_adi(sayfa):
    for blok in sayfa.get_text("blocks"):
        if "Şubesi" in blok[4]:
            return " ".join(blok[4].split())
    return ""


def pdf_fotograflari_oku(pdf_yolu):
    """Fotoğraflı liste PDF'ini okur.
    Dönüş: (fotograflar, tum_nolar)
      fotograflar = [{'okul_no', 'sinif', 'resim': PIL.Image}, ...]
      tum_nolar   = listede numarası görünen tüm öğrencilerin kümesi (fotoğrafsızlar dahil)
    """
    try:
        belge = pymupdf.open(pdf_yolu)
    except Exception as e:
        raise FotoListeHatasi(f"PDF açılamadı: {e}")

    fotograflar, tum_nolar = [], set()
    try:
        for sayfa in belge:
            numaralar = _numara_bloklari(sayfa)
            tum_nolar.update(n["no"] for n in numaralar)
            sinif = _sinif_adi(sayfa)
            # Sayfadaki fotoğrafları sırayla (yukarıdan aşağı, soldan sağa) eşleştir
            resimler = sorted(sayfa.get_image_info(xrefs=True), key=lambda i: (round(i["bbox"][1]), i["bbox"][0]))
            for bilgi in resimler:
                x0, y0, x1, y1 = bilgi["bbox"]
                if bilgi["bbox"][2] - bilgi["bbox"][0] < 20 or not bilgi.get("xref"):
                    continue          # logo / dekor değil, fotoğraf boyutunda olanlar
                adaylar = [n for n in numaralar
                           if not n["kullanildi"] and (x0 - 6) <= n["x"] <= (x1 + 6) and 0 <= n["y"] - y1 < 45]
                if not adaylar:
                    continue          # altında numara yok -> öğrenci fotoğrafı değil (örn. alt bilgi logosu)
                hedef = min(adaylar, key=lambda n: n["y"])
                hedef["kullanildi"] = True
                try:
                    ham = belge.extract_image(bilgi["xref"])["image"]
                    resim = ImageOps.exif_transpose(Image.open(io.BytesIO(ham))).convert("RGB")
                except Exception:
                    continue
                fotograflar.append({"okul_no": hedef["no"], "sinif": sinif, "resim": resim})
    finally:
        belge.close()

    if not tum_nolar:
        raise FotoListeHatasi("PDF'te öğrenci numarası bulunamadı. e-Okul'dan alınan 'Fotoğraflı Liste' PDF'ini seçin.")
    return fotograflar, tum_nolar


def fotograflari_kaydet(fotograflar, hedef_klasor, uzerine_yaz=False):
    """Fotoğrafları <okul_no>.jpg olarak kaydeder. Dönüş: (yazilan, atlanan)"""
    os.makedirs(hedef_klasor, exist_ok=True)
    yazilan = atlanan = 0
    for f in fotograflar:
        yol = os.path.join(hedef_klasor, f"{f['okul_no']}.jpg")
        if os.path.exists(yol) and not uzerine_yaz:
            atlanan += 1
            continue
        f["resim"].save(yol, "JPEG", quality=92)
        yazilan += 1
    return yazilan, atlanan


def mevcut_foto_nolari(klasor):
    """Klasörde fotoğrafı bulunan okul numaralarının kümesi (jpg/jpeg/png)."""
    if not klasor or not os.path.isdir(klasor):
        return set()
    nolar = set()
    for ad in os.listdir(klasor):
        kok, ext = os.path.splitext(ad)
        if ext.lower() in (".jpg", ".jpeg", ".png"):
            nolar.add(kok.strip())
    return nolar
