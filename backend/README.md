# Backend (FastAPI)

Makinelerin ölçüm, durum ve uyarı verilerini sunan REST API.

## Kurulum
1. MySQL'de `veritabani/schema.sql` dosyasını çalıştırın.
2. Proje kökünde `.env.example` dosyasını kopyalayıp adını `.env` yapın ve `DB_PASSWORD` satırına kendi MySQL şifrenizi yazın. API, `mqtt/subscriber.py` ile aynı `.env` ayarlarını kullanır.
3. Sanal ortam açıkken:

```
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

MySQL kurulu değilse API'yi örnek veriyle denemek için `.env` dosyasına `DATA_SOURCE=sample` satırını ekleyin.

API dokümantasyonu: http://127.0.0.1:8000/docs

## Testler
```
python -m pytest testler -v
```
`test_mysql_api.py` gerçek veritabanını kullanır; kendi test kayıtlarını ekler ve sonunda veritabanını eski haline getirir. MySQL'e bağlanılamazsa bu testler atlanır. Testleri çalıştırırken subscriber, publisher, `sim_agent` ve API (uvicorn) kapalı olmalıdır.

Kontrol programı testi (`test_run_control.py`) Mosquitto çalışıyorsa gerçek `publisher.py` ile çalışır. Uçtan uca test yalnızca istenirse çalışır:
```
RUN_E2E=1 python -m pytest testler/test_e2e_panel.py -v
```

## Endpoint'ler

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/health` | API çalışıyor mu |
| GET | `/health/db` | Veritabanı bağlantısı çalışıyor mu |
| GET | `/machines` | Makine listesi |
| GET | `/machines/{id}` | Tek makine |
| GET | `/machines/{id}/latest` | Makinenin son ölçümü |
| GET | `/measurements?machine_id=1&limit=100` | Ölçümler (zamana göre sıralı) |
| GET | `/alerts?machine_id=1&active=true&limit=100` | Kayıtlı uyarılar (en yeniden eskiye). `active=true` açık, `active=false` çözülmüş uyarılar |
| POST | `/alerts/check?machine_id=1` | Uyarı kontrolünü hemen çalıştırır, oluşan/kapanan uyarı türlerini döndürür |
| POST | `/alerts/{id}/resolve` | Uyarıyı elle kapatır |
| GET | `/alerts/rules` | Tanımlı uyarı kuralları |
| GET | `/alerts/preview/{id}` | Kuralları çalıştırır ama kaydetmez |

Yanıtlardaki alan adları `veritabani/schema.sql` ile aynıdır. Veritabanına bağlanılamazsa endpoint'ler `503` ve açıklayıcı bir mesaj döner.

## Web paneli uçları (`/api`)

`web-panel/API-SOZLESMESI.md` sözleşmesine göre yazıldı. Panelde:
`FactoryAPI.configure({baseUrl: 'http://localhost:8000/api'})`

| Metot | Adres | Açıklama |
|---|---|---|
| GET | `/api/runs/current` | Devam eden çalışma, yoksa `null` |
| GET | `/api/runs?from=&to=&scenarioId=&status=` | Çalışmalar (en yeniden eskiye) |
| GET | `/api/runs/{id}/snapshot` | Çalışma ve üç makinenin anlık durumu |
| GET | `/api/runs/{id}/machines/{machineId}/series?from=0&to=900&step=1` | Grafik noktaları (yatay eksen simülasyon saniyesi) |
| GET | `/api/runs/{id}/comparison?from=0&to=900` | Aralıkta üç makinenin özeti (sayaç farkları) |
| GET | `/api/alerts?runId=&machineId=&type=&status=&from=&to=` | Kural ve yapay zekâ uyarıları tek listede |
| POST | `/api/runs` gövde: `{"scenarioId": "normal"}` | Yeni çalışma başlatır (201). Devam eden çalışma varsa 409 |
| POST | `/api/runs/{id}/stop` | Kullanıcı durdurması, sonuçlar korunur (durum `user_stopped`) |
| GET | `/api/scenarios` | Başlatılabilen senaryolar |
| GET | `/api/control/status` | Simülasyon kontrol programı çalışıyor mu (Başlat düğmesi için) |
| GET | `/api/runs/{id}/export?format=csv&machineId=` | Çalışmanın ölçümlerini dosya olarak indirir (`csv` ya da `json`) |

