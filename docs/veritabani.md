# Veritabanı ve MQTT Veri Akışı Dokümantasyonu

Bu belge MQTT + MySQL katmanını anlatır: veri akışı, tablolar, alanlar, indeksler, yapılan testler ve bilinen sınırlar.
Tablo tanımlarının tek kaynağı `veritabani/schema.sql` dosyasıdır; bu belge onunla birlikte güncel tutulmalıdır.

## 1. Veri akışı

```
simulasyon.py ──► mqtt/publisher.py ──► Mosquitto (MQTT) ──► mqtt/subscriber.py ──► MySQL (akilli_fabrika)
                                              │
                                              └──► ai/canli_analiz.py (aynı telemetriyi dinler, uyarıları alerts'e yazar)
```

- **Broker:** Eclipse Mosquitto, `localhost:1883`.
- **İstemci kütüphanesi:** Eclipse Paho (`paho-mqtt` 2.x).
- **Topic:** `factory/cnc/<makine_id>/telemetry` (örnek: `factory/cnc/M1/telemetry`).
- **Sıklık:** her makine için 10 Hz (0,1 saniyede bir ölçüm), üç makine için toplam yaklaşık 30 mesaj/sn.
- **Kalite:** QoS 1. Subscriber kalıcı oturum kullanır; kapalıyken gelen mesajlar broker'da bekler.
- **Kontrol topic'leri** (`factory/control/simulation/...`) panelden başlatma/durdurma içindir, telemetri ile karışmaz.

## 2. MQTT mesaj formatı

JSON, UTF-8. Birimler: güç kW, enerji kWh, süreler saniye.

| Alan | Tür | Açıklama |
|---|---|---|
| `simulation_id` | metin | Simülasyon kodu (örnek `SIM-20261108-232224-214`) |
| `timestamp` | metin | ISO 8601, milisaniyeli, saat dilimi yok |
| `makine_id` | metin | `M1`, `M2`, `M3` |
| `makine_adi` | metin | Makine adı |
| `sequence_no` | tam sayı | Makine bazında 1'den başlayan sıra numarası |
| `baslangic_saniye`, `bitis_saniye`, `olcum_suresi_saniye` | sayı | Simülasyon zamanı |
| `faz` | metin | `baslangic_bosta`, `normal_kesme`, `arizali_kesme`, `ara_bosta`, `bitis_bosta`, `durdu` |
| `durum` | metin | `idle`, `working`, `stopped` |
| `guc_kw` | sayı | Anlık toplam güç |
| `toplam_enerji_kwh` | sayı | Kümülatif enerji |
| `tamamlanan_parca` | tam sayı | Tamamlanan parça sayısı |
| `calisma_saniye`, `bosta_saniye` | sayı | Kümülatif çalışma ve boşta süreleri |
| `ariza_etiketi` | 0/1 | 1 = arızalı kesme |

## 3. Subscriber davranışı (`mqtt/subscriber.py`)

- **Doğrulama:** `simulation_id`, `timestamp`, `makine_id`, `sequence_no`, `guc_kw` zorunludur. Eksik alanlı mesaj reddedilir.
- **Negatif güç reddi:** `guc_kw < 0` sensör arızası sayılır, kayıt yapılmaz (şartname gereği).
- **Tekrar kayıt koruması:** `measurements` tablosunda `(simulation_id, machine_id, seq)` benzersizdir; aynı ölçüm ikinci kez gelirse yazılmaz (`ON DUPLICATE KEY UPDATE seq = seq`). Aynı batch içinde tekrar eden satırlar da güvenle yazılır; MySQL 8'in `id = id` ile ürettiği 1869 hatası bu no-op ile önlenir.
- **Toplu yazma:** 100 mesajda bir ya da en geç 1 saniyede bir tek işlemle yazılır.
- **Yeniden bağlanma:** MQTT kopunca otomatik yeniden bağlanır ve aboneliği yeniler. MySQL kopunca mesajları bellekte tutar ve 2 saniye arayla yazmayı yeniden dener.
- **Kayıt kaybı koruması:** Bellekteki kuyruk 200.000 mesajla sınırlıdır; subscriber süreci kapanırsa bellekteki henüz yazılmamış mesajlar kaybolur.

## 4. Tablolar

`veritabani/schema.sql` altı tablo tanımlar. Aşağıda hangi tablonun şu an kullanıldığı da belirtilmiştir.

### 4.1 `machines` (kullanılıyor)
| Alan | Tür | Açıklama |
|---|---|---|
| `id` | INT, PK | |
| `machine_code` | VARCHAR(20), benzersiz | `M1`, `M2`, `M3` |
| `name` | VARCHAR(100) | Makine adı |
| `p_idle_kw` | DOUBLE | Boşta güç (kW) |
| `efficiency` | DOUBLE | Verim (0–1) |
| `created_at` | TIMESTAMP | |

