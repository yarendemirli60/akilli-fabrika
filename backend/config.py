"""
Backend ayarları ve makine sabitleri.

Makine sabitleri, makine mühendisliği şartnamesindeki Tablo 1 ve Tablo 2'den
ve veritabani/schema.sql içindeki başlangıç verisinden alınmıştır.
Uyarı eşikleri bu sabitlerden hesaplanır; böylece "eşik neden bu değer?"
sorusunun cevabı her zaman bir formüle dayanır.
"""

# Tablo 1: 42CrMo4 şaft işlemede net kesme gücü (kW)
P_CUT_NORMAL_KW = 11.52   # keskin takım
P_CUT_FAULTY_KW = 16.13   # aşınmış takım

# Tablo 2: tezgah bazlı sabitler (machine_code -> değerler)
# cut_s_per_part: bir parçadaki toplam kesme süresi (Tablo 3: iki kesme fazı).
# Tek aynalı tezgahlarda her kesme fazı 157.08 s, çift aynalıda 78.54 s.
MACHINE_CONSTANTS = {
    "M1": {"p_idle_kw": 3.2, "efficiency": 0.72, "sigma_active_normal": 0.60, "cut_s_per_part": 2 * 157.08},
    "M2": {"p_idle_kw": 1.1, "efficiency": 0.90, "sigma_active_normal": 0.13, "cut_s_per_part": 2 * 157.08},
    "M3": {"p_idle_kw": 4.2, "efficiency": 0.86, "sigma_active_normal": 0.35, "cut_s_per_part": 2 * 78.54},
}

# Tablo 3: her parçada üç boşta fazı var (başlangıç, ara, bitiş), her biri 15 s
IDLE_S_PER_PART = 3 * 15.0


def expected_cutting_power_kw(machine_code: str) -> float:
    """Normal kesmede şebekeden beklenen toplam güç: P_boşta + P_c / η"""
    c = MACHINE_CONSTANTS[machine_code]
    return c["p_idle_kw"] + P_CUT_NORMAL_KW / c["efficiency"]


def high_power_threshold_kw(machine_code: str) -> float:
    """
    Yüksek güç eşiği = beklenen normal kesme gücü + 3σ.
    Normal dağılımda ölçümlerin ~%99.7'si bu sınırın altında kalır,
    bu yüzden eşiği aşmak gürültüden çok gerçek bir sorunu işaret eder.
    """
    c = MACHINE_CONSTANTS[machine_code]
    return expected_cutting_power_kw(machine_code) + 3 * c["sigma_active_normal"]


def expected_energy_per_part_kwh(machine_code: str) -> float:
    """
    Arızasız bir parçanın beklenen enerjisi (kWh):
        E = (P_boşta * t_boşta + (P_boşta + P_c/η) * t_kesme) / 3600
    Gürültünün ortalaması sıfır olduğu için parça enerjisine etkisi ihmal edilebilir.
    """
    c = MACHINE_CONSTANTS[machine_code]
    kw_seconds = (c["p_idle_kw"] * IDLE_S_PER_PART
                  + expected_cutting_power_kw(machine_code) * c["cut_s_per_part"])
    return kw_seconds / 3600


def energy_per_part_limit_kwh(machine_code: str) -> float:
    """
    Parça başı enerji sınırı = beklenen enerji * (1 + tolerans).
    Aşınmış takımla tek kesme fazı bile parça enerjisini %14-18 artırıyor;
    %10 tolerans normal parçaları rahatça geçirip bu artışı yakalıyor.
    """
    return expected_energy_per_part_kwh(machine_code) * (1 + ENERGY_PER_PART_TOLERANCE)


# --- Uyarı kuralı parametreleri ---
NO_DATA_TIMEOUT_S = 10.0          # bu süre boyunca ölçüm gelmezse: veri_yok
STOPPED_POWER_RATIO = 0.2         # güç < boşta gücün %20'si ise makine durmuş sayılır
STOPPED_MIN_READINGS = 3          # art arda en az bu kadar ölçümde durmuş olmalı
HIGH_POWER_MIN_READINGS = 10      # yüksek güç, art arda 10 ölçümün ortalamasında aranır (10 Hz'de 1 sn)
LONG_IDLE_S = 60.0                # bu süreden uzun boşta kalırsa: uzun_bosta
ENERGY_PER_PART_TOLERANCE = 0.10  # parça başı enerji, beklenenin %10 fazlasını aşarsa: yuksek_enerji_parca
