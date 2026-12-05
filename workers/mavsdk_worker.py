import asyncio
import math
from mavsdk import System
from mavsdk.geofence import FenceType, Point, Polygon
from PyQt5.QtCore import QThread, pyqtSignal


# ==============================================================================
# MAVSDK İŞÇİ SINIFI (Worker Thread)
# ==============================================================================
class MavsdkWorker(QThread):
    """MAVSDK asenkron telemetri akışını ve uçuş komutlarını arka planda yönetir."""

    telemetry_update = pyqtSignal(
        float, float, float, float, float, float,
        int, int, float, str, float, float, float, float, float, int,
    )
    log_message = pyqtSignal(str)

    def __init__(self, connection_string, baudrate=57600):
        super().__init__()
        self.connection_string = connection_string
        try:
            self.baudrate = int(baudrate) if baudrate else 57600
        except (ValueError, TypeError):
            self.baudrate = 57600

        self.is_running = True
        self.is_uploading = False

        self.drone = System()
        self.loop = asyncio.new_event_loop()

        # Telemetri önbelleği
        self.t_roll = 0.0
        self.t_pitch = 0.0
        self.t_yaw = 0.0
        self.t_alt = 0.0
        self.t_speed = 0.0
        self.t_bat = 0.0
        self.t_sats = 0
        self.t_fix = 0
        self.t_hdop = 99.9
        self.t_mode = "UNKNOWN"
        self.t_lat = 0.0
        self.t_lon = 0.0
        self.t_target_lat = 0.0
        self.t_target_lon = 0.0
        self.t_msl_alt = 0.0
        self.t_wp = 0
        self.t_armed = False

    def run(self):
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self.main_task())
        except asyncio.CancelledError:
            pass

    async def main_task(self):
        self.log_message.emit(f"Bağlanılıyor: {self.connection_string}")
        try:
            await self.drone.connect(system_address=self.connection_string)

            async for state in self.drone.core.connection_state():
                if state.is_connected:
                    self.log_message.emit("Bağlantı Başarılı! Drone bulundu.")
                    break

            # Arka plan telemetri dinleyicilerini başlat
            asyncio.create_task(self.get_position())
            asyncio.create_task(self.get_attitude())
            asyncio.create_task(self.get_battery())
            asyncio.create_task(self.get_gps_info())
            asyncio.create_task(self.get_flight_mode())
            asyncio.create_task(self.get_velocity())
            asyncio.create_task(self.get_armed_status())
            asyncio.create_task(self.get_mission_progress())
            asyncio.create_task(self.get_status_text())

            # Arayüzü yormamak için 5 Hz (0.2 sn) hızında UI sinyali yayar
            while self.is_running:
                if not self.is_uploading:
                    try:
                        self.telemetry_update.emit(
                            float(self.t_roll), float(self.t_pitch), float(self.t_yaw),
                            float(self.t_alt), float(self.t_speed), float(self.t_bat),
                            int(self.t_sats), int(self.t_fix), float(self.t_hdop),
                            str(self.t_mode), float(self.t_lat), float(self.t_lon),
                            float(self.t_target_lat), float(self.t_target_lon),
                            float(self.t_msl_alt), int(self.t_wp),
                        )
                    except Exception:
                        pass
                await asyncio.sleep(0.2)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.log_message.emit(f"Bağlantı Hatası: {e}")

    # --- MAVSDK Telemetri Görevleri ---
    async def get_position(self):
        try:
            async for pos in self.drone.telemetry.position():
                self.t_lat = pos.latitude_deg
                self.t_lon = pos.longitude_deg
                self.t_alt = pos.relative_altitude_m
                self.t_msl_alt = pos.absolute_altitude_m
        except Exception:
            pass

    async def get_attitude(self):
        try:
            async for att in self.drone.telemetry.attitude_euler():
                self.t_roll = att.roll_deg
                self.t_pitch = att.pitch_deg
                self.t_yaw = att.yaw_deg
        except Exception:
            pass

    async def get_battery(self):
        try:
            async for bat in self.drone.telemetry.battery():
                self.t_bat = bat.voltage_v
        except Exception:
            pass

    async def get_gps_info(self):
        try:
            async for gps in self.drone.telemetry.gps_info():
                self.t_sats = gps.num_satellites
                self.t_fix = gps.fix_type.value
                self.t_hdop = 1.0
        except Exception:
            pass

    async def get_flight_mode(self):
        try:
            async for mode in self.drone.telemetry.flight_mode():
                self.t_mode = str(mode.name)
        except Exception:
            pass

    async def get_velocity(self):
        try:
            async for vel in self.drone.telemetry.velocity_ned():
                self.t_speed = math.sqrt(
                    vel.north_m_s ** 2 + vel.east_m_s ** 2 + vel.down_m_s ** 2
                )
        except Exception:
            pass

    async def get_armed_status(self):
        try:
            async for is_armed in self.drone.telemetry.armed():
                self.t_armed = is_armed
        except Exception:
            pass

    async def get_mission_progress(self):
        try:
            async for progress in self.drone.mission_raw.mission_progress():
                self.t_wp = progress.current
        except Exception:
            pass

    async def get_status_text(self):
        try:
            async for status in self.drone.telemetry.status_text():
                self.log_message.emit(f"PX4 BİLGİ: {status.text}")
        except Exception:
            pass

    def stop(self):
        self.is_running = False
        for task in asyncio.all_tasks(self.loop):
            task.cancel()
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.wait(200)
        self.quit()

    # --- MAVSDK Komut Fonksiyonları ---
    async def _arm(self):
        try:
            await self.drone.action.arm()
            self.log_message.emit(">> UÇAK: ARMED (Motorlar Çalıştırıldı)")
        except Exception as e:
            self.log_message.emit(f"!! Arm Hatası: {e}")

    async def _disarm(self):
        try:
            await self.drone.action.disarm()
            self.log_message.emit(">> UÇAK: DISARMED (Motorlar Kapatıldı)")
        except Exception as e:
            self.log_message.emit(f"!! Disarm Hatası: {e}")

    async def _set_mode(self, mode_name):
        try:
            if mode_name in ("MISSION", "AUTO"):
                await self.drone.mission_raw.start_mission()
            elif mode_name == "RTL":
                await self.drone.action.return_to_launch()
            elif mode_name == "LAND":
                await self.drone.action.land()
            elif mode_name == "LOITER":
                await self.drone.action.hold()
            elif mode_name == "POSCTL":
                await self.drone.manual_control.start_position_control()
            elif mode_name == "ALTCTL":
                await self.drone.manual_control.start_altitude_control()
            elif mode_name in ("MANUAL", "STABILIZED"):
                self.log_message.emit(
                    f"!! BİLGİ: {mode_name} modu bilgisayardan tetiklenemez, "
                    "lütfen RC kumanda şalterini kullanın."
                )
                return

            self.log_message.emit(f">> Mod Değiştirildi: {mode_name}")

        except Exception as e:
            error_str = str(e).upper() + repr(e).upper()
            if "INPUT" in error_str or "MANUAL" in error_str:
                self.log_message.emit(
                    f"!! BİLGİ: {mode_name} moduna geçilemedi. Lütfen sisteme RC Kumanda bağlayın!"
                )
            else:
                self.log_message.emit(f"!! Mod Değişim Reddedildi ({mode_name}): {e}")

    async def _upload_geofence(self, points_list):
        try:
            p_list = [Point(lat, lon) for lat, lon in points_list]
            polygon = Polygon(p_list, FenceType.INCLUSION)
            await self.drone.geofence.upload_geofence([polygon])
            self.log_message.emit(">> BAŞARILI: Yarışma Sınırları (Geofence) uçağa yüklendi! ✅")
        except Exception as e:
            self.log_message.emit(f"!! Geofence Yükleme Hatası: {e}")

    # --- Thread-Safe GUI Çağrıları ---
    def arm(self):
        asyncio.run_coroutine_threadsafe(self._arm(), self.loop)

    def disarm(self):
        asyncio.run_coroutine_threadsafe(self._disarm(), self.loop)

    def set_mode_safe(self, mode_name):
        asyncio.run_coroutine_threadsafe(self._set_mode(mode_name), self.loop)

    def execute_custom_command(self, coro):
        asyncio.run_coroutine_threadsafe(coro, self.loop)

    def upload_geofence(self, points_list):
        asyncio.run_coroutine_threadsafe(self._upload_geofence(points_list), self.loop)
