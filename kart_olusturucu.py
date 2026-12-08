# kart_olusturucu.py  --  Yeni tasarım (v2)
#   * Öğle Arası İzin Kartı  : YATAY  (85.6 x 54 mm)  -> A4'e 2x5 = 10 kart
#   * Öğrenci Kimlik Kartı   : DİKEY  (54 x 85.6 mm)  -> A4'e 3x3 =  9 kart
#   * Ziyaretçi Kartı        : DİKEY  (eski görünüm)  -> A4'e 3x3 =  9 kart
import io
import os
import sys
from functools import lru_cache

import qrcode
from PIL import Image, ImageOps
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib.colors import HexColor, Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont

from config import *

# ======================================================================
#  FONT
# ======================================================================
FONT_NORMAL = "Helvetica"
FONT_BOLD = "Helvetica-Bold"


def _temel_yol():
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def _font_kaydet():
    """Türkçe karakter destekleyen ilk fontu (normal+kalın çifti) kaydeder."""
    global FONT_NORMAL, FONT_BOLD
    temel = _temel_yol()
    adaylar = [
        (os.path.join(temel, "assets", "DejaVuSans.ttf"),
         os.path.join(temel, "assets", "DejaVuSans-Bold.ttf")),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for normal, kalin in adaylar:
        if os.path.exists(normal) and os.path.exists(kalin):
            try:
                pdfmetrics.registerFont(TTFont("KartFont", normal))
                pdfmetrics.registerFont(TTFont("KartFont-Bold", kalin))
                FONT_NORMAL, FONT_BOLD = "KartFont", "KartFont-Bold"
                return
            except Exception as e:
                print(f"[UYARI] Font yüklenemedi ({normal}): {e}")
    print("[UYARI] Türkçe destekli font bulunamadı; ş, ğ, İ harfleri bozuk çıkabilir. "
          "assets klasörüne DejaVuSans.ttf ve DejaVuSans-Bold.ttf koyun.")


_font_kaydet()

# ======================================================================
#  RENK YARDIMCILARI
# ======================================================================
KOYU_YAZI = Color(0.10, 0.12, 0.17)
GRI_YAZI = Color(0.42, 0.45, 0.50)
INCE_CIZGI = Color(0.85, 0.87, 0.90)
BEYAZ = Color(1, 1, 1)
SIYAH = Color(0, 0, 0)


def _renk(hex_kod):
    try:
        return HexColor(hex_kod)
    except Exception:
        return HexColor("#3DB3E3")


def _karistir(r1, r2, t):
    return Color(r1.red + (r2.red - r1.red) * t,
                 r1.green + (r2.green - r1.green) * t,
                 r1.blue + (r2.blue - r1.blue) * t)


def _koyulat(renk, t):
    return _karistir(renk, SIYAH, t)


def _acik(renk, t):
    return _karistir(renk, BEYAZ, t)


# ======================================================================
#  ÇİZİM YARDIMCILARI  (konum/ölçüler mm, yazı boyutu pt)
# ======================================================================
def _genislik(metin, font, boyut, aralik=0.0):
    return stringWidth(metin, font, boyut) + aralik * max(len(metin) - 1, 0)


def _kes(metin, font, boyut, max_w_mm, aralik=0.0):
    """Sığmayan metni '...' ile kısaltır."""
    max_pt = max_w_mm * mm
    if _genislik(metin, font, boyut, aralik) <= max_pt:
        return metin
    while len(metin) > 1 and _genislik(metin + "...", font, boyut, aralik) > max_pt:
        metin = metin[:-1]
    return metin.rstrip() + "..."


def _sigdir(metin, font, boyut, max_w_mm, min_boyut=5.0, aralik=0.0):
    """Metni genişliğe sığdırır: önce yazıyı küçültür, olmazsa kısaltır."""
    metin = str(metin)
    max_pt = max_w_mm * mm
    while boyut > min_boyut and _genislik(metin, font, boyut, aralik) > max_pt:
        boyut -= 0.25
    return _kes(metin, font, boyut, max_w_mm, aralik), boyut


def _satirlara_bol(metin, font, boyut, max_w_mm, max_satir=2, min_boyut=5.0):
    """Metni kelime kelime en fazla max_satir satıra böler; gerekirse küçültür."""
    kelimeler = str(metin).split()
    if not kelimeler:
        return [""], boyut
    max_pt = max_w_mm * mm
    b = boyut
    while True:
        satirlar, cur = [], ""
        for k in kelimeler:
            deneme = (cur + " " + k).strip()
            if not cur or stringWidth(deneme, font, b) <= max_pt:
                cur = deneme
            else:
                satirlar.append(cur)
                cur = k
        if cur:
            satirlar.append(cur)
        sigdi = len(satirlar) <= max_satir and all(stringWidth(s, font, b) <= max_pt for s in satirlar)
        if sigdi or b <= min_boyut:
            break
        b -= 0.25
    satirlar = satirlar[:max_satir]
    return [_kes(s, font, b, max_w_mm) for s in satirlar], b


def _yaz(c, x, y, metin, font, boyut, renk, hiza="sol", aralik=0.0, alfa=1.0):
    metin = str(metin)
    w = _genislik(metin, font, boyut, aralik)
    X = x * mm
    if hiza == "orta":
        X -= w / 2
    elif hiza == "sag":
        X -= w
    c.saveState()
    c.setFillColor(renk)
    if alfa < 1:
        c.setFillAlpha(alfa)
    t = c.beginText(X, y * mm)
    t.setFont(font, boyut)
    t.setCharSpace(aralik)
    t.textOut(metin)
    c.drawText(t)
    c.restoreState()


def _dikdortgen(c, x, y, w, h, r=0.0, dolgu=None, cizgi=None, kalinlik=0.4, alfa=1.0):
    c.saveState()
    if dolgu is not None:
        c.setFillColor(dolgu)
        if alfa < 1:
            c.setFillAlpha(alfa)
    if cizgi is not None:
        c.setStrokeColor(cizgi)
        c.setLineWidth(kalinlik)
    if r > 0:
        c.roundRect(x * mm, y * mm, w * mm, h * mm, r * mm,
                    stroke=1 if cizgi is not None else 0, fill=1 if dolgu is not None else 0)
    else:
        c.rect(x * mm, y * mm, w * mm, h * mm,
               stroke=1 if cizgi is not None else 0, fill=1 if dolgu is not None else 0)
    c.restoreState()


def _daire(c, cx, cy, r, dolgu=None, alfa=1.0, cizgi=None, kalinlik=0.4):
    c.saveState()
    if dolgu is not None:
        c.setFillColor(dolgu)
        if alfa < 1:
            c.setFillAlpha(alfa)
    if cizgi is not None:
        c.setStrokeColor(cizgi)
        c.setLineWidth(kalinlik)
    c.circle(cx * mm, cy * mm, r * mm,
             stroke=1 if cizgi is not None else 0, fill=1 if dolgu is not None else 0)
    c.restoreState()


def _cizgi(c, x1, y1, x2, y2, renk, kalinlik=0.4):
    c.saveState()
    c.setStrokeColor(renk)
    c.setLineWidth(kalinlik)
    c.line(x1 * mm, y1 * mm, x2 * mm, y2 * mm)
    c.restoreState()


def _yol_olustur(c, adimlar):
    """adimlar: ('M',x,y) ('L',x,y) ('C',x1,y1,x2,y2,x3,y3)  -- mm"""
    p = c.beginPath()
    for a in adimlar:
        if a[0] == "M":
            p.moveTo(a[1] * mm, a[2] * mm)
        elif a[0] == "L":
            p.lineTo(a[1] * mm, a[2] * mm)
        elif a[0] == "C":
            p.curveTo(*[v * mm for v in a[1:]])
    p.close()
    return p


def _gradyan(c, yol, x0, y0, x1, y1, renk1, renk2):
    c.saveState()
    c.clipPath(yol, stroke=0, fill=0)
    c.linearGradient(x0 * mm, y0 * mm, x1 * mm, y1 * mm, (renk1, renk2), (0, 1), extend=True)
    c.restoreState()


def _kart_klibi(c, w, h, r=3.2):
    p = c.beginPath()
    p.roundRect(0, 0, w * mm, h * mm, r * mm)
    c.clipPath(p, stroke=0, fill=0)


def _kart_cercevesi(c, w, h, r=3.2):
    """Kesim kılavuzu: çok ince gri yuvarlak köşeli çerçeve."""
    c.saveState()
    c.setStrokeColor(Color(0.72, 0.74, 0.78))
    c.setLineWidth(0.3)
    c.roundRect(0, 0, w * mm, h * mm, r * mm, stroke=1, fill=0)
    c.restoreState()


# ======================================================================
#  GÖRSELLER: LOGO, FOTOĞRAF, QR
# ======================================================================
def _meb_logo_yolu():
    yol = os.path.join(_temel_yol(), "assets", "meb_logo.png")
    return yol if os.path.exists(yol) else None


def _gecerli_dosya(yol):
    return bool(yol) and os.path.isfile(yol)


@lru_cache(maxsize=8)
def _logo_kirpilmis(yol, degisim):
    """Logonun etrafındaki saydam/beyaz boşlukları kırpar (PNG baytları döner)."""
    img = Image.open(yol).convert("RGBA")
    alfa = img.getchannel("A")
    if alfa.getextrema()[0] < 250:                       # saydam alan var
        maske = alfa.point(lambda v: 255 if v > 8 else 0)
    else:                                                # opak: beyaza yakın kenarları at
        maske = img.convert("L").point(lambda v: 255 if v < 245 else 0)
    kutu = maske.getbbox()
    if kutu:
        img = img.crop(kutu)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _logo_cipi(c, cx, cy, d, yol, doluluk=0.74, kirp=False):
    """Beyaz yuvarlak zemin üzerine logo yerleştirir.
    doluluk: logonun daire çapına oranı; kirp: logonun kendi iç boşluklarını da kırpar."""
    if not _gecerli_dosya(yol):
        return False
    try:
        if kirp:
            okuyucu = ImageReader(io.BytesIO(_logo_kirpilmis(yol, os.path.getmtime(yol))))
        else:
            okuyucu = ImageReader(yol)
    except Exception:
        return False
    _daire(c, cx, cy, d / 2 + 0.35, dolgu=BEYAZ, alfa=0.35)   # yumuşak hale
    _daire(c, cx, cy, d / 2, dolgu=BEYAZ)
    ic = d * doluluk
    c.drawImage(okuyucu, (cx - ic / 2) * mm, (cy - ic / 2) * mm, width=ic * mm, height=ic * mm,
                preserveAspectRatio=True, anchor="c", mask="auto")
    return True


def _meb_logo_cipi(c, cx, cy, d):
    """Bakanlık logosu: beyaz alan en aza insin diye kırpılıp dairenin neredeyse tamamına yayılır."""
    return _logo_cipi(c, cx, cy, d, _meb_logo_yolu(), doluluk=0.94, kirp=True)


def _foto_bul(okul_no, foto_klasoru):
    if not foto_klasoru or not os.path.isdir(foto_klasoru):
        return None
    okul_no = str(okul_no).strip()
    for ext in (".jpg", ".jpeg", ".png", ".JPG", ".JPEG", ".PNG"):
        yol = os.path.join(foto_klasoru, f"{okul_no}{ext}")
        if os.path.exists(yol):
            return yol
    return None


@lru_cache(maxsize=512)
def _foto_baytlari(yol, w_px, h_px, degisim):
    """Fotoğrafı döndürmeyi düzeltip kutuya DOLDURACAK şekilde kırpar (yüz için üst ağırlıklı)."""
    img = Image.open(yol)
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageOps.fit(img, (w_px, h_px), Image.LANCZOS, centering=(0.5, 0.28))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def _yer_tutucu(c, x, y, w, h):
    """Fotoğraf yoksa gri zemin + basit silüet."""
    _dikdortgen(c, x, y, w, h, dolgu=Color(0.93, 0.94, 0.96))
    cx = x + w / 2
    _daire(c, cx, y + h * 0.58, min(w, h) * 0.17, dolgu=Color(0.78, 0.80, 0.84))
    c.saveState()
    c.setFillColor(Color(0.78, 0.80, 0.84))
    c.ellipse((cx - w * 0.36) * mm, (y - h * 0.22) * mm, (cx + w * 0.36) * mm, (y + h * 0.36) * mm,
              stroke=0, fill=1)
    c.restoreState()


def _foto_alani(c, x, y, w, h, okul_no, ayar, daire=False, r=1.8):
    """Fotoğrafı (yoksa yer tutucuyu) yuvarlatılmış dikdörtgen/daire içine çizer."""
    c.saveState()
    p = c.beginPath()
    if daire:
        p.circle((x + w / 2) * mm, (y + h / 2) * mm, (w / 2) * mm)
    else:
        p.roundRect(x * mm, y * mm, w * mm, h * mm, r * mm)
    c.clipPath(p, stroke=0, fill=0)

    foto = _foto_bul(okul_no, ayar.get("foto_klasoru")) if ayar.get("foto_ekle", True) else None
    cizildi = False
    if foto:
        try:
            veri = _foto_baytlari(foto, int(w * 11.8), int(h * 11.8), os.path.getmtime(foto))
            c.drawImage(ImageReader(io.BytesIO(veri)), x * mm, y * mm, width=w * mm, height=h * mm)
            cizildi = True
        except Exception as e:
            print(f"[UYARI] Fotoğraf okunamadı ({foto}): {e}")
    if not cizildi:
        _yer_tutucu(c, x, y, w, h)
    c.restoreState()


def _qr_okuyucu(veri):
    qr = qrcode.QRCode(version=None, box_size=8, border=0,
                       error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(str(veri))
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    img = getattr(img, "get_image", lambda: img)().convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    return ImageReader(buf)


def _qr_ciz(c, x, y, boyut, okul_no):
    """QR kodu ince çerçeveli beyaz bir kutu içine çizer. (x, y) = kutunun sol alt köşesi."""
    pad = 0.9
    _dikdortgen(c, x - pad, y - pad, boyut + 2 * pad, boyut + 2 * pad, r=1.2,
                dolgu=BEYAZ, cizgi=INCE_CIZGI, kalinlik=0.4)
    try:
        c.drawImage(_qr_okuyucu(okul_no), x * mm, y * mm, width=boyut * mm, height=boyut * mm)
    except Exception as e:
        print(f"[UYARI] QR oluşturulamadı: {e}")


def _imza_blogu(c, merkez_x, cizgi_y, genislik, mudur, ana_renk, isim_boyut=4.8):
    _cizgi(c, merkez_x - genislik / 2, cizgi_y, merkez_x + genislik / 2, cizgi_y, Color(0.35, 0.37, 0.42), 0.4)
    if mudur:
        isim, b = _sigdir(mudur, FONT_BOLD, isim_boyut, genislik + 2, 3.8)
        _yaz(c, merkez_x, cizgi_y - 2.8, isim, FONT_BOLD, b, KOYU_YAZI, "orta")
    _yaz(c, merkez_x, cizgi_y - 5.3, "Okul Müdürü", FONT_NORMAL, 3.7, GRI_YAZI, "orta")


# ======================================================================
#  1) ÖĞLE ARASI İZİN KARTI  (YATAY)
# ======================================================================
def _izin_ciz(c, x, y, ogr, ayar):
    W, H = 85.6, 54.0
    ana = _renk(ayar.get("renk"))
    orta, koyu, acik = _koyulat(ana, 0.12), _koyulat(ana, 0.34), _acik(ana, 0.90)

    c.saveState()
    c.translate(x, y)
    c.saveState()
    _kart_klibi(c, W, H)
    _dikdortgen(c, 0, 0, W, H, dolgu=BEYAZ)

    # ---- Alt şerit (saat / açıklama / imza)
    _dikdortgen(c, 0, 0, W, 10.5, dolgu=acik)
    _dikdortgen(c, 0, 10.5, W, 0.35, dolgu=_acik(ana, 0.55))

    # ---- Eğik başlık bandı
    serit = _yol_olustur(c, [("M", 0, H - 16.4), ("L", W, H - 11.4), ("L", W, H - 12.6), ("L", 0, H - 17.6)])
    c.saveState()
    c.clipPath(serit, stroke=0, fill=0)
    c.setFillColor(_acik(ana, 0.45))
    c.rect(0, 0, W * mm, H * mm, stroke=0, fill=1)
    c.restoreState()

    baslik_yolu = _yol_olustur(c, [("M", 0, H), ("L", W, H), ("L", W, H - 11.4), ("L", 0, H - 16.4)])
    _gradyan(c, baslik_yolu, 0, H, W, H - 14, orta, koyu)
    c.saveState()
    c.clipPath(baslik_yolu, stroke=0, fill=0)
    _daire(c, W - 4, H + 1, 15, dolgu=BEYAZ, alfa=0.09)
    _daire(c, W - 27, H - 15, 9, dolgu=BEYAZ, alfa=0.07)
    _daire(c, 2, H + 4, 10, dolgu=BEYAZ, alfa=0.07)
    c.restoreState()

    # ---- Başlık: logolar + okul adı + kart başlığı
    sol_x = 4.0
    if _meb_logo_cipi(c, 4 + 5.2, H - 7.7, 10.4):
        sol_x = 4 + 10.4 + 2.4
    sag_x = W - 4.0
    if _logo_cipi(c, W - 4 - 4.2, H - 5.4, 8.4, ayar.get("okul_logo_yolu"), doluluk=0.94, kirp=True):
        sag_x = W - 4 - 8.4 - 2.4
    genislik = sag_x - sol_x

    okul, b = _sigdir(ayar.get("okul_adi", VARSAYILAN_OKUL), FONT_BOLD, 8.2, genislik, 5.2)
    _yaz(c, sol_x, H - 6.6, okul, FONT_BOLD, b, BEYAZ)
    altbaslik = ayar.get("baslik", VARSAYILAN_BASLIK)
    if ayar.get("yil"):
        altbaslik += f"  ·  {ayar['yil']}"
    alt, b2 = _sigdir(altbaslik, FONT_BOLD, 4.7, genislik, 3.6, aralik=0.35)
    _yaz(c, sol_x, H - 10.9, alt, FONT_BOLD, b2, BEYAZ, aralik=0.35, alfa=0.92)

    # ---- Fotoğraf
    px, py, pw, ph = 4.0, 12.2, 18.0, 24.0
    _dikdortgen(c, px - 0.7, py - 0.7, pw + 1.4, ph + 1.4, r=2.4, dolgu=ana)
    _foto_alani(c, px, py, pw, ph, ogr["okul_no"], ayar, r=1.8)

    # ---- Öğrenci bilgileri
    bx = 26.2
    sag_sinir = W - 4
    _yaz(c, bx, 35.0, "ADI SOYADI", FONT_BOLD, 3.6, koyu, aralik=0.45)
    ad, b = _sigdir(ogr["ad_soyad"], FONT_BOLD, 9.0, sag_sinir - bx, 5.6)
    _yaz(c, bx, 31.0, ad, FONT_BOLD, b, KOYU_YAZI)
    _cizgi(c, bx, 28.8, sag_sinir, 28.8, INCE_CIZGI, 0.5)

    deger_w = 40.0
    _yaz(c, bx, 26.2, "SINIF", FONT_BOLD, 3.6, koyu, aralik=0.45)
    sinif, b = _sigdir(ogr["sinif"], FONT_BOLD, 7.4, deger_w, 5.0)
    _yaz(c, bx, 22.4, sinif, FONT_BOLD, b, KOYU_YAZI)

    _yaz(c, bx, 17.8, "OKUL NO", FONT_BOLD, 3.6, koyu, aralik=0.45)
    _yaz(c, bx, 14.0, str(ogr["okul_no"]), FONT_BOLD, 7.4, KOYU_YAZI)

    if ayar.get("qr_ekle"):
        _qr_ciz(c, W - 4 - 13.4, 12.2, 13.4, ogr["okul_no"])

    # ---- Alt şerit içeriği
    # saat (saat ikonu + öğle arası saati)
    _daire(c, 6.7, 5.4, 2.1, cizgi=koyu, kalinlik=0.7)
    _cizgi(c, 6.7, 5.4, 6.7, 6.8, koyu, 0.7)
    _cizgi(c, 6.7, 5.4, 7.8, 5.4, koyu, 0.7)
    _yaz(c, 10.4, 7.5, "ÖĞLE ARASI", FONT_BOLD, 3.3, GRI_YAZI, aralik=0.4)
    saat, b = _sigdir(ayar.get("saat", VARSAYILAN_SAAT), FONT_BOLD, 7.6, 23.0, 5.0)
    _yaz(c, 10.4, 3.7, saat, FONT_BOLD, b, koyu)

    # açıklama metni
    _cizgi(c, 35.0, 2.4, 35.0, 8.1, _acik(ana, 0.55), 0.5)
    satirlar, b = _satirlara_bol(ayar.get("alt_yazi", VARSAYILAN_ALT_YAZI), FONT_NORMAL, 3.7, 21.0, 3, 3.0)
    n = len(satirlar)
    for i, s in enumerate(satirlar):
        _yaz(c, 36.6, 5.25 + (n - 1) * 1.25 - i * 2.5 - 0.45, s, FONT_NORMAL, b, Color(0.30, 0.33, 0.38))

    # imza
    _imza_blogu(c, 70.5, 7.4, 22.0, ayar.get("mudur_adi", ""), ana)

    c.restoreState()                 # klibi kaldır
    _kart_cercevesi(c, W, H)
    c.restoreState()                 # translate'i kaldır


# ======================================================================
#  2) ÖĞRENCİ KİMLİK KARTI  (DİKEY)
# ======================================================================
# --- Dikey kartların ortak parçaları (öğrenci / öğretmen / nöbetçi kartı aynı ailedendir) ---
def _dikey_kart(c, x, y, ayar, etiket, govde):
    """Ortak iskelet: dalgalı degrade başlık, logolar, okul adı ve başlık hapı.
    Kartın gövdesini govde(c, W, H, ana, orta, koyu, acik) geri çağrısı çizer."""
    W, H = 54.0, 85.6
    ana = _renk(ayar.get("renk"))
    orta, koyu, acik = _koyulat(ana, 0.12), _koyulat(ana, 0.34), _acik(ana, 0.90)

    c.saveState()
    c.translate(x, y)
    c.saveState()
    _kart_klibi(c, W, H)
    _dikdortgen(c, 0, 0, W, H, dolgu=BEYAZ)

    # ---- Alt renk bandı
    bant = _yol_olustur(c, [("M", 0, 0), ("L", W, 0), ("L", W, 2.2), ("L", 0, 2.2)])
    _gradyan(c, bant, 0, 0, W, 0, koyu, orta)

    # ---- Dalgalı başlık (arkada açık renkli gölge dalga + önde degrade)
    dalga_golge = _yol_olustur(c, [("M", 0, H), ("L", W, H), ("L", W, H - 25.2),
                                   ("C", W * .75, H - 32.5, W * .25, H - 32.5, 0, H - 25.2)])
    c.saveState()
    c.setFillColor(_acik(ana, 0.50))
    c.drawPath(dalga_golge, stroke=0, fill=1)
    c.restoreState()

    dalga = _yol_olustur(c, [("M", 0, H), ("L", W, H), ("L", W, H - 23.0),
                             ("C", W * .75, H - 30.2, W * .25, H - 30.2, 0, H - 23.0)])
    _gradyan(c, dalga, 0, H, W, H - 28, orta, koyu)
    c.saveState()
    c.clipPath(dalga, stroke=0, fill=0)
    _daire(c, W - 3, H - 1, 15, dolgu=BEYAZ, alfa=0.09)
    _daire(c, 2, H - 21, 9, dolgu=BEYAZ, alfa=0.07)
    _daire(c, W / 2, H + 6, 12, dolgu=BEYAZ, alfa=0.05)
    c.restoreState()

    # ---- Logolar + okul adı
    sol_var = _meb_logo_cipi(c, 4 + 4.3, H - 7.6, 8.6)
    sag_var = _logo_cipi(c, W - 4 - 4.3, H - 7.6, 8.6, ayar.get("okul_logo_yolu"), doluluk=0.94, kirp=True)
    ayrilan = 8.6 + 2.2 if (sol_var or sag_var) else 0
    metin_w = W - 8 - 2 * ayrilan
    satirlar, b = _satirlara_bol(ayar.get("okul_adi", VARSAYILAN_OKUL), FONT_BOLD, 7.0, metin_w, 2, 5.0)
    if len(satirlar) == 1:
        _yaz(c, W / 2, H - 8.3, satirlar[0], FONT_BOLD, b, BEYAZ, "orta")
    else:
        _yaz(c, W / 2, H - 6.6, satirlar[0], FONT_BOLD, b, BEYAZ, "orta")
        _yaz(c, W / 2, H - 6.6 - b * 0.42, satirlar[1], FONT_BOLD, b, BEYAZ, "orta")

    # ---- Başlık hapı
    eb = 4.4
    ew = _genislik(etiket, FONT_BOLD, eb, 0.3) / mm
    _dikdortgen(c, W / 2 - (ew + 5) / 2, H - 16.6, ew + 5, 4.6, r=2.3, dolgu=BEYAZ)
    _yaz(c, W / 2, H - 15.1, etiket, FONT_BOLD, eb, koyu, "orta", aralik=0.3)

    govde(c, W, H, ana, orta, koyu, acik)

    c.restoreState()
    _kart_cercevesi(c, W, H)
    c.restoreState()


def _foto_dairesi(c, W, H, ana, foto_no, foto_ayar):
    """Başlığın altında yarı taşan yuvarlak fotoğraf (yoksa silüet)."""
    cx, cy = W / 2, H - 31.4
    _daire(c, cx + 0.3, cy - 0.7, 14.2, dolgu=SIYAH, alfa=0.10)      # gölge
    _daire(c, cx, cy, 14.0, dolgu=BEYAZ)
    _daire(c, cx, cy, 12.9, dolgu=ana)
    _foto_alani(c, cx - 12.2, cy - 12.2, 24.4, 24.4, foto_no, foto_ayar, daire=True)


def _ad_ve_rozet(c, W, ad, rozet, koyu):
    """Ad soyad (en fazla 2 satır) + altında renkli hap (sınıf / görev)."""
    ad_satirlar, b = _satirlara_bol(ad, FONT_BOLD, 9.2, W - 7, 2, 6.2)
    if len(ad_satirlar) == 1:
        _yaz(c, W / 2, 34.6, ad_satirlar[0], FONT_BOLD, b, KOYU_YAZI, "orta")
    else:
        _yaz(c, W / 2, 36.6, ad_satirlar[0], FONT_BOLD, b, KOYU_YAZI, "orta")
        _yaz(c, W / 2, 36.6 - b * 0.43, ad_satirlar[1], FONT_BOLD, b, KOYU_YAZI, "orta")
    metin, sb = _sigdir(rozet, FONT_BOLD, 6.3, W - 10, 4.4)
    sw = _genislik(metin, FONT_BOLD, sb) / mm
    _dikdortgen(c, W / 2 - (sw + 6) / 2, 26.2, sw + 6, 4.5, r=2.25, dolgu=koyu)
    _yaz(c, W / 2, 27.6, metin, FONT_BOLD, sb, BEYAZ, "orta")


def _bilgi_satiri(c, W, bilgiler, koyu):
    """1 veya 2 sütunlu küçük bilgi satırı: [(ETİKET, değer), ...]"""
    if len(bilgiler) == 2:
        merkezler = [15.5, 38.5]
        _cizgi(c, W / 2, 17.9, W / 2, 23.2, INCE_CIZGI, 0.6)
    else:
        merkezler = [W / 2]
    for (etiket, deger), mx in zip(bilgiler, merkezler):
        _yaz(c, mx, 22.2, etiket, FONT_BOLD, 3.4, koyu, "orta", aralik=0.4)
        d, db = _sigdir(str(deger), FONT_BOLD, 7.8, 21, 5.0)
        _yaz(c, mx, 18.7, d, FONT_BOLD, db, KOYU_YAZI, "orta")
    _cizgi(c, 4, 16.4, W - 4, 16.4, INCE_CIZGI, 0.5)


def _alt_bolum(c, W, ayar, qr_veri, ana):
    """Alt kısım: QR (isteğe bağlı) + müdür imza alanı."""
    if ayar.get("qr_ekle"):
        _qr_ciz(c, 5.0, 4.9, 9.8, qr_veri)
        _imza_blogu(c, 36.5, 9.8, 22.0, ayar.get("mudur_adi", ""), ana, 4.4)
    else:
        _imza_blogu(c, W / 2, 9.8, 26.0, ayar.get("mudur_adi", ""), ana, 4.8)


def _kimlik_ciz(c, x, y, ogr, ayar):
    """Öğrenci kimlik kartı."""
    def govde(c, W, H, ana, orta, koyu, acik):
        _foto_dairesi(c, W, H, ana, ogr["okul_no"], ayar)
        _ad_ve_rozet(c, W, ogr["ad_soyad"], ogr["sinif"], koyu)
        _bilgi_satiri(c, W, [("OKUL NO", ogr["okul_no"]), ("GEÇERLİLİK", ayar.get("yil", VARSAYILAN_YIL))], koyu)
        _alt_bolum(c, W, ayar, ogr["okul_no"], ana)
    _dikey_kart(c, x, y, ayar, "ÖĞRENCİ KİMLİK KARTI", govde)


# ======================================================================
#  2b) ÖĞRETMEN KİMLİK KARTI  (DİKEY)
# ======================================================================
def _ogretmen_foto_ayari(ayar):
    """Öğretmen fotoğrafları ayrı klasörde tutulur (öğrenci okul numaralarıyla karışmasın)."""
    a = dict(ayar)
    a["foto_klasoru"] = ayar.get("ogretmen_foto_klasoru", "")
    a["foto_ekle"] = True
    return a


def _ogretmen_ciz(c, x, y, ogr, ayar):
    """ogr: {'id', 'ad_soyad', 'gorev'}"""
    foto_ayar = _ogretmen_foto_ayari(ayar)

    def govde(c, W, H, ana, orta, koyu, acik):
        _foto_dairesi(c, W, H, ana, ogr["id"], foto_ayar)
        _ad_ve_rozet(c, W, ogr["ad_soyad"], ogr.get("gorev") or "Öğretmen", koyu)
        _bilgi_satiri(c, W, [("GEÇERLİLİK", ayar.get("yil", VARSAYILAN_YIL))], koyu)
        _alt_bolum(c, W, ayar, f"OGRT-{ogr['id']}", ana)
    _dikey_kart(c, x, y, ayar, "ÖĞRETMEN KİMLİK KARTI", govde)


# ======================================================================
#  2c) NÖBETÇİ ÖĞRETMEN KARTI  (DİKEY, genel / kişiye bağlı değil)
# ======================================================================
def _nobetci_ciz(c, x, y, ayar):
    def govde(c, W, H, ana, orta, koyu, acik):
        # Fotoğraf yerine kalkan + onay işareti
        cx, cy = W / 2, H - 31.4
        _daire(c, cx + 0.3, cy - 0.7, 14.2, dolgu=SIYAH, alfa=0.10)
        _daire(c, cx, cy, 14.0, dolgu=BEYAZ)
        _daire(c, cx, cy, 12.9, dolgu=ana)
        kalkan = _yol_olustur(c, [("M", cx - 6.5, cy + 6.2), ("L", cx, cy + 8.4), ("L", cx + 6.5, cy + 6.2),
                                  ("L", cx + 6.5, cy + 0.4),
                                  ("C", cx + 6.5, cy - 4.6, cx + 2.6, cy - 7.0, cx, cy - 8.4),
                                  ("C", cx - 2.6, cy - 7.0, cx - 6.5, cy - 4.6, cx - 6.5, cy + 0.4)])
        c.saveState()
        c.setFillColor(BEYAZ)
        c.drawPath(kalkan, stroke=0, fill=1)
        c.setStrokeColor(ana)
        c.setLineWidth(1.5)
        c.setLineCap(1)
        c.setLineJoin(1)
        t = c.beginPath()
        t.moveTo((cx - 3.2) * mm, (cy + 0.1) * mm)
        t.lineTo((cx - 1.0) * mm, (cy - 2.3) * mm)
        t.lineTo((cx + 3.4) * mm, (cy + 3.0) * mm)
        c.drawPath(t, stroke=1, fill=0)
        c.restoreState()

        # Büyük başlık
        _yaz(c, W / 2, 34.6, "NÖBETÇİ", FONT_BOLD, 13.5, KOYU_YAZI, "orta", aralik=0.8)
        _yaz(c, W / 2, 30.0, "ÖĞRETMEN", FONT_BOLD, 8.4, koyu, "orta", aralik=1.6)

        # Elle doldurulacak alanlar (silinebilir kalemle yazılabilsin diye çizgili)
        nobet_yeri = (ayar.get("nobet_yeri") or "").strip()
        alanlar = [("ADI SOYADI", "", 25.8), ("NÖBET YERİ", nobet_yeri, 18.8), ("TARİH", "", 11.8)]
        for etiket, deger, ly in alanlar:
            _yaz(c, 5.5, ly, etiket, FONT_BOLD, 3.4, koyu, aralik=0.45)
            _cizgi(c, 5.5, ly - 4.6, W - 5.5, ly - 4.6, Color(0.55, 0.57, 0.62), 0.45)
            if deger:
                d, db = _sigdir(deger, FONT_BOLD, 7.4, W - 11.5, 5.0)
                _yaz(c, 5.5, ly - 3.3, d, FONT_BOLD, db, KOYU_YAZI)
        if ayar.get("yil"):
            _yaz(c, W / 2, 3.9, f"{ayar['yil']} Eğitim Öğretim Yılı", FONT_NORMAL, 3.6, GRI_YAZI, "orta")
    _dikey_kart(c, x, y, ayar, "NÖBET KARTI", govde)


# ======================================================================
#  3) ZİYARETÇİ KARTI  (DİKEY, eski görünüm)
# ======================================================================
@lru_cache(maxsize=1)
def _beyaz_meb_logo():
    """MEB logosunun beyaz (silüet) halini bellekte üretir; dosya yazmaz."""
    yol = _meb_logo_yolu()
    if not yol:
        return None
    try:
        img = Image.open(yol).convert("RGBA")
        alfa = img.getchannel("A")
        if alfa.getextrema() == (255, 255):      # saydam alan yoksa silüet anlamsız
            return None
        beyaz = Image.new("RGBA", img.size, (255, 255, 255, 0))
        beyaz.putalpha(alfa)
        buf = io.BytesIO()
        beyaz.save(buf, "PNG")
        return buf.getvalue()
    except Exception:
        return None


def _ziyaretci_ciz(c, x, y, numara, ayar):
    kw, kh = KART_GENISLIK, KART_YUKSEKLIK
    ana = _renk(ayar.get("renk", "#D32F2F"))

    c.setStrokeColorRGB(0.75, 0.75, 0.75)
    c.setLineWidth(0.5)
    c.rect(x, y, kw, kh)

    serit_h = 15 * mm
    c.setFillColor(ana)
    c.rect(x, y + kh - serit_h, kw, serit_h, fill=1, stroke=0)

    logo_boyut = 8 * mm
    logo_y = y + kh - serit_h + (serit_h - logo_boyut) / 2
    beyaz = _beyaz_meb_logo()
    okuyucu = ImageReader(io.BytesIO(beyaz)) if beyaz else (
        ImageReader(_meb_logo_yolu()) if _meb_logo_yolu() else None)
    if okuyucu:
        c.drawImage(okuyucu, x + (kw - logo_boyut) / 2, logo_y, width=logo_boyut, height=logo_boyut,
                    preserveAspectRatio=True, mask="auto")

    okul, b = _sigdir(ayar.get("okul_adi", "OKUL ADI"), FONT_BOLD, 7, (kw - 6 * mm) / mm, 4.5)
    c.setFillColorRGB(1, 1, 1)
    c.setFont(FONT_BOLD, b)
    c.drawCentredString(x + kw / 2, y + kh - serit_h + 3 * mm, okul)

    c.setFillColor(ana)
    c.setFont(FONT_BOLD, 22)
    c.drawCentredString(x + kw / 2, y + kh - 45 * mm, "ZİYARETÇİ")

    c.setFillColorRGB(0, 0, 0)
    c.setFont(FONT_BOLD, 14)
    c.drawCentredString(x + kw / 2, y + kh - 58 * mm, f"No: {numara}")

    c.setFillColorRGB(0.2, 0.2, 0.2)
    c.setFont(FONT_NORMAL, 4.5)
    c.drawCentredString(x + kw / 2, y + 6 * mm, "Okulda bulunduğunuz süre boyunca bu kartı")
    c.drawCentredString(x + kw / 2, y + 3.5 * mm, "görünür şekilde takınız. Çıkışta teslim ediniz.")


# ======================================================================
#  A4 YERLEŞİMİ + PDF ÜRETİMİ
# ======================================================================
def _izgara(kw, kh):
    """Kart ölçüsüne göre A4'e sığan sütun/satır sayısını hesaplar, ızgarayı ortalar."""
    sutun = max(1, int((A4_GENISLIK - 2 * SAYFA_KENAR + KART_ARALIK) // (kw + KART_ARALIK)))
    satir = max(1, int((A4_YUKSEKLIK - 2 * SAYFA_KENAR + KART_ARALIK) // (kh + KART_ARALIK)))
    toplam_w = sutun * kw + (sutun - 1) * KART_ARALIK
    toplam_h = satir * kh + (satir - 1) * KART_ARALIK
    x0 = (A4_GENISLIK - toplam_w) / 2
    ust = A4_YUKSEKLIK - (A4_YUKSEKLIK - toplam_h) / 2
    return sutun, satir, x0, ust


def _pdf_yaz(kartlar, kw, kh, ciz, cikti_yolu):
    sutun, satir, x0, ust = _izgara(kw, kh)
    sayfa_basi = sutun * satir
    c = canvas.Canvas(cikti_yolu, pagesize=(A4_GENISLIK, A4_YUKSEKLIK))
    for idx, kart in enumerate(kartlar):
        if idx > 0 and idx % sayfa_basi == 0:
            c.showPage()
        poz = idx % sayfa_basi
        s, r = poz % sutun, poz // sutun
        x = x0 + s * (kw + KART_ARALIK)
        y = ust - (r + 1) * kh - r * KART_ARALIK
        ciz(c, x, y, kart)
    c.save()
    return cikti_yolu


def pdf_uret(ogrenciler, ayarlar, cikti_yolu):
    """Öğle arası izin kartları (yatay)."""
    return _pdf_yaz(ogrenciler, YATAY_GENISLIK, YATAY_YUKSEKLIK,
                    lambda c, x, y, o: _izin_ciz(c, x, y, o, ayarlar), cikti_yolu)


def ogrenci_kimlik_uret(ogrenciler, ayarlar, cikti_yolu):
    """Öğrenci kimlik kartları (dikey)."""
    return _pdf_yaz(ogrenciler, DIKEY_GENISLIK, DIKEY_YUKSEKLIK,
                    lambda c, x, y, o: _kimlik_ciz(c, x, y, o, ayarlar), cikti_yolu)


def ogretmen_kimlik_uret(ogretmenler, ayarlar, cikti_yolu):
    """Öğretmen kimlik kartları (dikey). ogretmenler: [{'id','ad_soyad','gorev'}, ...]"""
    return _pdf_yaz(ogretmenler, DIKEY_GENISLIK, DIKEY_YUKSEKLIK,
                    lambda c, x, y, o: _ogretmen_ciz(c, x, y, o, ayarlar), cikti_yolu)


def nobetci_kart_uret(adet, ayarlar, cikti_yolu):
    """Genel nöbetçi öğretmen kartları (dikey), adet kadar."""
    return _pdf_yaz([None] * adet, DIKEY_GENISLIK, DIKEY_YUKSEKLIK,
                    lambda c, x, y, _: _nobetci_ciz(c, x, y, ayarlar), cikti_yolu)


def ziyaretci_kart_uret(baslangic_no, adet, ayarlar, cikti_yolu):
    """Ziyaretçi kartları (dikey). Numaralar baslangic_no+1'den başlar."""
    numaralar = [baslangic_no + i + 1 for i in range(adet)]
    return _pdf_yaz(numaralar, DIKEY_GENISLIK, DIKEY_YUKSEKLIK,
                    lambda c, x, y, n: _ziyaretci_ciz(c, x, y, n, ayarlar), cikti_yolu)


# ======================================================================
#  CANLI ÖNİZLEME  (gerçek PDF çizimini PNG'ye çevirir -> birebir aynı görüntü)
# ======================================================================
ORNEK_OGRENCI = {"okul_no": "1234", "ad_soyad": "Ayşe Nur ÇELİKÖZ", "sinif": "3. Sınıf / A Şubesi"}
ORNEK_OGRETMEN = {"id": "0", "ad_soyad": "Mehmet Ali YILMAZ", "gorev": "Sınıf Öğretmeni"}


def onizleme_resmi(tip, ayarlar, ogr=None, max_genislik=340, max_yukseklik=250):
    """tip: 'izin' | 'kimlik' | 'ziyaretci' | 'ogretmen' | 'nobetci'  ->  PIL.Image"""
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf       # eski PyMuPDF sürümleri

    ogr = ogr or (ORNEK_OGRETMEN if tip == "ogretmen" else ORNEK_OGRENCI)
    if tip == "izin":
        kw, kh, ciz = YATAY_GENISLIK, YATAY_YUKSEKLIK, lambda c, x, y: _izin_ciz(c, x, y, ogr, ayarlar)
    elif tip == "kimlik":
        kw, kh, ciz = DIKEY_GENISLIK, DIKEY_YUKSEKLIK, lambda c, x, y: _kimlik_ciz(c, x, y, ogr, ayarlar)
    elif tip == "ogretmen":
        kw, kh, ciz = DIKEY_GENISLIK, DIKEY_YUKSEKLIK, lambda c, x, y: _ogretmen_ciz(c, x, y, ogr, ayarlar)
    elif tip == "nobetci":
        kw, kh, ciz = DIKEY_GENISLIK, DIKEY_YUKSEKLIK, lambda c, x, y: _nobetci_ciz(c, x, y, ayarlar)
    else:
        kw, kh, ciz = DIKEY_GENISLIK, DIKEY_YUKSEKLIK, lambda c, x, y: _ziyaretci_ciz(c, x, y, 1, ayarlar)

    pad = 3 * mm
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(kw + 2 * pad, kh + 2 * pad))
    c.setFillColorRGB(0.92, 0.93, 0.95)
    c.rect(0, 0, kw + 2 * pad, kh + 2 * pad, stroke=0, fill=1)
    ciz(c, pad, pad)
    c.save()

    belge = pymupdf.open(stream=buf.getvalue(), filetype="pdf")
    sayfa = belge[0]
    zoom = min(max_genislik / sayfa.rect.width, max_yukseklik / sayfa.rect.height)
    pix = sayfa.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    resim = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    belge.close()
    return resim
