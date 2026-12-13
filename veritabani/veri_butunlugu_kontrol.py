"""
VERI BUTUNLUGU KONTROLU - Akilli Fabrika

MySQL'deki olcum verilerini tek komutla kontrol eder ve rapor yazar.
Elle yapilan "eksik kayit / tekrar kayit" kontrollerini tekrarlanabilir hale getirir.

Kullanim (proje ana klasorunden):
    python veritabani/veri_butunlugu_kontrol.py
    python veritabani/veri_butunlugu_kontrol.py --kod SIM-20261108-232224-214

Cikis kodu:
    0 = kritik hata yok
    1 = kritik hata var (yetim kayit, tekrar, negatif guc, gecersiz seq, bos zorunlu alan)
    2 = veritabanina baglanilamadi

Not: Sira numarasi bosluklari (kayip olcum) raporlanir ama kritik sayilmaz; cunku
calisma surerken son kayitlar henuz gelmemis olabilir. Bosluk varsa inceleyin.
"""

import argparse
import os
import sys
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

PROJE_KOKU = Path(__file__).resolve().parent.parent
load_dotenv(PROJE_KOKU / ".env")

DB_AYARLARI = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "akilli_fabrika"),
    "charset": "utf8mb4",
    "connection_timeout": 5,
}


class Rapor:
    def __init__(self):
        self.satirlar = []  # (seviye, baslik, deger, kritik_mi)

    def ekle(self, seviye, baslik, deger, kritik=False):
        self.satirlar.append((seviye, baslik, deger, kritik))

    def tamam(self, kritik=True):
        print("\n" + "=" * 60)
        print("VERI BUTUNLUGU RAPORU")
        print("=" * 60)

        kritik_hata = 0
        uyari = 0
        for seviye, baslik, deger, kritik_mi in self.satirlar:
            print(f"[{seviye:<6}] {baslik}: {deger}")
            if kritik_mi and deger:
                kritik_hata += 1
            elif seviye == "UYARI" and deger:
                uyari += 1

        print("=" * 60)
        if kritik_hata:
            print(f"SONUC: {kritik_hata} kritik hata var. Veri akisini kontrol edin.")
        else:
            print("SONUC: Kritik veri butunlugu hatasi yok.")
        if uyari:
            print(f"Not: {uyari} uyari maddesi var (kritik degil, inceleyin).")
        print("=" * 60)

        return 1 if (kritik and kritik_hata) else 0


def tek_sayi(cur, sql, params=()):
    cur.execute(sql, params)
    satir = cur.fetchone()
    return list(satir.values())[0] if satir else 0


