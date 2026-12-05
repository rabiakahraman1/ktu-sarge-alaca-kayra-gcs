import functools
import json
import math
import os
import sys
import time
from datetime import datetime

import requests
from mavsdk.mission_raw import MissionItem
from PyQt5.QtCore import QTimer, Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config import (
    APP_TITLE,
    COLOR_ACCENT_BLUE,
    COLOR_ACCENT_GREEN,
    COLOR_ACCENT_RED,
    COLOR_BG_MAIN,
    COLOR_BG_PANEL,
    COLOR_TEXT_WHITE,
    TEAM_NAME,
)
from pages.cockpit_page import CockpitPage
from pages.mission_page import MissionPage
from pages.telemetry_page import TelemetryPage
from utils.taktik_skor import (
    OwnState,
    RakipTelemetri,
    TaktikSeciciHisterezis,
    haversine_m,
    rank_targets,
)
from workers.mavsdk_worker import MavsdkWorker
from workers.server_thread import SunucuThread


# ==============================================================================
# İRTİFA DİYALOĞU
# ==============================================================================
class AltitudeDialog(QDialog):
    """Haritadan 'Buraya Uç' komutu verildiğinde hedef irtifa soran pencere."""

    def __init__(self, parent=None, current_alt=30.0):
        super().__init__(parent)
        self.setWindowTitle("Altitude")
        self.setFixedSize(300, 150)
        self.setStyleSheet(f"background-color: {COLOR_BG_PANEL}; color: white;")

        layout = QVBoxLayout()

        input_layout = QHBoxLayout()
        input_layout.addWidget(QLabel("Value:"))
        self.alt_input = QLineEdit(str(int(current_alt)))
        self.alt_input.setStyleSheet("background-color: white; color: black; font-weight: bold;")
        input_layout.addWidget(self.alt_input)
        layout.addLayout(input_layout)

        btn_layout = QHBoxLayout()
        self.btn_ok = QPushButton("OK")
        self.btn_ok.clicked.connect(self.accept)
        self.btn_ok.setStyleSheet(f"background-color: {COLOR_ACCENT_BLUE}; color: white; padding: 5px;")

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_cancel.setStyleSheet("background-color: #555; color: white; padding: 5px;")

        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addWidget(self.btn_ok)
        layout.addLayout(btn_layout)
        self.setLayout(layout)

    def get_value(self):
        try:
            return float(self.alt_input.text())
        except Exception:
            return 30.0


# ==============================================================================
# GEOMETRİ YARDIMCISI
# ==============================================================================
def is_point_in_polygon(lat, lon, polygon):
    """Verilen koordinatın geofence poligonu içinde olup olmadığını kontrol eder."""
    if not polygon or len(polygon) < 3:
        return True
    x, y = lon, lat
    inside = False
    n = len(polygon)
    p1x, p1y = polygon[0][1], polygon[0][0]
    for i in range(n + 1):
        p2x, p2y = polygon[i % n][1], polygon[i % n][0]
        if y > min(p1y, p2y) and y <= max(p1y, p2y) and x <= max(p1x, p2x):
            if p1y != p2y:
                xints = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
            if p1x == p2x or x <= xints:
                inside = not inside
        p1x, p1y = p2x, p2y
    return inside


