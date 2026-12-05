from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import Qt

from config import COLOR_ACCENT_BLUE, COLOR_ACCENT_RED


# ==============================================================================
# SAYFA 3: TELEMETRİ VE YARIŞMA SUNUCU BAĞLANTISI
# ==============================================================================
class TelemetryPage(QWidget):
    """Kilitlenme geçmişi tablosunu ve yarışma sunucusu bağlantı panelini içerir."""

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        # Kilitlenme Geçmişi Tablosu
        kilit_baslik = QLabel("KİLİTLENME GEÇMİŞİ")
        kilit_baslik.setAlignment(Qt.AlignCenter)
        kilit_baslik.setStyleSheet(
            "color: #007acc; font-weight: bold; font-size: 15px;"
            "padding: 8px; border-bottom: 1px solid #333;"
        )

        self.table_kilit_gecmis = QTableWidget(20, 5)
        self.table_kilit_gecmis.verticalHeader().setDefaultSectionSize(28)
        self.table_kilit_gecmis.setHorizontalHeaderLabels(
            ["RAKİP", "BAŞLANGIÇ", "BİTİŞ", "TOPLAM SÜRE", "DURUM"]
        )
        self.table_kilit_gecmis.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table_kilit_gecmis.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_kilit_gecmis.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table_kilit_gecmis.setStyleSheet(
            """
            QTableWidget { background-color: #111; color: white; gridline-color: #333; font-size: 13px; }
            QHeaderView::section { background-color: #222; color: #007acc; font-weight: bold; font-size: 13px; padding: 4px; }
            QTableWidget::item { padding: 4px; }
            """
        )

        # Sunucu Bağlantı Paneli
        server_frame = QFrame()
        server_frame.setStyleSheet("background-color: #1a1a1a; border: 1px solid #444; border-radius: 8px;")
        server_frame.setFixedHeight(80)
        server_layout = QHBoxLayout(server_frame)
        server_layout.setContentsMargins(20, 10, 20, 10)
        input_style = (
            "background-color: #222; color: white; border: 1px solid #555;"
            "padding: 5px; border-radius: 4px;"
        )

        server_layout.addWidget(QLabel("IP:", styleSheet="color: #aaa; border:none;"))
        self.inp_ip = QLineEdit("10.0.0.1")
        self.inp_ip.setStyleSheet(input_style)
        server_layout.addWidget(self.inp_ip)

        server_layout.addWidget(QLabel("PORT:", styleSheet="color: #aaa; border:none;"))
        self.inp_port = QLineEdit("5000")
        self.inp_port.setFixedWidth(60)
        self.inp_port.setStyleSheet(input_style)
        server_layout.addWidget(self.inp_port)

        server_layout.addWidget(QLabel("ID:", styleSheet="color: #aaa; border:none;"))
        self.inp_id = QLineEdit()
        self.inp_id.setPlaceholderText("Takım ID")
        self.inp_id.setStyleSheet(input_style)
        server_layout.addWidget(self.inp_id)

        server_layout.addWidget(QLabel("ŞİFRE:", styleSheet="color: #aaa; border:none;"))
        self.inp_pass = QLineEdit()
        self.inp_pass.setEchoMode(QLineEdit.Password)
        self.inp_pass.setStyleSheet(input_style)
        server_layout.addWidget(self.inp_pass)

        self.btn_connect = QPushButton("BAĞLAN")
        self.btn_connect.setStyleSheet(
            f"background-color: {COLOR_ACCENT_BLUE}; color: white; font-weight: bold;"
            "padding: 6px 15px; border-radius: 4px;"
        )
        server_layout.addWidget(self.btn_connect)

        self.lbl_status = QLabel("BAĞLI DEĞİL")
        self.lbl_status.setStyleSheet(
            f"color: {COLOR_ACCENT_RED}; font-weight: bold; border:none; margin-left: 10px;"
        )
        server_layout.addWidget(self.lbl_status)

        layout.addWidget(kilit_baslik)
        layout.addWidget(self.table_kilit_gecmis, 10)
        layout.addWidget(server_frame, 1)
        self.setLayout(layout)
