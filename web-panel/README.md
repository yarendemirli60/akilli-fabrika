# Canlı Web Paneli

Panel artık demo ölçüm üretmez; verileri backend /api uçlarından alır.

## Çalıştırma
1. backend/README.md içindeki MySQL, MQTT subscriber ve sim_agent kurulumunu tamamlayın.
2. Proje kökünde: uvicorn backend.main:app --reload
3. web-panel/index.html dosyasını Chrome/Edge ile açın veya bu klasörü yerel HTTP sunucusuyla sunun.
4. Varsayılan API: http://127.0.0.1:8000/api. Sayfa altındaki Backend bağlantısı bölümünden değiştirilebilir.

Panel üç saniyede bir API verilerini yeniler. Açılışta GET /runs/current ile devam eden çalışmaya bağlanır; otomatik başlatma POST'u göndermez. Başlat/durdur yalnızca düğmeyle backend'e iletilir. Bağlantı hatasında son başarılı değerler tutulur. Geçmiş seçiminde istekler seçilen runId'ye gider.

Chart.js yerel vendor klasöründedir. api-client.js önceki istemci yardımcı dosyasıdır; canlı ekran akışını live-panel.js yönetir.

## Backend sınırları ve doğrulama
- Yapay zekâ rozeti doğrudan ai.result alanını gösterir. Backend açık anomali için skor gönderirse rozet üzerinde gösterilir; skor yoksa yalnızca Olağandışı yazılır. Skor arıza olasılığı yüzdesi değildir. Analiz zamanı arayüzde gösterilmez.
- normal → Normal; anomaly → Olağandışı; yalnızca açık collecting sonucu → Analiz için veri birikiyor. Boş analiz zamanı normal sonucunu değiştirmez.
- Karşılaştırmadaki stoppedSeconds alanı dakika olarak duruş grafiğine ve tabloya aktarılır. Eksik alan sıfır kabul edilmez.
- Gerçek MySQL, MQTT, subscriber, sim_agent, yapay zekâ ve API birlikte çalıştırılarak panel tarayıcıda doğrulandı. Başlat/durdur, canlı ölçümler ve grafikler, makine detayı, karşılaştırma, uyarılar, geçmiş çalışma seçimi ve CSV indirme akışları kontrol edildi; tarayıcı hata kayıtlarında hata görülmedi.
- Backend testlerinde ilk çalıştırmada 89 test geçti, uçtan uca 2 test atlandı. Ardından bu 2 test ayrıca etkinleştirilerek çalıştırıldı ve geçti: toplam 91 farklı test başarılı oldu.
- Yerel Windows doğrulamasında MQTT broker olarak AMQTT kullanıldı. Bu kontrol, Mosquitto ile temiz kurulum testinin veya uzun süreli yapay zekâ yanlış alarm değerlendirmesinin yerine geçmez. Teslim öncesinde ekipten başka birinin Windows bilgisayarında README adımlarıyla temiz kurulum yapılmalıdır.
- Otomatik frontend kontrolü: API ile açılış, otomatik POST olmaması, bağlantı hatasında ölçüm koruma ve geçmiş çalışma kimliği.

Yapay zekâ yanlış alarmlarını panel düzeltmez veya gizlemez. Uyarı açma/kapama ve eşik düzenlemesi AI tarafındadır.

## CSV dışa aktarma
Geçmiş çalışmalar satırındaki CSV indir düğmesi /api/runs/{id}/export?format=csv ucundan ölçümleri indirir. İndirme hatası panelde gösterilir.
