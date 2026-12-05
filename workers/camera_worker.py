import time
import cv2
import numpy as np
from PyQt5.QtCore import QThread, pyqtSignal


# ==============================================================================
# KAMERA KÖPRÜSÜ 1: GStreamer RTP/UDP (vision_kamera.py yayını)
# ==============================================================================
class CameraWorker(QThread):
    """Port 5600 üzerindeki GStreamer RTP/H264 (veya FFMPEG fallback) yayınını okur."""

    frame_ready = pyqtSignal(np.ndarray)
    error_signal = pyqtSignal(str)
    connection_succes_signal = pyqtSignal(str)

    def __init__(self, pipeline):
        super().__init__()
        self.pipeline = pipeline
        self.is_running = True
        self.capture = None

    def run(self):
        # Düşük gecikmeli RTP/H264 GStreamer hattı (eski kareler birikmeden düşürülür)
        gst_pipeline = (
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

        self.capture = cv2.VideoCapture(gst_pipeline, cv2.CAP_GSTREAMER)

        if not self.capture.isOpened():
            self.capture = cv2.VideoCapture(self.pipeline, cv2.CAP_FFMPEG)
            if not self.capture.isOpened():
                self.error_signal.emit(
                    "HATA: GStreamer (port 5600) veya FFMPEG yayını açılamadı!\n"
                    "vision_kamera.py çalışıyor mu? GStreamer kurulu mu?\n"
                    'Kontrol: python3 -c "import cv2; '
                    'print(cv2.getBuildInformation())" | grep -i gstreamer'
                )
                return
            self.connection_succes_signal.emit(
                ">> KAMERA: FFMPEG stream bağlandı (fallback)"
            )
        else:
            self.connection_succes_signal.emit(
                ">> KAMERA: GStreamer RTP/H264 stream bağlandı (port 5600) — HUD görüntüsü aktif"
            )

        while self.is_running:
            ret, frame = self.capture.read()
            if ret and frame is not None:
                self.frame_ready.emit(frame)
            else:
                time.sleep(0.005)

    def stop(self):
        self.is_running = False
        self.wait(800)
        if self.capture is not None and self.capture.isOpened():
            self.capture.release()
            self.capture = None


# ==============================================================================
# KAMERA KÖPRÜSÜ 2: ROS2 Topic (Gazebo simülasyonu — fallback)
# ==============================================================================
class RosCameraWorker(QThread):
    """GStreamer yayını yoksa ROS2 kamera topic'inden görüntü alır."""

    frame_ready = pyqtSignal(np.ndarray)
    error_signal = pyqtSignal(str)
    connection_succes_signal = pyqtSignal(str)

    def __init__(self, topic: str, processed_topic: str = ""):
        super().__init__()
        self.topic = topic
        self.processed_topic = processed_topic
        self.is_running = True
        self._node = None
        self._latest_frame = None
        self._latest_processed = None

    def run(self):
        try:
            import rclpy
            import rclpy.executors
            from rclpy.node import Node
            from rclpy.qos import HistoryPolicy, QoSProfile, ReliabilityPolicy
            from sensor_msgs.msg import Image
            from cv_bridge import CvBridge
        except ImportError as e:
            self.error_signal.emit(f"HATA: ROS2 / cv_bridge bulunamadı → {e}")
            return

        if not rclpy.ok():
            rclpy.init()

        bridge = CvBridge()
        received_first_frame = False

        # Yalnızca en son mesajı tutarak gecikmeyi sıfırlar
        qos = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            history=HistoryPolicy.KEEP_LAST,
            depth=1,
        )

        class _Listener(Node):
            def __init__(listener_self):
                super().__init__("gcs_camera_listener")

        self._node = _Listener()

        def image_callback(msg):
            nonlocal received_first_frame
            if not self.is_running:
                return
            try:
                self._latest_frame = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
                if not received_first_frame:
                    received_first_frame = True
                    self.connection_succes_signal.emit(
                        f">> KAMERA (ROS2): Ham topic bağlandı\n"
                        f"   NOT: HUD çizimleri yok — GStreamer stream tercih edilmeli\n"
                        f"   Topic: {self.topic}"
                    )
            except Exception as e:
                self.error_signal.emit(f"HATA: ROS2 frame dönüştürme → {e}")

        def processed_callback(msg):
            if not self.is_running:
                return
            try:
                self._latest_processed = bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
            except Exception:
                pass

        self._node.create_subscription(Image, self.topic, image_callback, qos)

        if self.processed_topic:
            self._node.create_subscription(
                Image, self.processed_topic, processed_callback, qos
            )

        executor = rclpy.executors.SingleThreadedExecutor()
        executor.add_node(self._node)

        deadline = time.time() + 3.0
        next_emit = time.time()

        while self.is_running:
            executor.spin_once(timeout_sec=0.01)
            now = time.time()

            if not received_first_frame and now > deadline:
                self.error_signal.emit(
                    f"HATA: ROS2 topic'ten görüntü gelmedi (3sn)\n"
                    f"   Topic: {self.topic}\n   Gazebo çalışıyor mu?"
                )
                return

            if self._latest_frame is not None and now >= next_emit:
                frame = (
                    self._latest_processed
                    if self._latest_processed is not None
                    else self._latest_frame
                )
                self.frame_ready.emit(frame.copy())
                next_emit = now + (1.0 / 30.0)

        executor.shutdown()
        self._node.destroy_node()

    def stop(self):
        self.is_running = False
        self.wait(1000)