# ==============================================================================
# ANA PENCERE
# ==============================================================================
class MainWindow(QMainWindow):
    """Yer Kontrol İstasyonu ana penceresi ve sayfa/worker yöneticisi."""

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_TITLE)
        self.setGeometry(100, 100, 1400, 850)
        self.setStyleSheet(f"background-color: {COLOR_BG_MAIN}; color: {COLOR_TEXT_WHITE};")

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # --- Üst Menü (Navbar) ---
        navbar = QFrame()
        navbar.setFixedHeight(60)
        navbar.setStyleSheet(f"background-color: #1a1a1a; border-bottom: 3px solid {COLOR_ACCENT_BLUE};")
        nav_layout = QHBoxLayout(navbar)

        self.stack = QStackedWidget()

        self.btn_cockpit = QPushButton("KOKPİT")
        self.btn_mission = QPushButton("GÖREV")
        self.btn_telemetry = QPushButton("VERİLER")
        self.nav_btns = [self.btn_cockpit, self.btn_mission, self.btn_telemetry]

        for i, btn in enumerate(self.nav_btns):
            btn.setCheckable(True)
            btn.setFixedWidth(140)
            btn.setFixedHeight(40)
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: transparent;
                    color: #aaaaaa;
                    font-weight: bold;
                    font-size: 14px;
                    border: none;
                }}
                QPushButton:checked {{
                    color: {COLOR_ACCENT_BLUE};
                    border-bottom: 3px solid {COLOR_ACCENT_BLUE};
                }}
                QPushButton:hover {{
                    color: white;
                }}
                """
            )
            btn.clicked.connect(lambda checked, idx=i: self.switch_page(idx))
            nav_layout.addWidget(btn)

        nav_layout.addStretch()

        self.lbl_team = QLabel(TEAM_NAME)
        self.lbl_team.setFont(QFont("Arial", 18, QFont.Bold))
        self.lbl_team.setStyleSheet("color: white; letter-spacing: 2px;")
        nav_layout.addWidget(self.lbl_team)
        nav_layout.addStretch()

        # --- İHA Bağlantı Paneli ---
        conn_frame = QFrame()
        conn_frame.setStyleSheet("background-color: #1a1a1a; border-radius: 5px; margin-right: 10px;")
        conn_layout = QHBoxLayout(conn_frame)
        conn_layout.setContentsMargins(10, 5, 10, 5)
        conn_layout.setSpacing(10)

        combo_style = f"""
            QComboBox {{
                background-color: #2b2b2b;
                color: {COLOR_ACCENT_BLUE};
                border: 1px solid #555;
                border-radius: 6px;
                padding: 5px;
                padding-left: 10px;
                font-weight: bold;
                min-width: 100px;
            }}
            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 35px;
                border-left-width: 1px;
                border-left-color: #555;
                border-left-style: solid;
                background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #444, stop:1 #222);
                border-top-right-radius: 6px;
                border-bottom-right-radius: 6px;
            }}
            QComboBox::drop-down:hover {{
                background-color: #555;
            }}
            QComboBox::down-arrow {{
                image: none;
                border-left: 6px solid transparent;
                border-right: 6px solid transparent;
                border-top: 7px solid #aaaaaa;
                width: 0;
                height: 0;
                subcontrol-position: center;
                subcontrol-origin: padding;
            }}
            QComboBox::down-arrow:on {{
                border-top: none;
                border-bottom: 7px solid {COLOR_ACCENT_BLUE};
                top: 1px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #222;
                color: white;
                selection-background-color: {COLOR_ACCENT_BLUE};
                border: 1px solid #444;
                border-radius: 4px;
                outline: none;
                padding: 4px;
            }}
        """

        lbl_tip = QLabel("TIP:")
        lbl_tip.setStyleSheet("color: #aaaaaa; font-weight: bold;")

        self.combo_port = QComboBox()
        self.combo_port.addItems(["UDP", "TCP", "COM / Serial"])
        self.combo_port.setFixedWidth(115)
        self.combo_port.setStyleSheet(combo_style)

        self.lbl_conn_input = QLabel("PORT:")
        self.lbl_conn_input.setStyleSheet("color: #aaaaaa; font-weight: bold;")
        self.inp_conn = QLineEdit()
        self.inp_conn.setFixedWidth(130)
        self.inp_conn.setStyleSheet(
            "background-color: #2b2b2b; color: #00bfff; border: 1px solid #555;"
            "border-radius: 6px; padding: 5px 8px; font-weight: bold;"
        )

        lbl_baud = QLabel("BAUD:")
        lbl_baud.setStyleSheet("color: #aaaaaa; font-weight: bold;")
        self.combo_baud = QComboBox()
        self.combo_baud.addItems(["57600", "115200", "9600", "19200", "38400", "230400"])
        self.combo_baud.setFixedWidth(100)
        self.combo_baud.setStyleSheet(combo_style)

        self.combo_port.currentTextChanged.connect(self._on_port_type_changed)
        self._on_port_type_changed(self.combo_port.currentText())

        self.btn_uav_connect = QPushButton("BAĞLAN")
        self.btn_uav_connect.setCursor(Qt.PointingHandCursor)
        self.btn_uav_connect.setStyleSheet(
            f"""
            QPushButton {{
                background-color: transparent;
                color: {COLOR_ACCENT_GREEN};
                font-weight: bold;
                border: 2px solid {COLOR_ACCENT_GREEN};
                padding: 5px 20px;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: {COLOR_ACCENT_GREEN};
                color: black;
            }}
            """
        )
        self.btn_uav_connect.clicked.connect(self.toggle_connection)

        conn_layout.addWidget(lbl_tip)
        conn_layout.addWidget(self.combo_port)
        conn_layout.addWidget(self.lbl_conn_input)
        conn_layout.addWidget(self.inp_conn)
        conn_layout.addWidget(lbl_baud)
        conn_layout.addWidget(self.combo_baud)
        conn_layout.addWidget(self.btn_uav_connect)
        nav_layout.addWidget(conn_frame)

        # --- Sayfalar ---
        self.page1 = CockpitPage()
        self.page2 = MissionPage()
        self.page3 = TelemetryPage()

        self.stack.addWidget(self.page1)
        self.stack.addWidget(self.page2)
        self.stack.addWidget(self.page3)

        main_layout.addWidget(navbar)
        main_layout.addWidget(self.stack)
        self.switch_page(0)

        # --- Durum Değişkenleri ---
        self.mavlink_thread = None
        self.sunucu_thread = None
        self.current_lat = 0.0
        self.current_lon = 0.0
        self.current_alt = 0.0
        self.current_msl_alt = 0.0
        self.last_map_update_time = 0
        self.last_logged_wp_no = -1

        self.taktik_hisar = TaktikSeciciHisterezis()

        # --- Sinyal / Buton Bağlantıları ---
        self.page1.btn_send_commands.clicked.connect(self.action_send_slider_commands)
        self.page1.request_fly_to.connect(self.action_fly_to_target)

        self.page2.btn_upload.clicked.connect(self.upload_mission_to_uav)
        self.page2.btn_clear_mission.clicked.connect(self.action_clear_mission_from_uav)
        self.page2.btn_download.clicked.connect(self.action_download_mission_from_uav)
        self.page2.btn_upload_fence.clicked.connect(self.action_upload_fence)

        self.page1.btn_arm.clicked.connect(self.action_arm)
        self.page1.btn_disarm.clicked.connect(self.action_disarm)
        self.page1.btn_skip_wp.clicked.connect(self.action_skip_waypoint)
        self.page1.btn_set_mode_ok.clicked.connect(self.action_change_mode_from_combo)

        self.page3.btn_connect.clicked.connect(self.toggle_sunucu_connection)

        self.page1.btn_kilit_basla.clicked.connect(self.action_takip_baslat)
        self.page1.btn_kilit_birak.clicked.connect(self.action_takip_iptal)
        self.page1.btn_kami_qr_goster.clicked.connect(self.action_qr_odakla)
        self.page1.btn_kami_dalis.clicked.connect(self.action_kamikaze_baslat)
        self.page1.btn_kami_iptal.clicked.connect(self.action_kamikaze_iptal)

        self._prev_kilitlenme = 0
        self.server_qr_lat = 0.0
        self.server_qr_lon = 0.0

        self.is_tracking_active = False
        self.tracked_team_id = None

        self.is_kamikaze_active = False
        self.kami_phase = 0  # 0: Kapalı, 1: İntikal, 2: Dalış, 3: Kalkış
        self.kamikaze_mode_engaged = False
        self.kami_prev_alt = 0.0

        # Jetson HTTP API üzerinden QR çözüm sonucunu 1 Hz'de sorgula
        self._last_qr_text = ""
        self._qr_poll_timer = QTimer(self)
        self._qr_poll_timer.timeout.connect(self._poll_qr_result)
        self._qr_poll_timer.start(1000)

        # İhlal ve sayaç durumları
        self.hss_zones = []
        self.toplam_yasakli_sure = 0.0
        self.is_in_hss = False
        self.hss_son_zaman = 0.0

        self.sunucu_kopma_sayisi = 0
        self.is_server_disconnected = False
        self.sunucu_kopma_baslangic = 0.0

        self.geofence_polygon = []
        self.sinir_ihlali_sayisi = 0
        self.is_out_of_bounds = False
        self.sinir_ihlali_baslangic = 0.0

    def _on_port_type_changed(self, text):
        self.lbl_conn_input.setText("PORT:")
        if text == "UDP":
            self.inp_conn.setPlaceholderText("14550")
        elif text == "TCP":
            self.inp_conn.setPlaceholderText("5760")
        else:
            self.inp_conn.setPlaceholderText("/dev/ttyUSB0  veya  COM3")

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_btns):
            btn.setChecked(i == index)

    def toggle_connection(self):
        if self.mavlink_thread is not None and self.mavlink_thread.isRunning():
            self.mavlink_thread.stop()
            self.mavlink_thread = None

            if self.sunucu_thread:
                self.sunucu_thread.telemetry_ready = False

            self.page1.remove_drone_icon()
            self.page2.remove_drone_icon()

            self.btn_uav_connect.setText("BAĞLAN")
            self.btn_uav_connect.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: transparent;
                    color: {COLOR_ACCENT_GREEN};
                    font-weight: bold;
                    border: 2px solid {COLOR_ACCENT_GREEN};
                    padding: 5px 20px;
                    border-radius: 4px;
                }}
                """
            )
            self.lbl_team.setText(f"{TEAM_NAME} (Bağlantı Kesildi)")
        else:
            conn_type = self.combo_port.currentText()
            baud = int(self.combo_baud.currentText())
            user_input = self.inp_conn.text().strip() or self.inp_conn.placeholderText().strip()

            if conn_type == "UDP":
                port_num = user_input.split(":")[-1]
                connection_str = f"udp://0.0.0.0:{port_num}"
            elif conn_type == "TCP":
                port_num = user_input.split(":")[-1]
                connection_str = f"tcp://127.0.0.1:{port_num}"
            else:
                connection_str = f"serial://{user_input}:{baud}"

            self.mavlink_thread = MavsdkWorker(connection_str, baudrate=baud)
            self.mavlink_thread.telemetry_update.connect(self.on_telemetry_received)
            self.mavlink_thread.log_message.connect(self.on_log_received)
            self.mavlink_thread.start()

            self.btn_uav_connect.setText("KES")
            self.btn_uav_connect.setStyleSheet(
                "background-color: red; color: white; font-weight: bold; border: none; padding: 5px 20px;"
            )
            self.lbl_team.setText(TEAM_NAME)

    def toggle_sunucu_connection(self):
        if self.sunucu_thread is not None and self.sunucu_thread.isRunning():
            self.sunucu_thread.stop()
            self.sunucu_thread = None

            self.page3.btn_connect.setText("BAĞLAN")
            self.page3.btn_connect.setStyleSheet(
                f"background-color: {COLOR_ACCENT_BLUE}; color: white; font-weight: bold; padding: 6px 15px; border-radius: 4px;"
            )
            self.page3.lbl_status.setText("BAĞLI DEĞİL")
            self.page3.lbl_status.setStyleSheet(
                f"color: {COLOR_ACCENT_RED}; font-weight: bold; border:none; margin-left: 10px;"
            )
            self.page1.log_list.addItem(">> SUNUCU: Bağlantı kesildi.")
            self.clear_all_server_drawings()
        else:
            ip = self.page3.inp_ip.text()
            port = self.page3.inp_port.text()
            kadi = self.page3.inp_id.text()
            sifre = self.page3.inp_pass.text()

            if not kadi or not sifre:
                self.page1.log_list.addItem("!! SUNUCU HATA: Lütfen ID ve Şifre giriniz!")
                return

            self.page3.btn_connect.setText("KES")
            self.page3.btn_connect.setStyleSheet(
                "background-color: #d32f2f; color: white; font-weight: bold; padding: 6px 15px; border-radius: 4px;"
            )
            self.page3.lbl_status.setText("BAĞLANILIYOR...")
            self.page3.lbl_status.setStyleSheet(
                "color: yellow; font-weight: bold; border:none; margin-left: 10px;"
            )

            self.sunucu_thread = SunucuThread(ip, port, kadi, sifre)
            self.sunucu_thread.status_signal.connect(self.update_sunucu_status)
            self.sunucu_thread.log_signal.connect(self.on_log_received)
            self.sunucu_thread.hss_signal.connect(self.on_hss_received)
            self.sunucu_thread.qr_signal.connect(self.on_qr_received)
            self.sunucu_thread.diger_iha_signal.connect(self.on_diger_iha_received)
            self.sunucu_thread.time_offset_signal.connect(self.page1.camera_system.update_time_offset)
            self.sunucu_thread.start()

    def update_sunucu_status(self, text, color):
        self.page3.lbl_status.setText(text)
        self.page3.lbl_status.setStyleSheet(
            f"color: {color}; font-weight: bold; border:none; margin-left: 10px;"
        )

        if color == COLOR_ACCENT_RED:
            self.clear_all_server_drawings()
            if not self.is_server_disconnected:
                self.is_server_disconnected = True
                self.sunucu_kopma_sayisi += 1
                self.sunucu_kopma_baslangic = time.time()
                self.page1.lbl_kopma_sayisi.setText(f"Sunucu Kopma: {self.sunucu_kopma_sayisi} Kez")
        elif color == COLOR_ACCENT_GREEN and self.is_server_disconnected:
            self.is_server_disconnected = False
            self.animate_and_reset_label(self.page1.lbl_kopma_suresi, "Kopukluk Süresi: 0.0 sn")

    def on_hss_received(self, hss_list):
        self.hss_zones = hss_list
        self.page1.draw_hss_zones(json.dumps(hss_list))

    def on_qr_received(self, lat, lon):
        self.server_qr_lat = lat
        self.server_qr_lon = lon
        self.page1.draw_qr_target(lat, lon)

    def on_diger_iha_received(self, konum_listesi):
        """Sunucudan gelen rakipleri puanlar, haritada günceller ve aktif takipteki hedefi Jetson'a iletir."""
        if self.sunucu_thread and self.sunucu_thread.is_logged_in:
            my_tel = self.sunucu_thread.current_telemetry
            own_state = OwnState(
                lat=my_tel.get("iha_enlem", 0.0),
                lon=my_tel.get("iha_boylam", 0.0),
                alt_m=my_tel.get("iha_irtifa", 0.0),
                yonelme_deg=my_tel.get("iha_yonelme", 0.0),
                hiz_ms=my_tel.get("iha_hiz", 0.0),
            )
        else:
            own_state = OwnState()

        rakipler = [
            RakipTelemetri(
                takim_numarasi=int(iha.get("takim_numarasi", 0)),
                iha_enlem=iha.get("iha_enlem", 0.0),
                iha_boylam=iha.get("iha_boylam", 0.0),
                iha_irtifa=iha.get("iha_irtifa", 0.0),
                iha_yonelme=iha.get("iha_yonelme", 0.0),
                iha_hizi=iha.get("iha_hiz", 0.0),
                zaman_farki=iha.get("zaman_farki", 0.0),
            )
            for iha in konum_listesi
        ]

        sirali_hedefler = rank_targets(own=own_state, rakipler=rakipler, hisar=self.taktik_hisar)
        self.page1.update_rival_list(sirali_hedefler)

        # Listeden çıkan rakiplerin kalmaması için eski ikonları temizle
        self.page1.clear_rival_markers()
        for iha in konum_listesi:
            try:
                self.page1.draw_rival_iha(
                    iha["takim_numarasi"],
                    iha["iha_enlem"],
                    iha["iha_boylam"],
                    iha.get("iha_irtifa", 0),
                    iha.get("iha_yonelme", 0),
                )
            except Exception:
                pass

        if self.is_tracking_active and self.tracked_team_id:
            for iha in konum_listesi:
                if str(iha.get("takim_numarasi")) == str(self.tracked_team_id):
                    self.tracked_rival_lat = iha.get("iha_enlem", 0.0)
                    self.tracked_rival_lon = iha.get("iha_boylam", 0.0)

                    gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
                    try:
                        url = f"http://{gorev_bilgisayari_ip}:8000/hedef_guncelle"
                        r = requests.post(url, json=iha, timeout=1.0)
                        if r.status_code != 200:
                            self.page1.log_list.addItem(f"!! HEDEF GÜNCELLE HATASI ({r.status_code})")
                    except Exception as e:
                        self.page1.log_list.addItem(f"!! HEDEF GÜNCELLE AĞ HATASI: {e}")
                    break

    def on_telemetry_received(
        self, roll, pitch, yaw, alt, speed, bat, sats, fix_type, hdop, mode, lat, lon, t_lat, t_lon, msl_alt, wp_no
    ):
        if mode == "HOLD":
            mode = "LOITER"

        def safe(val):
            try:
                v = float(val)
                return 0.0 if math.isnan(v) else v
            except Exception:
                return 0.0

        s_roll, s_pitch, s_yaw = safe(roll), safe(pitch), safe(yaw)
        s_alt, s_speed, s_bat = safe(alt), safe(speed), safe(bat)
        s_lat, s_lon = safe(lat), safe(lon)
        s_t_lat, s_t_lon = safe(t_lat), safe(t_lon)
        s_msl_alt = safe(msl_alt)

        self.current_lat = s_lat
        self.current_lon = s_lon
        self.current_alt = s_alt
        self.current_msl_alt = s_msl_alt
        self.current_wp_no = wp_no

        current_time = time.time()

        # 1. HSS (Yasaklı Bölge) Kontrolü
        in_any_hss = any(
            haversine_m(s_lat, s_lon, zone.get("hssEnlem", 0), zone.get("hssBoylam", 0))
            <= zone.get("hssYaricap", 0)
            for zone in self.hss_zones
        )
        if in_any_hss:
            if not self.is_in_hss:
                self.is_in_hss = True
                self.hss_son_zaman = current_time
            else:
                self.toplam_yasakli_sure += current_time - self.hss_son_zaman
                self.hss_son_zaman = current_time
            self.page1.lbl_yasakli_sure.setText(f"HSS'de Geçen Süre: {self.toplam_yasakli_sure:.1f} sn")
        else:
            self.is_in_hss = False

        # 2. Geofence (Sınır) İhlali Kontrolü
        if self.geofence_polygon and len(self.geofence_polygon) >= 3:
            if not is_point_in_polygon(s_lat, s_lon, self.geofence_polygon):
                if not self.is_out_of_bounds:
                    self.is_out_of_bounds = True
                    self.sinir_ihlali_sayisi += 1
                    self.sinir_ihlali_baslangic = current_time
                    self.page1.lbl_sinir_sayisi.setText(f"Sınır İhlali: {self.sinir_ihlali_sayisi} Kez")
                gecen_sure = current_time - self.sinir_ihlali_baslangic
                self.page1.lbl_sinir_suresi.setText(f"Sınır Dışı Süresi: {gecen_sure:.1f} sn")
            elif self.is_out_of_bounds:
                self.is_out_of_bounds = False
                self.animate_and_reset_label(self.page1.lbl_sinir_suresi, "Sınır Dışı Süresi: 0.0 sn")

        # 3. Sunucu Kopukluk Süresi
        if self.is_server_disconnected:
            kopma_suresi = current_time - self.sunucu_kopma_baslangic
            self.page1.lbl_kopma_suresi.setText(f"Kopukluk Süresi: {kopma_suresi:.1f} sn")

        # --- Harita Hedef Çizgisi Öncelikleri ---
        final_target_lat = 0.0
        final_target_lon = 0.0

        if self.is_tracking_active and self.tracked_team_id:
            final_target_lat = getattr(self, "tracked_rival_lat", 0.0)
            final_target_lon = getattr(self, "tracked_rival_lon", 0.0)
        elif self.is_kamikaze_active:
            final_target_lat = self.server_qr_lat
            final_target_lon = self.server_qr_lon
        elif "AUTO" in mode or "MISSION" in mode:
            current_display_wp = wp_no + 1
            self.page1.lbl_current_wp.setText(f"WP: {current_display_wp}")
            self.page1.chk_skip_lock.setEnabled(True)

            if wp_no != self.last_logged_wp_no:
                if self.last_logged_wp_no != -1:
                    cmd_type = "WAYPOINT"
                    try:
                        cmd_widget = self.page2.wp_table.cellWidget(wp_no, 1)
                        if cmd_widget:
                            cmd_type = cmd_widget.currentText()
                    except Exception:
                        pass

                    if cmd_type == "DO_LAND_START":
                        self.page1.log_list.addItem(f">> Görev: WP {current_display_wp} -> İniş sekansı.")
                    elif cmd_type == "RTL":
                        self.page1.log_list.addItem(f">> Görev: WP {current_display_wp} -> RTL başladı.")
                    elif cmd_type == "LAND":
                        self.page1.log_list.addItem(
                            f">> Görev: WP {current_display_wp} -> LAND hedefine alçalınıyor."
                        )
                    else:
                        self.page1.log_list.addItem(
                            f">> Görev Güncellendi: Yönelilen Hedef -> WP {current_display_wp}"
                        )
                self.last_logged_wp_no = wp_no

            table = self.page2.wp_table
            if wp_no < table.rowCount():
                try:
                    final_target_lat = float(table.item(wp_no, 2).text())
                    final_target_lon = float(table.item(wp_no, 3).text())
                except Exception:
                    final_target_lat, final_target_lon = s_t_lat, s_t_lon
            else:
                final_target_lat, final_target_lon = s_t_lat, s_t_lon
        else:
            self.page1.lbl_current_wp.setText("WP: --")
            self.page1.chk_skip_lock.setChecked(False)
            self.page1.chk_skip_lock.setEnabled(False)
            if s_t_lat != 0.0 and s_t_lon != 0.0:
                final_target_lat, final_target_lon = s_t_lat, s_t_lon

        def fmt(val):
            try:
                return "NaN" if math.isnan(float(val)) else f"{float(val):.1f}"
            except Exception:
                return "NaN"

        self.page1.lbl_speed_v.setText(fmt(speed))
        self.page1.lbl_alt_v.setText(fmt(alt))
        self.page1.lbl_bat_v.setText(fmt(bat))
        self.page1.lbl_rssi_v.setText("100%")
        self.page1.lbl_gps_v.setText(str(sats))
        self.page1.lbl_hdop_v.setText(f"{hdop:.1f}" if hdop < 90 else "--")

        if hdop < 1.5:
            hdop_color = "#00e676"
        elif hdop <= 2.5:
            hdop_color = "#ffeb3b"
        else:
            hdop_color = "#d32f2f"
        self.page1.lbl_hdop_v.setStyleSheet(
            f"color: {hdop_color}; font-size: 14px; font-weight: bold; border:none;"
        )

        if fix_type >= 3 and sats >= 8 and hdop <= 2.5:
            status_text, status_color = "3D FIX", "#00e676"
        elif fix_type == 2 or (fix_type >= 3 and sats < 8):
            status_text, status_color = "2D/ZAYIF", "#ffeb3b"
        else:
            status_text, status_color = "NO FIX", "#d32f2f"

        self.page1.lbl_gps_status_v.setText(status_text)
        self.page1.lbl_gps_status_v.setStyleSheet(
            f"color: {status_color}; font-size: 14px; font-weight: bold; border:none;"
        )

        hud_mode = mode
        if self.mavlink_thread:
            if self.mavlink_thread.t_armed:
                self.page1.lbl_arm_status.setText("ARMED")
                self.page1.lbl_arm_status.setStyleSheet(
                    "background-color: #2e7d32; color: white; font-weight: bold;"
                    "border: 1px solid #4caf50; border-radius: 4px;"
                )
            else:
                self.page1.lbl_arm_status.setText("DISARMED")
                self.page1.lbl_arm_status.setStyleSheet(
                    "background-color: #333; color: red; font-weight: bold;"
                    "border: 1px solid #555; border-radius: 4px;"
                )
                hud_mode = "DISARMED"

        self.page1.hud.update_telemetry(
            s_roll, s_pitch, s_yaw, s_alt, s_speed, s_bat, sats, hud_mode, speed, alt, bat
        )
        self.page1.lbl_current_mode_display.setText(mode)

        if current_time - self.last_map_update_time > 0.1:
            if s_lat != 0 and s_lon != 0:
                current_tab = self.stack.currentIndex()
                if current_tab == 0:
                    self.page1.update_drone_position(
                        s_lat, s_lon, s_yaw, final_target_lat, final_target_lon
                    )
                elif current_tab == 1:
                    self.page2.update_drone_position(
                        s_lat, s_lon, s_yaw, final_target_lat, final_target_lon
                    )
            self.last_map_update_time = current_time

        # --- Kamikaze Faz ve İrtifa Yönetimi ---
        self.page1.update_kami_irtifa(s_alt)

        if self.is_kamikaze_active:
            if mode == "OFFBOARD":
                self.kamikaze_mode_engaged = True
            elif self.kamikaze_mode_engaged and mode != "OFFBOARD":
                self.is_kamikaze_active = False
                self.kami_phase = 0
                self.kamikaze_mode_engaged = False
                self.page1.update_kami_durum("--", "#ff9800")
            else:
                alt_diff = s_alt - self.kami_prev_alt
                self.kami_prev_alt = s_alt
                tolerans = 0.5

                if self.kami_phase == 1 and alt_diff < -tolerans:
                    self.kami_phase = 2
                    self.page1.update_kami_durum("DALIŞ", "#ff5252")
                elif self.kami_phase == 2 and alt_diff > tolerans:
                    self.kami_phase = 3
                    self.page1.update_kami_durum("KALKIŞ / PAS GEÇME", "#ffeb3b")

        if self.is_kamikaze_active:
            alt_diff = s_alt - self.kami_prev_alt
            self.kami_prev_alt = s_alt
            if alt_diff < -0.3:
                self.page1.update_kami_durum("DALIŞ", "#ff5252")
            elif alt_diff > 0.3:
                self.page1.update_kami_durum("KALKIŞ / PAS GEÇME", "#ffeb3b")
        else:
            self.page1.update_kami_durum("--", "#ff9800")

        # --- Yarışma Sunucusu Telemetri Paketi ---
        if self.sunucu_thread and self.sunucu_thread.is_logged_in:
            is_otonom = 1 if ("MISSION" in mode or "AUTO" in mode or "RTL" in mode) else 0
            cam = getattr(self.page1, "camera_system", None)
            is_kilitlenme = int(getattr(cam, "is_locked", False)) if cam else 0

            self.sunucu_thread.current_telemetry.update(
                {
                    "iha_enlem":       s_lat,
                    "iha_boylam":      s_lon,
                    "iha_irtifa":      s_msl_alt,
                    "iha_dikilme":     s_pitch,
                    "iha_yonelme":     s_yaw,
                    "iha_yatis":       s_roll,
                    "iha_hiz":         s_speed,
                    "iha_batarya":     s_bat,
                    "iha_otonom":      is_otonom,
                    "iha_kilitlenme":  is_kilitlenme,
                    "hedef_merkez_X":  int(getattr(cam, "target_center_x", 0)) if cam else 0,
                    "hedef_merkez_Y":  int(getattr(cam, "target_center_y", 0)) if cam else 0,
                    "hedef_genislik":  int(getattr(cam, "target_width", 0)) if cam else 0,
                    "hedef_yukseklik": int(getattr(cam, "target_height", 0)) if cam else 0,
                }
            )
            self.sunucu_thread.telemetry_ready = True

            if self._prev_kilitlenme == 1 and is_kilitlenme == 0:
                self.sunucu_thread.send_kilitlenme(otonom_kilitlenme=is_otonom)
            self._prev_kilitlenme = is_kilitlenme

    def on_log_received(self, message):
        self.page1.log_list.addItem(f">> {message}")
        if "Fail" in message or "Error" in message:
            self.page1.btn_tab_logs.setStyleSheet("background-color: #d32f2f; color: white;")

    def clear_all_server_drawings(self):
        self.page1.clear_rival_markers()
        self.page1.draw_hss_zones("[]")
        self.page1.draw_qr_target(0.0, 0.0)
        self.server_qr_lat = 0.0
        self.server_qr_lon = 0.0

    def closeEvent(self, event):
        if self.mavlink_thread and self.mavlink_thread.isRunning():
            try:
                self.mavlink_thread.log_message.disconnect()
                self.mavlink_thread.telemetry_update.disconnect()
            except Exception:
                pass
            self.mavlink_thread.stop()
        if self.sunucu_thread and self.sunucu_thread.isRunning():
            self.sunucu_thread.stop()
        if self.page1.camera_system.is_running:
            self.page1.camera_system.stop()
        event.accept()

    def action_arm(self):
        if self.mavlink_thread and self.mavlink_thread.isRunning():
            self.mavlink_thread.arm()
        else:
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok !!")

    def action_disarm(self):
        if self.mavlink_thread and self.mavlink_thread.isRunning():
            self.mavlink_thread.disarm()
        else:
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok !!")

    def action_set_mode(self, mode_name):
        if self.mavlink_thread and self.mavlink_thread.isRunning():
            self.mavlink_thread.t_target_lat = 0.0
            self.mavlink_thread.t_target_lon = 0.0
            self.mavlink_thread.set_mode_safe(mode_name)
        else:
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok !!")

    def action_takeoff(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok !!")
            return
        if not self.mavlink_thread.t_armed:
            self.page1.log_list.addItem("!! GÜVENLİK İHLALİ: Önce uçağı ARM etmelisiniz!")
            return

        async def _do_takeoff():
            try:
                target_alt = max(30.0, float(self.page1.slider_alt.value()))
                await self.mavlink_thread.drone.action.set_takeoff_altitude(target_alt)
                await self.mavlink_thread.drone.action.takeoff()
                self.page1.log_list.addItem(f">> {target_alt}m irtifaya kalkış başlatıldı!")
            except Exception as e:
                self.page1.log_list.addItem(f"!! Kalkış Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_do_takeoff())

    def action_qr_odakla(self):
        if self.server_qr_lat == 0.0 or self.server_qr_lon == 0.0:
            self.page1.log_list.addItem("!! HATA: Sunucudan geçerli bir QR koordinatı henüz alınmadı!")
            return
        self.page1.focus_map_on_qr(self.server_qr_lat, self.server_qr_lon)
        self.page1.log_list.addItem(
            f">> HARİTA: QR hedefine odaklanıldı ({self.server_qr_lat:.5f}, {self.server_qr_lon:.5f}) ve Serbest Moda geçildi."
        )

    def action_kamikaze_baslat(self):
        qr_lat, qr_lon = self.server_qr_lat, self.server_qr_lon
        if qr_lat == 0.0 or qr_lon == 0.0:
            self.page1.log_list.addItem("!! HATA: Sunucudan geçerli bir QR koordinatı henüz alınmadı!")
            return

        gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
        url = f"http://{gorev_bilgisayari_ip}:8000/kamikaze_baslat"
        payload = {"qr_lat": qr_lat, "qr_lon": qr_lon}

        self.page1.log_list.addItem(
            f">> KAMİKAZE: Jetson'a dalış emri gönderiliyor... Hedef: {qr_lat:.6f}, {qr_lon:.6f}"
        )

        try:
            res = requests.post(url, json=payload, timeout=3)
            if res.status_code == 200:
                self.is_kamikaze_active = True
                self.kami_phase = 1
                self.kamikaze_mode_engaged = False
                self.kami_prev_alt = self.current_alt
                self.page1.update_kami_durum("İNTİKAL", "#00bfff")

                self._kamikaze_baslangic_dt = datetime.utcnow()
                if self.sunucu_thread and self.sunucu_thread.is_logged_in:
                    self.sunucu_thread.send_qr_koordinat(qr_lat, qr_lon)
            else:
                self.page1.log_list.addItem(
                    f"!! KAMİKAZE HATASI: Görev bilgisayarı hata döndürdü (HTTP {res.status_code})"
                )
        except requests.exceptions.Timeout:
            self.page1.log_list.addItem("!! AĞ HATASI: Jetson yanıt vermiyor (Zaman Aşımı).")
        except requests.exceptions.ConnectionError:
            self.page1.log_list.addItem("!! AĞ HATASI: Jetson'a bağlanılamadı, portu (8000) kontrol edin.")
        except Exception as e:
            self.page1.log_list.addItem(f"!! BEKLENMEYEN HATA: {e}")

    def action_kamikaze_iptal(self):
        self.page1.log_list.addItem(">> İPTAL: Görev bilgisayarına dalış iptal emri gönderiliyor...")
        gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
        url = f"http://{gorev_bilgisayari_ip}:8000/kamikaze_iptal"

        try:
            res = requests.get(url, timeout=3)
            if res.status_code == 200:
                self.page1.log_list.addItem(">> İPTAL: Jetson üzerindeki kamikaze_mission.py durduruldu.")
                self.is_kamikaze_active = False
                self.kami_phase = 0
                self.kamikaze_mode_engaged = False
                self.page1.update_kami_durum("İPTAL EDİLDİ", "#aaaaaa")
            else:
                self.page1.log_list.addItem(f"!! İPTAL HATASI: Jetson (HTTP {res.status_code})")
                self.is_kamikaze_active = False
        except Exception as e:
            self.page1.log_list.addItem(f"!! İPTAL AĞ HATASI: İptal emri iletilemedi! ({e})")

        if self.mavlink_thread and self.mavlink_thread.isRunning():
            self.mavlink_thread.set_mode_safe("LOITER")
            self.page1.log_list.addItem(">> GÜVENLİK: Kamikaze iptal edildi, sabit kanat LOITER modunda turluyor.")

    def _poll_qr_result(self):
        gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
        if not gorev_bilgisayari_ip:
            return

        url = f"http://{gorev_bilgisayari_ip}:8000/qr_sonuc"
        try:
            res = requests.get(url, timeout=0.5)
            if res.status_code == 200:
                qr_metni = res.json().get("qr_metni", "")
                if qr_metni and qr_metni != self._last_qr_text:
                    self._last_qr_text = qr_metni
                    self.is_kamikaze_active = False
                    self.kami_phase = 0
                    self.kamikaze_mode_engaged = False

                    self.page1.update_qr_solved_text(qr_metni)
                    self.page1.log_list.addItem(f"🎯 QR ŞİFRE ÇÖZÜLDÜ: {qr_metni}")
                    self.page1.update_kami_durum("BAŞARILI - KALKIŞ", "#00e676")

                    if self.sunucu_thread and self.sunucu_thread.is_logged_in:
                        baslangic = getattr(self, "_kamikaze_baslangic_dt", datetime.utcnow())
                        self.sunucu_thread.send_kamikaze(baslangic, datetime.utcnow(), qr_metni)
        except Exception:
            pass

    def action_send_slider_commands(self):
        target_alt = self.page1.slider_alt.value()
        target_speed = self.page1.slider_speed.value()
        self.page1.log_list.addItem(
            f">> GÜNCELLENİYOR: Hava Hızı {target_speed} m/s | İrtifa {target_alt} m"
        )

        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok, Komut Gönderilemedi !!")
            return

        async def _update_speed_alt():
            try:
                await self.mavlink_thread.drone.action.set_current_speed(float(target_speed))
                target_msl = (self.current_msl_alt - self.current_alt) + target_alt
                await self.mavlink_thread.drone.action.goto_location(
                    self.current_lat, self.current_lon, target_msl, 0
                )
            except Exception as e:
                self.page1.log_list.addItem(f"!! Hız/İrtifa Güncelleme Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_update_speed_alt())

    def action_fly_to_target(self, lat, lon):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok !!")
            return

        if self.mavlink_thread.t_fix < 3:
            self.page1.log_list.addItem(
                "!! GÜVENLİK İHLALİ: Uçak henüz uydulara kilitlenmedi (3D Fix bekleniyor)!"
            )
            return

        dialog = AltitudeDialog(self, current_alt=self.current_alt)
        if dialog.exec_() == QDialog.Accepted:
            target_alt = dialog.get_value()
            self.page1.log_list.addItem(f">> Hedef Gönderildi: {lat:.6f}, {lon:.6f} | Alt: {target_alt}m")

            async def _fly_to():
                try:
                    target_msl = (self.current_msl_alt - self.current_alt) + target_alt
                    await self.mavlink_thread.drone.action.goto_location(lat, lon, target_msl, 0)
                    self.mavlink_thread.t_target_lat = lat
                    self.mavlink_thread.t_target_lon = lon
                except Exception as e:
                    self.page1.log_list.addItem(f"!! Hedefe Gitme Hatası: {e}")

            self.mavlink_thread.execute_custom_command(_fly_to())

    def action_skip_waypoint(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            return

        current = getattr(self, "current_wp_no", 0)
        target_wp = current + 1
        self.page1.log_list.addItem(f">> WP {current} Atlanıyor -> Hedef: {target_wp}")

        async def _skip_wp():
            try:
                await self.mavlink_thread.drone.mission_raw.set_current_mission_item(target_wp)
                self.page1.chk_skip_lock.setChecked(False)
            except Exception as e:
                self.page1.log_list.addItem(f"!! WP Atlama Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_skip_wp())

    def upload_mission_to_uav(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Uçak Bağlı Değil! Görev Yüklenemedi.")
            return

        table = self.page2.wp_table
        row_count = table.rowCount()
        if row_count == 0:
            self.page1.log_list.addItem(">> Tablo boş, yüklenecek görev yok.")
            return

        self.page1.log_list.addItem(f">> PX4'e Görev Yükleniyor... ({row_count} Nokta)")

        mission_items = []
        seq_counter = 0

        for i in range(row_count):
            cmd_widget = table.cellWidget(i, 1)
            if not cmd_widget:
                continue
            cmd_text = cmd_widget.currentText()

            try:
                lat = float(table.item(i, 2).text())
                lon = float(table.item(i, 3).text())
                alt = float(table.item(i, 4).text())
            except Exception:
                continue

            if cmd_text in ("DO_CHANGE_SPEED", "DO_LAND_START", "RTL"):
                hidden_wp = MissionItem(
                    seq=seq_counter,
                    frame=6,
                    command=16,
                    current=1 if seq_counter == 0 else 0,
                    autocontinue=1,
                    param1=0.0,
                    param2=0.0,
                    param3=0.0,
                    param4=float("nan"),
                    x=int(round(lat * 1e7)),
                    y=int(round(lon * 1e7)),
                    z=float(alt),
                    mission_type=0,
                )
                mission_items.append(hidden_wp)
                seq_counter += 1

            command_id = 16
            frame = 6
            p1, p2, p3, p4 = 0.0, 0.0, 0.0, float("nan")
            item_x = int(round(lat * 1e7))
            item_y = int(round(lon * 1e7))
            item_z = float(alt)

            if cmd_text == "TAKEOFF":
                command_id = 22
                p1 = 15.0
            elif cmd_text == "LAND":
                command_id = 21
            elif cmd_text == "RTL":
                command_id = 20
                frame = 2
                item_x, item_y, item_z = 0, 0, 0.0
            elif cmd_text == "LOITER":
                command_id = 17
                p3 = 30.0
            elif cmd_text == "DO_LAND_START":
                command_id = 189
                frame = 2
                item_x, item_y, item_z = 0, 0, 0.0
            elif cmd_text == "DO_CHANGE_SPEED":
                command_id = 178
                frame = 2
                p1, p2, p3 = 1.0, float(alt), -1.0
                item_x, item_y, item_z = 0, 0, 0.0

            item = MissionItem(
                seq=seq_counter,
                frame=frame,
                command=command_id,
                current=1 if seq_counter == 0 else 0,
                autocontinue=1,
                param1=p1,
                param2=p2,
                param3=p3,
                param4=p4,
                x=item_x,
                y=item_y,
                z=item_z,
                mission_type=0,
            )
            mission_items.append(item)
            seq_counter += 1

        async def _upload():
            try:
                await self.mavlink_thread.drone.mission_raw.upload_mission(mission_items)
                self.mavlink_thread.log_message.emit(">> PX4 Görevi Kabul Etti ve Onayladı! ✅")
            except Exception as e:
                self.mavlink_thread.log_message.emit(f"!! Yükleme Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_upload())

    def action_upload_fence(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Uçak Bağlı Değil! Sınır Yüklenemedi.")
            return

        table = self.page2.fence_table
        row_count = table.rowCount()
        if row_count < 3:
            self.page1.log_list.addItem("!! HATA: Sınır (Geofence) için en az 3 nokta gereklidir!")
            return

        points_list = []
        str_list = []
        for i in range(row_count):
            try:
                lat = float(table.item(i, 1).text())
                lon = float(table.item(i, 2).text())
                points_list.append((lat, lon))
                str_list.append(f"{lat},{lon}")
            except Exception:
                pass

        self.geofence_polygon = points_list
        self.page1.log_list.addItem(f">> Geofence Yükleniyor... ({len(points_list)} Nokta)")
        self.mavlink_thread.upload_geofence(points_list)
        self.page1.draw_fence_polygon(";".join(str_list))

    def action_clear_mission_from_uav(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok! Görev Silinemedi.")
            return

        reply = QMessageBox.question(
            self,
            "Görevi Sil",
            "DİKKAT: Uçaktaki ve haritadaki tüm görev silinecek ve uçak LOITER moduna geçecek.\n\nOnaylıyor musunuz?",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel,
            QMessageBox.No,
        )
        if reply == QMessageBox.Cancel:
            return

        self.page2.wp_table.setRowCount(0)
        self.page2.refresh_map_from_table()
        self.page1.log_list.addItem(">> Arayüz temizlendi.")

        if reply == QMessageBox.Yes:
            self.action_set_mode("LOITER")
            self.page1.log_list.addItem(">> GÜVENLİK: Uçak LOITER moduna alındı (Durduruldu).")

        async def _clear():
            try:
                await self.mavlink_thread.drone.mission_raw.clear_mission()
                self.page1.log_list.addItem(">> Uçak hafızasındaki görev temizlendi.")
            except Exception as e:
                self.page1.log_list.addItem(f"!! Silme Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_clear())

    def action_download_mission_from_uav(self):
        if not self.mavlink_thread or not self.mavlink_thread.isRunning():
            self.page1.log_list.addItem("!! HATA: Bağlantı Yok!")
            return

        self.page1.log_list.addItem(">> Görev İndirme Başlatıldı...")

        async def _download():
            try:
                mission_items = await self.mavlink_thread.drone.mission_raw.download_mission()
                QTimer.singleShot(0, functools.partial(self._update_mission_ui, mission_items))
            except Exception as e:
                self.page1.log_list.addItem(f"!! İndirme Hatası: {e}")

        self.mavlink_thread.execute_custom_command(_download())

    def _update_mission_ui(self, mission_items):
        self.page2.btn_download.setEnabled(True)

        count = len(mission_items)
        if count == 0:
            self.page1.log_list.addItem(">> BİLGİ: Uçakta kayıtlı görev YOK (0 Waypoint).")
            QMessageBox.information(self, "Bilgi", "Uçakta kayıtlı bir görev planı bulunamadı.")
            self.page2.wp_table.setRowCount(0)
            self.page2.refresh_map_from_table()
            return

        self.page1.log_list.addItem(f">> {count} adet MAVLink paketi bulundu. Arayüze dönüştürülüyor...")
        self.page2.wp_table.setRowCount(0)

        ground_msl = self.current_msl_alt - self.current_alt
        ui_rows = []

        for item in mission_items:
            lat = item.x / 1.0e7 if item.x != 0 else 0.0
            lon = item.y / 1.0e7 if item.y != 0 else 0.0
            alt = item.z

            if item.command in (178, 189, 20) and item.frame == 2:
                if ui_rows:
                    last_row = ui_rows[-1]
                    if item.command == 178:
                        last_row["cmd"] = "DO_CHANGE_SPEED"
                        last_row["alt"] = item.param2
                    elif item.command == 189:
                        last_row["cmd"] = "DO_LAND_START"
                    elif item.command == 20:
                        last_row["cmd"] = "RTL"
                continue

            if alt > (ground_msl - 50) and alt > 100:
                alt = max(0.0, alt - ground_msl)

            cmd_text = "WAYPOINT"
            if item.command == 22:
                cmd_text = "TAKEOFF"
            elif item.command == 21:
                cmd_text = "LAND"
            elif item.command == 17:
                cmd_text = "LOITER"

            ui_rows.append({"lat": lat, "lon": lon, "alt": alt, "cmd": cmd_text})

        for idx, row_data in enumerate(ui_rows):
            self.page2.add_table_row(idx, row_data["lat"], row_data["lon"])
            self.page2.wp_table.item(idx, 4).setText(str(int(row_data["alt"])))
            cmd_widget = self.page2.wp_table.cellWidget(idx, 1)
            if cmd_widget:
                cmd_widget.setCurrentText(row_data["cmd"])

        self.page2.refresh_map_from_table()
        self.page1.log_list.addItem(">> Görev Başarıyla Arayüze İşlendi.")

    def action_change_mode_from_combo(self):
        selected_mode = self.page1.combo_mode_select.currentText()
        self.page1.log_list.addItem(f">> Mod İsteği: {selected_mode}...")

        self.page1.btn_set_mode_ok.setEnabled(False)
        QTimer.singleShot(1000, lambda: self.page1.btn_set_mode_ok.setEnabled(True))

        if selected_mode == "TAKEOFF":
            self.action_takeoff()
        else:
            self.action_set_mode(selected_mode)

    def action_takip_baslat(self):
        selected_team = self.page1.get_selected_rival_team()
        if not selected_team:
            self.page1.log_list.addItem("!! HATA: Lütfen tablodan bir rakip seçin!")
            return

        self.page1.log_list.addItem(
            f">> TAKİP: {selected_team} ID'li uçak için kilitlenme emri gönderiliyor..."
        )
        gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
        url = f"http://{gorev_bilgisayari_ip}:8000/takip_baslat?takim_id={selected_team}"

        try:
            res = requests.get(url, timeout=3)
            if res.status_code != 200:
                self.page1.log_list.addItem(f"!! TAKİP HATASI (HTTP {res.status_code})")
                try:
                    self.page1.log_list.addItem(f"!! SUNUCU MESAJI: {res.json().get('mesaj', '')}")
                except Exception:
                    self.page1.log_list.addItem(f"!! HAM HATA DETAYI: {res.text[:120]}")
                return

            yanit = res.json()
            self.page1.log_list.addItem(f">> TAKİP: {yanit.get('mesaj', 'Başarılı.')}")
            self.is_tracking_active = True
            self.tracked_team_id = selected_team

        except requests.exceptions.Timeout:
            self.page1.log_list.addItem("!! AĞ HATASI: Görev bilgisayarı (8000) yanıt vermiyor (Zaman Aşımı).")
        except requests.exceptions.ConnectionError:
            self.page1.log_list.addItem(
                "!! AĞ HATASI: 8000 portuna bağlanılamadı, kabloyu veya kodu kontrol edin."
            )
        except Exception as e:
            self.page1.log_list.addItem(f"!! BEKLENMEYEN HATA: {e}")

    def action_takip_iptal(self):
        self.page1.log_list.addItem(">> İPTAL: Görev bilgisayarına 'Durdur' emri gönderiliyor...")
        gorev_bilgisayari_ip = self.page3.inp_ip.text().strip()
        url = f"http://{gorev_bilgisayari_ip}:8000/takip_iptal"

        try:
            res = requests.get(url, timeout=3)
            if res.status_code != 200:
                self.page1.log_list.addItem(
                    f"!! İPTAL HATASI: Görev bilgisayarı hata kodu döndürdü! (HTTP {res.status_code})"
                )
                try:
                    error_json = res.json()
                    self.page1.log_list.addItem(
                        f"!! SUNUCU MESAJI: {error_json.get('mesaj', res.text[:120])}"
                    )
                except Exception:
                    self.page1.log_list.addItem(f"!! HAM HATA DETAYI: {res.text[:120]}")
                return

            yanit = res.json()
            self.page1.log_list.addItem(f">> İPTAL: {yanit.get('mesaj', 'Takip durduruldu.')}")
            self.is_tracking_active = False
            self.tracked_team_id = None

            if self.mavlink_thread and self.mavlink_thread.isRunning():
                self.mavlink_thread.set_mode_safe("LOITER")
                self.page1.log_list.addItem(">> GÜVENLİK: Uçak LOITER moduna alındı.")

        except requests.exceptions.Timeout:
            self.page1.log_list.addItem(
                "!! AĞ HATASI: Zaman aşımı! İptal emri görev bilgisayarına ulaşamadı."
            )
        except requests.exceptions.ConnectionError:
            self.page1.log_list.addItem("!! AĞ HATASI: Bağlantı koptu! İptal emri gönderilemedi.")
        except Exception as e:
            self.page1.log_list.addItem(f"!! BEKLENMEYEN İPTAL HATASI ({type(e).__name__}): {e}")

    def animate_and_reset_label(self, label, default_text, blinks=6):
        original_style = label.styleSheet()

        def step(count):
            if count <= 0:
                label.setStyleSheet(original_style)
                label.setText(default_text)
                return
            if count % 2 == 0:
                label.setStyleSheet(original_style + " background-color: #d32f2f; color: white;")
            else:
                label.setStyleSheet(original_style)
            QTimer.singleShot(250, lambda: step(count - 1))

        step(blinks)


# ==============================================================================
# UYGULAMAYI BAŞLATMA
# ==============================================================================
if __name__ == "__main__":
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)

    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))

    window = MainWindow()
    window.show()

    sys.exit(app.exec_())
