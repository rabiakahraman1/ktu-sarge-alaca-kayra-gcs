from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import QObject, Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QColor
from PyQt5.QtWebChannel import QWebChannel
from PyQt5.QtWebEngineWidgets import QWebEngineView

from config import (
    COLOR_ACCENT_BLUE,
    COLOR_ACCENT_GREEN,
    COLOR_ACCENT_RED,
    COLOR_BG_PANEL,
    COLOR_TEXT_GRAY,
)
from widgets.camera_widget import CameraSystemWidget
from widgets.hud import ProfessionalHUD


# ==============================================================================
# JAVASCRIPT - PYTHON KÖPRÜSÜ
# ==============================================================================
class MapBridge(QObject):
    """Haritadaki sağ tık koordinatlarını JS'den Python'a iletir."""

    right_click_signal = pyqtSignal(float, float)

    @pyqtSlot(float, float)
    def handle_right_click(self, lat, lon):
        try:
            self.right_click_signal.emit(float(lat), float(lon))
        except Exception as e:
            print(f"Köprü Hatası: {e}")


class SelectableLogList(QTextEdit):
    """Seçilebilir ve kopyalanabilir otomatik kaydırmalı log ekranı."""

    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setStyleSheet(
            "QTextEdit { background-color: #111; color: white; border: none;"
            "font-family: 'Segoe UI', Consolas; font-size: 12px; outline: none; }"
        )

    def addItem(self, text):
        self.append(text)
        scrollbar = self.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())


