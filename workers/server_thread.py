import threading
import time
from datetime import datetime
import requests
from PyQt5.QtCore import QThread, pyqtSignal

import config
from config import COLOR_ACCENT_GREEN, COLOR_ACCENT_RED


# ==============================================================================
# SUNUCU KÖPRÜSÜ (WORKER THREAD)
# ==============================================================================
class SunucuThread(QThread):
    """Yarışma sunucusu ile 1 Hz telemetri, HSS, QR ve zaman senkronizasyonu sağlar."""

    status_signal      = pyqtSignal(str, str)    # Durum etiketi + renk
    log_signal         = pyqtSignal(str)         # Log ekranı
    hss_signal         = pyqtSignal(list)        # HSS bölge listesi
    qr_signal          = pyqtSignal(float, float)# QR coğrafi koordinatı
    diger_iha_signal   = pyqtSignal(list)        # Diğer İHA konum listesi
    time_offset_signal = pyqtSignal(float)       # Sunucu saat farkı

    def __init__(self, ip, port, kadi, sifre):
        super().__init__()
        self.base_url     = f"http://{ip}:{port}"
        self.kadi         = kadi
        self.sifre        = sifre
        self.is_running   = True
        self.is_logged_in = False
        self._stop_event  = threading.Event()

        try:
            _takim_no = int(self.kadi) if self.kadi.isdigit() else getattr(config, "TEAM_NUMBER", 1)
        except Exception:
            _takim_no = 1

        self.current_telemetry = {
            "takim_numarasi":  _takim_no,
            "iha_enlem":       0.0,
            "iha_boylam":      0.0,
            "iha_irtifa":      0.0,
            "iha_dikilme":     0.0,
            "iha_yonelme":     0.0,
            "iha_yatis":       0.0,
            "iha_hiz":         0.0,
            "iha_batarya":     0.0,
            "iha_otonom":      0,
            "iha_kilitlenme":  0,
            "hedef_merkez_X":  0,
            "hedef_merkez_Y":  0,
            "hedef_genislik":  0,
            "hedef_yukseklik": 0,
        }

    def run(self):
        self._try_login()

        while self.is_running:
            if not self.is_logged_in:
                self._try_login()
                self._stop_event.wait(5)
                continue

            self.send_telemetry()
            self.fetch_hss()
            self.fetch_qr()
            self.fetch_server_time()
            self._stop_event.wait(1)  # Şartname: 1 Hz

    def _try_login(self):
        url = f"{self.base_url}/api/giris"
        payload = {"kadi": self.kadi, "sifre": self.sifre}
        try:
            r = requests.post(url, json=payload, timeout=3)
            if r.status_code == 200:
                self.is_logged_in = True
                self.status_signal.emit("BAĞLANDI", COLOR_ACCENT_GREEN)
                self.log_signal.emit(f">> SUNUCU BAĞLANDI: {self.base_url}")
            else:
                self.is_logged_in = False
                self.status_signal.emit(f"GİRİŞ HATASI: {r.status_code}", COLOR_ACCENT_RED)
                self.log_signal.emit(f"!! SUNUCU: Giriş reddedildi — HTTP {r.status_code}")
        except requests.exceptions.ConnectionError:
            self.is_logged_in = False
            self.status_signal.emit("BAĞLANTI YOK", COLOR_ACCENT_RED)
            self.log_signal.emit(f"!! SUNUCU: Bağlantı kurulamadı → {self.base_url}")
        except Exception as e:
            self.is_logged_in = False
            self.status_signal.emit("HATA", COLOR_ACCENT_RED)
            self.log_signal.emit(f"!! SUNUCU GİRİŞ HATASI: {e}")

    def send_telemetry(self):
        """Uçak bağlıyken 1 Hz hızında sunucuya telemetri gönderir ve dosyaya kaydeder."""
        if not getattr(self, "telemetry_ready", False):
            return

        now = datetime.utcnow()
        payload = self.current_telemetry.copy()
        payload["gps_saati"] = {
            "saat":       now.hour,
            "dakika":     now.minute,
            "saniye":     now.second,
            "milisaniye": int(now.microsecond / 1000),
        }
        url = f"{self.base_url}/api/telemetri_gonder"
        try:
            r = requests.post(url, json=payload, timeout=2)
            if r.status_code == 200:
                t = self.current_telemetry
                log_metni = (
                    f"[{now.strftime('%H:%M:%S')}] [TELEMETRİ] Takim={t['takim_numarasi']} | "
                    f"Enlem={t['iha_enlem']:.5f} Boylam={t['iha_boylam']:.5f} | "
                    f"Irtifa={t['iha_irtifa']:.1f}m Hiz={t['iha_hiz']:.1f}m/s | "
                    f"Batarya=%{t['iha_batarya']:.0f} Otonom={t['iha_otonom']} "
                    f"Kilitlenme={t['iha_kilitlenme']}\n"
                )
                with open("telemetri_kayitlari.txt", "a", encoding="utf-8") as dosya:
                    dosya.write(log_metni)
                try:
                    konum_listesi = r.json().get("konumBilgileri", [])
                    if konum_listesi:
                        self.diger_iha_signal.emit(konum_listesi)
                except Exception:
                    pass
            elif r.status_code == 400:
                self.log_signal.emit("!! TELEMETRİ: Hız sınırı aşıldı (400)")
            elif r.status_code == 401:
                self.is_logged_in = False
                self.status_signal.emit("OTURUM DÜŞTÜ", COLOR_ACCENT_RED)
                self.log_signal.emit("!! TELEMETRİ: Oturum geçersiz — yeniden giriş yapılacak.")
            else:
                self.log_signal.emit(f"!! TELEMETRİ REDDEDİLDİ ({r.status_code})")
        except requests.exceptions.Timeout:
            self.log_signal.emit("!! TELEMETRİ: Sunucu zaman aşımı")
        except requests.exceptions.ConnectionError:
            self.is_logged_in = False
            self.status_signal.emit("BAĞLANTI KOPTU", COLOR_ACCENT_RED)
            self.log_signal.emit("!! TELEMETRİ: Bağlantı kesildi — yeniden bağlanılacak.")
        except Exception as e:
            self.log_signal.emit(f"!! TELEMETRİ GÖNDERİM HATASI: {e}")

    def send_kilitlenme(self, otonom_kilitlenme: int):
        if not self.is_logged_in:
            self.log_signal.emit("!! KİLİTLENME: Sunucuya giriş yok!")
            return
        now = datetime.utcnow()
        payload = {
            "kilitlenmeBitisZamani": {
                "saat":       now.hour,
                "dakika":     now.minute,
                "saniye":     now.second,
                "milisaniye": int(now.microsecond / 1000),
            },
            "otonom_kilitlenme": otonom_kilitlenme,
        }
        try:
            r = requests.post(
                f"{self.base_url}/api/kilitlenme_bilgisi", json=payload, timeout=3
            )
            if r.status_code == 200:
                data = r.json()
                if data.get("durum") == 1:
                    self.log_signal.emit(">> KİLİTLENME: Sunucu onayladı ✓")
                else:
                    self.log_signal.emit(f"!! KİLİTLENME REDDEDİLDİ: {data.get('mesaj', '')}")
            else:
                self.log_signal.emit(f"!! KİLİTLENME HATASI ({r.status_code}): {r.text[:120]}")
        except Exception as e:
            self.log_signal.emit(f"!! KİLİTLENME GÖNDERİM HATASI: {e}")

    def send_kamikaze(self, baslangic_dt: datetime, bitis_dt: datetime, qr_metni: str):
        if not self.is_logged_in:
            self.log_signal.emit("!! KAMİKAZE: Sunucuya giriş yok!")
            return

        def _dt_to_dict(dt):
            return {
                "saat":       dt.hour,
                "dakika":     dt.minute,
                "saniye":     dt.second,
                "milisaniye": int(dt.microsecond / 1000),
            }

        payload = {
            "kamikazeBaslangicZamani": _dt_to_dict(baslangic_dt),
            "kamikazeBitisZamani":     _dt_to_dict(bitis_dt),
            "qrMetni":                 qr_metni,
        }
        try:
            r = requests.post(
                f"{self.base_url}/api/kamikaze_bilgisi", json=payload, timeout=3
            )
            if r.status_code == 200:
                self.log_signal.emit(f">> KAMİKAZE BİLGİSİ GÖNDERİLDİ: '{qr_metni}'")
            else:
                self.log_signal.emit(f"!! KAMİKAZE GÖNDERİM HATASI ({r.status_code})")
        except Exception as e:
            self.log_signal.emit(f"!! KAMİKAZE GÖNDERİM HATASI: {e}")

    def send_qr_koordinat(self, lat: float, lon: float):
        if not self.is_logged_in:
            self.log_signal.emit("!! QR KOORDİNAT: Sunucuya giriş yok!")
            return
        payload = {"qrEnlem": lat, "qrBoylam": lon}
        try:
            r = requests.post(
                f"{self.base_url}/api/qr_koordinati_guncelle", json=payload, timeout=3
            )
            if r.status_code == 200:
                self.log_signal.emit(f">> QR KOORDİNATI GÖNDERİLDİ: {lat:.6f}, {lon:.6f}")
            else:
                self.log_signal.emit(f"!! QR KOORDİNAT HATASI ({r.status_code}): {r.text[:80]}")
        except Exception as e:
            self.log_signal.emit(f"!! QR KOORDİNAT GÖNDERİM HATASI: {e}")

    def fetch_hss(self):
        try:
            r = requests.get(f"{self.base_url}/api/hss_koordinatlari", timeout=2)
            if r.status_code == 200:
                self.hss_signal.emit(r.json().get("hss_koordinat_bilgileri", []))
        except Exception:
            pass

    def fetch_qr(self):
        try:
            r = requests.get(f"{self.base_url}/api/qr_koordinati", timeout=2)
            if r.status_code == 200:
                data = r.json()
                lat  = data.get("qrEnlem", 0.0)
                lon  = data.get("qrBoylam", 0.0)
                if lat != 0.0 and lon != 0.0:
                    self.qr_signal.emit(lat, lon)
                    return
            self.qr_signal.emit(0.0, 0.0)
        except Exception:
            self.qr_signal.emit(0.0, 0.0)

    def fetch_server_time(self):
        try:
            r = requests.get(f"{self.base_url}/api/sunucusaati", timeout=2)
            if r.status_code == 200:
                data = r.json()
                now  = datetime.utcnow()
                server_dt = datetime(
                    year=now.year,
                    month=now.month,
                    day=data.get("gun", now.day),
                    hour=data.get("saat", 0),
                    minute=data.get("dakika", 0),
                    second=data.get("saniye", 0),
                    microsecond=data.get("milisaniye", 0) * 1000,
                )
                self.time_offset_signal.emit(server_dt.timestamp() - time.time())
        except Exception:
            pass

    def stop(self):
        self.is_running = False
        self._stop_event.set()
        self.quit()
        self.wait()
