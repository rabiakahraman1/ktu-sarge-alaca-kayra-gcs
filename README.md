# KTÜ SARGE ALACA - KAYRA Yer Kontrol İstasyonu (GCS)

Sabit kanat İHA görev planlama, canlı telemetri takibi, taktik hedef puanlama, kamera/HUD izleme ve yarışma sunucusu haberleşmesi için geliştirilmiş **PyQt5** ve **MAVSDK** tabanlı Yer Kontrol İstasyonu (Ground Control Station) uygulamasıdır.

## Öne Çıkan Özellikler

- **Kokpit & Yapay Ufuk (HUD):** Roll, pitch, yaw (pusula şeridi), hava hızı, irtifa, batarya durumu, GPS fix/uydu/HDOP bilgileri ve uçuş modu göstergesi.
- **Canlı Harita & Taktik Takip:** Leaflet tabanlı canlı konum, iz çizgisi, HSS (yasaklı bölge) çemberleri, geofence sınırı, QR hedef işaretleme ve rakip İHA takibi.
- **Çoklu Hedef Taktik Puanlama (`utils/taktik_skor.py`):** Mesafe, aspect angle (tail-chase / head-on), irtifa farkı, yaklaşma hızı ve telemetri tazeliğine göre histerezis destekli hedef sıralaması.
- **Görev & Sınır Planlama:** Harita üzerinden etkileşimli waypoint ekleme/düzenleme, iniş açısı kontrolü, geofence çizimi ve PX4'e görev/sınır yükleme-indirme.
- **Kamera & Zaman Damgası:** GStreamer RTP/H264 (port 5600) öncelikli, ROS2 topic fallback destekli canlı görüntü akışı ve sunucu saatine senkronlu zaman damgası.
- **Yarışma Sunucusu Köprüsü:** 1 Hz telemetri gönderimi, HSS/QR koordinat çekme, kilitlenme ve kamikaze bildirimleri.

## Klasör Yapısı

```text
ktu-sarge-alaca-kayra-gcs/
├── main.py                  # Ana pencere ve uygulama giriş noktası
├── config.py                # Takım adı, başlık ve arayüz renk sabitleri
├── requirements.txt         # Gerekli Python paketleri
├── pages/
│   ├── cockpit_page.py      # Kokpit, harita, kamera ve muharebe paneli
│   ├── mission_page.py      # Waypoint ve Geofence planlama haritası
│   └── telemetry_page.py    # Kilitlenme geçmişi ve sunucu bağlantısı
├── widgets/
│   ├── hud.py               # Yapay ufuk ve telemetri HUD bileşeni
│   └── camera_widget.py     # GStreamer / ROS2 kamera görüntü bileşeni
├── workers/
│   ├── mavsdk_worker.py     # MAVSDK asenkron telemetri ve komut iş parçacığı
│   ├── server_thread.py     # Yarışma sunucusu HTTP köprüsü (1 Hz)
│   └── camera_worker.py     # GStreamer RTP ve ROS2 kamera alıcıları
└── utils/
    └── taktik_skor.py       # Çoklu hedef taktik puanlama ve histerezis motoru
```

## Kurulum ve Çalıştırma

```bash
pip install -r requirements.txt
python main.py
```