# ==============================================================================
# SAYFA 1: KOKPİT
# ==============================================================================
class CockpitPage(QWidget):
    """HUD, uçuş modları, kamera, canlı harita ve muharebe yönetim paneli."""

    request_fly_to = pyqtSignal(float, float)

    def __init__(self):
        super().__init__()

        self.layout = QGridLayout()
        self.layout.setContentsMargins(5, 5, 5, 5)
        self.layout.setSpacing(5)

        # ======================================================================
        # 1. SOL SÜTUN (HUD, Modlar, Kontroller, İhlal Durumu)
        # ======================================================================
        left_container = QFrame()
        left_container.setStyleSheet(f"background-color: {COLOR_BG_PANEL}; border-radius: 5px;")
        left_layout = QVBoxLayout(left_container)
        left_layout.setContentsMargins(5, 5, 5, 5)

        self.hud = ProfessionalHUD()
        self.hud.setMinimumSize(300, 240)
        left_layout.addWidget(self.hud, 40)

        # --- Uçuş Modları ve Arm Paneli ---
        modes_group = QGroupBox("UÇUŞ MODLARI")
        modes_group.setStyleSheet(
            """
            QGroupBox { color: #aaaaaa; font-weight: bold; border: 1px solid #444; margin-top: 15px; padding-top: 10px; }
            QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top center; padding: 0 5px; }
            """
        )

        modes_layout = QVBoxLayout(modes_group)
        modes_layout.setSpacing(12)
        modes_layout.setContentsMargins(10, 20, 10, 10)

        # Satır 1: ARM | Durum | DISARM | Kilit
        row1_layout = QHBoxLayout()

        self.btn_arm = QPushButton("ARM")
        self.btn_arm.setStyleSheet(
            "background-color: #2e7d32; color: white; font-weight: bold; border-radius: 4px; padding: 5px;"
        )
        self.btn_arm.setCursor(Qt.PointingHandCursor)

        self.lbl_arm_status = QLabel("DISARMED")
        self.lbl_arm_status.setAlignment(Qt.AlignCenter)
        self.lbl_arm_status.setStyleSheet(
            "background-color: #333; color: red; font-weight: bold; border: 1px solid #555; border-radius: 4px;"
        )
        self.lbl_arm_status.setFixedHeight(30)

        self.btn_disarm = QPushButton("DISARM")
        self.btn_disarm.setEnabled(False)
        self.btn_disarm.setCursor(Qt.PointingHandCursor)
        self.btn_disarm.setStyleSheet(
            """
            QPushButton { background-color: #d32f2f; color: white; font-weight: bold; border-radius: 4px; padding: 5px; }
            QPushButton:disabled { background-color: #500000; color: #888; }
            """
        )

        self.chk_disarm_lock = QCheckBox()
        self.chk_disarm_lock.setToolTip("Disarm kilidini açmak için işaretleyin")
        self.chk_disarm_lock.setStyleSheet(
            f"QCheckBox::indicator {{ width: 20px; height: 20px; border: 1px solid #666; background: #222; border-radius: 3px; }}"
            f"QCheckBox::indicator:checked {{ background-color: {COLOR_ACCENT_RED}; border: 1px solid red; }}"
        )
        self.chk_disarm_lock.stateChanged.connect(self.toggle_disarm_button)

        row1_layout.addWidget(self.btn_arm)
        row1_layout.addWidget(self.lbl_arm_status)
        row1_layout.addWidget(self.btn_disarm)
        row1_layout.addWidget(self.chk_disarm_lock)
        modes_layout.addLayout(row1_layout)

        # Görev WP Atlama Satırı
        row_mission = QHBoxLayout()
        lbl_wp_title = QLabel("GÖREV:")
        lbl_wp_title.setStyleSheet("color: #aaaaaa; font-weight: bold; border:none;")

        self.lbl_current_wp = QLabel("WP: --")
        self.lbl_current_wp.setAlignment(Qt.AlignCenter)
        self.lbl_current_wp.setStyleSheet(
            f"background-color: #222; color: {COLOR_ACCENT_GREEN}; font-weight: bold;"
            "border: 1px solid #555; border-radius: 4px; padding: 0 5px;"
        )
        self.lbl_current_wp.setFixedHeight(30)

        self.chk_skip_lock = QCheckBox()
        self.chk_skip_lock.setToolTip("Atla butonunu aktif et")
        self.chk_skip_lock.setStyleSheet(
            "QCheckBox::indicator { width: 25px; height: 25px; border: 1px solid #555; background: #222; border-radius: 4px; }"
            "QCheckBox::indicator:checked { background-color: #007acc; border: 1px solid #007acc; }"
        )

        self.btn_skip_wp = QPushButton("ATLA >>")
        self.btn_skip_wp.setEnabled(False)
        self.btn_skip_wp.setFixedHeight(30)
        self.btn_skip_wp.setCursor(Qt.PointingHandCursor)
        self.btn_skip_wp.setStyleSheet(
            """
            QPushButton { background-color: #007acc; color: white; font-weight: bold; border: none; border-radius: 4px; padding: 0 10px; }
            QPushButton:disabled { background-color: #1a3a4a; color: #555; }
            QPushButton:hover { background-color: #009be6; }
            """
        )
        self.chk_skip_lock.stateChanged.connect(lambda s: self.btn_skip_wp.setEnabled(s == Qt.Checked))

        row_mission.addWidget(lbl_wp_title)
        row_mission.addWidget(self.lbl_current_wp)
        row_mission.addStretch()
        row_mission.addWidget(self.chk_skip_lock)
        row_mission.addWidget(self.btn_skip_wp)
        modes_layout.addLayout(row_mission)

        # Mevcut Mod Göstergesi
        row2_layout = QHBoxLayout()
        row2_layout.setSpacing(10)

        lbl_static_mod = QLabel("MOD:")
        lbl_static_mod.setStyleSheet("color: #aaaaaa; font-weight: bold; font-size: 14px; border: none;")
        lbl_static_mod.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lbl_static_mod.setFixedWidth(50)

        self.lbl_current_mode_display = QLabel("BEKLENİYOR")
        self.lbl_current_mode_display.setAlignment(Qt.AlignCenter)
        self.lbl_current_mode_display.setFixedHeight(35)
        self.lbl_current_mode_display.setStyleSheet(
            f"""
            background-color: #222;
            color: {COLOR_ACCENT_BLUE};
            font-size: 18px;
            font-weight: bold;
            border: 1px solid #444;
            border-radius: 5px;
            letter-spacing: 1px;
            """
        )

        row2_layout.addWidget(lbl_static_mod)
        row2_layout.addWidget(self.lbl_current_mode_display)
        modes_layout.addLayout(row2_layout)

        # Mod Seçim Listesi ve OK Butonu
        row3_layout = QHBoxLayout()

        lbl_mod_sec = QLabel("MOD SEÇ:")
        lbl_mod_sec.setStyleSheet("color: #aaaaaa; font-weight: bold; font-size: 13px; border: none;")
        lbl_mod_sec.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row3_layout.addWidget(lbl_mod_sec)

        self.combo_mode_select = QComboBox()
        self.combo_mode_select.addItems(
            ["TAKEOFF", "MISSION", "LOITER", "RTL", "LAND", "MANUAL", "STABILIZED", "ALTCTL", "POSCTL"]
        )
        self.combo_mode_select.setStyleSheet(
            f"""
            QComboBox {{
                background-color: #2b2b2b;
                color: {COLOR_ACCENT_BLUE};
                border: 1px solid #555;
                border-radius: 6px;
                padding: 5px;
                padding-left: 10px;
                font-weight: bold;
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
        )
        self.combo_mode_select.setFixedHeight(35)

        self.btn_set_mode_ok = QPushButton("OK")
        self.btn_set_mode_ok.setFixedWidth(50)
        self.btn_set_mode_ok.setFixedHeight(35)
        self.btn_set_mode_ok.setCursor(Qt.PointingHandCursor)
        self.btn_set_mode_ok.setStyleSheet(
            f"background-color: {COLOR_ACCENT_BLUE}; color: white; font-weight: bold; border-radius: 4px;"
        )

        row3_layout.addWidget(self.combo_mode_select)
        row3_layout.addWidget(self.btn_set_mode_ok)
        modes_layout.addLayout(row3_layout)
        left_layout.addWidget(modes_group, 30)

        # --- İrtifa ve Hız Kontrolleri ---
        controls_group = QGroupBox("KONTROLLER")
        controls_group.setStyleSheet(
            """
            QGroupBox { color: #aaaaaa; font-weight: bold; border: 1px solid #444; margin-top: 15px; }
            QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top center; padding: 0 5px; }
            """
        )
        controls_layout = QGridLayout(controls_group)
        controls_layout.setContentsMargins(5, 15, 5, 5)

        self.slider_alt = QSlider(Qt.Vertical)
        self.slider_alt.setRange(0, 300)
        self.slider_alt.setValue(50)
        self.slider_alt.setStyleSheet(
            f"QSlider::handle:vertical {{ background: {COLOR_ACCENT_GREEN}; height: 18px; border-radius: 9px; margin: 0 -4px; }}"
            "QSlider::groove:vertical { background: #333; width: 10px; border-radius: 5px; }"
        )
        self.lbl_target_alt = QLabel("ALT\n50m")
        self.lbl_target_alt.setAlignment(Qt.AlignCenter)
        self.lbl_target_alt.setStyleSheet(f"color: {COLOR_ACCENT_GREEN}; font-size:14px; font-weight:bold;")

        self.slider_speed = QSlider(Qt.Horizontal)
        self.slider_speed.setRange(0, 35)
        self.slider_speed.setValue(15)
        self.slider_speed.setStyleSheet(
            f"QSlider::handle:horizontal {{ background: {COLOR_ACCENT_BLUE}; width: 18px; height: 18px; border-radius: 9px; margin: -4px 0; }}"
            "QSlider::groove:horizontal { background: #333; height: 10px; border-radius: 5px; }"
        )
        self.lbl_target_speed = QLabel("HIZ: 15 m/s")
        self.lbl_target_speed.setAlignment(Qt.AlignCenter)
        self.lbl_target_speed.setStyleSheet(f"color: {COLOR_ACCENT_BLUE}; font-size:14px; font-weight:bold;")

        self.btn_send_commands = QPushButton("GÖNDER")
        self.btn_send_commands.setFixedHeight(30)
        self.btn_send_commands.setStyleSheet(
            "QPushButton { background-color:#555; color:white; font-weight:bold; font-size: 12px; border-radius: 4px; border: 1px solid #333; }"
            "QPushButton:hover { background-color:#666; border: 1px solid white; }"
        )

        controls_layout.addWidget(self.lbl_target_alt, 0, 0, Qt.AlignCenter)
        controls_layout.addWidget(self.slider_alt, 1, 0, 4, 1, Qt.AlignHCenter)
        controls_layout.addWidget(self.lbl_target_speed, 1, 1, Qt.AlignBottom)
        controls_layout.addWidget(self.slider_speed, 2, 1, Qt.AlignTop)
        controls_layout.addWidget(self.btn_send_commands, 3, 1)

        self.slider_alt.valueChanged.connect(lambda v: self.lbl_target_alt.setText(f"ALT\n{v}m"))
        self.slider_speed.valueChanged.connect(lambda v: self.lbl_target_speed.setText(f"HIZ: {v} m/s"))
        left_layout.addWidget(controls_group, 30)

        # --- Sistem ve İhlal Durumu ---
        sistem_group = QGroupBox("SİSTEM VE İHLAL DURUMU")
        sistem_group.setStyleSheet(
            """
            QGroupBox { color: #aaaaaa; font-weight: bold; border: 1px solid #444; margin-top: 15px; padding-top: 5px; }
            QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top center; padding: 0 5px; }
            """
        )
        sistem_inner_layout = QVBoxLayout(sistem_group)
        sistem_inner_layout.setContentsMargins(5, 10, 5, 5)
        sistem_inner_layout.setSpacing(4)

        self.lbl_yasakli_sure = QLabel("HSS'de Geçen Süre: 0.0 sn")
        self.lbl_yasakli_sure.setStyleSheet(
            "color: #ff5252; font-weight: bold; font-size: 11px; border: 1px solid #ff5252;"
            "padding: 4px; border-radius: 3px; background-color: #1a0000;"
        )

        kopma_yatay = QHBoxLayout()
        self.lbl_kopma_sayisi = QLabel("Sunucu Kopma: 0 Kez")
        self.lbl_kopma_sayisi.setStyleSheet(
            "color: #ff9800; font-weight: bold; font-size: 11px; border: 1px solid #ff9800;"
            "padding: 4px; border-radius: 3px; background-color: #1a1000;"
        )
        self.lbl_kopma_suresi = QLabel("Kopukluk Süresi: 0.0 sn")
        self.lbl_kopma_suresi.setStyleSheet(
            "color: #ff9800; font-weight: bold; font-size: 11px; border: 1px solid #ff9800;"
            "padding: 4px; border-radius: 3px; background-color: #1a1000;"
        )
        kopma_yatay.addWidget(self.lbl_kopma_sayisi)
        kopma_yatay.addWidget(self.lbl_kopma_suresi)

        sinir_yatay = QHBoxLayout()
        self.lbl_sinir_sayisi = QLabel("Sınır İhlali: 0 Kez")
        self.lbl_sinir_sayisi.setStyleSheet(
            "color: #00bcd4; font-weight: bold; font-size: 11px; border: 1px solid #00bcd4;"
            "padding: 4px; border-radius: 3px; background-color: #00181a;"
        )
        self.lbl_sinir_suresi = QLabel("Sınır Dışı Süresi: 0.0 sn")
        self.lbl_sinir_suresi.setStyleSheet(
            "color: #00bcd4; font-weight: bold; font-size: 11px; border: 1px solid #00bcd4;"
            "padding: 4px; border-radius: 3px; background-color: #00181a;"
        )
        sinir_yatay.addWidget(self.lbl_sinir_sayisi)
        sinir_yatay.addWidget(self.lbl_sinir_suresi)

        sistem_inner_layout.addWidget(self.lbl_yasakli_sure)
        sistem_inner_layout.addLayout(kopma_yatay)
        sistem_inner_layout.addLayout(sinir_yatay)
        left_layout.addWidget(sistem_group, 20)

        # ======================================================================
        # 2. SAĞ BÖLGE (Kamera, Harita, Muharebe Paneli, Telemetri/Loglar)
        # ======================================================================
        right_side_layout = QVBoxLayout()
        right_side_layout.setSpacing(5)

        # --- Üst Kısım: Kamera (%45) ve Harita (%55) ---
        top_half_layout = QHBoxLayout()
        top_half_layout.setSpacing(5)

        self.camera_system = CameraSystemWidget()
        self.camera_system.log_request_signal.connect(lambda msg: self.log_list.addItem(msg))

        map_container = QWidget()
        map_layout = QVBoxLayout(map_container)
        map_layout.setContentsMargins(0, 0, 0, 0)

        map_header = QHBoxLayout()
        self.combo_map_type = QComboBox()
        self.combo_map_type.addItems(["Hibrit (Google)", "Uydu (Esri)"])
        self.combo_map_type.setStyleSheet(
            "background-color:#333; color:white; border:1px solid #555; font-weight:bold;"
        )
        self.combo_map_type.currentIndexChanged.connect(self.change_map_type)

        map_header.addStretch()
        map_header.addWidget(QLabel("Harita:", styleSheet="font-weight:bold; color:#ccc;"))
        map_header.addWidget(self.combo_map_type)

        self.cockpit_map = QWebEngineView()

        self.bridge = MapBridge()
        self.bridge.right_click_signal.connect(self.show_context_menu)

        self.channel = QWebChannel()
        self.channel.registerObject("pyBridge", self.bridge)
        self.cockpit_map.page().setWebChannel(self.channel)

        profile = self.cockpit_map.page().profile()
        profile.setHttpUserAgent(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        )

        html_cockpit = """
        <!DOCTYPE html>
        <html><head>
        <meta charset="utf-8">
        <style>
            body,html{margin:0;padding:0;height:100%;width:100%; user-select: none; background: #121212;}
            .leaflet-div-icon { background: transparent !important; border: none !important; }
            .plane-rotate-layer { width: 40px; height: 40px; display: flex; align-items: center; justify-content: center; transform-origin: center center; will-change: transform; }
            .plane-svg { width: 100%; height: 100%; display: block; filter: drop-shadow(0px 2px 3px rgba(0,0,0,0.5)); }
            .home-marker { background-color: #d32f2f; border: 2px solid white; border-radius: 50%; color: white; font-weight: bold; text-align: center; line-height: 24px; width: 24px; height: 24px; box-shadow: 0 0 5px rgba(0,0,0,0.8); }
            .map-controls { position: absolute; top: 10px; left: 45px; z-index: 1000; display: flex; flex-direction: column; gap: 5px; }
            .mode-btn { background: rgba(30, 30, 30, 0.85); border: 1px solid #c0c0c0; color: #c0c0c0; padding: 4px 8px; cursor: pointer; font-family: sans-serif; font-weight: bold; font-size: 11px; border-radius: 4px; transition: 0.2s; }
            .mode-btn:hover { background: rgba(50, 50, 50, 0.9); color: white; }
            .mode-btn.active { background: #000080; border-color: #000080; color: white; box-shadow: 0 0 5px #000080; }
            .kamikaze-target { position: relative; width: 30px; height: 30px; }
            .kamikaze-target::before { content: ''; position: absolute; top: 0; left: 0; right: 0; bottom: 0; border: 2px solid #00ff00; border-radius: 50%; box-shadow: 0 0 8px #00ff00, inset 0 0 8px #00ff00; }
            .kamikaze-target::after { content: ''; position: absolute; top: 50%; left: 50%; width: 8px; height: 8px; background-color: red; border-radius: 50%; transform: translate(-50%, -50%); box-shadow: 0 0 5px red; }
            .kamikaze-label { position: absolute; top: -18px; left: -6px; color: #00ff00; font-weight: bold; font-size: 14px; text-shadow: 1px 1px 2px black, -1px -1px 2px black, 0px 0px 4px #00ff00; font-family: sans-serif; letter-spacing: 1px; }
        </style>
        <link rel="stylesheet" href="https://unpkg.com/leaflet@1.7.1/dist/leaflet.css" />
        <script src="https://unpkg.com/leaflet@1.7.1/dist/leaflet.js"></script>
        <script src="qrc:///qtwebchannel/qwebchannel.js"></script>
        </head>
        <body oncontextmenu="return false;">
            <div id="map" style="width:100%;height:100vh;"></div>
            <div class="map-controls">
                <div id="btnFocus" class="mode-btn active" onclick="setMapMode('focus')">ODAKLA</div>
                <div id="btnFree" class="mode-btn" onclick="setMapMode('free')">SERBEST</div>
            </div>
        <script>
            var map = L.map('map', {attributionControl: false, zoomControl: true}).setView([40.995, 39.77], 14);
            var layer = L.tileLayer('https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}', {maxZoom: 20}).addTo(map);
            var fencePolygon = L.polygon([], {color: '#ff0000', fillColor: 'transparent', fillOpacity: 0, weight: 3}).addTo(map);

            var isMapFreeMode = false;

            function setMapMode(mode) {
                if (mode === 'free') {
                    isMapFreeMode = true;
                    document.getElementById('btnFree').classList.add('active');
                    document.getElementById('btnFocus').classList.remove('active');
                } else {
                    isMapFreeMode = false;
                    document.getElementById('btnFocus').classList.add('active');
                    document.getElementById('btnFree').classList.remove('active');
                    forceCenter();
                }
            }

            function updateFence(dataString) {
                if (!dataString || dataString === "CLEAR" || dataString === "") {
                    fencePolygon.setLatLngs([]);
                    return;
                }
                var points = dataString.split(";");
                var coords = [];
                points.forEach(function(p) {
                    var parts = p.split(",");
                    if(parts.length === 2) {
                        coords.push([parseFloat(parts[0]), parseFloat(parts[1])]);
                    }
                });
                fencePolygon.setLatLngs(coords);
            }

            var pyBridge = null;
            new QWebChannel(qt.webChannelTransport, function(channel) {
                pyBridge = channel.objects.pyBridge;
            });

            map.on('contextmenu', function(e) {
                if (pyBridge) {
                    pyBridge.handle_right_click(e.latlng.lat, e.latlng.lng);
                }
            });

            var svgContent = '<svg class="plane-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#00e5ff" stroke="white" stroke-width="1.5"><path d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>';
            var iconHtml = '<div class="plane-rotate-layer">' + svgContent + '</div>';
            var planeIcon = L.divIcon({ html: iconHtml, className: '', iconSize: [40, 40], iconAnchor: [20, 20] });

            var enemySvgContent = '<svg class="plane-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#f4511e" stroke="white" stroke-width="1.5"><path d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>';
            var enemyIconHtml = '<div class="plane-rotate-layer">' + enemySvgContent + '</div>';
            var enemyPlaneIcon = L.divIcon({ html: enemyIconHtml, className: '', iconSize: [40, 40], iconAnchor: [20, 20] });

            var enemyMarkers = {};

            function updateRivalIHA(teamId, lat, lon, heading) {
                if (lat === 0 && lon === 0) return;

                if (!enemyMarkers[teamId]) {
                    var marker = L.marker([lat, lon], {
                        icon: enemyPlaneIcon,
                        zIndexOffset: 1500
                    }).bindTooltip("ID: " + teamId, {permanent: true, direction: "right", opacity: 0.8}).addTo(map);
                    enemyMarkers[teamId] = marker;
                } else {
                    enemyMarkers[teamId].setLatLng([lat, lon]);
                }

                var markerElement = enemyMarkers[teamId].getElement();
                if (markerElement) {
                    var rotateLayer = markerElement.querySelector('.plane-rotate-layer');
                    if (rotateLayer) { rotateLayer.style.transform = 'rotate(' + heading + 'deg)'; }
                }
            }

            function clearRivalMarkers() {
                for (var id in enemyMarkers) {
                    if (enemyMarkers.hasOwnProperty(id)) {
                        map.removeLayer(enemyMarkers[id]);
                    }
                }
                enemyMarkers = {};
            }

            var droneHomePoint = null;
            var homeMarker = null;
            var homeIcon = L.divIcon({ className: '', html: "<div class='home-marker'>H</div>", iconSize: [24, 24], iconAnchor: [12, 12] });

            var droneMarker = null;
            var trailPolyline = L.polyline([], {color: '#00e5ff', weight: 2, opacity: 0.8}).addTo(map);
            var headingLine = L.polyline([], {color: 'red', weight: 3}).addTo(map);
            var targetLine = L.polyline([], {color: '#00ff00', weight: 2, dashArray: '5, 10'}).addTo(map);

            var hssLayerGroup = L.layerGroup().addTo(map);

            function updateHSS(hssDataString) {
                hssLayerGroup.clearLayers();
                if (!hssDataString || hssDataString === "[]") return;

                var hssZones = JSON.parse(hssDataString);
                hssZones.forEach(function(zone) {
                    L.circle([zone.hssEnlem, zone.hssBoylam], {
                        color: 'red',
                        weight: 2,
                        fillColor: '#f03',
                        fillOpacity: 0.3,
                        radius: zone.hssYaricap
                    }).addTo(hssLayerGroup);
                });
            }

            var qrMarker = null;
            var qrIcon = L.divIcon({
                className: 'custom-div-icon',
                html: "<div class='kamikaze-target'><div class='kamikaze-label'>QR</div></div>",
                iconSize: [30, 30],
                iconAnchor: [15, 15]
            });

            function updateQR(lat, lon) {
                if (lat === 0 && lon === 0) {
                    if (qrMarker !== null) {
                        map.removeLayer(qrMarker);
                        qrMarker = null;
                    }
                    return;
                }
                if (qrMarker === null) {
                    qrMarker = L.marker([lat, lon], {icon: qrIcon, zIndexOffset: 850}).addTo(map);
                } else {
                    qrMarker.setLatLng([lat, lon]);
                }
            }

            var isFirstLock = true;
            var lastLat = 0, lastLon = 0;
            var pathPoints = [];

            function updateDrone(lat, lon, hdg, targetLat, targetLon) {
                if (!droneHomePoint && lat !== 0 && lon !== 0) {
                    droneHomePoint = L.latLng(lat, lon);
                    homeMarker = L.marker([lat, lon], {icon: homeIcon, zIndexOffset: 900}).addTo(map);
                }

                lastLat = lat; lastLon = lon;
                if (droneMarker === null) {
                    droneMarker = L.marker([lat, lon], {icon: planeIcon, zIndexOffset: 2000}).addTo(map);
                }
                droneMarker.setLatLng([lat, lon]);

                var markerElement = droneMarker.getElement();
                if (markerElement) {
                    var rotateLayer = markerElement.querySelector('.plane-rotate-layer');
                    if (rotateLayer) { rotateLayer.style.transform = 'rotate(' + hdg + 'deg)'; }
                }

                pathPoints.push([lat, lon]);
                if (pathPoints.length > 100) pathPoints.shift();
                trailPolyline.setLatLngs(pathPoints);

                var dist = 0.0020;
                var rad = (hdg * Math.PI) / 180;
                var frontLat = lat + (dist * Math.cos(rad));
                var frontLon = lon + (dist * Math.sin(rad));
                headingLine.setLatLngs([[lat, lon], [frontLat, frontLon]]);

                if (targetLat != 0 && targetLon != 0) { targetLine.setLatLngs([[lat, lon], [targetLat, targetLon]]); }
                else { targetLine.setLatLngs([]); }

                var currentLatLng = L.latLng(lat, lon);

                if (isFirstLock && lat !== 0 && lon !== 0) {
                    map.setView(currentLatLng, 16);
                    isFirstLock = false;
                } else if (lat !== 0 && lon !== 0 && !isMapFreeMode) {
                    if (!map.getBounds().contains(currentLatLng)) {
                        map.setView(currentLatLng, map.getZoom());
                    }
                }
            }

            function forceCenter() { if (lastLat !== 0) map.setView([lastLat, lastLon], map.getZoom()); }

            function setType(t){
                map.removeLayer(layer);
                if(t==0) layer=L.tileLayer('https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}');
                else if(t==1) layer=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}');
                layer.addTo(map);
            }

            function setNewHome(lat, lon) {
                droneHomePoint = L.latLng(lat, lon);
                if (homeMarker) {
                    homeMarker.setLatLng([lat, lon]);
                } else {
                    homeMarker = L.marker([lat, lon], {icon: homeIcon, zIndexOffset: 900}).addTo(map);
                }
            }

            function removeDrone() {
                if (droneMarker) {
                    map.removeLayer(droneMarker);
                    droneMarker = null;
                }
            }

            function focusOnQR(lat, lon) {
                if (lat !== 0 && lon !== 0) {
                    map.setView([lat, lon], map.getZoom());
                    setMapMode('free');
                }
            }
        </script></body></html>
        """

        self.cockpit_map.setHtml(html_cockpit)

        map_layout.addLayout(map_header)
        map_layout.addWidget(self.cockpit_map)

        top_half_layout.addWidget(self.camera_system, 45)
        top_half_layout.addWidget(map_container, 55)

        # --- Alt Kısım: Muharebe Paneli ve Telemetri/Loglar ---
        bottom_half_layout = QHBoxLayout()
        bottom_half_layout.setSpacing(5)

        self.frame_muharebe = QFrame()
        self.frame_muharebe.setStyleSheet(
            "background-color: #1a1a1a; border: 1px solid #333; border-radius: 4px;"
        )
        muharebe_layout = QHBoxLayout(self.frame_muharebe)
        muharebe_layout.setContentsMargins(5, 5, 5, 5)

        muharebe_ici_layout = QHBoxLayout()
        muharebe_ici_layout.setSpacing(5)

        # Kilitlenme Yönetimi
        kilit_layout = QVBoxLayout()
        kilit_layout.addWidget(
            QLabel("KİLİTLENME YÖNETİMİ", styleSheet="color: #007acc; font-weight: bold; font-size: 13px; border:none;"),
            alignment=Qt.AlignCenter,
        )

        # Rakip İHA Listesi Tablosu
        self.table_rakipler = QTableWidget(0, 3)
        self.table_rakipler.setHorizontalHeaderLabels(["RAKİP ID", "PUAN", "SEÇİM"])

        header = self.table_rakipler.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        self.table_rakipler.setColumnWidth(1, 120)
        self.table_rakipler.setColumnWidth(2, 70)

        self.table_rakipler.setStyleSheet(
            """
            QTableWidget {
                background-color: #0a0a0a;
                color: #e0e0e0;
                gridline-color: #333;
                border: 1px solid #333;
                font-family: 'Segoe UI', Arial;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #1a1a1a;
                color: #00bfff;
                font-weight: bold;
                border: 1px solid #333;
                padding: 4px;
            }
            QTableWidget::item {
                border-bottom: 1px solid #222;
            }
            """
        )
        self.table_rakipler.verticalHeader().setVisible(True)
        self.table_rakipler.verticalHeader().setFixedWidth(30)
        self.table_rakipler.setShowGrid(True)

        kilit_btn_layout = QVBoxLayout()

        self.lbl_kilit_durum = QLabel("DURUM: --")
        self.lbl_kilit_durum.setAlignment(Qt.AlignCenter)
        self.lbl_kilit_durum.setStyleSheet(
            "color: #00e676; font-size: 12px; font-weight: bold; border: 1px solid #444;"
            "background-color: #222; border-radius: 3px; padding: 3px;"
        )

        self.btn_kilit_basla = QPushButton("KİLİTLEN")
        self.btn_kilit_basla.setStyleSheet(
            """
            QPushButton {
                background-color: #2e7d32;
                color: white;
                font-weight: bold;
                border-radius: 3px;
                padding: 5px;
                border: 1px solid #1b5e20;
            }
            QPushButton:hover { background-color: #4caf50; }
            QPushButton:pressed { background-color: #1b5e20; padding-top: 7px; padding-bottom: 3px; }
            """
        )

        birak_kac_layout = QHBoxLayout()

        self.btn_kilit_birak = QPushButton("TAKİBİ BIRAK")
        self.btn_kilit_birak.setStyleSheet(
            """
            QPushButton {
                background-color: #d32f2f;
                color: white;
                font-weight: bold;
                border-radius: 3px;
                padding: 5px;
                border: 1px solid #b71c1c;
            }
            QPushButton:hover { background-color: #f44336; }
            QPushButton:pressed { background-color: #9a0007; padding-top: 7px; padding-bottom: 3px; }
            """
        )

        self.btn_kilit_kac = QPushButton("KAÇ")
        self.btn_kilit_kac.setStyleSheet(
            """
            QPushButton {
                background-color: #111;
                color: red;
                font-weight: bold;
                border: 2px solid red;
                padding: 5px;
                border-radius: 3px;
            }
            QPushButton:hover { background-color: #2b0000; }
            QPushButton:pressed { background-color: #500000; border: 2px solid #b71c1c; padding-top: 7px; padding-bottom: 3px; }
            """
        )

        birak_kac_layout.addWidget(self.btn_kilit_birak)
        birak_kac_layout.addWidget(self.btn_kilit_kac)

        lbl_sure_baslik = QLabel("Anlık Kilitlenme Süresi")
        lbl_sure_baslik.setAlignment(Qt.AlignCenter)
        lbl_sure_baslik.setStyleSheet("color: #aaa; font-size: 9px; border:none; margin-top: 2px;")

        self.lbl_kilit_sure = QLabel("00:00.00")
        self.lbl_kilit_sure.setAlignment(Qt.AlignCenter)
        self.lbl_kilit_sure.setStyleSheet(
            "color: #00e676; font-size: 18px; font-weight: bold; border: 1px solid #555;"
            "background-color: #111; border-radius: 3px; padding: 2px;"
        )

        kilit_btn_layout.addWidget(self.lbl_kilit_durum)
        kilit_btn_layout.addWidget(self.btn_kilit_basla)
        kilit_btn_layout.addLayout(birak_kac_layout)
        kilit_btn_layout.addWidget(lbl_sure_baslik)
        kilit_btn_layout.addWidget(self.lbl_kilit_sure)

        kilit_layout.addLayout(kilit_btn_layout, 1)

        # Kamikaze Yönetimi
        kami_frame = QFrame()
        kami_frame.setStyleSheet("background-color: #111; border: 1px solid #333; border-radius: 4px;")
        kami_layout = QVBoxLayout(kami_frame)
        kami_layout.setContentsMargins(5, 5, 5, 5)
        kami_layout.setSpacing(5)

        kami_layout.addWidget(
            QLabel("KAMİKAZE YÖNETİMİ", styleSheet="color: #d32f2f; font-weight: bold; font-size: 13px; border:none;"),
            alignment=Qt.AlignCenter,
        )

        kami_info_layout = QHBoxLayout()
        self.lbl_kami_durum = QLabel("DURUM: --")
        self.lbl_kami_durum.setAlignment(Qt.AlignCenter)
        self.lbl_kami_durum.setStyleSheet(
            "background-color: #222; color: #ff9800; font-weight: bold;"
            "border: 1px solid #444; padding: 5px; border-radius: 3px;"
        )

        self.lbl_kami_irtifa = QLabel("İRTİFA: 0m")
        self.lbl_kami_irtifa.setAlignment(Qt.AlignCenter)
        self.lbl_kami_irtifa.setStyleSheet(
            "background-color: #222; color: #00e676; font-weight: bold;"
            "border: 1px solid #444; padding: 5px; border-radius: 3px;"
        )

        kami_info_layout.addWidget(self.lbl_kami_durum)
        kami_info_layout.addWidget(self.lbl_kami_irtifa)
        kami_layout.addLayout(kami_info_layout)

        kami_btn_layout = QHBoxLayout()
        self.btn_kami_qr_goster = QPushButton("QR HEDEF GÖSTER")
        self.btn_kami_qr_goster.setStyleSheet(
            """
            QPushButton {
                background-color: #ff9800;
                color: black;
                font-weight: bold;
                padding: 6px;
                border-radius: 3px;
                border: 1px solid #e65100;
            }
            QPushButton:hover { background-color: #ffb74d; }
            QPushButton:pressed { background-color: #e65100; padding-top: 8px; padding-bottom: 4px; }
            """
        )

        self.btn_kami_dalis = QPushButton("DALIŞA GEÇ")
        self.btn_kami_dalis.setStyleSheet(
            """
            QPushButton {
                background-color: #d32f2f;
                color: white;
                font-weight: bold;
                padding: 6px;
                border-radius: 3px;
                border: 1px solid #b71c1c;
            }
            QPushButton:hover { background-color: #f44336; }
            QPushButton:pressed { background-color: #9a0007; padding-top: 8px; padding-bottom: 4px; }
            """
        )

        self.btn_kami_iptal = QPushButton("İPTAL")
        self.btn_kami_iptal.setStyleSheet(
            """
            QPushButton {
                background-color: #111;
                color: red;
                font-weight: bold;
                padding: 6px;
                border-radius: 3px;
                border: 2px solid red;
            }
            QPushButton:hover { background-color: #2b0000; }
            QPushButton:pressed { background-color: #500000; border: 2px solid #b71c1c; padding-top: 8px; padding-bottom: 4px; }
            """
        )

        kami_btn_layout.addWidget(self.btn_kami_qr_goster)
        kami_btn_layout.addWidget(self.btn_kami_dalis)
        kami_btn_layout.addWidget(self.btn_kami_iptal)
        kami_layout.addLayout(kami_btn_layout)

        qr_layout = QVBoxLayout()
        qr_layout.addWidget(
            QLabel("Kamikaze QR Hedef Verisi:", styleSheet="color: #aaa; font-size: 11px; border:none;")
        )
        self.lbl_qr_data = QLabel("--")
        self.lbl_qr_data.setAlignment(Qt.AlignCenter)
        self.lbl_qr_data.setStyleSheet(
            "background-color: #050505; color: #00e676; font-size: 14px; font-weight: bold;"
            "border: 1px solid #444; padding: 8px; border-radius: 3px; letter-spacing: 1px;"
        )
        qr_layout.addWidget(self.lbl_qr_data)
        kami_layout.addLayout(qr_layout)
        kami_layout.addStretch()

        # Sağ yarı: Kilitlenme + Kamikaze alt alta
        sag_layout = QVBoxLayout()
        sag_layout.setSpacing(5)
        sag_layout.addLayout(kilit_layout, 50)
        sag_layout.addWidget(kami_frame, 50)

        # Sol yarı: Rakip tablosu + En yüksek puanlı hedef paneli
        muharebe_sol_layout = QVBoxLayout()
        muharebe_sol_layout.setSpacing(5)
        muharebe_sol_layout.addWidget(self.table_rakipler, 82)

        self.frame_en_yuksek = QFrame()
        self.frame_en_yuksek.setStyleSheet(
            "QFrame { background-color: #1a1a1a; border: 1px solid #333; border-radius: 4px; }"
        )
        self.frame_en_yuksek.setFixedHeight(40)
        ey_layout = QHBoxLayout(self.frame_en_yuksek)
        ey_layout.setContentsMargins(10, 0, 10, 0)

        lbl_ey_title = QLabel("EN YÜKSEK PUANLI HEDEF:")
        lbl_ey_title.setStyleSheet("color: #aaaaaa; font-weight: bold; font-size: 11px; border: none;")

        self.lbl_best_team_id = QLabel("--")
        self.lbl_best_team_id.setStyleSheet("color: #007acc; font-weight: bold; font-size: 13px; border: none;")

        self.lbl_best_team_score = QLabel("-- Puan")
        self.lbl_best_team_score.setStyleSheet("color: #00e676; font-weight: bold; font-size: 13px; border: none;")

        self.chk_best_team_select = QCheckBox()
        self.chk_best_team_select.setStyleSheet(
            "QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid #555; background: #222; border-radius: 2px; }"
            "QCheckBox::indicator:checked { background-color: #007acc; border: 1px solid #00bfff; }"
        )
        self.chk_best_team_select.stateChanged.connect(self._on_best_team_checked)

        ey_layout.addWidget(lbl_ey_title)
        ey_layout.addWidget(self.lbl_best_team_id)
        ey_layout.addWidget(self.lbl_best_team_score)
        ey_layout.addStretch()
        ey_layout.addWidget(
            QLabel("OTOMATİK SEÇ:", styleSheet="color: #aaaaaa; font-size: 11px; font-weight: bold; border: none;")
        )
        ey_layout.addWidget(self.chk_best_team_select)

        muharebe_sol_layout.addWidget(self.frame_en_yuksek, 18)

        muharebe_ici_layout.addLayout(muharebe_sol_layout, 55)
        muharebe_ici_layout.addLayout(sag_layout, 45)
        muharebe_layout.addLayout(muharebe_ici_layout, 1)

        # Telemetri ve Log Sekmeleri
        tabs_container = QFrame()
        tabs_container.setStyleSheet("background-color: #151515; border: 1px solid #333; border-radius: 4px;")
        tabs_layout = QVBoxLayout(tabs_container)
        tabs_layout.setContentsMargins(0, 0, 0, 0)
        tabs_layout.setSpacing(0)

        tab_btn_layout = QHBoxLayout()
        tab_btn_layout.setSpacing(0)

        tab_style = """
            QPushButton { background-color: #222; color: #888; border: none; font-weight: bold; padding: 5px; border-bottom: 2px solid #333; }
            QPushButton:checked { background-color: #1a1a1a; color: white; border-bottom: 2px solid #007acc; }
            QPushButton:hover { background-color: #333; }
        """

        self.btn_tab_telem = QPushButton("TELEMETRİ")
        self.btn_tab_telem.setCheckable(True)
        self.btn_tab_telem.setChecked(True)
        self.btn_tab_telem.setStyleSheet(tab_style)

        self.btn_tab_logs = QPushButton("LOG KAYITLARI")
        self.btn_tab_logs.setCheckable(True)
        self.btn_tab_logs.setStyleSheet(tab_style)

        tab_btn_layout.addWidget(self.btn_tab_telem)
        tab_btn_layout.addWidget(self.btn_tab_logs)

        self.info_stack = QStackedWidget()

        self.frame_telem = QFrame()
        self.frame_telem.setStyleSheet("background-color: transparent; border: none;")
        telem_layout = QGridLayout(self.frame_telem)
        telem_layout.setContentsMargins(5, 5, 5, 5)

        self.lbl_speed_v = QLabel("--")
        self.lbl_alt_v = QLabel("--")
        self.lbl_bat_v = QLabel("--")
        self.lbl_rssi_v = QLabel("--")
        self.lbl_gps_status_v = QLabel("--")
        self.lbl_gps_v = QLabel("--")
        self.lbl_hdop_v = QLabel("--")

        val_style = "color: #007acc; font-size: 14px; font-weight: bold; border:none;"
        for lbl in (
            self.lbl_speed_v,
            self.lbl_alt_v,
            self.lbl_bat_v,
            self.lbl_gps_status_v,
            self.lbl_gps_v,
            self.lbl_hdop_v,
            self.lbl_rssi_v,
        ):
            lbl.setStyleSheet(val_style)

        telem_lbl_style = f"color:{COLOR_TEXT_GRAY}; border:none; font-weight:bold;"
        telem_layout.addWidget(QLabel("HIZ:", styleSheet=telem_lbl_style), 0, 0)
        telem_layout.addWidget(self.lbl_speed_v, 0, 1)
        telem_layout.addWidget(QLabel("İRTİFA:", styleSheet=telem_lbl_style), 1, 0)
        telem_layout.addWidget(self.lbl_alt_v, 1, 1)
        telem_layout.addWidget(QLabel("PİL:", styleSheet=telem_lbl_style), 2, 0)
        telem_layout.addWidget(self.lbl_bat_v, 2, 1)
        telem_layout.addWidget(QLabel("SİNYAL:", styleSheet=telem_lbl_style), 3, 0)
        telem_layout.addWidget(self.lbl_rssi_v, 3, 1)

        telem_layout.addWidget(QLabel("GPS STATUS:", styleSheet=telem_lbl_style), 0, 2)
        telem_layout.addWidget(self.lbl_gps_status_v, 0, 3)
        telem_layout.addWidget(QLabel("UYDU:", styleSheet=telem_lbl_style), 1, 2)
        telem_layout.addWidget(self.lbl_gps_v, 1, 3)
        telem_layout.addWidget(QLabel("HDOP:", styleSheet=telem_lbl_style), 2, 2)
        telem_layout.addWidget(self.lbl_hdop_v, 2, 3)

        self.log_list = SelectableLogList()

        self.info_stack.addWidget(self.frame_telem)
        self.info_stack.addWidget(self.log_list)

        self.btn_tab_telem.clicked.connect(lambda: self.switch_info_tab(0))
        self.btn_tab_logs.clicked.connect(lambda: self.switch_info_tab(1))

        tabs_layout.addLayout(tab_btn_layout)
        tabs_layout.addWidget(self.info_stack)

        bottom_half_layout.addWidget(self.frame_muharebe, 80)
        bottom_half_layout.addWidget(tabs_container, 20)

        right_side_layout.addLayout(top_half_layout, 60)
        right_side_layout.addLayout(bottom_half_layout, 40)

        self.layout.addWidget(left_container, 0, 0)
        self.layout.addLayout(right_side_layout, 0, 1)
        self.layout.setColumnStretch(0, 20)
        self.layout.setColumnStretch(1, 80)
        self.setLayout(self.layout)

        self.is_auto_best_mode = False
        self.manual_tracked_team_id = None

    def toggle_disarm_button(self, state):
        self.btn_disarm.setEnabled(state == Qt.Checked)

    def switch_info_tab(self, index):
        self.info_stack.setCurrentIndex(index)
        self.btn_tab_telem.setChecked(index == 0)
        self.btn_tab_logs.setChecked(index == 1)

    def change_map_type(self, index):
        self.cockpit_map.page().runJavaScript(f"setType({index});")

    def update_drone_position(self, lat, lon, heading, target_lat=0, target_lon=0):
        self.cockpit_map.page().runJavaScript(
            f"updateDrone({lat}, {lon}, {heading}, {target_lat}, {target_lon});"
        )

    def set_new_home_position(self, lat, lon):
        self.cockpit_map.page().runJavaScript(f"setNewHome({lat}, {lon});")

    def remove_drone_icon(self):
        self.cockpit_map.page().runJavaScript("removeDrone();")

    def show_context_menu(self, lat, lon):
        try:
            lat, lon = float(lat), float(lon)
        except Exception:
            return

        menu = QMenu(self)
        menu.setStyleSheet(
            """
            QMenu { background-color: #2b2b2b; color: #e0e0e0; border: 1px solid #007acc; }
            QMenu::item { padding: 8px 24px; font-size: 14px; font-weight: bold; }
            QMenu::item:selected { background-color: #007acc; color: white; }
            QMenu::separator { background-color: #555; height: 1px; margin: 5px 0; }
            QMenu::item:disabled { color: #e0e0e0; background-color: transparent; }
            """
        )

        action_info = menu.addAction(f"Koord: {lat:.5f}, {lon:.5f}")
        action_info.setEnabled(False)
        menu.addSeparator()

        action_fly = menu.addAction("Buraya Uç")
        action_roi = menu.addAction("Kamerayı Kilitle (ROI)")
        menu.addSeparator()
        action_home = menu.addAction("Yeni Home Ayarla")

        action = menu.exec_(self.cursor().pos())

        if action == action_fly:
            self.request_fly_to.emit(lat, lon)

        elif action == action_roi:
            if self.window().mavlink_thread and self.window().mavlink_thread.isRunning():
                async def _set_roi():
                    try:
                        await self.window().mavlink_thread.drone.gimbal.set_roi_location(lat, lon, 0.0)
                    except Exception as e:
                        self.log_list.addItem(f"!! ROI Hatası: {e}")

                self.window().mavlink_thread.execute_custom_command(_set_roi())
                self.log_list.addItem(f">> ROI İsteği Gönderildi: {lat:.5f}, {lon:.5f}")

        elif action == action_home:
            confirm = QMessageBox.question(
                self,
                "Home Noktası Değişimi",
                "DİKKAT: Artık HOME noktası burası olacak.\n\nOnaylıyor musunuz?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )

            if confirm == QMessageBox.Yes:
                if self.window().mavlink_thread and self.window().mavlink_thread.isRunning():
                    async def _set_home():
                        try:
                            self.window().page1.log_list.addItem(
                                f">> YENİ HOME İSTEĞİ: {lat:.5f}, {lon:.5f}"
                            )
                        except Exception as e:
                            self.window().page1.log_list.addItem(f"!! Home Değişim Hatası: {e}")

                    self.window().mavlink_thread.execute_custom_command(_set_home())
                    self.window().page2.set_new_home_position(lat, lon)
                    self.set_new_home_position(lat, lon)
                else:
                    self.log_list.addItem(">> Bağlantı Yok: Home değişimi yapılamadı.")

    def draw_hss_zones(self, hss_json_str):
        self.cockpit_map.page().runJavaScript(f"updateHSS('{hss_json_str}');")

    def draw_qr_target(self, lat, lon):
        self.cockpit_map.page().runJavaScript(f"updateQR({lat}, {lon});")

    def draw_fence_polygon(self, data_str):
        self.cockpit_map.page().runJavaScript(f"updateFence('{data_str}');")

    def update_qr_solved_text(self, text: str):
        self.lbl_qr_data.setText(text if text else "--")
        if text:
            self.lbl_qr_data.setStyleSheet(
                "background-color: #001a00; color: #00ff88; font-size: 14px; font-weight: bold;"
                "border: 1px solid #00ff88; padding: 8px; border-radius: 3px; letter-spacing: 1px;"
            )
        else:
            self.lbl_qr_data.setStyleSheet(
                "background-color: #050505; color: #00e676; font-size: 14px; font-weight: bold;"
                "border: 1px solid #444; padding: 8px; border-radius: 3px; letter-spacing: 1px;"
            )

    def focus_map_on_qr(self, lat, lon):
        self.cockpit_map.page().runJavaScript(f"focusOnQR({lat}, {lon});")

    def update_rival_list(self, sirali_hedefler):
        """Tabloyu güncellerken operatörün takip seçimini (otomatik veya manuel) korur."""
        if not sirali_hedefler:
            self.lbl_best_team_id.setText("--")
            self.lbl_best_team_score.setText("-- Puan")
            self.table_rakipler.setRowCount(0)
            return

        sirali_hedefler = sorted(sirali_hedefler, key=lambda x: x.skor_toplam, reverse=True)
        en_iyi = sirali_hedefler[0]

        self.lbl_best_team_id.setText(f"Takım {en_iyi.takim_numarasi}")
        self.lbl_best_team_score.setText(f"{en_iyi.skor_toplam:.1f} Puan")

        secili_takim_id = None
        if self.is_auto_best_mode:
            secili_takim_id = str(en_iyi.takim_numarasi)
        elif self.manual_tracked_team_id is not None:
            secili_takim_id = str(self.manual_tracked_team_id)

        self.chk_best_team_select.blockSignals(True)
        self.chk_best_team_select.setChecked(secili_takim_id == str(en_iyi.takim_numarasi))
        self.chk_best_team_select.blockSignals(False)

        self.table_rakipler.setRowCount(0)

        for row_idx, hedef in enumerate(sirali_hedefler):
            raw_id = str(hedef.takim_numarasi)
            self.table_rakipler.insertRow(row_idx)

            id_item = QTableWidgetItem(f"Takım {raw_id}")
            id_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            id_item.setForeground(QColor("#00bfff"))
            self.table_rakipler.setItem(row_idx, 0, id_item)

            puan_item = QTableWidgetItem(f"{hedef.skor_toplam:.1f}")
            puan_item.setTextAlignment(Qt.AlignCenter)
            puan_item.setForeground(QColor("#ffcc00"))
            self.table_rakipler.setItem(row_idx, 1, puan_item)

            chk_widget = QWidget()
            chk_layout = QHBoxLayout(chk_widget)
            chk_layout.setContentsMargins(0, 0, 0, 0)
            chk_layout.setAlignment(Qt.AlignCenter)
            chk = QCheckBox()
            chk.setStyleSheet(
                "QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid #555; background: #1a1a1a; border-radius: 2px; }"
                "QCheckBox::indicator:checked { background-color: #007acc; border: 1px solid #00bfff; }"
            )
            if raw_id == secili_takim_id:
                chk.setChecked(True)

            def on_check(state, current_chk=chk, current_row=row_idx, t_id=raw_id):
                if state == Qt.Checked:
                    self.is_auto_best_mode = False
                    self.manual_tracked_team_id = t_id

                    for r in range(self.table_rakipler.rowCount()):
                        other_w = self.table_rakipler.cellWidget(r, 2)
                        if other_w:
                            other_chk = other_w.findChild(QCheckBox)
                            if other_chk and other_chk != current_chk:
                                other_chk.blockSignals(True)
                                other_chk.setChecked(False)
                                other_chk.blockSignals(False)

                    self.chk_best_team_select.blockSignals(True)
                    self.chk_best_team_select.setChecked(current_row == 0)
                    self.chk_best_team_select.blockSignals(False)
                else:
                    self.is_auto_best_mode = False
                    if self.manual_tracked_team_id == t_id:
                        self.manual_tracked_team_id = None

                    self.chk_best_team_select.blockSignals(True)
                    self.chk_best_team_select.setChecked(False)
                    self.chk_best_team_select.blockSignals(False)

            chk.stateChanged.connect(on_check)
            chk_layout.addWidget(chk)
            self.table_rakipler.setCellWidget(row_idx, 2, chk_widget)

    def get_selected_rival_team(self):
        for row in range(self.table_rakipler.rowCount()):
            chk_widget = self.table_rakipler.cellWidget(row, 2)
            if chk_widget:
                chk = chk_widget.findChild(QCheckBox)
                if chk and chk.isChecked():
                    item = self.table_rakipler.item(row, 0)
                    if item:
                        return item.text().replace("Takım ", "")
        return None

    def draw_rival_iha(self, takim_id, lat, lon, alt, heading):
        self.cockpit_map.page().runJavaScript(f"updateRivalIHA('{takim_id}', {lat}, {lon}, {heading});")

    def clear_rival_markers(self):
        self.cockpit_map.page().runJavaScript("clearRivalMarkers();")

    def _on_best_team_checked(self, state):
        is_checked = state == Qt.Checked
        self.is_auto_best_mode = is_checked
        self.manual_tracked_team_id = None

        for r in range(self.table_rakipler.rowCount()):
            chk_widget = self.table_rakipler.cellWidget(r, 2)
            if chk_widget:
                chk = chk_widget.findChild(QCheckBox)
                if chk:
                    chk.blockSignals(True)
                    chk.setChecked(is_checked and r == 0)
                    chk.blockSignals(False)

    def update_kami_irtifa(self, alt):
        self.lbl_kami_irtifa.setText(f"İRTİFA: {alt:.1f}m")

    def update_kami_durum(self, durum, renk="#ff9800"):
        self.lbl_kami_durum.setText(f"DURUM: {durum}")
        self.lbl_kami_durum.setStyleSheet(
            f"background-color: #222; color: {renk}; font-weight: bold;"
            "border: 1px solid #444; padding: 5px; border-radius: 3px;"
        )
