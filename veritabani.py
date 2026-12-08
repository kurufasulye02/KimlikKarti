import sqlite3
import pandas as pd
import os
import sys
from contextlib import closing

# EXE'nin çalıştığı gerçek klasörü bul (Geçici _MEIPASS klasörünü değil)
if getattr(sys, 'frozen', False):
    UYGULAMA_DIZINI = os.path.dirname(sys.executable)
else:
    UYGULAMA_DIZINI = os.path.dirname(os.path.abspath(__file__))

DB_ADI = os.path.join(UYGULAMA_DIZINI, "okul_veritabani.db")
SUTUNLAR = ["okul_no", "ad_soyad", "sinif", "tasimali_durum"]

_TABLO_SQL = """
    CREATE TABLE IF NOT EXISTS ogrenciler (
        okul_no TEXT PRIMARY KEY,
        ad_soyad TEXT,
        sinif TEXT,
        tasimali_durum TEXT
    )
"""


_OGRETMEN_SQL = """
    CREATE TABLE IF NOT EXISTS ogretmenler (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ad_soyad TEXT NOT NULL,
        gorev TEXT
    )
"""


def veritabani_olustur():
    """Veritabanını ve tabloyu oluşturur. Eski sürümde pandas'ın 'replace' ile
    birincil anahtarsız bıraktığı tabloyu da otomatik onarır (veri kaybı olmaz)."""
    with closing(sqlite3.connect(DB_ADI)) as conn:
        var = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ogrenciler'").fetchone()
        if var:
            bilgi = conn.execute("PRAGMA table_info(ogrenciler)").fetchall()
            kolonlar = [r[1] for r in bilgi]
            pk_var = any(r[5] for r in bilgi)
            if not pk_var or set(SUTUNLAR) - set(kolonlar):
                ortak = ", ".join(s for s in SUTUNLAR if s in kolonlar)
                conn.execute("ALTER TABLE ogrenciler RENAME TO ogrenciler_eski")
                conn.execute(_TABLO_SQL)
                conn.execute(f"INSERT OR REPLACE INTO ogrenciler ({ortak}) "
                             f"SELECT {ortak} FROM ogrenciler_eski")
                conn.execute("DROP TABLE ogrenciler_eski")
        else:
            conn.execute(_TABLO_SQL)
        conn.execute(_OGRETMEN_SQL)
        conn.commit()


def ogrencileri_kaydet(df: pd.DataFrame):
    """Öğrencileri ekler veya (aynı okul_no varsa) günceller. Diğer kayıtlara dokunmaz."""
    veritabani_olustur()
    satirlar = []
    for _, r in df.iterrows():
        satirlar.append(tuple(
            "" if pd.isna(r.get(s, "")) else str(r.get(s, "")) for s in SUTUNLAR))
    with closing(sqlite3.connect(DB_ADI)) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO ogrenciler (okul_no, ad_soyad, sinif, tasimali_durum) "
            "VALUES (?, ?, ?, ?)", satirlar)
        conn.commit()


def ogrencileri_yukle() -> pd.DataFrame:
    """Veritabanından öğrencileri okur (hepsi metin). Hata olursa boş DataFrame döner."""
    try:
        veritabani_olustur()
        with closing(sqlite3.connect(DB_ADI)) as conn:
            df = pd.read_sql_query("SELECT okul_no, ad_soyad, sinif, tasimali_durum FROM ogrenciler", conn)
        return df.fillna("").astype(str)
    except Exception:
        return pd.DataFrame(columns=SUTUNLAR)


def ogrencileri_sil(okul_nolari):
    """Verilen okul numaralarını veritabanından siler (EXE'nin yanındaki doğru dosyadan)."""
    veritabani_olustur()
    with closing(sqlite3.connect(DB_ADI)) as conn:
        conn.executemany("DELETE FROM ogrenciler WHERE okul_no = ?", [(str(n),) for n in okul_nolari])
        conn.commit()


def veritabani_temizle():
    """Tüm öğrencileri veritabanından siler."""
    veritabani_olustur()
    with closing(sqlite3.connect(DB_ADI)) as conn:
        conn.execute("DELETE FROM ogrenciler")
        conn.commit()


# ----------------------------------------------------------------------
#  ÖĞRETMENLER
# ----------------------------------------------------------------------
def ogretmen_ekle(ad_soyad, gorev=""):
    """Öğretmen ekler, yeni kaydın numarasını (id) döndürür."""
    veritabani_olustur()
    with closing(sqlite3.connect(DB_ADI)) as conn:
        imlec = conn.execute("INSERT INTO ogretmenler (ad_soyad, gorev) VALUES (?, ?)",
                             (ad_soyad.strip(), (gorev or "").strip()))
        conn.commit()
        return imlec.lastrowid


def ogretmen_guncelle(ogretmen_id, ad_soyad, gorev=""):
    veritabani_olustur()
    with closing(sqlite3.connect(DB_ADI)) as conn:
        conn.execute("UPDATE ogretmenler SET ad_soyad = ?, gorev = ? WHERE id = ?",
                     (ad_soyad.strip(), (gorev or "").strip(), int(ogretmen_id)))
        conn.commit()


def ogretmenleri_yukle() -> pd.DataFrame:
    """Sütunlar: id, ad_soyad, gorev (hepsi metin)."""
    try:
        veritabani_olustur()
        with closing(sqlite3.connect(DB_ADI)) as conn:
            df = pd.read_sql_query("SELECT id, ad_soyad, gorev FROM ogretmenler ORDER BY id", conn)
        return df.fillna("").astype(str)
    except Exception:
        return pd.DataFrame(columns=["id", "ad_soyad", "gorev"])


def ogretmenleri_sil(idler):
    veritabani_olustur()
    with closing(sqlite3.connect(DB_ADI)) as conn:
        conn.executemany("DELETE FROM ogretmenler WHERE id = ?", [(int(i),) for i in idler])
        conn.commit()
