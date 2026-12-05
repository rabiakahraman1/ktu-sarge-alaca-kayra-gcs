# -*- coding: utf-8 -*-
"""
taktik_skor.py — Çoklu Hedef Taktik Puanlama Motoru
=====================================================
Yer Kontrol İstasyonu'nda çalışır. Yarışma sunucusundan (veya saha
testinde doğrudan PX4 SITL'lerden) gelen rakip İHA telemetrilerini
(konumBilgileri dizisi formatı) alır, her biri için 0-100 arası bir
"Taktik Skor" hesaplar ve sıralı bir öneri listesi üretir.

*** ÖNEMLİ MİMARİ KARAR ***
Bu modül SADECE öneri üretir. Nihai hedef seçimi her zaman operatöre
aittir. Histerezis, "şu an kilitli hedeften ASLA otomatik kopma"
anlamına gelmez — sadece önerilen sıralamanın gürültüden (ping-pong)
etkilenmemesini sağlar. Operatör isterse her an listeden başka bir
İHA'ya tıklayıp takibi başlatabilir.

────────────────────────────────────────────────────────────────────
AKADEMİK TEMEL — Hava Muharebesi "Tehdit/Fırsat Değerlendirmesi"
────────────────────────────────────────────────────────────────────
Hava muharebesi situational-assessment literatüründe hedef değerlendirmesi
klasik olarak 5 bileşenli bir "üstünlük fonksiyonları" (superiority
functions) kümesiyle yapılır: açı (angle), mesafe (range/distance),
irtifa (altitude), hız (velocity), ve silah/sensör kabiliyeti.
Bu çalışmada "tehdit" yerine "fırsat" ölçülüyor (biz avcıyız), ama
matematiksel form aynıdır — sadece optimum nokta tersine çevrilir.

Kaynaklar:
  [1] Cao, Y. et al. (2021). "Target Threat Assessment in Air Combat
      Based on Improved Glowworm Swarm Optimization and ELM Neural
      Network." International Journal of Aerospace Engineering, Wiley.
  [2] Li, Z. et al. (2024). "Multi-UAV Cooperative Air Combat Target
      Assignment Method Based on VNS-IBPSO in Complex Dynamic
      Environment." International Journal of Aerospace Engineering.
  [3] Park, H. (2019). "Research on Autonomous Maneuvering Decision of
      UCAV based on Approximate Dynamic Programming", arXiv:1908.10010.
  [4] Shima, T., & Rasmussen, S. (2009). UAV Cooperative Decision and
      Control. SIAM, Bölüm 5 (Standoff Tracking / Task Allocation).
  [5] Åström, K. J., & Hägglund, T. (2006). Advanced PID Control,
      Bölüm "State Machines and Hysteresis".
  [6] Bar-Shalom, Y., et al. (2001). Estimation with Applications to
      Tracking and Navigation, Wiley. Bölüm 10.
────────────────────────────────────────────────────────────────────

Skor Formülü (0-100, yüksek = daha iyi/kolay hedef):

    S_total = W_dist · S_dist
            + W_aa   · S_aa
            + W_alt  · S_alt
            + W_clos · S_closure
            + W_lat  · S_tazelik
            + Bonus_vis              (opsiyonel, kamerada görülüyorsa)

    S_dist     = clamp(1 - d/D_max, 0, 1)                      [1][4]
    S_aa       = (1 + cos(AA)) / 2                              [3]
                 AA = açı(hedefin_hızı, hedef→biz_vektörü)
                 AA=0°  → hedef bize sırtını dönmüş (tail-chase, KOLAY)
                 AA=180°→ hedef bize doğru geliyor (head-on, ZOR)
    S_alt      = clamp(1 - (h_hedef - h_biz)/H_ref, 0, 1)       [2]
                 hedef bizden yüksekteyse ceza, aşağıdaysa bonus
    S_closure  = clamp((v_radyal_yaklasma)/V_ref, -1, 1) → [0,1]'e ölçekli
                 hedef bize yaklaşıyorsa pozitif (yakalama fırsatı artar)
    S_tazelik  = clamp(1 - zaman_farki_ms/T_max_ms, 0, 1)       [6]
    Bonus_vis  = sabit puan (hedef şu an kamerada/Kalman'da görülüyorsa)
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ═══════════════════════════════════════════════════════════════
# YAPILANDIRMA — Skor Ağırlıkları ve Referans Değerler
# ═══════════════════════════════════════════════════════════════

W_DIST    = 35.0   # Mesafe — en yakın hedef en kolay yakalanabilir [1][4]
W_AA      = 30.0   # Aspect Angle — tail-chase mi head-on mu [3]
W_ALT     = 15.0   # İrtifa avantajı [2]
W_CLOSURE = 10.0   # Yaklaşma hızı (radyal hız) [2]
W_FRESH   = 10.0   # Telemetri tazeliği (zaman_farki cezası) [6]
W_SUM     = W_DIST + W_AA + W_ALT + W_CLOSURE + W_FRESH  # = 100.0

BONUS_VIS = 15.0   # Kamerada/Kalman'da aktif görülüyorsa eklenen bonus

# Referans/normalizasyon sabitleri
D_MAX_M  = 500.0   # Bu mesafenin ötesi S_dist=0 (menzil dışı) [4]
H_REF_M  = 50.0    # İrtifa farkının skoru sıfırladığı eşik [2]
V_REF_MS = 15.0    # Closure hızının skoru doyurduğu referans hız
T_MAX_MS = 1500.0  # zaman_farki bu değerin üstündeyse veri "bayat" [6]

# Histerezis (Ping-Pong önleyici) [5]
HYSTERESIS_MARGIN = 8.0   # Önerilen #1 hedefinin değişmesi için minimum skor farkı
HYSTERESIS_HOLD_S = 1.5   # Adayın marjı koruma süresi (saniye)

# Veri geçerlilik eşiği (1 Hz yayın için 2x periyot toleranslı)
MAX_TELEMETRY_AGE_S = 2.0


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


# ═══════════════════════════════════════════════════════════════
# VERİ YAPILARI
# ═══════════════════════════════════════════════════════════════

@dataclass
class OwnState:
    """Bizim İHA'mızın anlık durumu (kendi MAVSDK telemetrimizden)."""
    lat: float = 0.0
    lon: float = 0.0
    alt_m: float = 0.0
    yonelme_deg: float = 0.0   # yaw / heading, 0-360, kuzeyden
    hiz_ms: float = 0.0


