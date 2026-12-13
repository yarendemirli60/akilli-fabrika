"""
Veri butunlugu testleri - Akilli Fabrika (1. kisi: MQTT / MySQL)

Iki bolumden olusur:
  1) Subscriber dogrulama mantigi (MQTT'den gelen mesaj kabul/red kurallari)
     - Bu testler veritabani gerektirmez.
  2) Gercek MySQL uzerinde tekrar kayit korumasi ve sira numarasi bosluk tespiti
     - MySQL'e baglanilamazsa atlanir (skip).

Calistirma:
    python -m pytest testler/test_veri_butunlugu.py -v
"""

import importlib.util
import uuid
from datetime import datetime
from pathlib import Path

import mysql.connector
import pytest

PROJE_KOKU = Path(__file__).resolve().parent.parent


def _subscriber_yukle():
    """mqtt/subscriber.py dosyasini paket yapmadan yukler (mqtt/ klasoru paket degil)."""
    yol = PROJE_KOKU / "mqtt" / "subscriber.py"
    spec = importlib.util.spec_from_file_location("akilli_mqtt_subscriber", yol)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


subscriber = _subscriber_yukle()


def _db_available() -> bool:
    try:
        from backend.database import DB_CONFIG

        conn = mysql.connector.connect(**DB_CONFIG)
        conn.close()
        return True
    except mysql.connector.Error:
        return False


db_gerekli = pytest.mark.skipif(not _db_available(), reason="MySQL'e baglanilamadi")


def gecerli_mesaj():
    return {
        "simulation_id": "SIM-TEST",
        "timestamp": "2026-12-13T10:00:00.000",
        "makine_id": "M1",
        "makine_adi": "15 Yıllık Torna",
        "sequence_no": 5,
        "baslangic_saniye": 0.4,
        "bitis_saniye": 0.5,
        "olcum_suresi_saniye": 0.1,
        "faz": "normal_kesme",
        "durum": "working",
        "guc_kw": 19.2,
        "toplam_enerji_kwh": 1.23,
        "tamamlanan_parca": 2,
        "calisma_saniye": 10.0,
        "bosta_saniye": 2.0,
        "ariza_etiketi": 0,
    }


# ------------------------------------------------------------------
# 1) Subscriber dogrulama mantigi
# ------------------------------------------------------------------
def test_gecerli_mesaj_kabul_edilir():
    kayit = subscriber.dogrula(gecerli_mesaj())

    assert kayit["simulation_code"] == "SIM-TEST"
    assert kayit["machine_code"] == "M1"
    assert kayit["seq"] == 5
    assert kayit["power_kw"] == 19.2
    assert kayit["fault_label"] == 0
    assert isinstance(kayit["ts"], datetime)


@pytest.mark.parametrize("alan", subscriber.GEREKLI_ALANLAR)
def test_eksik_alan_reddedilir(alan):
    mesaj = gecerli_mesaj()
    del mesaj[alan]

    with pytest.raises(ValueError):
        subscriber.dogrula(mesaj)


def test_negatif_guc_reddedilir():
    mesaj = gecerli_mesaj()
    mesaj["guc_kw"] = -1.5

    with pytest.raises(ValueError):
        subscriber.dogrula(mesaj)


def test_sequence_no_tam_sayiya_cevrilir():
    mesaj = gecerli_mesaj()
    mesaj["sequence_no"] = "7"

    assert subscriber.dogrula(mesaj)["seq"] == 7


# ------------------------------------------------------------------
# 2) Gercek MySQL: tekrar kayit korumasi + sira boslugu
# ------------------------------------------------------------------
@db_gerekli
def test_tekrar_kayit_ve_sira_boslugu():
    from backend.database import DB_CONFIG

    kod = f"PYTEST-BUTUNLUK-{uuid.uuid4().hex[:8]}"
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor(dictionary=True)
    sim_id = None

    def satir(seq):
        # EKLE_SQL ile ayni sirada 15 alan
        return (
            sim_id, machine_id, seq, datetime.now(), 0.0, 0.1, 0.1,
            "normal_kesme", "working", 19.2, 1.0, 1, 10.0, 2.0, 0,
        )

    try:
        cur.execute("SELECT id FROM machines WHERE machine_code = 'M1'")
        makine = cur.fetchone()
        if not makine:
            pytest.skip("M1 makinesi yok; once schema.sql calistirilmali")
        machine_id = makine["id"]

        cur.execute(
            "INSERT INTO simulations (simulation_code, scenario, started_at) "
            "VALUES (%s, 'test', NOW(3))",
            (kod,),
        )
        sim_id = cur.lastrowid
        conn.commit()

        # Ayni olcum iki kez gonderilir: benzersiz anahtar sayesinde tek satir olmali
        cur.executemany(subscriber.EKLE_SQL, [satir(1), satir(1)])
        conn.commit()
        cur.execute(
            "SELECT COUNT(*) AS n FROM measurements "
            "WHERE simulation_id = %s AND machine_id = %s AND seq = 1",
            (sim_id, machine_id),
        )
        assert cur.fetchone()["n"] == 1, "Tekrar kayit korumasi calismadi"

        # seq 2 eksik birakilip seq 3 eklenir: bosluk tespiti 1 dondurmeli
        cur.execute(subscriber.EKLE_SQL, satir(3))
        conn.commit()
        cur.execute(
            "SELECT COUNT(*) AS adet, MIN(seq) AS ilk, MAX(seq) AS son, "
            "MAX(seq) - MIN(seq) + 1 - COUNT(*) AS eksik "
            "FROM measurements WHERE simulation_id = %s AND machine_id = %s",
            (sim_id, machine_id),
        )
        sonuc = cur.fetchone()
        assert sonuc["adet"] == 2
        assert sonuc["eksik"] == 1, "Sira boslugu tespiti yanlis"

    finally:
        if sim_id is not None:
            cur.execute("DELETE FROM measurements WHERE simulation_id = %s", (sim_id,))
            cur.execute("DELETE FROM simulations WHERE id = %s", (sim_id,))
            conn.commit()
        cur.close()
        conn.close()
