"""
Canlı yapay zekâ analizinin dayanıklılık testleri (veritabanı ve MQTT gerektirmez).

- Sıra numarasında boşluk olunca program durmamalı, süre takibi yeniden başlamalı.
- Çalışma bittiğinde (veri kesildiğinde) açık uyarılar kapatılabilmeli.

Çalıştırma:  python -m pytest testler/test_ai_canli.py -v
"""
import sys
from pathlib import Path

AI_KLASORU = Path(__file__).resolve().parent.parent / "ai"
sys.path.insert(0, str(AI_KLASORU))

from canli_analiz import zaman_asimina_ugrayanlar  # noqa: E402
from tahmin import AnomaliTespit                    # noqa: E402

SIM = "PYTEST-AI"


def olcum(sira, guc, durum="working", makine="M1", sim=SIM):
    """0,1 saniyelik, kesintisiz bir ölçüm (sıra numarası zamanı belirler)."""
    return {
        "simulation_id": sim,
        "sequence_no": sira,
        "timestamp": f"2026-12-13T10:00:{(sira // 10) % 60:02d}.{sira % 10}00",
        "makine_id": makine,
        "durum": durum,
        "guc_kw": guc,
        "baslangic_saniye": round((sira - 1) * 0.1, 3),
        "bitis_saniye": round(sira * 0.1, 3),
        "olcum_suresi_saniye": 0.1,
        "tamamlanan_parca": 0,
    }


def test_arizali_guc_uc_ardisik_olcumde_uyari_acar():
    tespit = AnomaliTespit()
    acilan = []
    for sira in range(1, 6):
        acilan += tespit.degerlendir(olcum(sira, 25.6))["acilan_uyarilar"]   # M1 arızalı kesme gücü
    assert [u["uyari_turu"] for u in acilan] == ["guc_anomalisi"]


def test_sira_boslugu_programi_durdurmaz():
    tespit = AnomaliTespit()
    for sira in range(1, 4):
        tespit.degerlendir(olcum(sira, 19.2))
    # 4-6 numaralı ölçümler hiç gelmedi
    sonuc = tespit.degerlendir(olcum(7, 19.2))
    assert sonuc["atlandi"] is False
    assert sonuc["eksik_olcum"] == 3
    # Sonraki ölçümler normal şekilde işlenmeye devam eder
    assert tespit.degerlendir(olcum(8, 19.2))["eksik_olcum"] == 0


def test_tekrar_gelen_olcum_atlanir():
    tespit = AnomaliTespit()
    tespit.degerlendir(olcum(1, 19.2))
    assert tespit.degerlendir(olcum(1, 19.2))["atlandi"] is True


def test_oturum_kapaninca_acik_uyarilar_kapanir():
    tespit = AnomaliTespit()
    for sira in range(1, 6):
        tespit.degerlendir(olcum(sira, 25.6))
    assert len(tespit.aktif_uyarilar(SIM)) == 1

    kapananlar = tespit.oturumu_kapat(SIM, "2026-12-13T10:05:00.000", "calisma_bitti_veya_veri_kesildi")
    assert [u["uyari_turu"] for u in kapananlar] == ["guc_anomalisi"]
    assert kapananlar[0]["bitis_timestamp"] == "2026-12-13T10:05:00.000"
    assert kapananlar[0]["kapanma_nedeni"] == "calisma_bitti_veya_veri_kesildi"
    assert tespit.aktif_uyarilar(SIM) == []
    assert tespit.oturumu_kapat(SIM, "2026-12-13T10:05:00.000", "x") == []   # ikinci kez: boş


def test_zaman_asimi():
    son_mesaj = {"SIM-A": 100.0, "SIM-B": 108.0}
    assert zaman_asimina_ugrayanlar(son_mesaj, 111.0, sure=10.0) == ["SIM-A"]
    assert zaman_asimina_ugrayanlar(son_mesaj, 105.0, sure=10.0) == []


def test_anomali_skoru_0_1_araliginda():
    tespit = AnomaliTespit()
    normal = tespit.degerlendir(olcum(1, 19.2))            # M1 normal kesme gücü
    assert 0.0 < normal["if_skoru"] < 0.5                  # normal örnek 0,5'in altında

    tespit = AnomaliTespit()
    for sira in range(1, 4):
        sonuc = tespit.degerlendir(olcum(sira, 25.6))      # M1 arızalı kesme gücü
    uyari = sonuc["acilan_uyarilar"][0]
    assert uyari["uyari_turu"] == "guc_anomalisi"
    assert 0.0 < uyari["skor_esigi"] < uyari["anomali_skoru"] <= 1.0
