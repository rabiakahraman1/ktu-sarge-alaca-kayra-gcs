import time
from datetime import datetime
import cv2
import numpy as np
from PyQt5.QtWidgets import QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget
from PyQt5.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QFont, QImage, QPixmap

from config import COLOR_ACCENT_BLUE
from workers.camera_worker import CameraWorker, RosCameraWorker


# ==============================================================================
# KAMERA SİSTEMİ BİLEŞENİ
# ==============================================================================
class CameraSystemWidget(QWidget):
    """GStreamer RTP/H264 öncelikli, ROS2 fallback destekli kamera görüntü bileşeni."""

    log_request_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()

        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)

        self.top_threat_strip = QLabel("")
        self.top_threat_strip.setAlignment(Qt.AlignCenter)
        self.top_threat_strip.setFixedHeight(40)
        self.top_threat_strip.setFont(QFont("Arial", 14, QFont.Bold))
        self.top_threat_strip.setStyleSheet("background-color: black; color: black;")

        self.camera_display = QLabel("KAMERA KAPALI")
        self.camera_display.setAlignment(Qt.AlignCenter)
        self.camera_display.setStyleSheet(
            "background-color: #050505; color: #555;"
            "border-left: 1px solid #333; border-right: 1px solid #333;"
        )
        self.camera_display.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.camera_display.setScaledContents(True)

        self.bottom_threat_strip = QLabel("")
        self.bottom_threat_strip.setAlignment(Qt.AlignCenter)
        self.bottom_threat_strip.setFixedHeight(40)
        self.bottom_threat_strip.setFont(QFont("Arial", 14, QFont.Bold))
        self.bottom_threat_strip.setStyleSheet("background-color: black; color: black;")

        self.btn_toggle_power = QPushButton("KAMERA AÇ")
        self.btn_toggle_power.setFixedHeight(30)
        self.btn_toggle_power.setCursor(Qt.PointingHandCursor)
        self._set_power_button(active=False)
        self.btn_toggle_power.clicked.connect(self.toggle_power)

        self.layout.addWidget(self.top_threat_strip)
        self.layout.addWidget(self.camera_display, 1)
        self.layout.addWidget(self.bottom_threat_strip)
        self.layout.addWidget(self.btn_toggle_power)
        self.setLayout(self.layout)

        self.camera_worker = None
        self.is_running = False
        self.active_camera_index = 0

        self.time_offset = 0.0
        self.video_writer = None
        self.is_recording = False
        self.record_filename = "gorev_kaydi.mp4"

        # ROS2 kamera topic'leri (simülasyon fallback)
        self.ros_topic = (
            "/world/baylands/model/rc_cessna_0/link/base_link"
            "/sensor/front_camera/image"
        )
        self.processed_topic = ""

        # GStreamer RTP/H264 hattı (vision_kamera.py yayını, port 5600)
        self.gstreamer_pipeline = (
            "udpsrc port=5600 buffer-size=2097152 "
            'caps="application/x-rtp,media=video,encoding-name=H264,payload=96,clock-rate=90000" '
            "! rtpjitterbuffer latency=0 drop-on-latency=true "
            "! rtph264depay "
            "! h264parse "
            "! avdec_h264 lowres=0 skip-frame=0 "
            "! queue max-size-buffers=1 leaky=downstream "
            "! videoconvert "
            "! appsink max-buffers=1 drop=true sync=false emit-signals=true"
        )

    def _set_power_button(self, active: bool):
        self.btn_toggle_power.setText("KAMERA KAPAT" if active else "KAMERA AÇ")
        self.btn_toggle_power.setStyleSheet(
            f"background-color: {COLOR_ACCENT_BLUE}; color: white; font-weight: bold; border: none;"
        )

    @pyqtSlot(float)
    def update_time_offset(self, offset):
        self.time_offset = offset

    def select_camera(self, index):
        self.active_camera_index = index
        try:
            self.btn_front_cam.setChecked(index == 0)
            self.btn_rear_cam.setChecked(index == 1)
        except AttributeError:
            pass

    def toggle_power(self):
        if self.is_running:
            self.stop()
            self._set_power_button(active=False)
        else:
            self.start()
            self._set_power_button(active=True)

    def start(self):
        """Önce GStreamer RTP/H264 (port 5600) dener, başarısız olursa ROS2 topic'e geçer."""
        if self.camera_worker is not None and self.camera_worker.isRunning():
            return

        self.camera_display.setText("KAYNAK ARANIYOR...\n(GStreamer RTP → ROS2)")
        self.log_request_signal.emit(">> KAMERA: GStreamer RTP/H264 (port 5600) deneniyor...")
        self._try_gstreamer()

    def _try_gstreamer(self):
        worker = CameraWorker(self.gstreamer_pipeline)
        worker.frame_ready.connect(self.process_frame)
        worker.connection_succes_signal.connect(self.handle_success)
        worker.error_signal.connect(self._gstreamer_failed)
        self.camera_worker = worker
        self.is_running = True
        worker.start()

    @pyqtSlot(str)
    def _gstreamer_failed(self, msg):
        self.log_request_signal.emit(
            f">> GStreamer yok/başarısız → ROS2 topic deneniyor...\n"
            f"   (vision_kamera.py çalışıyor mu? takim_backend.py başlatıldı mı?)\n"
            f"   ({msg})"
        )
        if self.camera_worker:
            try:
                self.camera_worker.frame_ready.disconnect()
            except TypeError:
                pass
            self.camera_worker.stop()
            self.camera_worker = None

        self._try_ros()

    def _try_ros(self):
        worker = RosCameraWorker(self.ros_topic, self.processed_topic)
        worker.frame_ready.connect(self.process_frame)
        worker.connection_succes_signal.connect(self.handle_success)
        worker.error_signal.connect(self._ros_failed)
        self.camera_worker = worker
        worker.start()

    @pyqtSlot(str)
    def _ros_failed(self, msg):
        err = (
            "HATA: GStreamer (port 5600) ve ROS2 topic görüntüsü alınamadı.\n"
            "Kontrol listesi:\n"
            "1) takim_backend.py çalışıyor mu?  →  GET /durum\n"
            "2) vision_kamera.py çalışıyor mu?  →  vision_pursuit_canli: true\n"
            "3) vision_kamera.py → STREAM_HEDEF_IP bu GCS makinesinin IP'si mi?\n"
            "4) UDP 5600 portu güvenlik duvarında açık mı?\n"
            "5) Gazebo çalışıyor mu? (ROS2 fallback için)"
        )
        self.camera_display.setText(err)
        self.log_request_signal.emit(f"!! KAMERA: {err}\n   Son hata: {msg}")
        self.stop()
        self._set_power_button(active=False)

    @pyqtSlot(str)
    def handle_success(self, msg):
        self.log_request_signal.emit(msg)

    @pyqtSlot(str)
    def handle_error(self, error_msg):
        self.camera_display.setText(error_msg)
        self.log_request_signal.emit(error_msg)
        self.stop()

    def stop(self):
        if self.camera_worker:
            try:
                self.camera_worker.frame_ready.disconnect()
            except TypeError:
                pass
            self.camera_worker.stop()
            self.camera_worker = None

        self.camera_display.clear()
        self.camera_display.setText("KAMERA KAPALI")
        self.is_running = False
        self.reset_threats()

    @pyqtSlot(np.ndarray)
    def process_frame(self, frame):
        # 1. Sunucu senkronlu zaman damgası
        current_server_time = time.time() + self.time_offset
        dt = datetime.fromtimestamp(current_server_time)
        time_str = dt.strftime("%H:%M:%S") + f".{int(dt.microsecond / 1000):03d}"

        font = cv2.FONT_HERSHEY_SIMPLEX
        text_size = cv2.getTextSize(time_str, font, 1, 2)[0]
        text_x = frame.shape[1] - text_size[0] - 20
        text_y = 40
        cv2.putText(frame, time_str, (text_x, text_y), font, 1, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(frame, time_str, (text_x, text_y), font, 1, (255, 255, 255), 2, cv2.LINE_AA)

        # 2. Video kaydı
        if self.is_recording:
            if self.video_writer is None:
                h_f, w_f, _ = frame.shape
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                self.video_writer = cv2.VideoWriter(
                    self.record_filename, fourcc, 15.0, (w_f, h_f)
                )
            self.video_writer.write(frame)

        # 3. Ekranda göster
        if self.active_camera_index == 1:
            frame_display = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            frame_display = cv2.cvtColor(frame_display, cv2.COLOR_GRAY2RGB)
        else:
            frame_display = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        h, w, ch = frame_display.shape
        qt_image = QImage(frame_display.data, w, h, ch * w, QImage.Format_RGB888)
        scaled_pixmap = QPixmap.fromImage(qt_image).scaled(
            self.camera_display.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )
        self.camera_display.setPixmap(scaled_pixmap)

    def reset_threats(self):
        self.top_threat_strip.setText("")
        self.top_threat_strip.setStyleSheet("background-color: black;")
        self.bottom_threat_strip.setText("")
        self.bottom_threat_strip.setStyleSheet("background-color: black;")

    def start_recording(self, filename="gorev_kaydi.mp4"):
        if self.is_running:
            self.record_filename = filename
            self.is_recording = True

    def stop_recording(self):
        self.is_recording = False
        if self.video_writer:
            self.video_writer.release()
            self.video_writer = None
