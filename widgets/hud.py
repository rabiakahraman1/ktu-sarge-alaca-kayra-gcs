import math
from PyQt5.QtWidgets import QSizePolicy, QWidget
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt5.QtCore import Qt

from config import (
    COLOR_ACCENT_BLUE,
    COLOR_TEXT_GRAY,
    HUD_GROUND_COLOR,
    HUD_LINE_COLOR,
    HUD_SKY_COLOR,
)


# ==============================================================================
# YAPAY UFUK VE TELEMETRİ GÖSTERGESİ (HUD)
# ==============================================================================
class ProfessionalHUD(QWidget):
    """Yapay ufuk, pitch merdiveni, pusula şeridi, hız/irtifa ve pil durumunu çizer."""

    def __init__(self):
        super().__init__()

        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0
        self.altitude = 0.0
        self.speed = 0.0
        self.battery_voltage = 0.0
        self.gps_satellites = 0
        self.current_mode = "DISARMED"

        self.disp_speed = "0.0"
        self.disp_alt = "0.0"
        self.disp_bat_pct = "%0"

        # Pil gerilim aralığı (3S LiPo: 10.5V-12.6V, 4S LiPo: 14.0V-16.8V)
        self.BAT_MAX_V = 12.6
        self.BAT_MIN_V = 10.5

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(350, 400)
        self.setStyleSheet(f"background-color: black; border: 2px solid {COLOR_ACCENT_BLUE};")

    def update_telemetry(self, roll, pitch, yaw, alt, speed, bat, gps, mode, raw_speed, raw_alt, raw_bat):
        self.roll = roll
        self.pitch = pitch
        self.yaw = yaw
        self.altitude = alt
        self.speed = speed
        self.battery_voltage = bat
        self.gps_satellites = gps
        self.current_mode = mode

        self.disp_speed = "NaN" if math.isnan(raw_speed) else f"{raw_speed:.1f}"
        self.disp_alt = "NaN" if math.isnan(raw_alt) else f"{raw_alt:.1f}"

        if math.isnan(raw_bat):
            self.disp_bat_pct = "NaN"
        else:
            current_volt = max(self.BAT_MIN_V, min(self.BAT_MAX_V, raw_bat))
            pct = ((current_volt - self.BAT_MIN_V) / (self.BAT_MAX_V - self.BAT_MIN_V)) * 100
            self.disp_bat_pct = f"%{int(pct)}"

        self.update()

    def get_smooth_battery_color(self, percentage):
        p = max(0, min(100, percentage))
        if p < 50:
            green_val = int((p / 50) * 255)
            return QColor(255, green_val, 0)
        red_val = int(255 - ((p - 50) / 50) * 255)
        return QColor(red_val, 255, 0)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w = self.width()
        h = self.height()
        cx = w / 2
        cy = h / 2

        # 1. Yapay Ufuk
        pitch_shift = self.pitch * 5
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.roll)
        painter.translate(-cx, -cy + pitch_shift)

        painter.fillRect(int(-w), int(-h * 4), int(w * 4), int(h * 4 + cy), HUD_SKY_COLOR)
        painter.fillRect(int(-w), int(cy), int(w * 4), int(h * 4), HUD_GROUND_COLOR)

        painter.setPen(QPen(HUD_LINE_COLOR, 3))
        painter.drawLine(int(-w), int(cy), int(w * 4), int(cy))
        painter.restore()

        # 2. Pitch Merdiveni
        painter.save()
        painter.translate(cx, cy)
        painter.rotate(-self.roll)
        painter.setPen(QPen(HUD_LINE_COLOR, 1))
        painter.setFont(QFont("Arial", 9, QFont.Bold))

        for i in range(-90, 91, 10):
            if i == 0:
                continue
            y_pos = i * 5 + pitch_shift
            if -h / 2 < y_pos < h / 2:
                line_width = 50 if i % 20 == 0 else 25
                painter.drawLine(int(-line_width), int(y_pos), int(line_width), int(y_pos))
                painter.drawText(int(line_width + 5), int(y_pos + 5), str(abs(i)))
        painter.restore()

        # 3. Pusula Şeridi
        painter.setBrush(QColor(0, 0, 0, 150))
        painter.setPen(Qt.NoPen)
        tape_width = 300
        painter.drawRect(int(cx - tape_width / 2), 0, tape_width, 35)

        painter.setPen(QPen(HUD_LINE_COLOR, 1))
        painter.setFont(QFont("Consolas", 10, QFont.Bold))

        fov_width = 80
        px_per_deg = tape_width / fov_width
        cardinal = {0: "N", 90: "E", 180: "S", 270: "W"}

        for deg in range(int(self.yaw - fov_width / 2), int(self.yaw + fov_width / 2) + 1):
            normalized_deg = deg % 360
            x_pos = cx + (deg - self.yaw) * px_per_deg

            if cx - tape_width / 2 < x_pos < cx + tape_width / 2:
                if normalized_deg % 15 == 0:
                    painter.drawLine(int(x_pos), 20, int(x_pos), 35)
                    dir_text = cardinal.get(normalized_deg, str(normalized_deg))
                    text_width = painter.fontMetrics().width(dir_text)
                    painter.drawText(int(x_pos - text_width / 2), 18, dir_text)
                elif normalized_deg % 5 == 0:
                    painter.drawLine(int(x_pos), 28, int(x_pos), 35)

        painter.setPen(QPen(Qt.red, 2))
        painter.drawLine(int(cx), 35, int(cx), 45)

        # 4. Hız ve İrtifa Şeritleri
        painter.setBrush(QColor(0, 0, 0, 120))
        painter.setPen(QPen(QColor(COLOR_ACCENT_BLUE), 2))
        font_header = QFont("Arial", 9, QFont.Bold)
        painter.setFont(font_header)

        # Sol: Hız
        painter.drawRect(0, int(cy - 120), 80, 240)
        painter.setPen(Qt.white)
        painter.drawText(5, int(cy - 125), "HIZ")
        painter.setFont(QFont("Arial", 16, QFont.Bold))
        painter.drawText(10, int(cy), self.disp_speed)
        painter.setFont(QFont("Arial", 10))
        painter.setPen(QColor(COLOR_TEXT_GRAY))
        painter.drawText(10, int(cy) + 25, "m/s")

        # Sağ: İrtifa
        painter.setPen(QPen(QColor(COLOR_ACCENT_BLUE), 2))
        painter.drawRect(int(w - 80), int(cy - 120), 80, 240)
        painter.setPen(Qt.white)
        painter.setFont(font_header)
        painter.drawText(int(w - 75), int(cy - 125), "İRTİFA")
        painter.setFont(QFont("Arial", 16, QFont.Bold))
        painter.drawText(int(w - 70), int(cy), self.disp_alt)
        painter.setFont(QFont("Arial", 10))
        painter.setPen(QColor(COLOR_TEXT_GRAY))
        painter.drawText(int(w - 70), int(cy) + 25, "m")

        # 5. Pil Göstergesi (Sol Alt)
        current_volt = max(self.BAT_MIN_V, min(self.BAT_MAX_V, self.battery_voltage))
        bat_pct = ((current_volt - self.BAT_MIN_V) / (self.BAT_MAX_V - self.BAT_MIN_V)) * 100

        bat_x, bat_y = 10, h - 40
        bat_w, bat_h = 60, 25
        nip_w = 4

        painter.setPen(QPen(Qt.white, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(bat_x, bat_y, bat_w, bat_h)
        painter.drawRect(bat_x + bat_w, bat_y + 6, nip_w, bat_h - 12)

        fill_width = int((bat_w - 4) * (bat_pct / 100.0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(self.get_smooth_battery_color(bat_pct)))
        if fill_width > 0:
            painter.drawRect(bat_x + 2, bat_y + 2, fill_width, bat_h - 4)

        painter.setPen(Qt.white)
        painter.setFont(QFont("Consolas", 10, QFont.Bold))
        painter.drawText(int(bat_x), bat_y - 5, self.disp_bat_pct)

        # 6. Uçuş Modu (Sağ Alt)
        mode_text = self.current_mode
        painter.setPen(QColor("red") if "DISARM" in mode_text else QColor("yellow"))
        painter.setFont(QFont("Consolas", 11, QFont.Bold))
        text_w = painter.fontMetrics().width(mode_text)
        painter.drawText(int(w - text_w - 10), int(h - 15), mode_text)

        # 7. Uçak Sembolü (Merkez)
        painter.setPen(QPen(QColor("yellow"), 4))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(int(cx - 50), int(cy), int(cx - 15), int(cy))
        painter.drawLine(int(cx + 15), int(cy), int(cx + 50), int(cy))
        painter.drawPoint(int(cx), int(cy))
        painter.setPen(QPen(QColor("yellow"), 2))
        painter.drawLine(int(cx), int(cy), int(cx), int(cy - 10))