@dataclass
class RakipTelemetri:
    """Sunucudan (konumBilgileri[i]) veya PX4 SITL'den okunan rakip İHA durumu."""
    takim_numarasi: int
    iha_enlem: float
    iha_boylam: float
    iha_irtifa: float
    iha_dikilme: float = 0.0
    iha_yonelme: float = 0.0
    iha_yatis: float = 0.0
    iha_hizi: float = 0.0
    zaman_farki: float = 0.0
    alindi_ts: float = field(default_factory=time.time)

    @property
    def gecerli(self) -> bool:
        return (time.time() - self.alindi_ts) < MAX_TELEMETRY_AGE_S


@dataclass
class HedefSkoru:
    """Bir rakip için hesaplanmış nihai skor ve ayrıştırılmış bileşenler."""
    takim_numarasi: int
    skor_toplam: float
    mesafe_m: float
    s_dist: float
    s_aa: float
    s_alt: float
    s_closure: float
    s_fresh: float
    bonus_vis_aktif: bool
    aa_deg: float
    girdi: RakipTelemetri


# ═══════════════════════════════════════════════════════════════
# YARDIMCI GEOMETRİ FONKSİYONLARI
# ═══════════════════════════════════════════════════════════════

def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """İki coğrafi koordinat arasındaki mesafeyi metre cinsinden hesaplar."""
    r = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """1 noktasından 2 noktasına olan kerteriz (derece, 0-360, kuzeyden)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlmb = math.radians(lon2 - lon1)
    y = math.sin(dlmb) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlmb)
    brg = math.degrees(math.atan2(y, x))
    return (brg + 360.0) % 360.0


def angle_diff_deg(a: float, b: float) -> float:
    """İki açı arasındaki en kısa farkı [0, 180] aralığında döndürür."""
    d = abs(a - b) % 360.0
    return d if d <= 180.0 else 360.0 - d


# ═══════════════════════════════════════════════════════════════
# SKORLAMA — Tekil Hedef
# ═══════════════════════════════════════════════════════════════

def score_target(
    own: OwnState,
    rakip: RakipTelemetri,
    gorebiliyor_muyuz: bool = False,
) -> HedefSkoru:
    """Tek bir rakip İHA için 0-115 aralığında (BONUS_VIS dahilse) taktik skor hesaplar."""
    d = haversine_m(own.lat, own.lon, rakip.iha_enlem, rakip.iha_boylam)

    # Yakınlık skoru [1][4]
    s_dist = clamp(1.0 - d / D_MAX_M, 0.0, 1.0)

    # Aspect Angle skoru: AA≈0° tail-chase (kolay), AA≈180° head-on (zor) [3]
    bearing_biz_to_hedef = bearing_deg(own.lat, own.lon, rakip.iha_enlem, rakip.iha_boylam)
    aa_deg = angle_diff_deg(rakip.iha_yonelme, bearing_biz_to_hedef)
    s_aa = (1.0 + math.cos(math.radians(aa_deg))) / 2.0

    # İrtifa avantajı: hedef aşağıdaysa bonus, yukarıdaysa ceza [2]
    dalt = rakip.iha_irtifa - own.alt_m
    s_alt = clamp(1.0 - dalt / H_REF_M, 0.0, 1.0)

    # Yaklaşma hızı (radyal closure) [2]
    bearing_hedef_to_biz = (bearing_biz_to_hedef + 180.0) % 360.0
    closing_angle = angle_diff_deg(rakip.iha_yonelme, bearing_hedef_to_biz)
    radial_closure_ms = rakip.iha_hizi * math.cos(math.radians(closing_angle))
    s_closure = clamp((radial_closure_ms / V_REF_MS + 1.0) / 2.0, 0.0, 1.0)

    # Telemetri tazeliği [6]
    s_fresh = clamp(1.0 - rakip.zaman_farki / T_MAX_MS, 0.0, 1.0)

    skor = (
        W_DIST * s_dist
        + W_AA * s_aa
        + W_ALT * s_alt
        + W_CLOSURE * s_closure
        + W_FRESH * s_fresh
    )

    if gorebiliyor_muyuz:
        skor += BONUS_VIS

    return HedefSkoru(
        takim_numarasi=rakip.takim_numarasi,
        skor_toplam=round(skor, 2),
        mesafe_m=round(d, 1),
        s_dist=round(s_dist, 3),
        s_aa=round(s_aa, 3),
        s_alt=round(s_alt, 3),
        s_closure=round(s_closure, 3),
        s_fresh=round(s_fresh, 3),
        bonus_vis_aktif=gorebiliyor_muyuz,
        aa_deg=round(aa_deg, 1),
        girdi=rakip,
    )


# ═══════════════════════════════════════════════════════════════
# HİSTEREZİS — Ping-Pong Önleyici Sıralama Durumu [5]
# ═══════════════════════════════════════════════════════════════

class TaktikSeciciHisterezis:
    """Önerilen #1 hedefinin ani gürültülerde sürekli değişmesini (ping-pong) önler."""

    def __init__(self) -> None:
        self._mevcut_onerilen: Optional[int] = None
        self._adaylik_baslangic: Dict[int, float] = {}

    def update(self, skorlar: List[HedefSkoru]) -> List[HedefSkoru]:
        """Skorları sıralar ve histerezis marjı/süresi dolmadan rank #1'i değiştirmez."""
        if not skorlar:
            self._mevcut_onerilen = None
            return []

        siralanmis = sorted(skorlar, key=lambda h: h.skor_toplam, reverse=True)
        en_iyi = siralanmis[0]
        now = time.monotonic()

        if self._mevcut_onerilen is None:
            self._mevcut_onerilen = en_iyi.takim_numarasi
            return siralanmis

        mevcut = next(
            (h for h in skorlar if h.takim_numarasi == self._mevcut_onerilen), None
        )

        # Mevcut önerilen listeden düştüyse beklemeden yeni en iyiye geç
        if mevcut is None:
            self._mevcut_onerilen = en_iyi.takim_numarasi
            self._adaylik_baslangic.clear()
            return siralanmis

        if en_iyi.takim_numarasi == mevcut.takim_numarasi:
            self._adaylik_baslangic.clear()
            return siralanmis

        fark = en_iyi.skor_toplam - mevcut.skor_toplam
        if fark < HYSTERESIS_MARGIN:
            self._adaylik_baslangic.clear()
            return self._mevcudu_tepeye_tasi(siralanmis, mevcut.takim_numarasi)

        aday_id = en_iyi.takim_numarasi
        if aday_id not in self._adaylik_baslangic:
            self._adaylik_baslangic[aday_id] = now

        if (now - self._adaylik_baslangic[aday_id]) < HYSTERESIS_HOLD_S:
            return self._mevcudu_tepeye_tasi(siralanmis, mevcut.takim_numarasi)

        self._mevcut_onerilen = aday_id
        self._adaylik_baslangic.clear()
        return siralanmis

    @staticmethod
    def _mevcudu_tepeye_tasi(siralanmis: List[HedefSkoru], takim_no: int) -> List[HedefSkoru]:
        idx = next((i for i, h in enumerate(siralanmis) if h.takim_numarasi == takim_no), None)
        if idx is None or idx == 0:
            return siralanmis
        out = siralanmis[:]
        item = out.pop(idx)
        out.insert(0, item)
        return out

    @property
    def mevcut_onerilen(self) -> Optional[int]:
        return self._mevcut_onerilen

    def manuel_sec(self, takim_numarasi: int) -> None:
        """Operatör elle hedef seçtiğinde histerezis durumunu o hedefe göre sıfırlar."""
        self._mevcut_onerilen = takim_numarasi
        self._adaylik_baslangic.clear()


# ═══════════════════════════════════════════════════════════════
# ANA API
# ═══════════════════════════════════════════════════════════════

def rank_targets(
    own: OwnState,
    rakipler: List[RakipTelemetri],
    hisar: Optional[TaktikSeciciHisterezis] = None,
    gorus_durumu: Optional[Dict[int, bool]] = None,
) -> List[HedefSkoru]:
    """Geçerli rakip İHA'ları taktik skoruna göre en iyiden en kötüye sıralar."""
    gorus_durumu = gorus_durumu or {}
    gecerli_rakipler = [r for r in rakipler if r.gecerli]

    skorlar = [
        score_target(own, r, gorebiliyor_muyuz=gorus_durumu.get(r.takim_numarasi, False))
        for r in gecerli_rakipler
    ]

    if hisar is not None:
        return hisar.update(skorlar)
    return sorted(skorlar, key=lambda h: h.skor_toplam, reverse=True)