def kontrol_et(baglanti, kod=None):
    cur = baglanti.cursor(dictionary=True)
    rapor = Rapor()

    sim_id = None
    if kod:
        cur.execute("SELECT id FROM simulations WHERE simulation_code = %s", (kod,))
        satir = cur.fetchone()
        if not satir:
            print(f"[HATA] Simulasyon kodu bulunamadi: {kod}")
            return None
        sim_id = satir["id"]
        filtre = " AND m.simulation_id = %s"
        filtre_p = (sim_id,)
    else:
        filtre = ""
        filtre_p = ()

    # Genel ozet
    rapor.ekle("BILGI", "Toplam olcum", tek_sayi(cur, "SELECT COUNT(*) FROM measurements"))
    rapor.ekle("BILGI", "Toplam simulasyon", tek_sayi(cur, "SELECT COUNT(*) FROM simulations"))
    rapor.ekle("BILGI", "Toplam uyari", tek_sayi(cur, "SELECT COUNT(*) FROM alerts"))
    if kod:
        rapor.ekle("BILGI", f"Filtre (kod)", kod)

    # 1) Yetim kayitlar (FK ihlali)
    rapor.ekle(
        "KRITIK", "Simulasyonsuz olcum",
        tek_sayi(cur,
                 "SELECT COUNT(*) FROM measurements m "
                 "LEFT JOIN simulations s ON s.id = m.simulation_id "
                 f"WHERE s.id IS NULL{filtre}", filtre_p),
        kritik=True,
    )
    rapor.ekle(
        "KRITIK", "Makinesiz olcum",
        tek_sayi(cur,
                 "SELECT COUNT(*) FROM measurements m "
                 "LEFT JOIN machines mc ON mc.id = m.machine_id "
                 f"WHERE mc.id IS NULL{filtre}", filtre_p),
        kritik=True,
    )

    # 2) Tekrar kayit
    rapor.ekle(
        "KRITIK", "Tekrar eden (simulasyon, makine, seq)",
        tek_sayi(cur,
                 "SELECT COUNT(*) FROM ("
                 "  SELECT m.simulation_id, m.machine_id, m.seq, COUNT(*) c"
                 "  FROM measurements m WHERE 1=1" + filtre +
                 "  GROUP BY m.simulation_id, m.machine_id, m.seq HAVING c > 1"
                 ") t", filtre_p),
        kritik=True,
    )

    # 3) Deger araliklari
    rapor.ekle(
        "KRITIK", "Negatif guc (power_kw < 0)",
        tek_sayi(cur, f"SELECT COUNT(*) FROM measurements m WHERE m.power_kw < 0{filtre}", filtre_p),
        kritik=True,
    )
    rapor.ekle(
        "KRITIK", "Gecersiz sira numarasi (seq < 1)",
        tek_sayi(cur, f"SELECT COUNT(*) FROM measurements m WHERE m.seq < 1{filtre}", filtre_p),
        kritik=True,
    )

    # 4) Bos zorunlu alanlar (kolonlar NOT NULL olsa da emniyet icin)
    rapor.ekle(
        "KRITIK", "Bos zorunlu alan",
        tek_sayi(cur,
                 "SELECT COUNT(*) FROM measurements m WHERE "
                 "(m.simulation_id IS NULL OR m.machine_id IS NULL OR m.seq IS NULL "
                 " OR m.ts IS NULL OR m.power_kw IS NULL)"
                 f"{filtre}", filtre_p),
        kritik=True,
    )

    # 5) Zaman tutarliligi
    rapor.ekle(
        "UYARI", "ended_at < started_at olan simulasyon",
        tek_sayi(cur,
                 "SELECT COUNT(*) FROM simulations "
                 "WHERE ended_at IS NOT NULL AND started_at IS NOT NULL "
                 "AND ended_at < started_at"),
    )

    # 6) Sira numarasi bosluklari (kayip olcum)
    cur.execute(
        "SELECT m.simulation_id, mc.machine_code, COUNT(*) adet, MIN(m.seq) ilk, "
        "MAX(m.seq) son, MAX(m.seq) - MIN(m.seq) + 1 - COUNT(*) eksik "
        "FROM measurements m JOIN machines mc ON mc.id = m.machine_id "
        f"WHERE 1=1{filtre} "
        "GROUP BY m.simulation_id, mc.machine_code HAVING eksik > 0 "
        "ORDER BY eksik DESC",
        filtre_p,
    )
    bosluklar = cur.fetchall()
    if bosluklar:
        for b in bosluklar:
            rapor.ekle(
                "UYARI",
                f"Sira boslugu (sim={b['simulation_id']}, {b['machine_code']})",
                f"{b['eksik']} eksik | ilk={b['ilk']} son={b['son']} adet={b['adet']}",
            )
    else:
        rapor.ekle("OK", "Sira boslugu yok", 0)

    # 7) Kullanilmayan tablolar (bilgi)
    rapor.ekle("BILGI", "analyses satiri (kullanilmiyor)",
               tek_sayi(cur, "SELECT COUNT(*) FROM analyses"))
    rapor.ekle("BILGI", "model_results satiri (kullanilmiyor)",
               tek_sayi(cur, "SELECT COUNT(*) FROM model_results"))

    # 8) Makine sayisi
    makine = tek_sayi(cur, "SELECT COUNT(*) FROM machines")
    rapor.ekle("UYARI" if makine != 3 else "OK", "Makine sayisi (3 beklenir)", makine)

    cur.close()
    return rapor


def main():
    parser = argparse.ArgumentParser(description="Akilli Fabrika veri butunlugu kontrolu")
    parser.add_argument("--kod", default=None,
                        help="Yalnizca bu simulasyon kodunu kontrol et (ornek: SIM-...)")
    args = parser.parse_args()

    try:
        baglanti = mysql.connector.connect(**DB_AYARLARI)
    except mysql.connector.Error as hata:
        print(f"[HATA] MySQL'e baglanilamadi: {hata}")
        print(".env dosyasindaki DB_USER / DB_PASSWORD / DB_NAME degerlerini ve "
              "schema.sql'in calistirildigini kontrol edin.")
        return 2

    try:
        rapor = kontrol_et(baglanti, args.kod)
    finally:
        baglanti.close()

    if rapor is None:
        return 2
    return rapor.tamam()


if __name__ == "__main__":
    sys.exit(main())
