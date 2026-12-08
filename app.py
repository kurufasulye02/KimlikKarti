import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pandas as pd
import os
import sys
import re
import threading
import urllib.request
import json
import webbrowser
import subprocess
from PIL import Image, ImageOps, ImageTk

from veritabani import (veritabani_olustur, ogrencileri_kaydet, ogrencileri_yukle,
                        ogrencileri_sil, UYGULAMA_DIZINI, ogretmen_ekle, ogretmen_guncelle,
                        ogretmenleri_yukle, ogretmenleri_sil)
from foto_liste import (pdf_fotograflari_oku, fotograflari_kaydet, mevcut_foto_nolari,
                        FotoListeHatasi)
from ayar_islem import ayarlari_yukle, ayarlari_kaydet
from veri_islem import (tasimali_oku, eokul_oku, listeleri_birlestir, sinif_formatla,
                        VeriHatasi, SUTUNLAR)
from kart_olusturucu import (pdf_uret, ziyaretci_kart_uret, ogrenci_kimlik_uret, ogretmen_kimlik_uret,
                             nobetci_kart_uret, onizleme_resmi)

# --- GÜNCELLEME AYARLARI ---
GITHUB_KULLANICI = "hasandede74"
GITHUB_REPO = "KimlikKarti"
MEVCUT_SURUM = "3.0.0"

GOREV_ONERILERI = ["Sınıf Öğretmeni", "Okul Müdürü", "Müdür Başyardımcısı", "Müdür Yardımcısı",
                   "Okul Öncesi Öğretmeni", "Rehber Öğretmen", "Özel Eğitim Öğretmeni",
                   "İngilizce Öğretmeni", "Din Kültürü ve Ahlak Bilgisi Öğretmeni", "Beden Eğitimi Öğretmeni",
                   "Müzik Öğretmeni", "Görsel Sanatlar Öğretmeni", "Bilişim Teknolojileri Öğretmeni"]

ONIZLEME_GEN, ONIZLEME_YUK = 340, 205
ISARET_ACIK, ISARET_KAPALI = "[ X ]", "[  ]"

# Türkçe harfleri sadeleştirip küçültür: "İBRAHİM" aranırken "ibrahim" yazmak yeterli olur
_TR_CEVIR = str.maketrans("çÇğĞıİIöÖşŞüÜ", "ccggiiioossuu")


def katla(metin):
    return str(metin).translate(_TR_CEVIR).lower()


def surum_tuple(surum):
    return tuple(int(p) for p in re.findall(r"\d+", str(surum)))


def guncelleme_kontrol_et():
    """GitHub'daki son sürümü kontrol eder. Ayarlar varsayılan (örnek) ise hiç istek atmaz."""
    if GITHUB_KULLANICI.startswith("github_kullanici") or GITHUB_REPO.startswith("proje_repo"):
        return False, None, None
    url = f"https://api.github.com/repos/{GITHUB_KULLANICI}/{GITHUB_REPO}/releases/latest"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "OgleIzinKarti"})
        with urllib.request.urlopen(req, timeout=5) as response:
            data = json.loads(response.read().decode())
        son_surum = data["tag_name"].lstrip("v")
        if surum_tuple(son_surum) > surum_tuple(MEVCUT_SURUM):
            return True, son_surum, data["html_url"]
    except Exception:
        pass
    return False, None, None


class IzinKartiApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"Kart Oluşturucu - Okul Yönetim Paneli (v{MEVCUT_SURUM})")
        gen = min(1250, self.root.winfo_screenwidth() - 40)
        yuk = min(850, self.root.winfo_screenheight() - 90)
        self.root.geometry(f"{gen}x{yuk}")

        veritabani_olustur()
        self.kayitli_ayarlar = ayarlari_yukle()
        self.veri_df = pd.DataFrame(columns=SUTUNLAR)
        self.foto_klasoru = self.kayitli_ayarlar.get("foto_klasoru", "")
        if self.foto_klasoru and not os.path.isdir(self.foto_klasoru):
            self.foto_klasoru = ""
        self.foto_nolari = mevcut_foto_nolari(self.foto_klasoru)
        self.okul_logo_yolu = self.kayitli_ayarlar.get("okul_logo_yolu", "")

        # Seçimler tabloda değil burada tutulur (arama/filtre yapınca kaybolmaz)
        self.secili = {"izin": set(), "kimlik": set(), "ogretmen": set()}
        self.son_secilen = {"izin": None, "kimlik": None, "ogretmen": None}
        self.ogretmen_df = pd.DataFrame(columns=["id", "ad_soyad", "gorev"])
        self._nobetci_odak = False     # öğretmen sekmesinde önizleme nöbetçi kartını mı göstersin
        self._onizleme_job = None

        self.meb_renkleri = {
            "Okul Öncesi (Pembe)": "#E66CA9", "İlkokul (Açık Mavi)": "#3DB3E3",
            "Ortaokul (Koyu Mavi)": "#0071B9", "Ortaöğretim (Turuncu)": "#F26829",
            "Diğer (Turkuaz)": "#19BBB7", "Ziyaretçi (Kırmızı)": "#D32F2F", "Kimlik (Mor)": "#8E24AA"
        }
        self.ipucu_metni = "Okul No, Ad Soyad, Sınıf, Taşımalı (Evet) veya Fotoğrafsız ile arama yapın..."
        self.ipucu_kimlik = "Okul No, Ad Soyad veya Fotoğrafsız ile arama yapın..."

        self.arayuz_olustur()

        # Kayıtlı liste varsa açılışta otomatik yükle
        self.veritabanindan_yukle(sessiz=True)
        self.ogretmenleri_yenile()
        # Güncelleme kontrolü arka planda (açılışı yavaşlatmaz)
        self._guncelleme_baslat()

    # ------------------------------------------------------------------
    # GÜNCELLEME (arka plan)
    # ------------------------------------------------------------------
    def _guncelleme_baslat(self):
        self._guncelleme_sonucu = None
        self._guncelleme_deneme = 0

        def is_parcacigi():
            self._guncelleme_sonucu = guncelleme_kontrol_et()

        threading.Thread(target=is_parcacigi, daemon=True).start()
        self.root.after(1000, self._guncelleme_bekle)

    def _guncelleme_bekle(self):
        if self._guncelleme_sonucu is None:
            self._guncelleme_deneme += 1
            if self._guncelleme_deneme < 15:
                self.root.after(1000, self._guncelleme_bekle)
            return
        yeni_var, surum, sayfa_linki = self._guncelleme_sonucu
        if yeni_var:
            if messagebox.askyesno("Yeni Güncelleme Mevcut",
                                   f"Yeni sürüm ({surum}) yayınlandı!\n\nİndirme sayfasına gitmek ister misiniz?"):
                webbrowser.open(sayfa_linki)

    # ------------------------------------------------------------------
    # ARAYÜZ
    # ------------------------------------------------------------------
    def arayuz_olustur(self):
        # --- SOL PANEL ---
        sol_panel = tk.Frame(self.root, width=360, bg="#f4f4f4", padx=10, pady=10)
        sol_panel.pack(side=tk.LEFT, fill=tk.Y)
        sol_panel.pack_propagate(False)

        # Butonlar en alta, önizlemenin de altına: küçük ekranda kırpılmasın
        btn_satir = tk.Frame(sol_panel, bg="#f4f4f4")
        btn_satir.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        tk.Button(btn_satir, text="💾 Ayarları Kaydet", bg="#FF9800", fg="white",
                  command=self.ayarlari_kaydet_btn).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        tk.Button(btn_satir, text="ℹ️ Hakkında", bg="#607D8B", fg="white",
                  command=self.hakkinda_penceresi).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        # Önizleme en alta ÖNCE yerleştirilir: ekran küçük olsa bile kırpılmaz
        self.canvas_onizleme = tk.Canvas(sol_panel, width=ONIZLEME_GEN, height=ONIZLEME_YUK, bg="#ECEFF3",
                                         highlightthickness=1, highlightbackground="#ccc")
        self.canvas_onizleme.pack(side=tk.BOTTOM, pady=2)
        tk.Label(sol_panel, text="👁️ Tasarım Önizlemesi", font=("Segoe UI", 10, "bold"),
                 bg="#f4f4f4").pack(side=tk.BOTTOM, anchor="w", pady=(4, 0))

        tk.Label(sol_panel, text="⚙️ Genel Ayarlar", font=("Segoe UI", 12, "bold"), bg="#f4f4f4").pack(pady=(0, 4))

        self.ent_okul = self._etiket_input(sol_panel, "Okul Adı:", self.kayitli_ayarlar.get("okul_adi", "Hasandede İlkokulu"))
        self.ent_mudur = self._etiket_input(sol_panel, "Okul Müdürü Adı:", self.kayitli_ayarlar.get("mudur_adi", "Orhan ALKAN"))
        self.ent_yil = self._etiket_input(sol_panel, "Eğitim Yılı:", self.kayitli_ayarlar.get("yil", "2026-2027"))
        self.ent_saat = self._etiket_input(sol_panel, "Öğle Arası Saati:", self.kayitli_ayarlar.get("saat", "12.00 - 13.00"))

        # RENK SEÇİMİ
        tk.Label(sol_panel, text="🎨 Kurum / Kart Rengi:", bg="#f4f4f4").pack(anchor="w", pady=(5, 2))
        self.cmb_renk = ttk.Combobox(sol_panel, values=list(self.meb_renkleri.keys()), state="readonly")
        kayitli_renk = self.kayitli_ayarlar.get("renk", "İlkokul (Açık Mavi)")
        self.cmb_renk.set(kayitli_renk if kayitli_renk in self.meb_renkleri else "İlkokul (Açık Mavi)")
        self.cmb_renk.pack(fill=tk.X, pady=(0, 5))
        self.cmb_renk.bind("<<ComboboxSelected>>", self.onizleme_guncelle)

        # LOGO YÜKLEME
        tk.Label(sol_panel, text="🏫 Okul Logosu:", bg="#f4f4f4").pack(anchor="w", pady=(2, 0))
        tk.Button(sol_panel, text="Logo Yükle", command=self.logo_sec).pack(fill=tk.X, pady=(0, 2))
        self.lbl_logo = tk.Label(sol_panel, text="Logo seçilmedi", fg="gray", bg="#f4f4f4", font=("Segoe UI", 8))
        self.lbl_logo.pack(anchor="w")
        if self.okul_logo_yolu:
            if os.path.isfile(self.okul_logo_yolu):
                self.lbl_logo.config(text=f"Seçildi: {os.path.basename(self.okul_logo_yolu)}", fg="green")
            else:
                self.okul_logo_yolu = ""

        # QR KOD
        self.var_qr = tk.BooleanVar(value=self.kayitli_ayarlar.get("qr_ekle", False))
        tk.Checkbutton(sol_panel, text="QR Kod Ekle (İzin ve Kimlik)", variable=self.var_qr, bg="#f4f4f4",
                       command=self.onizleme_guncelle).pack(anchor="w", pady=(5, 0))


        # --- SAĞ PANEL (Sekmeler) ---
        sag_panel = tk.Frame(self.root, padx=10, pady=10)
        sag_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        self.notebook = ttk.Notebook(sag_panel)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.tab_izin = tk.Frame(self.notebook)
        self.notebook.add(self.tab_izin, text="🚪 Öğle Arası İzin Kartı")
        self.arayuz_izin_karti(self.tab_izin)

        self.tab_ziyaretci = tk.Frame(self.notebook)
        self.notebook.add(self.tab_ziyaretci, text="🤝 Ziyaretçi Kartı")
        self.arayuz_ziyaretci_karti(self.tab_ziyaretci)

        self.tab_kimlik = tk.Frame(self.notebook)
        self.notebook.add(self.tab_kimlik, text="🎓 Öğrenci Kimlik Kartı")
        self.arayuz_kimlik_karti(self.tab_kimlik)

        self.tab_ogretmen = tk.Frame(self.notebook)
        self.notebook.add(self.tab_ogretmen, text="👤 Öğretmen / Nöbetçi Kartı")
        self.arayuz_ogretmen_karti(self.tab_ogretmen)

        self.notebook.bind("<<NotebookTabChanged>>", self.onizleme_guncelle)
        self.onizleme_guncelle()

    # ------------------------------------------------------------------
    # CANLI ÖNİZLEME  (PDF'e giden çizimin birebir aynısı)
    # ------------------------------------------------------------------
    def _aktif_tip(self):
        try:
            return ("izin", "ziyaretci", "kimlik", "ogretmen")[self.notebook.index(self.notebook.select())]
        except Exception:
            return "izin"

    def onizleme_planla(self, event=None):
        """Yazı yazarken her tuşta değil, kısa bir bekleme sonrası yeniler."""
        if self._onizleme_job:
            self.root.after_cancel(self._onizleme_job)
        self._onizleme_job = self.root.after(300, self.onizleme_guncelle)

    def onizleme_guncelle(self, event=None):
        self._onizleme_job = None
        if not hasattr(self, "canvas_onizleme") or not hasattr(self, "notebook"):
            return
        tip = self._aktif_tip()
        ogr = None
        if tip in ("izin", "kimlik") and self.son_secilen.get(tip) is not None and not self.veri_df.empty:
            satir = self.veri_df[self.veri_df["okul_no"] == self.son_secilen[tip]]
            if not satir.empty:
                r = satir.iloc[0]
                ogr = {"okul_no": r["okul_no"], "ad_soyad": r["ad_soyad"], "sinif": r["sinif"]}
        elif tip == "ogretmen":
            if self._nobetci_odak:
                tip = "nobetci"
            elif self.son_secilen.get("ogretmen") is not None and not self.ogretmen_df.empty:
                satir = self.ogretmen_df[self.ogretmen_df["id"] == self.son_secilen["ogretmen"]]
                if not satir.empty:
                    r = satir.iloc[0]
                    ogr = {"id": r["id"], "ad_soyad": r["ad_soyad"], "gorev": r["gorev"]}
        self.canvas_onizleme.delete("all")
        try:
            resim = onizleme_resmi(tip, self._kart_ayarlari(), ogr, ONIZLEME_GEN - 6, ONIZLEME_YUK - 6)
            self.onizleme_img = ImageTk.PhotoImage(resim)
            self.canvas_onizleme.create_image(ONIZLEME_GEN // 2, ONIZLEME_YUK // 2, image=self.onizleme_img)
        except ImportError:
            self.canvas_onizleme.create_text(ONIZLEME_GEN // 2, ONIZLEME_YUK // 2, justify="center", fill="#888",
                                             text="Önizleme için PyMuPDF gerekli:\npip install pymupdf")
        except Exception as e:
            self.canvas_onizleme.create_text(ONIZLEME_GEN // 2, ONIZLEME_YUK // 2, justify="center", fill="#c00",
                                             width=ONIZLEME_GEN - 20, text=f"Önizleme oluşturulamadı:\n{e}")

    def _kart_ayarlari(self):
        """Hem önizleme hem PDF için aynı ayar sözlüğü."""
        return {
            "okul_adi": self.ent_okul.get().strip(), "mudur_adi": self.ent_mudur.get().strip(),
            "yil": self.ent_yil.get().strip(), "saat": self.ent_saat.get().strip(),
            "baslik": "ÖĞLE ARASI ÇIKIŞ İZİN KARTI",
            "alt_yazi": "Velisinin izniyle öğle arasında okuldan çıkabilir.",
            "renk": self.meb_renkleri.get(self.cmb_renk.get(), "#3DB3E3"),
            "qr_ekle": self.var_qr.get(),
            "foto_ekle": True, "foto_klasoru": self.foto_klasoru,
            "okul_logo_yolu": self.okul_logo_yolu,
            "ogretmen_foto_klasoru": self._ogretmen_foto_klasoru(),
            "nobet_yeri": self.ent_nobet_yeri.get().strip() if hasattr(self, "ent_nobet_yeri") else "",
        }

    # ------------------------------------------------------------------
    # SEKME 1: İZİN KARTI
    # ------------------------------------------------------------------
    def arayuz_izin_karti(self, parent):
        veri_islem_frame = tk.Frame(parent, bg="#f9f9f9", bd=1, relief="solid", padx=5, pady=5)
        veri_islem_frame.pack(fill=tk.X, pady=(5, 10))

        tk.Label(veri_islem_frame, text="📁 Veri İşlemleri", font=("Segoe UI", 9, "bold"), bg="#f9f9f9").pack(anchor="w")

        satir1 = tk.Frame(veri_islem_frame, bg="#f9f9f9")
        satir1.pack(fill=tk.X, pady=(2, 2))
        tk.Button(satir1, text="Taşımalı Excel Yükle", bg="#2196F3", fg="white", command=self.tasimali_yukle).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(satir1, text="E-Okul Listesi Yükle", bg="#2196F3", fg="white", command=self.eokul_yukle).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(satir1, text="Fotoğraf Klasörü Seç", bg="#9E9E9E", fg="white", command=self.foto_sec).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        satir2 = tk.Frame(veri_islem_frame, bg="#f9f9f9")
        satir2.pack(fill=tk.X, pady=(2, 2))
        tk.Button(satir2, text="💾 Kayıtlı Listeyi Yükle", bg="#4CAF50", fg="white", command=self.veritabanindan_yukle).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        tk.Button(satir2, text="📷 Fotoğraflı Liste (PDF) Yükle", bg="#6D4C41", fg="white", command=self.foto_liste_yukle).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        self.lbl_durum = tk.Label(veri_islem_frame, text="Liste bekleniyor...", fg="gray", font=("Segoe UI", 8, "italic"), bg="#f9f9f9")
        self.lbl_durum.pack(anchor="e")

        ust_frame = tk.Frame(parent)
        ust_frame.pack(fill=tk.X, pady=5)

        tk.Label(ust_frame, text="Öğrenci Seçimi ve Manuel Ekleme", font=("Segoe UI", 11, "bold")).pack(side=tk.LEFT)
        self.lbl_secili_izin = tk.Label(ust_frame, text="Seçili: 0", fg="#555", font=("Segoe UI", 9))
        self.lbl_secili_izin.pack(side=tk.LEFT, padx=10)

        btn_frame = tk.Frame(ust_frame)
        btn_frame.pack(side=tk.RIGHT)
        tk.Button(btn_frame, text="☑ Tümünü Seç", command=lambda: self.tumunu_sec("izin")).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="☐ Temizle", command=lambda: self.secimi_temizle("izin")).pack(side=tk.LEFT, padx=2)
        tk.Button(btn_frame, text="🗑️ Seçili Öğrencileri Sil", bg="#f44336", fg="white", command=self.ogrenci_sil).pack(side=tk.LEFT, padx=5)
        tk.Button(btn_frame, text="+ Manuel Ekle", bg="#009688", fg="white", command=self.manuel_ekle).pack(side=tk.LEFT)

        arama_frame = tk.Frame(parent, pady=5)
        arama_frame.pack(fill=tk.X)
        tk.Label(arama_frame, text="🔍 Ara:").pack(side=tk.LEFT)

        self.ent_arama = tk.Entry(arama_frame, fg="gray")
        self.ent_arama.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        self.ent_arama.insert(0, self.ipucu_metni)
        self.ent_arama.bind("<FocusIn>", lambda e: self._ipucu_temizle(self.ent_arama, self.ipucu_metni))
        self.ent_arama.bind("<FocusOut>", lambda e: self._ipucu_geri_getir(self.ent_arama, self.ipucu_metni))
        self.ent_arama.bind("<KeyRelease>", self.arama_yap)

        # Alt buton ÖNCE yerleştirilir; tablo kalan alanı doldurur
        alt_pdf_frame = tk.Frame(parent)
        alt_pdf_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=10)
        tk.Button(alt_pdf_frame, text="🖨️ Seçili Öğrencilerin İzin Kartlarını PDF Yap", bg="#4CAF50", fg="white",
                  font=("Segoe UI", 11, "bold"), command=lambda: self.pdf_olustur("izin")).pack(expand=True)

        tablo_cerceve = tk.Frame(parent)
        tablo_cerceve.pack(fill=tk.BOTH, expand=True)
        self.tablo = ttk.Treeview(tablo_cerceve, columns=("Sec", "No", "Ad Soyad", "Sınıf", "Taşımalı", "Foto"), show="headings", height=14)
        self.tablo.heading("Sec", text="Seç")
        self.tablo.heading("No", text="Okul No")
        self.tablo.heading("Ad Soyad", text="Adı Soyadı")
        self.tablo.heading("Sınıf", text="Sınıfı")
        self.tablo.heading("Taşımalı", text="Taşımalı")
        self.tablo.heading("Foto", text="Fotoğraf")

        self.tablo.column("Sec", width=50, anchor="center")
        self.tablo.column("No", width=80, anchor="center")
        self.tablo.column("Ad Soyad", width=200)
        self.tablo.column("Sınıf", width=150)
        self.tablo.column("Taşımalı", width=70, anchor="center")
        self.tablo.column("Foto", width=70, anchor="center")

        scrollbar = ttk.Scrollbar(tablo_cerceve, orient=tk.VERTICAL, command=self.tablo.yview)
        self.tablo.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tablo.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tablo.bind("<Double-1>", lambda e: self.satir_degistir(e, "izin"))
        self.tablo.bind("<space>", lambda e: self.secili_satirlari_degistir("izin"))

    # ------------------------------------------------------------------
    # SEKME 2: ZİYARETÇİ KARTI
    # ------------------------------------------------------------------
    def arayuz_ziyaretci_karti(self, parent):
        tk.Label(parent, text="Ziyaretçi Kartı Oluşturma", font=("Segoe UI", 14, "bold")).pack(pady=(20, 10))
        bilgi_frame = tk.Frame(parent, bg="#f9f9f9", padx=20, pady=20, relief="groove", borderwidth=2)
        bilgi_frame.pack(pady=10)
        tk.Label(bilgi_frame, text="Kaç adet ziyaretçi kartı basmak istiyorsunuz?", font=("Segoe UI", 11), bg="#f9f9f9").pack(pady=5)
        self.ent_ziyaretci_adet = tk.Entry(bilgi_frame, font=("Segoe UI", 14), width=10, justify="center")
        self.ent_ziyaretci_adet.pack(pady=10)
        self.ent_ziyaretci_adet.insert(0, "1")
        tk.Button(bilgi_frame, text="🖨️ Ziyaretçi Kartlarını PDF Yap", bg="#D32F2F", fg="white", font=("Segoe UI", 11, "bold"), command=lambda: self.pdf_olustur("ziyaretci")).pack(pady=10)

    # ------------------------------------------------------------------
    # SEKME 3: KİMLİK KARTI
    # ------------------------------------------------------------------
    def arayuz_kimlik_karti(self, parent):
        tk.Label(parent, text="Öğrenci Kimlik Kartı Oluşturma", font=("Segoe UI", 14, "bold")).pack(pady=(10, 5))
        tk.Label(parent, text="Listeden çift tıklayarak seçim yapın.", font=("Segoe UI", 10), fg="gray").pack(pady=5)

        arama_frame = tk.Frame(parent, pady=5)
        arama_frame.pack(fill=tk.X)
        tk.Label(arama_frame, text="🔍 Ara:").pack(side=tk.LEFT)

        self.ent_arama_kimlik = tk.Entry(arama_frame, fg="gray")
        self.ent_arama_kimlik.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=10)
        self.ent_arama_kimlik.insert(0, self.ipucu_kimlik)
        self.ent_arama_kimlik.bind("<FocusIn>", lambda e: self._ipucu_temizle(self.ent_arama_kimlik, self.ipucu_kimlik))
        self.ent_arama_kimlik.bind("<FocusOut>", lambda e: self._ipucu_geri_getir(self.ent_arama_kimlik, self.ipucu_kimlik))
        self.ent_arama_kimlik.bind("<KeyRelease>", self.arama_yap_kimlik)

        secim_frame = tk.Frame(parent)
        secim_frame.pack(fill=tk.X, pady=(0, 4))
        tk.Button(secim_frame, text="☑ Tümünü Seç", command=lambda: self.tumunu_sec("kimlik")).pack(side=tk.LEFT, padx=2)
        tk.Button(secim_frame, text="☐ Temizle", command=lambda: self.secimi_temizle("kimlik")).pack(side=tk.LEFT, padx=2)
        self.lbl_secili_kimlik = tk.Label(secim_frame, text="Seçili: 0", fg="#555", font=("Segoe UI", 9))
        self.lbl_secili_kimlik.pack(side=tk.LEFT, padx=10)

        tk.Button(parent, text="🖨️ Seçili Öğrencilerin Kimlik Kartlarını PDF Yap", bg="#8E24AA", fg="white",
                  font=("Segoe UI", 11, "bold"), command=lambda: self.pdf_olustur("kimlik")).pack(side=tk.BOTTOM, fill=tk.X, pady=10)

        tablo_cerceve = tk.Frame(parent)
        tablo_cerceve.pack(fill=tk.BOTH, expand=True)
        self.tablo_kimlik = ttk.Treeview(tablo_cerceve, columns=("Sec", "No", "Ad Soyad", "Sınıf", "Foto"), show="headings", height=8)
        self.tablo_kimlik.heading("Sec", text="Seç")
        self.tablo_kimlik.heading("No", text="Okul No")
        self.tablo_kimlik.heading("Ad Soyad", text="Adı Soyadı")
        self.tablo_kimlik.heading("Sınıf", text="Sınıfı")
        self.tablo_kimlik.heading("Foto", text="Fotoğraf")

        self.tablo_kimlik.column("Sec", width=50, anchor="center")
        self.tablo_kimlik.column("No", width=80, anchor="center")
        self.tablo_kimlik.column("Ad Soyad", width=200)
        self.tablo_kimlik.column("Sınıf", width=150)
        self.tablo_kimlik.column("Foto", width=70, anchor="center")

        scrollbar = ttk.Scrollbar(tablo_cerceve, orient=tk.VERTICAL, command=self.tablo_kimlik.yview)
        self.tablo_kimlik.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.tablo_kimlik.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tablo_kimlik.bind("<Double-1>", lambda e: self.satir_degistir(e, "kimlik"))
        self.tablo_kimlik.bind("<space>", lambda e: self.secili_satirlari_degistir("kimlik"))

    # ------------------------------------------------------------------
    # SEKME 4: ÖĞRETMEN KİMLİK KARTI + NÖBETÇİ ÖĞRETMEN KARTI
    # ------------------------------------------------------------------
    def arayuz_ogretmen_karti(self, parent):
        tk.Label(parent, text="Öğretmen Kimlik Kartı", font=("Segoe UI", 14, "bold")).pack(pady=(10, 2))
        tk.Label(parent, text="Öğretmenleri ekleyin, çift tıklayarak seçin. (Fotoğraflar programa kopyalanır.)",
                 font=("Segoe UI", 9), fg="gray").pack()

        # Alttan yukarı sırayla yerleştirilir: nöbetçi kutusu, PDF butonu, sonra tablo
        nobetci = tk.LabelFrame(parent, text=" 🛡️ Nöbetçi Öğretmen Kartı (genel, kişiye bağlı değil) ",
                                font=("Segoe UI", 9, "bold"), padx=10, pady=6)
        nobetci.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 6))
        tk.Label(nobetci, text="Nöbet Yeri (boş bırakılırsa elle yazılır):").pack(side=tk.LEFT)
        self.ent_nobet_yeri = tk.Entry(nobetci, width=24)
        self.ent_nobet_yeri.pack(side=tk.LEFT, padx=(6, 12))
        tk.Label(nobetci, text="Adet:").pack(side=tk.LEFT)
        self.ent_nobetci_adet = tk.Entry(nobetci, width=5, justify="center")
        self.ent_nobetci_adet.insert(0, "9")
        self.ent_nobetci_adet.pack(side=tk.LEFT, padx=(4, 12))
        tk.Button(nobetci, text="🖨️ Nöbetçi Kartlarını PDF Yap", bg="#EF6C00", fg="white",
                  font=("Segoe UI", 10, "bold"), command=self.nobetci_pdf_olustur).pack(side=tk.RIGHT)
        for e in (self.ent_nobet_yeri, self.ent_nobetci_adet):
            e.bind("<FocusIn>", self._nobetci_onizle)
            e.bind("<KeyRelease>", self._nobetci_onizle)

        tk.Button(parent, text="🖨️ Seçili Öğretmenlerin Kimlik Kartlarını PDF Yap", bg="#00897B", fg="white",
                  font=("Segoe UI", 11, "bold"), command=self.ogretmen_pdf_olustur).pack(side=tk.BOTTOM, fill=tk.X, pady=6)

        ust = tk.Frame(parent)
        ust.pack(fill=tk.X, pady=(8, 4))
        tk.Button(ust, text="+ Öğretmen Ekle", bg="#009688", fg="white",
                  command=lambda: self.ogretmen_formu()).pack(side=tk.LEFT, padx=2)
        tk.Button(ust, text="✏️ Düzenle", command=self.ogretmen_duzenle).pack(side=tk.LEFT, padx=2)
        tk.Button(ust, text="🗑️ Seçilileri Sil", bg="#f44336", fg="white",
                  command=self.ogretmen_sil).pack(side=tk.LEFT, padx=2)
        self.lbl_secili_ogretmen = tk.Label(ust, text="Seçili: 0", fg="#555", font=("Segoe UI", 9))
        self.lbl_secili_ogretmen.pack(side=tk.LEFT, padx=10)
        tk.Button(ust, text="☐ Temizle", command=lambda: self.secimi_temizle("ogretmen")).pack(side=tk.RIGHT, padx=2)
        tk.Button(ust, text="☑ Tümünü Seç", command=lambda: self.tumunu_sec("ogretmen")).pack(side=tk.RIGHT, padx=2)

        cerceve = tk.Frame(parent)
        cerceve.pack(fill=tk.BOTH, expand=True)
        self.tablo_ogretmen = ttk.Treeview(cerceve, columns=("Sec", "Ad Soyad", "Görev", "Foto"), show="headings", height=8)
        for kol, baslik, gen, hiza in (("Sec", "Seç", 50, "center"), ("Ad Soyad", "Adı Soyadı", 230, "w"),
                                       ("Görev", "Görevi", 250, "w"), ("Foto", "Fotoğraf", 70, "center")):
            self.tablo_ogretmen.heading(kol, text=baslik)
            self.tablo_ogretmen.column(kol, width=gen, anchor=hiza)
        sb = ttk.Scrollbar(cerceve, orient=tk.VERTICAL, command=self.tablo_ogretmen.yview)
        self.tablo_ogretmen.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tablo_ogretmen.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tablo_ogretmen.bind("<Double-1>", lambda e: self.satir_degistir(e, "ogretmen"))
        self.tablo_ogretmen.bind("<space>", lambda e: self.secili_satirlari_degistir("ogretmen"))
        self.tablo_ogretmen.bind("<ButtonRelease-1>", self._ogretmen_tikla)

    def _nobetci_onizle(self, event=None):
        self._nobetci_odak = True
        self.onizleme_planla()

    def _ogretmen_tikla(self, event):
        """Tek tıklanan öğretmenin kartını önizlemede göster."""
        iid = self.tablo_ogretmen.identify_row(event.y)
        if iid:
            self.son_secilen["ogretmen"] = iid
            self._nobetci_odak = False
            self.onizleme_planla()

    # --- Fotoğraf yolları (öğretmen fotoğrafları öğrenci fotoğraflarından ayrı klasörde)
    def _ogretmen_foto_klasoru(self):
        return os.path.join(UYGULAMA_DIZINI, "ogretmen_fotograflari")

    def _ogretmen_foto_yolu(self, ogretmen_id):
        return os.path.join(self._ogretmen_foto_klasoru(), f"{ogretmen_id}.jpg")

    def _ogretmen_foto_kaydet(self, ogretmen_id, kaynak):
        os.makedirs(self._ogretmen_foto_klasoru(), exist_ok=True)
        img = ImageOps.exif_transpose(Image.open(kaynak)).convert("RGB")
        img.thumbnail((700, 900))
        img.save(self._ogretmen_foto_yolu(ogretmen_id), "JPEG", quality=92)

    # --- Liste
    def ogretmenleri_yenile(self):
        self.ogretmen_df = ogretmenleri_yukle()
        mevcut = set(self.ogretmen_df["id"])
        self.secili["ogretmen"] &= mevcut
        if self.son_secilen["ogretmen"] not in mevcut:
            self.son_secilen["ogretmen"] = None
        tablo = self.tablo_ogretmen
        for i in tablo.get_children():
            tablo.delete(i)
        for _, r in self.ogretmen_df.iterrows():
            foto = "✔ Var" if os.path.exists(self._ogretmen_foto_yolu(r["id"])) else "✘ Yok"
            isaret = ISARET_ACIK if r["id"] in self.secili["ogretmen"] else ISARET_KAPALI
            tablo.insert("", tk.END, iid=r["id"], values=(isaret, r["ad_soyad"], r["gorev"], foto))
        self._secim_sayisi_guncelle()
        self.onizleme_planla()

    # --- Ekle / düzenle formu
    def ogretmen_formu(self, kayit=None):
        pencere = tk.Toplevel(self.root)
        pencere.title("Öğretmen Düzenle" if kayit else "Öğretmen Ekle")
        pencere.geometry("380x330")
        pencere.resizable(False, False)
        pencere.grab_set()

        tk.Label(pencere, text="Adı Soyadı:").pack(pady=(14, 2))
        ent_ad = tk.Entry(pencere, width=38)
        ent_ad.pack()

        tk.Label(pencere, text="Görevi (listeden seçin veya yazın):").pack(pady=(10, 2))
        cmb_gorev = ttk.Combobox(pencere, values=GOREV_ONERILERI, width=35)
        cmb_gorev.pack()

        tk.Label(pencere, text="Fotoğraf:").pack(pady=(10, 2))
        secilen_foto = {"yol": None}
        lbl_foto = tk.Label(pencere, text="Seçilmedi", fg="gray", font=("Segoe UI", 8))

        def foto_sec():
            yol = filedialog.askopenfilename(parent=pencere, filetypes=[("Resim", "*.jpg *.jpeg *.png")])
            if yol:
                secilen_foto["yol"] = yol
                lbl_foto.config(text=f"Seçildi: {os.path.basename(yol)}", fg="green")

        tk.Button(pencere, text="Fotoğraf Seç", command=foto_sec).pack()
        lbl_foto.pack()

        if kayit:
            ent_ad.insert(0, kayit["ad_soyad"])
            cmb_gorev.set(kayit["gorev"])
            if os.path.exists(self._ogretmen_foto_yolu(kayit["id"])):
                lbl_foto.config(text="Mevcut fotoğraf var (değiştirmek için yenisini seçin)", fg="#555")

        def kaydet():
            ad = ent_ad.get().strip()
            if not ad:
                messagebox.showerror("Hata", "Ad Soyad zorunludur.", parent=pencere)
                return
            try:
                if kayit:
                    ogretmen_id = kayit["id"]
                    ogretmen_guncelle(ogretmen_id, ad, cmb_gorev.get())
                else:
                    ogretmen_id = ogretmen_ekle(ad, cmb_gorev.get())
                if secilen_foto["yol"]:
                    self._ogretmen_foto_kaydet(ogretmen_id, secilen_foto["yol"])
            except Exception as e:
                messagebox.showerror("Hata", f"Kaydedilemedi:\n{e}", parent=pencere)
                return
            self.son_secilen["ogretmen"] = str(ogretmen_id)
            self._nobetci_odak = False
            pencere.destroy()
            self.ogretmenleri_yenile()

        tk.Button(pencere, text="Kaydet", bg="#4CAF50", fg="white", command=kaydet).pack(pady=16)

    def ogretmen_duzenle(self):
        secili = self.tablo_ogretmen.selection()
        if len(secili) != 1:
            messagebox.showwarning("Uyarı", "Düzenlemek için tabloda tek bir öğretmene tıklayın (satır vurgulansın).")
            return
        satir = self.ogretmen_df[self.ogretmen_df["id"] == secili[0]]
        if not satir.empty:
            self.ogretmen_formu(satir.iloc[0].to_dict())

    def ogretmen_sil(self):
        idler = sorted(self.secili["ogretmen"], key=int)
        if not idler:
            messagebox.showwarning("Uyarı", "Silmek istediğiniz öğretmenleri çift tıklayarak seçin.")
            return
        if not messagebox.askyesno("Emin misiniz?", f"Seçili {len(idler)} öğretmen kalıcı olarak silinecek. Onaylıyor musunuz?"):
            return
        ogretmenleri_sil(idler)
        for i in idler:
            try:
                os.remove(self._ogretmen_foto_yolu(i))
            except OSError:
                pass
        self.secili["ogretmen"] -= set(idler)
        self.ogretmenleri_yenile()

    # --- PDF
    def ogretmen_pdf_olustur(self):
        secili = self.secili["ogretmen"]
        if self.ogretmen_df.empty or not secili:
            messagebox.showwarning("Uyarı", "Lütfen tablodan en az bir öğretmen seçin.")
            return
        kayitlar = self.ogretmen_df[self.ogretmen_df["id"].isin(secili)].to_dict("records")
        yol = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                           initialfile="ogretmen_kimlik_kartlari.pdf")
        if yol:
            try:
                ogretmen_kimlik_uret(kayitlar, self._kart_ayarlari(), yol)
                messagebox.showinfo("Başarılı", f"Öğretmen kimlik kartları kaydedildi ({len(kayitlar)} adet):\n{yol}")
            except Exception as e:
                messagebox.showerror("PDF Hatası", str(e))

    def nobetci_pdf_olustur(self):
        adet_str = self.ent_nobetci_adet.get().strip()
        if not adet_str.isdigit() or not (0 < int(adet_str) <= 500):
            messagebox.showerror("Hata", "Adet 1 ile 500 arasında bir sayı olmalı.")
            return
        yol = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                           initialfile="nobetci_ogretmen_kartlari.pdf")
        if yol:
            try:
                nobetci_kart_uret(int(adet_str), self._kart_ayarlari(), yol)
                messagebox.showinfo("Başarılı", f"{adet_str} adet nöbetçi öğretmen kartı kaydedildi:\n{yol}")
            except Exception as e:
                messagebox.showerror("PDF Hatası", str(e))

    # ------------------------------------------------------------------
    # HAKKINDA PENCERESİ
    # ------------------------------------------------------------------
    def hakkinda_penceresi(self):
        pencere = tk.Toplevel(self.root)
        pencere.title("Hakkında - Okul Kart Oluşturucu")
        pencere.geometry("500x450")
        pencere.resizable(False, False)
        pencere.grab_set()

        tk.Label(pencere, text="🎒 Okul Kart Oluşturucu", font=("Segoe UI", 16, "bold"), fg="#2E8B57").pack(pady=(20, 5))
        tk.Label(pencere, text=f"Sürüm: {MEVCUT_SURUM}", font=("Segoe UI", 10), fg="gray").pack(pady=(0, 15))

        aciklama = """
        Bu program, okul yöneticileri ve öğretmenlerin ihtiyaç duyduğu 
        okul kartlarını hızlı ve pratik bir şekilde oluşturup PDF olarak 
        kaydetmelerini sağlar.

        • İzin, ziyaretçi, öğrenci kimlik, öğretmen kimlik ve nöbetçi öğretmen kartları.
        • E-Okul ve Taşımalı Excel listeleri ile tam uyumludur.
        • Manuel öğrenci ekleme ve silme özelliği vardır.
        • Verileriniz yerel veritabanında (SQLite) güvenle saklanır.
        • MEB kurum renkleri ve logolar desteklenir.
        
        GitHub: github.com/hasandede74/KimlikKarti
        """
        tk.Label(pencere, text=aciklama, font=("Segoe UI", 9), justify="left", wraplength=450).pack(pady=10)

        btn_frame = tk.Frame(pencere)
        btn_frame.pack(pady=20)

        def readme_ac():
            base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
            readme_yolu = os.path.join(base_path, "README.md")
            if not os.path.exists(readme_yolu):
                readme_yolu = "README.md"

            if os.path.exists(readme_yolu):
                if os.name == 'nt':
                    os.startfile(readme_yolu)
                else:
                    subprocess.call(('xdg-open' if sys.platform.startswith('linux') else 'open', readme_yolu))
            else:
                messagebox.showinfo("Bilgi", "README.md dosyası bulunamadı. Lütfen dosyanın programla aynı dizinde olduğundan emin olun.")

        tk.Button(btn_frame, text="📄 README Dosyasını Aç", bg="#2196F3", fg="white", command=readme_ac).pack(side=tk.LEFT, padx=10)
        tk.Button(btn_frame, text="Kapat", bg="#9E9E9E", fg="white", command=pencere.destroy).pack(side=tk.LEFT, padx=10)

    # ------------------------------------------------------------------
    # YARDIMCI FONKSİYONLAR
    # ------------------------------------------------------------------
    def _etiket_input(self, parent, etiket, varsayilan):
        tk.Label(parent, text=etiket, bg="#f4f4f4").pack(anchor="w")
        ent = tk.Entry(parent)
        ent.insert(0, varsayilan)
        ent.pack(fill=tk.X, pady=(0, 4))
        ent.bind("<KeyRelease>", self.onizleme_planla)
        return ent

    def _ipucu_temizle(self, entry, ipucu):
        if entry.get() == ipucu:
            entry.delete(0, tk.END)
            entry.config(fg="black")

    def _ipucu_geri_getir(self, entry, ipucu):
        if not entry.get():
            entry.insert(0, ipucu)
            entry.config(fg="gray")

    def _arama_kelimesi(self, entry, ipucu):
        kelime = entry.get()
        return "" if kelime == ipucu else kelime.strip()

    def _filtrele(self, kelime):
        """Tüm sütunlarda (Türkçe harf duyarsız, regex'siz) arama yapar."""
        df = self.veri_df
        if df.empty or not kelime:
            return df
        foto = df["okul_no"].map(lambda n: "fotoğraflı" if n in self.foto_nolari else "fotoğrafsız")
        metin = (df.astype(str).agg(" ".join, axis=1) + " " + foto).map(katla)
        return df[metin.str.contains(katla(kelime), regex=False)]

    # ------------------------------------------------------------------
    # TABLO + SEÇİM YÖNETİMİ  (seçimler self.secili içinde, satır kimliği = okul_no)
    # ------------------------------------------------------------------
    def _tablo_doldur(self, tablo, tip, df):
        for i in tablo.get_children():
            tablo.delete(i)
        secili = self.secili[tip]
        for _, row in df.iterrows():
            no = str(row["okul_no"])
            isaret = ISARET_ACIK if no in secili else ISARET_KAPALI
            foto = "✔ Var" if no in self.foto_nolari else "✘ Yok"
            if tip == "izin":
                degerler = (isaret, no, row["ad_soyad"], row["sinif"], row.get("tasimali_durum", ""), foto)
            else:
                degerler = (isaret, no, row["ad_soyad"], row["sinif"], foto)
            tablo.insert("", tk.END, iid=no, values=degerler)
        self._secim_sayisi_guncelle()

    def arama_yap(self, event=None):
        kelime = self._arama_kelimesi(self.ent_arama, self.ipucu_metni)
        self._tablo_doldur(self.tablo, "izin", self._filtrele(kelime))

    def arama_yap_kimlik(self, event=None):
        kelime = self._arama_kelimesi(self.ent_arama_kimlik, self.ipucu_kimlik)
        self._tablo_doldur(self.tablo_kimlik, "kimlik", self._filtrele(kelime))

    def tablolari_yenile(self):
        """Her iki tabloyu, arama kutularındaki mevcut filtreyle yeniden doldurur."""
        self.arama_yap()
        self.arama_yap_kimlik()

    def _secim_sayisi_guncelle(self):
        if hasattr(self, "lbl_secili_izin"):
            self.lbl_secili_izin.config(text=f"Seçili: {len(self.secili['izin'])}")
        if hasattr(self, "lbl_secili_kimlik"):
            self.lbl_secili_kimlik.config(text=f"Seçili: {len(self.secili['kimlik'])}")
        if hasattr(self, "lbl_secili_ogretmen"):
            self.lbl_secili_ogretmen.config(text=f"Seçili: {len(self.secili['ogretmen'])}")

    def _tablo_al(self, tip):
        return {"izin": self.tablo, "kimlik": self.tablo_kimlik, "ogretmen": self.tablo_ogretmen}[tip]

    def _isaretle(self, tip, no, secili_mi):
        tablo = self._tablo_al(tip)
        if secili_mi:
            self.secili[tip].add(no)
            self.son_secilen[tip] = no
        else:
            self.secili[tip].discard(no)
            if self.son_secilen[tip] == no:
                self.son_secilen[tip] = next(iter(self.secili[tip]), None)
        if tablo.exists(no):
            tablo.set(no, "Sec", ISARET_ACIK if secili_mi else ISARET_KAPALI)

    def satir_degistir(self, event, tip):
        """Çift tıklanan satırın (veya vurgulu satırların) seçimini tersine çevirir."""
        tablo = self._tablo_al(tip)
        iid = tablo.identify_row(event.y)
        if not iid:
            return
        hedefler = tablo.selection() if iid in tablo.selection() else (iid,)
        yeni = iid not in self.secili[tip]
        for h in hedefler:
            self._isaretle(tip, h, yeni)
        if tip == "ogretmen":
            self._nobetci_odak = False
        self._secim_sayisi_guncelle()
        self.onizleme_planla()

    def secili_satirlari_degistir(self, tip):
        tablo = self._tablo_al(tip)
        hedefler = tablo.selection()
        if not hedefler:
            return
        yeni = hedefler[0] not in self.secili[tip]
        for h in hedefler:
            self._isaretle(tip, h, yeni)
        self._secim_sayisi_guncelle()
        self.onizleme_planla()

    def tumunu_sec(self, tip):
        """Tabloda o an GÖRÜNEN (filtrelenmiş) tüm satırları seçer."""
        for iid in self._tablo_al(tip).get_children():
            self._isaretle(tip, iid, True)
        self._secim_sayisi_guncelle()
        self.onizleme_planla()

    def secimi_temizle(self, tip):
        for iid in list(self.secili[tip]):
            self._isaretle(tip, iid, False)
        self.son_secilen[tip] = None
        self._secim_sayisi_guncelle()
        self.onizleme_planla()

    def _secili_ogrencileri_al(self, tip):
        if self.veri_df.empty or not self.secili[tip]:
            return []
        df = self.veri_df[self.veri_df["okul_no"].isin(self.secili[tip])]
        return df[["okul_no", "ad_soyad", "sinif"]].to_dict("records")

    # ------------------------------------------------------------------
    # ÖĞRENCİ SİL / EKLE
    # ------------------------------------------------------------------
    def ogrenci_sil(self):
        secilenler = sorted(self.secili["izin"])
        if not secilenler:
            messagebox.showwarning("Uyarı", "Lütfen silmek istediğiniz öğrencileri tablodan seçin.")
            return
        if not messagebox.askyesno("Emin misiniz?", f"Seçili {len(secilenler)} öğrenci kalıcı olarak silinecek. Onaylıyor musunuz?"):
            return
        ogrencileri_sil(secilenler)
        self.veri_df = self.veri_df[~self.veri_df["okul_no"].isin(secilenler)].reset_index(drop=True)
        for tip in ("izin", "kimlik"):
            self.secili[tip] -= set(secilenler)
            if self.son_secilen[tip] in secilenler:
                self.son_secilen[tip] = None
        self.tablolari_yenile()
        self.onizleme_planla()
        messagebox.showinfo("Başarılı", "Seçili öğrenciler silindi.")

    def manuel_ekle(self):
        pencere = tk.Toplevel(self.root)
        pencere.title("Manuel Öğrenci Ekle")
        pencere.geometry("320x320")
        pencere.grab_set()

        tk.Label(pencere, text="Okul No:").pack(pady=(10, 2))
        ent_no = tk.Entry(pencere)
        ent_no.pack()

        tk.Label(pencere, text="Adı Soyadı:").pack(pady=2)
        ent_ad = tk.Entry(pencere)
        ent_ad.pack()

        tk.Label(pencere, text="Sınıfı:").pack(pady=2)
        ent_sinif = tk.Entry(pencere)
        ent_sinif.pack()

        tk.Label(pencere, text="Taşımalı Durumu:").pack(pady=2)
        cmb_tasimali = ttk.Combobox(pencere, values=["Evet", "Hayır"], state="readonly")
        cmb_tasimali.set("Hayır")
        cmb_tasimali.pack()

        def kaydet():
            no = ent_no.get().strip()
            ad = ent_ad.get().strip()
            sinif = sinif_formatla(ent_sinif.get().strip())
            tasimali = cmb_tasimali.get()

            if not no or not ad:
                messagebox.showerror("Hata", "Okul No ve Ad Soyad zorunludur.", parent=pencere)
                return
            if not self.veri_df.empty and (self.veri_df["okul_no"] == no).any():
                if not messagebox.askyesno("Kayıt Mevcut", f"{no} numaralı öğrenci zaten listede.\nBilgileri güncellensin mi?", parent=pencere):
                    return

            yeni_kayit = pd.DataFrame([{"okul_no": no, "ad_soyad": ad, "sinif": sinif, "tasimali_durum": tasimali}])
            self.veri_df = listeleri_birlestir(self.veri_df, yeni_kayit)
            ogrencileri_kaydet(self.veri_df)
            self.tablolari_yenile()
            pencere.destroy()
            messagebox.showinfo("Başarılı", f"{ad} listeye eklendi.")

        tk.Button(pencere, text="Kaydet", bg="#4CAF50", fg="white", command=kaydet).pack(pady=20)

    # ------------------------------------------------------------------
    # DOSYA / VERİ YÜKLEME
    # ------------------------------------------------------------------
    def logo_sec(self):
        dosya = filedialog.askopenfilename(filetypes=[("Resim", "*.png *.jpg *.jpeg")])
        if dosya:
            self.okul_logo_yolu = dosya
            self.lbl_logo.config(text=f"Seçildi: {os.path.basename(dosya)}", fg="green")
            self.onizleme_guncelle()

    def _liste_ekle(self, yeni_df):
        self.veri_df = listeleri_birlestir(self.veri_df, yeni_df)
        self.tablolari_yenile()
        ogrencileri_kaydet(self.veri_df)
        self._durum_guncelle()

    def tasimali_yukle(self):
        dosya = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx *.xls")])
        if not dosya:
            return
        try:
            self._liste_ekle(tasimali_oku(dosya))
        except Exception as e:
            messagebox.showerror("Hata", str(e))

    def eokul_yukle(self):
        dosya = filedialog.askopenfilename(filetypes=[("Excel", "*.xls *.xlsx")])
        if not dosya:
            return
        try:
            self._liste_ekle(eokul_oku(dosya))
        except Exception as e:
            messagebox.showerror("Hata", str(e))

    def veritabanindan_yukle(self, sessiz=False):
        df = ogrencileri_yukle()
        if df.empty:
            if not sessiz:
                messagebox.showwarning("Uyarı", "Veritabanında kayıtlı öğrenci bulunamadı.")
            return
        self.veri_df = df
        for tip in ("izin", "kimlik"):
            self.secili[tip] &= set(df["okul_no"])
        self.tablolari_yenile()
        self._durum_guncelle()

    def _durum_guncelle(self):
        n = len(self.veri_df)
        if not n:
            self.lbl_durum.config(text="Liste bekleniyor...", fg="gray")
            return
        metin = f"✅ {n} öğrenci listelendi"
        if self.foto_klasoru:
            var = sum(1 for no in self.veri_df["okul_no"] if no in self.foto_nolari)
            metin += f"  •  Fotoğraf: {var}/{n}"
        self.lbl_durum.config(text=metin, fg="green")

    def foto_yenile(self):
        """Foto klasörünü yeniden tarar; tabloları, sayacı ve önizlemeyi günceller."""
        self.foto_nolari = mevcut_foto_nolari(self.foto_klasoru)
        self.tablolari_yenile()
        self._durum_guncelle()
        self.onizleme_planla()

    def foto_liste_yukle(self):
        """e-Okul 'Fotoğraflı Liste' PDF'lerinden fotoğrafları <okul_no>.jpg olarak aktarır."""
        dosyalar = filedialog.askopenfilenames(title="Fotoğraflı Liste PDF dosyalarını seçin",
                                               filetypes=[("PDF", "*.pdf")])
        if not dosyalar:
            return
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            fotolar, tum_nolar = {}, set()
            for dosya in dosyalar:
                liste, nolar = pdf_fotograflari_oku(dosya)
                tum_nolar |= nolar
                for f in liste:
                    fotolar[f["okul_no"]] = f          # aynı no iki listede varsa sonuncusu geçerli
        except FotoListeHatasi as e:
            self.root.config(cursor="")
            messagebox.showerror("Hata", str(e))
            return
        except Exception as e:
            self.root.config(cursor="")
            messagebox.showerror("Hata", f"Liste okunurken sorun oluştu:\n{e}")
            return
        self.root.config(cursor="")

        if not fotolar:
            messagebox.showinfo("Bilgi", "Seçilen PDF'lerde fotoğraf bulunamadı (hiçbir öğrencinin fotoğrafı yok).")
            return

        # Klasör seçilmemişse programın yanında 'fotograflar' klasörü kullanılır
        if not self.foto_klasoru:
            self.foto_klasoru = os.path.join(UYGULAMA_DIZINI, "fotograflar")
            self.kayitli_ayarlar["foto_klasoru"] = self.foto_klasoru
            ayarlari_kaydet(self.kayitli_ayarlar)

        mevcut = mevcut_foto_nolari(self.foto_klasoru)
        cakisan = len(mevcut & set(fotolar))
        uzerine_yaz = False
        if cakisan:
            cevap = messagebox.askyesnocancel(
                "Mevcut Fotoğraflar",
                f"{cakisan} öğrencinin fotoğrafı klasörde zaten var.\n\n"
                "Evet: Üzerine yaz (yeni listeyle güncelle)\n"
                "Hayır: Mevcutları koru, sadece eksikleri ekle\n"
                "İptal: Hiçbir şey yapma")
            if cevap is None:
                return
            uzerine_yaz = cevap
        try:
            yazilan, atlanan = fotograflari_kaydet(list(fotolar.values()), self.foto_klasoru, uzerine_yaz)
        except Exception as e:
            messagebox.showerror("Hata", f"Fotoğraflar kaydedilemedi:\n{e}")
            return

        self.foto_yenile()
        fotosuz_liste = len(tum_nolar - set(fotolar))
        mesaj = f"{yazilan} fotoğraf aktarıldı"
        if atlanan:
            mesaj += f" ({atlanan} mevcut fotoğraf korundu)"
        mesaj += f".\nPDF'te {fotosuz_liste} öğrencinin fotoğrafı yok."
        if not self.veri_df.empty:
            eksik = sum(1 for no in self.veri_df["okul_no"] if no not in self.foto_nolari)
            mesaj += f"\nÖğrenci listenizde fotoğrafı olmayan: {eksik}"
        mesaj += f"\n\nKlasör: {self.foto_klasoru}"
        messagebox.showinfo("Başarılı", mesaj)

    def foto_sec(self):
        klasor = filedialog.askdirectory()
        if klasor:
            self.foto_klasoru = klasor
            self.foto_yenile()

    def ayarlari_kaydet_btn(self):
        yeni_ayarlar = self.kayitli_ayarlar.copy()
        yeni_ayarlar.update({
            "okul_adi": self.ent_okul.get(), "mudur_adi": self.ent_mudur.get(),
            "yil": self.ent_yil.get(), "saat": self.ent_saat.get(),
            "renk": self.cmb_renk.get(),
            "qr_ekle": self.var_qr.get(),
            "okul_logo_yolu": self.okul_logo_yolu,
            "foto_klasoru": self.foto_klasoru,
        })
        yeni_ayarlar.pop("sablon", None)      # eski "Klasik/Modern" ayarı artık yok
        ayarlari_kaydet(yeni_ayarlar)
        self.kayitli_ayarlar = yeni_ayarlar
        messagebox.showinfo("Başarılı", "Ayarlarınız kaydedildi.")

    # ------------------------------------------------------------------
    # PDF ÜRETİMİ
    # ------------------------------------------------------------------
    def pdf_olustur(self, kart_tipi):
        if kart_tipi in ("izin", "kimlik"):
            secilenler = self._secili_ogrencileri_al(kart_tipi)
            if not secilenler:
                messagebox.showwarning("Uyarı", "Lütfen tablodan en az bir öğrenci seçin.")
                return
            if self.foto_klasoru:
                fotosuz = [o for o in secilenler if o["okul_no"] not in self.foto_nolari]
                if fotosuz and not messagebox.askyesno(
                        "Fotoğrafı Olmayan Öğrenci",
                        f"Seçili {len(fotosuz)} öğrencinin fotoğrafı yok; kartlarında boş silüet çıkacak.\n\nYine de devam edilsin mi?"):
                    return
            ad, uret = (("izin_kartlari.pdf", pdf_uret) if kart_tipi == "izin"
                        else ("kimlik_kartlari.pdf", ogrenci_kimlik_uret))
            kayit_yolu = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile=ad)
            if kayit_yolu:
                try:
                    uret(secilenler, self._kart_ayarlari(), kayit_yolu)
                    etiket = "İzin" if kart_tipi == "izin" else "Kimlik"
                    messagebox.showinfo("Başarılı", f"{etiket} kartları kaydedildi ({len(secilenler)} adet):\n{kayit_yolu}")
                except Exception as e:
                    messagebox.showerror("PDF Hatası", str(e))

        elif kart_tipi == "ziyaretci":
            adet_str = self.ent_ziyaretci_adet.get().strip()
            if not adet_str.isdigit() or int(adet_str) <= 0:
                messagebox.showerror("Hata", "Lütfen geçerli bir sayı giriniz.")
                return
            adet = int(adet_str)
            son_no = int(self.kayitli_ayarlar.get("son_ziyaretci_no", 0) or 0)
            baslangic_no = son_no
            if son_no > 0:
                cevap = messagebox.askyesno("Hafıza", f"Daha önce en son {son_no} numaralı kart basılmış.\nKaldığınız yerden devam edilsin mi?")
                if not cevap:
                    baslangic_no = 0
            kayit_yolu = filedialog.asksaveasfilename(defaultextension=".pdf", filetypes=[("PDF", "*.pdf")], initialfile="ziyaretci_kartlari.pdf")
            if kayit_yolu:
                try:
                    ziyaretci_kart_uret(baslangic_no, adet, self._kart_ayarlari(), kayit_yolu)
                    yeni_son_no = baslangic_no + adet
                    self.kayitli_ayarlar["son_ziyaretci_no"] = yeni_son_no
                    ayarlari_kaydet(self.kayitli_ayarlar)
                    messagebox.showinfo("Başarılı", f"{adet} adet Ziyaretçi Kartı kaydedildi.\nSon numara: {yeni_son_no}")
                except Exception as e:
                    messagebox.showerror("PDF Hatası", str(e))


if __name__ == "__main__":
    root = tk.Tk()
    app = IzinKartiApp(root)
    root.mainloop()