Şema, üç makineyi başlangıç verisi olarak ekler (M1 15 Yıllık Torna, M2 Eco CNC, M3 Çift Aynalı CNC).

### 4.2 `simulations` (kullanılıyor)
| Alan | Tür | Açıklama |
|---|---|---|
| `id` | INT, PK | Backend'de "çalışma" (run) kimliği |
| `simulation_code` | VARCHAR(50), benzersiz | Publisher'ın ürettiği kod |
| `scenario` | VARCHAR(50) | Senaryo. Subscriber doldurmaz |
| `started_at` | DATETIME(3) | İlk ölçümün zamanı |
| `ended_at` | DATETIME(3) | Subscriber doldurmaz. Backend, çalışma panelden durdurulduğunda doldurur (durum `user_stopped`); terminalden başlatılan çalışmalarda 30 saniye ölçüm gelmezse `completed` sayar |

### 4.3 `measurements` (kullanılıyor, ana veri tablosu)
| Alan | Tür | Açıklama |
|---|---|---|
| `id` | BIGINT, PK | |
| `simulation_id` | INT, FK → `simulations.id` | |
| `machine_id` | INT, FK → `machines.id` | |
| `seq` | INT | Makine bazında sıra numarası (`sequence_no`) |
| `ts` | DATETIME(3) | Ölçüm bitiş zamanı (`timestamp`) |
| `start_s`, `end_s`, `duration_s` | DOUBLE | Simülasyon zamanı (saniye) |
| `phase` | VARCHAR(30) | Faz |
| `status` | VARCHAR(20) | `idle` / `working` / `stopped` |
| `power_kw` | DOUBLE, NOT NULL | Anlık güç |
| `energy_kwh` | DOUBLE | Kümülatif enerji |
| `completed_parts` | INT | Tamamlanan parça |
| `work_s`, `idle_s` | DOUBLE | Kümülatif çalışma / boşta süresi |
| `fault_label` | TINYINT | 0 normal, 1 arızalı (eğitim/test etiketi) |

### 4.4 `alerts` (kullanılıyor)
| Alan | Tür | Açıklama |
|---|---|---|
| `id` | BIGINT, PK | |
| `machine_id` | INT, FK → `machines.id` | |
| `alert_type` | VARCHAR(50) | Uyarı türü |
| `severity` | VARCHAR(20) | `info` / `warning` / `critical` |
| `message` | VARCHAR(255) | Açıklama. Yapay zekâ uyarılarının mesajı `AI` öneki ile başlar |
| `created_at` | DATETIME(3) | Oluşma zamanı |
| `resolved_at` | DATETIME(3), boş olabilir | Doluysa uyarı kapanmıştır |

Uyarıları iki program yazar: backend kural motoru (örnek türler: `makine_durdu`, `veri_yok`, `yuksek_guc`, `uzun_bosta`, `yuksek_enerji_parca`) ve yapay zekâ programı `ai/canli_analiz.py` (`AI|` ile başlayan mesajlar). Kesin tür listesi için `backend/README.md` dosyasına bakın.

### 4.5 `analyses` ve 4.6 `model_results` (şu an kullanılmıyor)
Başlangıçta AI özellik pencereleri (`analyses`) ve model skorları (`model_results`) için ayrıldı. Yapay zekâ tarafı anomali skorunu yalnızca karar vermek için kullandığı ve sonuçları `alerts` tablosuna uyarı olarak yazdığı için bu iki tablo **boştur**. Şemada kalmaları ve gelecekte (örneğin anomali skorunu panelde göstermek için) kullanılabilmeleri kararlaştırıldı.

- `analyses`: `id`, `machine_id`, `simulation_id`, `window_start`, `window_end`, `mean_power_kw`, `max_power_kw`, `std_power_kw`, `production_rate`, `work_idle_ratio`, `energy_per_part_kwh`, `created_at`
- `model_results`: `id`, `analysis_id` (FK → `analyses.id`), `model_version`, `anomaly_score`, `is_anomaly`, `created_at`

## 5. İndeksler

| Tablo | İndeks | Sütunlar | Amaç |
|---|---|---|---|
| `machines` | `machine_code` (benzersiz) | `machine_code` | Kod ile makine bulma |
| `simulations` | `simulation_code` (benzersiz) | `simulation_code` | Kod ile çalışma bulma |
| `measurements` | `uq_measurement` (benzersiz) | `simulation_id, machine_id, seq` | Tekrar kayıt koruması, sıra numarasıyla sorgu |
| `measurements` | `idx_machine_ts` | `machine_id, ts` | Makineye göre zaman sorguları |
| `measurements` | `idx_sim_machine_end` | `simulation_id, machine_id, end_s` | Panelin simülasyon saniyesi aralıklı sorguları |
| `analyses` | `idx_analysis_machine` | `machine_id, window_end` | |
| `alerts` | `idx_alert_machine` | `machine_id, created_at` | Makineye göre uyarı listesi |