Notlar:
- "Çalışma" (run) = `simulations` tablosundaki bir simülasyon.
- Çalışma durumu: `ended_at` doluysa `user_stopped` (bu alanı yalnızca kullanıcı durdurması doldurur); kontrol programı yürütüyorsa `running`; kontrol programı bittiğini bildirdiyse `completed` ya da `error`. Terminalden başlatılan çalışmalarda 30 saniyedir ölçüm gelmiyorsa `completed`.
- Uyarı türleri: `makine_durdu → unexpected_stop`, `veri_yok → no_data`, `uzun_bosta → long_idle`, `yuksek_guc → power_limit`, `yuksek_enerji_parca → energy_per_part_limit`; yapay zekâdan `guc_anomalisi` ve `yavas_uretim → ai_anomaly`, `uzun_bosta → long_idle`. `source` alanı `rule` ya da `ai`.
- Yapay zekâ uyarılarını `ai/canli_analiz.py` yazar (mesajı `AI|` ile başlar); backend uyarı motoru bunlara dokunmaz. Bir çalışmadan 10 saniye veri gelmezse (çalışma durdurulduğunda ya da bittiğinde) yapay zekâ o çalışmanın açık uyarılarını kendisi kapatır.
- Çalışma devam etmiyorsa (`completed`, `user_stopped`, `error`) snapshot'taki makine durumu `stopped` döner.
- `ai.score`: açık bir yapay zekâ güç anomalisi uyarısı varsa, uyarıyı açan ölçümlerin 0–1 arası Isolation Forest anomali skoru (Liu vd., 2008; 1'e yaklaştıkça daha anormal). Skor olasılık değildir. Yapay zekâ skoru uyarı açıklamasına `(anomali skoru 0.78, eşik 0.72)` biçiminde yazar; ayrı bir tablo kullanılmaz. Açık uyarı yoksa `null`.
- Dışa aktarılan CSV, simülasyon CSV'leriyle (`normal_veriler.csv`) aynı `;` ayraçlı sütunları taşır; sonuna `sequence_no` ve `kayit_zamani` eklenir. Bu yüzden `python mqtt/publisher.py --csv calisma_12.csv` ile tekrar oynatılabilir.
- `/api/alerts` için `runId` verilirse `from`/`to` simülasyon saniyesidir, verilmezse ISO 8601 tarihtir.

## Panelden simülasyon başlatma / durdurma

```
Panel ─POST /api/runs─► API ─MQTT komutu─► sim_agent ─► mqtt/publisher.py ─► MQTT ─► subscriber ─► MySQL
```

- API ile kontrol programı `factory/control/simulation/cmd` ve `.../status` topic'leri üzerinden haberleşir (ayrıntı: `backend/sim_protocol.py`). Her komutun bir kimliği var, cevap bu kimlikle eşleştirilir.
- Durum mesajı "retained"; kontrol programı beklenmedik şekilde kapanırsa broker "Last Will" mesajıyla `offline` yayınlar. Bu durumda başlat/durdur 503 döner.
- Kontrol programı `publisher.py` ve `simulasyon.py` dosyalarını değiştirmez; yalnızca mevcut `--sim-id`, `--csv` seçeneklerini ve `cikis` komutunu kullanır.
- Aynı anda tek çalışma: API ve kontrol programı ikinci başlatmayı reddeder (409).
- **Duruma göre uyarı bastırma (ISA-18.2):** çalışma durdurulduğunda ya da bittiğinde veri kesilmesi arıza sayılmaz; uyarı motoru o çalışma için kural çalıştırmaz ve açık kural uyarılarını kapatır.

Çalıştırma sırası (her biri ayrı terminalde, proje kökünden):
1. `python mqtt/subscriber.py`
2. `python -m backend.sim_agent`
3. `uvicorn backend.main:app --reload`
4. (yapay zekâ uyarıları için) `python ai/canli_analiz.py`

Panelden ya da `/docs` sayfasından `POST /api/runs` ile başlatılır; publisher'ı elle çalıştırmaya gerek yoktur.

### Senaryolar

| scenarioId | Paneldeki adı | Ne yapar |
|---|---|---|
| `normal` | Normal çalışma | Canlı simülasyon, arızasız |
| `yuksek_guc` | Yüksek güç tüketimi | Canlı simülasyon, başlangıçta `ariza M3` |
| `beklenmeyen_durus` | Beklenmeyen duruş | Canlı simülasyon, 60. sn `durdur M2`, 120. sn `baslat M2` |
| `kayit_normal` | Kayıtlı veri (normal) | `normal_veriler.csv` gerçek zamanlı |
| `kayit_arizali` | Kayıtlı veri (arızalı) | `test_veriler.csv` gerçek zamanlı |

`scenarioId` olarak paneldeki ad da gönderilebilir. "Uzun boşta bekleme" senaryosunu simülasyon henüz üretemediği için `/api/scenarios` listesinde yoktur; bu adla istenirse 422 döner (simülasyona bir bekleme komutu eklenmesi gerekir).

## Uyarı kuralları

| alert_type | Önem | Koşul |
|---|---|---|
| `makine_durdu` | critical | Son 3 ölçümde durum `stopped` veya güç < boşta gücün %20'si |
| `veri_yok` | warning | 10 saniyeden uzun süre ölçüm gelmemesi |
| `yuksek_guc` | warning | Son 10 ölçümün ortalaması > P_boşta + P_c/η + 3σ |
| `uzun_bosta` | info | 60 saniyeden uzun kesintisiz boşta kalma |
| `yuksek_enerji_parca` | warning | Son tamamlanan parçanın enerjisi > beklenen parça enerjisi × 1.10 |

Yüksek güç eşikleri (şartname Tablo 1 ve 2):

| Makine | Normal kesme gücü | Uyarı eşiği |
|---|---|---|
| M1 – 15 Yıllık Torna | 19.20 kW | 21.00 kW |
| M2 – Eco CNC | 13.90 kW | 14.29 kW |
| M3 – Çift Aynalı CNC | 17.60 kW | 18.65 kW |

Parça başı enerji sınırları (şartname Tablo 1, 2 ve 3):

Beklenen parça enerjisi = (P_boşta × 45 s + (P_boşta + P_c/η) × t_kesme) / 3600. Burada 45 s üç boşta fazının toplamı, t_kesme iki kesme fazının toplamıdır (M1 ve M2'de 314.16 s, M3'te 157.08 s). Sınır, bu değerin %10 fazlasıdır. Aşınmış takımla tek bir kesme fazı bile parça enerjisini %14–18 artırdığı için %10 tolerans normal parçaları geçirir, arızalı parçaları yakalar.

| Makine | Beklenen parça enerjisi | Uyarı sınırı | test_veriler.csv'de arızalı parça |
|---|---|---|---|
| M1 – 15 Yıllık Torna | 1.716 kWh | 1.887 kWh | 1.995 kWh |
| M2 – Eco CNC | 1.227 kWh | 1.349 kWh | 1.450 kWh |
| M3 – Çift Aynalı CNC | 0.820 kWh | 0.902 kWh | 0.937 kWh |

Bir parçanın enerjisi, parçanın tamamlandığı andaki enerji sayacından bir önceki parçanınki çıkarılarak bulunur (ilk parçada çalışmanın başı 0 kWh'tir). Bir parça M1 ve M2'de yaklaşık 6 dakika sürdüğü için bu hesap kural penceresindeki ölçümlerden değil, doğrudan `measurements` tablosundan yapılır (`MySQLRepository.energy_at_parts`). Uyarı, parçanın tamamlandığı turda oluşur; sınırın altında kalan yeni bir parça tamamlandığında kapanır. Parça başı enerji uyarısı bütün parçaya ait olduğu için panelde güç grafiğindeki noktaları işaretlemez.

Eşikler, tolerans ve süreler `backend/config.py` içinden değiştirilebilir.

## Uyarı motoru

API açıkken arka planda her 2 saniyede bir bütün makineler için kurallar çalıştırılır ve sonuç `alerts` tablosuna işlenir:

- Kural tetiklendi, açık kaydı yok → yeni uyarı eklenir
- Kural hâlâ tetikleniyor → aynı uyarı tekrar yazılmaz
- Kural artık tetiklenmiyor → uyarının `resolved_at` alanı doldurulur (normale dönüş)

Ek kurallar:
- Kurallar her makinenin yalnızca son çalışmasındaki ölçümlerle çalışır; önceki çalışmanın ölçümleri karışmaz.
- `yuksek_guc` uyarısı ancak ortalamaya giren son 10 ölçümün hepsi kesim (`working`) sırasındaysa kapanır; boşta fazındaki düşük güç uyarıyı yanlışlıkla kapatmaz.
- `yuksek_enerji_parca` uyarısı ancak yeni bir parçanın enerjisi hesaplanabildiğinde kapanır.
- Çalışma bittiğinde ya da kullanıcı durdurduğunda açık kural uyarıları kapatılır (yukarıdaki "duruma göre uyarı bastırma").

Oluşan ve kapanan uyarılar uvicorn terminalinde `[UYARI]` satırlarıyla görünür.

`.env` ile ayarlanabilir:

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `ALERT_ENGINE` | `on` | `off` yazılırsa motor çalışmaz |
| `ALERT_CHECK_INTERVAL_S` | `2` | Kontrol aralığı (saniye) |

