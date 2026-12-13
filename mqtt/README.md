# MQTT ve MySQL katmanı (`mqtt/`)

Simülasyonun ürettiği ölçümleri MQTT ile yayınlayan (`publisher.py`) ve MySQL'e kaydeden (`subscriber.py`) programlar.
Tablolar, mesaj formatı, indeksler ve yapılan testler için: [`docs/veritabani.md`](../docs/veritabani.md).
Tüm komutlar **proje ana klasöründen** çalıştırılır.

## Gerekenler

- Python 3.12 ve `pip install -r requirements.txt`
- MySQL 8 (Workbench ile birlikte) ve `veritabani/schema.sql` dosyasının çalıştırılmış olması
- Eclipse Mosquitto (MQTT broker)
- Proje ana klasöründe `.env` dosyası (`.env.example` dosyasını kopyalayıp `DB_PASSWORD` satırına kendi MySQL şifrenizi yazın)

## Mosquitto kurulumu (Windows)

1. https://mosquitto.org/download adresinden Windows kurulum dosyasını indirip kurun.
2. `C:\Program Files\mosquitto\mosquitto.conf` dosyasını **yönetici olarak** açın ve en alta şu iki satırı ekleyin:

```
listener 1883
allow_anonymous true
```

3. **Yönetici** komut isteminde servisi başlatın (ayarı değiştirdiyseniz önce `net stop mosquitto`):

```
net start mosquitto
```

4. Deneme için iki ayrı komut isteminde:

```
cd "C:\Program Files\mosquitto"
mosquitto_sub -h localhost -t "test/#"
mosquitto_pub -h localhost -t "test/a" -m "merhaba"
```

İlk pencerede `merhaba` görünüyorsa broker çalışıyordur.

## Çalıştırma

Önce subscriber, sonra publisher başlatılır. Her biri ayrı terminalde çalışır.

**Subscriber** (verileri MySQL'e kaydeder):

```
python mqtt/subscriber.py
```

`[MQTT] Baglandi ve abone olundu` yazısı görünmeli. Her 10 saniyede bir `[RAPOR] Kaydedilen: ... | Tekrar: ... | Reddedilen: ...` satırı yazar. Durdurmak için Ctrl+C.

**Publisher, canlı simülasyon:**

```
python mqtt/publisher.py
```

Üç makineyi 10 Hz ile yayınlar. Çalışırken simülasyona terminalden komut verilebilir:

| Komut | Etki |
|---|---|
| `durum` | Makine durumlarını yazar |
| `ariza M3` / `onar M3` | M3'te arızalı kesmeyi başlatır / kaldırır |
| `durdur M2` / `baslat M2` | M2'yi durdurur / yeniden başlatır |
| `cikis` | Simülasyonu düzgün kapatır |

**Publisher, kayıtlı veriyi yeniden oynatma:**

```
python mqtt/publisher.py --csv normal_veriler.csv --hiz 1
```

| Seçenek | Anlamı |
|---|---|
| `--csv <dosya>` | Canlı simülasyon yerine CSV dosyasını yayınlar (`normal_veriler.csv`, `test_veriler.csv`) |
| `--hiz <sayı>` | 1 = gerçek zaman, 10 = 10 kat hızlı, 0 = beklemeden. Hızlı modlarda zaman damgaları ileri bir saati gösterebilir, uzun çalıştırmada (`--hiz 0`) az sayıda mesaj kaybı gözlenmiştir; panel `--hiz 1` kullanır |
| `--sim-id <kod>` | Simülasyon kodu. Verilmezse `SIM-<tarih>-<saat>` üretilir. Aynı kodla aynı veri ikinci kez gönderilirse tekrar kayıt yazılmaz |
| `--kodlama <ad>` | CSV kodlaması (varsayılan `utf-8-sig`; hata verirse `cp1254` deneyin) |

> Panelden (`POST /api/runs`) başlatılan çalışmalarda publisher'ı `sim_agent` kendisi başlatır. O sırada ayrıca elle publisher çalıştırmayın.

## Doğrulama

Bir çalışmanın verisi eksiksiz kaydedildi mi? Workbench'te (`<kod>` yerine simülasyon kodunu yazın):

```sql
SELECT machine_id, COUNT(*) AS adet, MIN(seq) AS ilk, MAX(seq) AS son,
       MAX(seq) - MIN(seq) + 1 - COUNT(*) AS eksik
FROM akilli_fabrika.measurements
WHERE simulation_id = (SELECT id FROM akilli_fabrika.simulations WHERE simulation_code = '<kod>')
GROUP BY machine_id;
```

`eksik` her makine için 0 olmalıdır.

Tüm veritabanını tek komutla kontrol etmek için:

```
python veritabani/veri_butunlugu_kontrol.py
```

## Sorun giderme

| Belirti | Olası neden / çözüm |
|---|---|
| `MQTT broker'a baglanilamadi` | Mosquitto çalışmıyor. Yönetici komut isteminde `net start mosquitto` |
| `MySQL'e baglanilamadi` | MySQL çalışmıyor ya da `.env` içindeki `DB_USER`, `DB_PASSWORD`, `DB_NAME` yanlış; `schema.sql` çalıştırılmamış olabilir |
| `Kaydedilen` artmıyor | Publisher/`sim_agent` çalışmıyor, ya da publisher'dan önce başlatılan subscriber bağlantısını bekliyor |
| `Reddedilen` artıyor | Gelen mesajda zorunlu alan eksik ya da `guc_kw` negatif (terminalde `[RED]` satırında neden yazar) |
| `Baglanti sorunu ... tekrar denenecek` | MySQL geçici olarak kapalı; mesajlar bellekte tutulur, MySQL gelince yazılır |
| CSV okurken kodlama hatası | `--kodlama cp1254` ekleyin |
| `Error 1061 Duplicate key name` (`guncelleme_001_indeks.sql`) | İndeks zaten var, sorun değil |