`idx_sim_machine_end` sonradan eklendi. Daha önce kurulmuş veritabanlarında `veritabani/guncelleme_001_indeks.sql` dosyası bir kez çalıştırılır (`Error 1061` indeksin zaten var olduğunu gösterir).

## 6. Yapılan testler

Aşağıdaki testler geliştirme bilgisayarında elle yapıldı; sonuçlar o günkü ölçümlerdir.

| Test | Sonuç |
|---|---|
| Canlı akış (3 makine, 10 Hz) | Yaklaşık 36.000 kayıt, kayıp ve tekrar yok |
| Aynı CSV'nin (216.302 satır) aynı simülasyon koduyla iki kez gönderilmesi | Çift kayıt oluşmadı; ilk gönderimde eksik kalan kayıtlar ikinci gönderimde tamamlandı; her makinede sıra numaraları kesintisiz |
| Mosquitto'nun yaklaşık 30 saniye kapatılması (canlı akış sürerken) | Her iki taraf yeniden bağlandı; eksik kayıt 0 |
| MySQL'in yaklaşık 55 saniye kapatılması (canlı akış sürerken) | Mesajlar bellekte birikti ve yazıldı; eksik kayıt 0 |
| Arıza senaryosu (`ariza M3`) | Kayıtlar `fault_label = 1` ve yaklaşık 23 kW ile kaydedildi |
| İndeks ölçümü (yaklaşık 261.000 satır) | Zaman aralıklı `AVG` sorgusu 0,1–0,2 sn'den yaklaşık 0,01 sn'ye indi; `ORDER BY end_s` kullanan sayaç sorgusu 0,000 sn |

Eksik kayıt kontrolü için kullanılan sorgu:

```sql
SELECT machine_id, COUNT(*) AS adet, MIN(seq) AS ilk, MAX(seq) AS son,
       MAX(seq) - MIN(seq) + 1 - COUNT(*) AS eksik
FROM measurements
WHERE simulation_id = (SELECT id FROM simulations WHERE simulation_code = '<kod>')
GROUP BY machine_id;
```

`eksik` her makine için 0 olmalıdır.

### 6.1 Otomatik veri bütünlüğü kontrolü

Elle yapılan kontrolleri tekrarlanabilir hâle getiren betik:

```
python veritabani/veri_butunlugu_kontrol.py
python veritabani/veri_butunlugu_kontrol.py --kod SIM-20261108-232224-214
```

Betik şunları kontrol eder ve sonucu `[OK] / [UYARI] / [KRITIK]` olarak yazar:

- `measurements` içinde karşılığı olmayan `simulation_id` / `machine_id` (yetim kayıt)
- `(simulation_id, machine_id, seq)` tekrarı
- negatif güç (`power_kw < 0`), geçersiz `seq` (`< 1`)
- zorunlu alanların boş olması (`simulation_id`, `machine_id`, `seq`, `ts`, `power_kw`)
- `ended_at < started_at` olan çalışmalar
- her (simülasyon, makine) için sıra numarası boşlukları (kayıp ölçüm)
- `analyses` / `model_results` satır sayıları (bilgi amaçlı)

Çıkış kodu `0` ise kritik hata yoktur; `1` ise kritik hata vardır (kritik: yetim kayıt, tekrar, negatif güç). Boşluklar raporlanır ama kritik sayılmaz.

Aynı mantığın birim testleri `testler/test_veri_butunlugu.py` içindedir:

```
python -m pytest testler/test_veri_butunlugu.py -v
```

## 7. Bilinen sınırlar

- **Hızlı CSV gönderiminde (`--hiz 0`) kayıp:** stres testinde ilk gönderimde yaklaşık %0,4 ile %3,3 arası mesaj kaybı gözlendi, nedeni araştırılmadı. Canlı akışta (saniyede 30 mesaj) kayıp gözlenmedi.
- **CSV'nin hızlı modunda zaman damgaları** yükleme anına göre hesaplandığı için ileri bir saati gösterebilir; panel gerçek hızda (`--hiz 1`) kullanır.
- **Kopma testleri** yalnızca tek bir kesintiyle (30 ve 55 saniye) denendi; daha uzun kesintiler denenmedi.
- **Subscriber kapanırsa** bellekteki yazılmamış mesajlar kaybolur.
- **`simulations.ended_at`** yalnızca panelden durdurmada (backend tarafından) doldurulur; subscriber bitişi kaydetmez.
- **Şartnamedeki eksik veri interpolasyonu** (en fazla 3 ardışık eksik nokta) ve sıra numarası boşluğu için ayrı bir uyarı bu katmanda **uygulanmadı**; gelecek çalışma olarak ele alınacaktır.
