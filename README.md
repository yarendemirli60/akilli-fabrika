# akilli-fabrika

Üç CNC makinesinin yazılımsal simülasyonu ile IoT tabanlı enerji ve üretim izleme, yapay zekâ destekli anomali tespit sistemi.

Simülasyon verileri MQTT üzerinden yayınlanır, MySQL'e kaydedilir; FastAPI bu verileri sunar, web paneli grafik ve uyarı olarak gösterir, Isolation Forest modeli anomali tespiti yapar.

## Sistem bileşenleri

| Katman | Klasör | Ne yapar |
|---|---|---|
| Simülasyon | `simülasyon/` | Üç CNC makinesinin güç/üretim verisini üretir |
| MQTT | `mqtt/` | Veriyi yayınlar (`publisher.py`) ve MySQL'e yazar (`subscriber.py`) |
| Veritabanı | `veritabani/` | MySQL şeması ve veri bütünlüğü kontrolü |
| Yapay zekâ | `ai/` | Isolation Forest modeli, canlı anomali tespiti |
| Backend | `backend/` | FastAPI REST API + uyarı motoru + simülasyon kontrolü |
| Web paneli | `web-panel/` | Kontrol paneli, Chart.js grafikleri, uyarı ekranı |
| Testler | `testler/` | Backend, API, uyarı ve veri bütünlüğü testleri |
| Dokümanlar | `docs/` | Veritabanı/MQTT dokümantasyonu |

> Tüm komutlar **proje ana klasöründen** çalıştırılır.

## Gereksinimler

- **Python 3.12**
- **MySQL 8** (MySQL Workbench ile birlikte)
- **Eclipse Mosquitto** (MQTT broker) – Windows kurulumu
- **Chrome / Edge** (web paneli için)

## Kurulum (sıfırdan)

### 1. Depoyu klonla

```
git clone <repo-adresi> akilli-fabrika
cd akilli-fabrika
```

### 2. Python sanal ortamı ve paketler

Windows PowerShell:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

> Sanal ortamı her yeni terminalde tekrar aktive etmen gerekir.

### 3. `.env` dosyası

`.env.example` dosyasını kopyalayıp adını `.env` yapın ve `DB_PASSWORD` satırına kendi MySQL şifrenizi yazın:

```
copy .env.example .env
```

`.env` örneği:

```
MQTT_HOST=localhost
MQTT_PORT=1883

DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=kendi_mysql_sifreniz
DB_NAME=akilli_fabrika
```

> `.env` **GitHub'a yüklenmez** (`.gitignore` içinde). Herkes kendi bilgisayarında oluşturur.

İsteğe bağlı ayarlar:

| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `ALERT_ENGINE` | `on` | `off` yazılırsa backend uyarı motoru çalışmaz |
| `ALERT_CHECK_INTERVAL_S` | `2` | Uyarı kontrol aralığı (saniye) |
| `DATA_SOURCE` | – | `sample` yazılırsa API MySQL olmadan örnek veriyle çalışır |

### 4. MySQL şemasını oluştur

**MySQL Workbench (önerilen):**

1. Workbench'te `veritabani/schema.sql` dosyasını açın.
2. `Ctrl+Shift+Enter` ile tüm dosyayı çalıştırın.
3. `akilli_fabrika` veritabanı ve 6 tablo oluşur; üç makine başlangıç verisi eklenir.

**Komut satırı (MySQL `bin` klasörü PATH'te ise, cmd üzerinden):**

```
cmd /c "mysql -u root -p < veritabani\schema.sql"
```

> `schema.sql` birden fazla kez çalıştırılabilir (`IF NOT EXISTS`). Daha önce kurulmuş eski bir veritabanınız varsa indeks için bir kez `veritabani/guncelleme_001_indeks.sql` çalıştırın.

### 5. Mosquitto (MQTT broker)

1. https://mosquitto.org/download adresinden Windows kurulum paketini indirip kurun.
2. `C:\Program Files\mosquitto\mosquitto.conf` dosyasını **yönetici olarak** açın ve en alta ekleyin:

```
listener 1883
allow_anonymous true
```

3. **Yönetici** komut isteminde servisi başlatın:

```
net start mosquitto
```

4. Hızlı test (iki ayrı terminal):

```
cd "C:\Program Files\mosquitto"
mosquitto_sub -h localhost -t "test/#"
```

```
cd "C:\Program Files\mosquitto"
mosquitto_pub -h localhost -t "test/a" -m "merhaba"
```

İlk pencerede `merhaba` görünüyorsa broker çalışıyor.

## Çalıştırma

### A) Panelden (önerilen demo akışı)

Her biri **ayrı terminalde** ve sanal ortam aktifken, proje ana klasöründen:

1. **Subscriber** – MQTT verilerini MySQL'e yazar:

```
python mqtt/subscriber.py
```

2. **Simülasyon kontrol programı** – panelden başlat/durdur için:

```
python -m backend.sim_agent
```

3. **API** – web paneline veri sunar:

```
uvicorn backend.main:app --reload
```

4. **(İsteğe bağlı) Yapay zekâ** – canlı anomali tespiti, uyarıları `alerts` tablosuna yazar:

```
python ai/canli_analiz.py
```

5. **Web paneli** – `web-panel/index.html` dosyasını Chrome/Edge ile açın veya yerel sunucuyla sunun:

```
python -m http.server 5500 --directory web-panel
```

Ardından `http://127.0.0.1:5500` adresini açın. Varsayılan API adresi `http://127.0.0.1:8000/api`; sayfa altındaki **Backend bağlantısı** bölümünden değiştirilebilir.

6. Panelde **Başlat** düğmesine basın. Publisher'ı ayrıca elle çalıştırmayın (kontrol programı başlatır).

### B) Elle (terminal, panel olmadan)

```
python mqtt/subscriber.py
```

ikinci terminalde:

```
python mqtt/publisher.py
```

Canlı simülasyon komutları: `durum`, `ariza M3`, `onar M3`, `durdur M2`, `baslat M2`, `cikis`.
Kayıtlı CSV'yi oynatmak için: `python mqtt/publisher.py --csv normal_veriler.csv --hiz 1`.

## Doğrulama

API çalışıyor mu:

- `http://127.0.0.1:8000/health` → `{"status":"ok"}`
- `http://127.0.0.1:8000/health/db` → `{"database":"ok"}`
- Swagger: `http://127.0.0.1:8000/docs`

Bir çalışmanın verisi eksiksiz mi (Workbench'te `<kod>` yerine simülasyon kodu):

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

Belirli bir çalışma için:

```
python veritabani/veri_butunlugu_kontrol.py --kod SIM-20261108-232224-214
```

Çıkış kodu `0` ise kritik hata yoktur, `1` ise kritik hata vardır.

## Testler

```
python -m pytest testler -v
```

- Veri bütünlüğü testleri: `python -m pytest testler/test_veri_butunlugu.py -v`
- `test_mysql_api.py` gerçek MySQL kullanır; MySQL yoksa atlanır. Test sırasında subscriber, publisher, `sim_agent` ve API kapalı olmalıdır.
- Uçtan uca panel testi yalnızca istenirse (PowerShell):

```
$env:RUN_E2E=1; python -m pytest testler/test_e2e_panel.py -v
```

## Panelden başlatılabilen senaryolar

| scenarioId | Paneldeki adı | Ne yapar |
|---|---|---|
| `normal` | Normal çalışma | Canlı simülasyon, arızasız |
| `yuksek_guc` | Yüksek güç tüketimi | Canlı simülasyon, başlangıçta `ariza M3` |
| `beklenmeyen_durus` | Beklenmeyen duruş | 60. sn `durdur M2`, 120. sn `baslat M2` |
| `kayit_normal` | Kayıtlı veri (normal) | `normal_veriler.csv` gerçek zamanlı |
| `kayit_arizali` | Kayıtlı veri (arızalı) | `test_veriler.csv` gerçek zamanlı |

> "Uzun boşta bekleme" senaryosu simülasyon tarafından henüz üretilemediği için listede yoktur; bu adla başlatılmak istenirse API `422` döner.

## Sık karşılaşılan hatalar

| Belirti | Çözüm |
|---|---|
| `MQTT broker'a baglanilamadi` | Mosquitto çalışmıyor: yönetici terminalde `net start mosquitto` |
| `MySQL'e baglanilamadi` | MySQL kapalı ya da `.env` içindeki `DB_USER`, `DB_PASSWORD`, `DB_NAME` yanlış; `schema.sql` çalıştırılmamış olabilir |
| API `503` dönüyor | Veritabanı bağlantısı yok; MySQL ve `.env` kontrol edin |
| Panel güncellenmiyor | API adresi yanlış ya da uvicorn kapalı; `http://127.0.0.1:8000/health` deneyin |
| `port 8000 already in use` | Başka bir uvicorn çalışıyor; kapatın veya `--port 8001` kullanın |
| `Reddedilen` sayısı artıyor | Mesajda zorunlu alan eksik ya da `guc_kw` negatif (subscriber `[RED]` satırında nedeni yazar) |
| CSV kodlama hatası | `--kodlama cp1254` ekleyin |
| `Error 1061 Duplicate key name` | İndeks zaten var; sorun değil |

## Dokümantasyon

- MQTT + MySQL katmanı: [`mqtt/README.md`](mqtt/README.md)
- Veritabanı şeması ve veri akışı: [`docs/veritabani.md`](docs/veritabani.md)
- Backend API ve uyarı kuralları: [`backend/README.md`](backend/README.md)
- Web paneli: [`web-panel/README.md`](web-panel/README.md) ve [`web-panel/API-SOZLESMESI.md`](web-panel/API-SOZLESMESI.md)

## Notlar

- `analyses` ve `model_results` tabloları şemada durur; yapay zekâ şu an sonuçları `alerts` tablosuna yazdığı için bu iki tablo boştur. Gelecekte anomali skorunu panelde göstermek için kullanılabilir.
- `normal_veriler.csv` ve `test_veriler.csv` kayıtlı senaryolar için depoda tutulur; canlı akış bunlara ihtiyaç duymaz.
- Şifreler ve `.env` dosyası GitHub'a yüklenmez.
