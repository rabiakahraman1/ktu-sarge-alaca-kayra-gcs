from PyQt5.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWebEngineWidgets import QWebEngineView

from config import COLOR_ACCENT_BLUE, COLOR_ACCENT_GREEN


# ==============================================================================
# FARE TEKERLEĞİNE TEPKİ VERMEYEN COMBOBOX
# ==============================================================================
class NoScrollComboBox(QComboBox):
    """Tablo içinde kaydırma yaparken kazara komut değişmesini engeller."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        event.ignore()


# ==============================================================================
# SAYFA 2: GÖREV VE SINIR (GEOFENCE) PLANLAMA
# ==============================================================================
class MissionPage(QWidget):
    """Harita üzerinden waypoint görev planı ve geofence sınırı oluşturma sayfası."""

    fence_changed_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.current_fence_data = ""

        self.layout = QVBoxLayout()
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(5)

        # 1. Harita (Web View)
        self.map_view = QWebEngineView()

        html_code = """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <style>
                body,html{margin:0;padding:0;height:100%;width:100%; background:#121212; font-family: sans-serif;}
                #map{width:100%;height:100vh;}

                .wp-marker { background-color: #ffcc00; border: 2px solid #000; border-radius: 50%; color: #000; font-weight: bold; text-align: center; line-height: 22px; width: 22px; height: 22px; font-size: 11px; box-shadow: 0 0 5px rgba(0,0,0,0.8); z-index: 1000 !important; }
                .plane-rotate-layer { width: 40px; height: 40px; display: flex; align-items: center; justify-content: center; transform-origin: center center; will-change: transform; }
                .plane-svg { width: 100%; height: 100%; display: block; filter: drop-shadow(0px 2px 3px rgba(0,0,0,0.5)); }
                .plus-marker { background-color: rgba(255, 255, 255, 0.9); border: 2px solid #00e676; border-radius: 50%; color: #00e676; font-weight: bold; text-align: center; line-height: 14px; width: 16px; height: 16px; font-size: 14px; box-shadow: 0 0 4px rgba(0,0,0,0.5); cursor: pointer; z-index: 900 !important; }
                .plus-marker:hover { transform: scale(1.2); }

                #dist-info { position: absolute; bottom: 20px; right: 10px; background-color: rgba(0, 0, 0, 0.6); color: #00e676; padding: 10px; border-radius: 8px; font-size: 12px; line-height: 1.5; z-index: 9999; pointer-events: none; border: 1px solid #444; min-width: 140px; max-height: 300px; overflow-y: auto; }
                .total-dist { font-size: 13px; font-weight: bold; color: #ffcc00; border-top: 1px solid #666; margin-top: 5px; padding-top: 5px; }
                .segment-dist { border-bottom: 1px solid #333; margin-bottom: 2px; }
                .home-marker { background-color: #d32f2f; border: 2px solid white; border-radius: 50%; color: white; font-weight: bold; text-align: center; line-height: 24px; width: 24px; height: 24px; box-shadow: 0 0 5px rgba(0,0,0,0.8); }

                #mode-panel { position: absolute; top: 20px; left: 15px; z-index: 1000; display: flex; flex-direction: column; gap: 10px; }
                .mode-btn { background: rgba(20,20,20,0.6); color: #ccc; padding: 12px 20px; border-radius: 6px; font-size: 13px; font-weight: bold; cursor: pointer; border: 2px solid transparent; transition: 0.3s; text-align: center; backdrop-filter: blur(4px); box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
                .mode-btn:hover { background: rgba(50,50,50,0.8); color: white; }
                .mode-btn.active { background: rgba(0, 122, 204, 0.85); color: white; border: 2px solid #00e5ff; box-shadow: 0 0 10px rgba(0,229,255,0.4); }
            </style>
            <link rel="stylesheet" href="https://unpkg.com/leaflet@1.7.1/dist/leaflet.css" />
            <script src="https://unpkg.com/leaflet@1.7.1/dist/leaflet.js"></script>
        </head>
        <body>
            <div id="mode-panel">
                <div class="mode-btn active" id="btn-mission" onclick="setMode('mission')">GÖREV (WP)</div>
                <div class="mode-btn" id="btn-fence" onclick="setMode('fence')">SINIR (FENCE)</div>
            </div>

            <div id="map"></div>
            <div id="dist-info"><div>Görev Boş</div></div>

            <script>
                var map = L.map('map', {attributionControl: false, zoomControl: false}).setView([40.995, 39.77], 15);
                L.control.zoom({position: 'topright'}).addTo(map);
                var layer = L.tileLayer('https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}', {maxZoom: 20}).addTo(map);

                function setType(t){
                    map.removeLayer(layer);
                    if(t==0) layer=L.tileLayer('https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}', {maxZoom: 20});
                    else if(t==1) layer=L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {maxZoom: 20});
                    layer.addTo(map);
                }

                var svgContent = '<svg class="plane-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="#00e5ff" stroke="white" stroke-width="1.5"><path d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>';
                var iconHtml = '<div class="plane-rotate-layer">' + svgContent + '</div>';
                var planeIcon = L.divIcon({ html: iconHtml, className: '', iconSize: [40, 40], iconAnchor: [20, 20] });
                var homeIcon = L.divIcon({ className: '', html: "<div class='home-marker'>H</div>", iconSize: [24, 24], iconAnchor: [12, 12] });
                var markers = []; var midpoints = [];
                var polyline = L.polyline([], {color: '#ffcc00', weight: 3, opacity: 0.9, dashArray: '10, 10'}).addTo(map);
                var droneMarker = null; var droneHomePoint = null; var homeMarker = null;
                var trailPolyline = L.polyline([], {color: '#00e5ff', weight: 2, opacity: 0.8}).addTo(map);
                var headingLine = L.polyline([], {color: 'red', weight: 3}).addTo(map);
                var targetLine = L.polyline([], {color: '#00ff00', weight: 2, dashArray: '5, 10'}).addTo(map);
                var pathPoints = [];

                var currentMode = 'mission';
                var fenceMarkers = [];
                var fenceMidpoints = [];
                var fencePolygon = L.polygon([], {color: '#ff0000', fillColor: 'transparent', fillOpacity: 0, weight: 3}).addTo(map);

                function safeRemove(layer) {
                    if (layer && map.hasLayer(layer)) { map.removeLayer(layer); }
                }

                function setMode(mode) {
                    currentMode = mode;
                    document.getElementById('btn-mission').className = mode === 'mission' ? 'mode-btn active' : 'mode-btn';
                    document.getElementById('btn-fence').className = mode === 'fence' ? 'mode-btn active' : 'mode-btn';
                    document.title = "MODE_CHANGE:" + currentMode;
                    updateDistances();
                }

                function clearFence() {
                    fenceMarkers.forEach(m => safeRemove(m));
                    fenceMarkers = [];
                    updateFencePolygon();
                }

                function clearFenceMidpoints() {
                    fenceMidpoints.forEach(m => safeRemove(m));
                    fenceMidpoints = [];
                }

                function updateFencePolygon() {
                    var coords = fenceMarkers.map(m => m.getLatLng());
                    fencePolygon.setLatLngs(coords);
                    clearFenceMidpoints();

                    if (fenceMarkers.length >= 2) {
                        fenceMarkers.forEach((m, index) => {
                            var nextIndex = (index + 1) % fenceMarkers.length;
                            if (fenceMarkers.length === 2 && index === 1) return;

                            var p1 = m.getLatLng();
                            var p2 = fenceMarkers[nextIndex].getLatLng();
                            if (p1.distanceTo(p2) > 10) {
                                var midLat = (p1.lat + p2.lat) / 2;
                                var midLon = (p1.lng + p2.lng) / 2;
                                var midIcon = L.divIcon({ className: 'mid-icon', html: "<div class='plus-marker'>+</div>", iconSize: [16, 16], iconAnchor: [8, 8] });
                                var midMarker = L.marker([midLat, midLon], {icon: midIcon, draggable: false}).addTo(map);
                                midMarker.on('click', function() { insertFenceWaypoint(index, midLat, midLon); });
                                fenceMidpoints.push(midMarker);
                            }
                        });
                    }

                    var pyCoords = coords.map(p => p.lat.toFixed(7) + "," + p.lng.toFixed(7)).join(";");
                    if(pyCoords === "") pyCoords = "CLEAR";
                    document.title = "FENCE_UPDATE:" + pyCoords;
                    updateDistances();
                }

                function addFenceWaypoint(lat, lon) {
                    var marker = L.marker([lat, lon], {draggable: true});
                    marker.on('drag', function() { updateFencePolygon(); });
                    marker.on('dragend', function() {
                        var idx = fenceMarkers.indexOf(marker);
                        document.title = "FENCE_MOVE:" + idx + "|" + marker.getLatLng().lat.toFixed(7) + "|" + marker.getLatLng().lng.toFixed(7);
                    });
                    marker.on('contextmenu', function(e) {
                        var idx = fenceMarkers.indexOf(marker);
                        L.popup().setLatLng(e.latlng).setContent('<button onclick="deleteFenceByIndex(' + idx + ')" style="background:#d32f2f; color:white; border:none; padding:4px 8px; border-radius:4px; cursor:pointer;">Sınır Noktasını Sil</button>').openOn(map);
                    });
                    marker.addTo(map);
                    fenceMarkers.push(marker);
                    updateFenceIcons();
                    updateFencePolygon();
                    document.title = "FENCE_ADD:" + lat.toFixed(7) + "|" + lon.toFixed(7);
                }

                function insertFenceWaypoint(index, lat, lon) {
                    var marker = L.marker([lat, lon], {draggable: true});
                    marker.on('drag', function() { updateFencePolygon(); });
                    marker.on('dragend', function() {
                        var idx = fenceMarkers.indexOf(marker);
                        document.title = "FENCE_MOVE:" + idx + "|" + marker.getLatLng().lat.toFixed(7) + "|" + marker.getLatLng().lng.toFixed(7);
                    });
                    marker.on('contextmenu', function(e) {
                        var idx = fenceMarkers.indexOf(marker);
                        L.popup().setLatLng(e.latlng).setContent('<button onclick="deleteFenceByIndex(' + idx + ')" style="background:#d32f2f; color:white; border:none; padding:4px 8px; border-radius:4px; cursor:pointer;">Sınır Noktasını Sil</button>').openOn(map);
                    });
                    marker.addTo(map);
                    fenceMarkers.splice(index + 1, 0, marker);
                    updateFenceIcons();
                    updateFencePolygon();
                    document.title = "FENCE_INSERT:" + (index + 1) + "|" + lat.toFixed(7) + "|" + lon.toFixed(7);
                }

                function updateFenceIcons() {
                    fenceMarkers.forEach((m, i) => {
                        m.setIcon(L.divIcon({ className: 'custom-div-icon', html: "<div class='wp-marker' style='background-color:#ff5252; border-color:white; color:white;'>" + (i+1) + "</div>", iconSize: [22, 22], iconAnchor: [11, 11] }));
                    });
                }

                function deleteFenceByIndex(index) {
                    if (index > -1 && index < fenceMarkers.length) {
                        map.closePopup();
                        safeRemove(fenceMarkers[index]);
                        fenceMarkers.splice(index, 1);
                        updateFenceIcons();
                        updateFencePolygon();
                        document.title = "FENCE_DEL:" + index;
                    }
                }

                function updateFenceMarkerData(index, lat, lon) {
                    if(fenceMarkers[index]) {
                        fenceMarkers[index].setLatLng([lat, lon]);
                        updateFencePolygon();
                    }
                }

                map.on('click', function(e) {
                    if(currentMode === 'mission') { addWaypoint(e.latlng.lat, e.latlng.lng, true); }
                    else if (currentMode === 'fence') { addFenceWaypoint(e.latlng.lat, e.latlng.lng); }
                });

                function createMarker(lat, lon, alt = 50, cmd = "WAYPOINT") {
                    var marker = L.marker([lat, lon], {draggable: true});
                    marker.alt = alt; marker.cmd = cmd;
                    marker.on('dragstart', function() { clearMidpoints(); });
                    marker.on('drag', function() { updateLinesOnly(); });
                    marker.on('dragend', function() { updateAll(); sendMoveEvent(marker); });
                    marker.on('contextmenu', function(e) {
                        var idx = markers.indexOf(marker);
                        var popupContent = '<button onclick="triggerDelete(' + idx + ')" style="cursor:pointer; background:#d32f2f; color:white; border:none; padding:6px 12px; border-radius:4px; font-weight:bold;">Noktayı Sil</button>';
                        L.popup().setLatLng(e.latlng).setContent(popupContent).openOn(map);
                    });
                    return marker;
                }

                function updateDistances() {
                    var divInfo = document.getElementById('dist-info');

                    if (currentMode === 'fence') {
                        if (fenceMarkers.length === 0) {
                            divInfo.innerHTML = "<div>Sınır Belirlenmedi</div>";
                            return;
                        }
                        var maxDist = 0;
                        var refPoint = droneHomePoint ? droneHomePoint : fenceMarkers[0].getLatLng();
                        var refName = droneHomePoint ? "HOME" : "İlk Nokta";

                        fenceMarkers.forEach(function(m) {
                            var d = m.getLatLng().distanceTo(refPoint);
                            if (d > maxDist) maxDist = d;
                        });

                        divInfo.innerHTML = "<div style='color: #00e5ff; font-weight: bold; font-size: 13px; border-bottom: 1px solid #444; padding-bottom: 5px; margin-bottom: 5px;'>SİNYAL GÜVENLİĞİ</div>" +
                                            "<div>Sınıra En Uzak Mesafe:</div>" +
                                            "<div style='color: #ffcc00; font-size: 16px; font-weight: bold; margin-top: 2px;'>" + maxDist.toFixed(1) + " m</div>" +
                                            "<div style='color:#ccc; font-size:9px;'>(" + refName + " konumuna göre)</div>";
                        return;
                    }

                    if (markers.length < 2) {
                        divInfo.innerHTML = "<div>En az 2 nokta gerekli</div>";
                        return;
                    }
                    var html = ""; var totalDist = 0;
                    var landHtml = "";

                    for (var i = 0; i < markers.length - 1; i++) {
                        var p1 = markers[i].getLatLng(); var p2 = markers[i + 1].getLatLng();
                        var dist = p1.distanceTo(p2); totalDist += dist;
                        html += "<div class='segment-dist'>WP " + (i+1) + " &#8594; " + (i+2) + " : <span style='color:white; float:right;'>" + dist.toFixed(1) + " m</span></div>";
                    }
                    var totalKm = (totalDist / 1000).toFixed(2);
                    html += "<div class='total-dist'>TOPLAM: <span style='float:right;'>" + totalKm + " km (" + Math.round(totalDist) + "m)</span></div>";

                    var maxDistFromHome = -1; var farthestWpIndex = -1;
                    var referencePoint = droneHomePoint ? droneHomePoint : markers[0].getLatLng();
                    var refNameM = droneHomePoint ? "HOME" : "WP1";

                    for (var i = 0; i < markers.length; i++) {
                        var distFromHome = markers[i].getLatLng().distanceTo(referencePoint);
                        if (distFromHome > maxDistFromHome) {
                            maxDistFromHome = distFromHome; farthestWpIndex = i;
                        }

                        // İniş açısı (glide slope) kontrolü
                        if (i > 0 && markers[i].cmd === "LAND") {
                            var prevMarker = markers[i-1];
                            var currentMarker = markers[i];
                            var groundDist = prevMarker.getLatLng().distanceTo(currentMarker.getLatLng());
                            var altDiff = prevMarker.alt - currentMarker.alt;

                            if (groundDist > 0) {
                                var angleRad = Math.atan(altDiff / groundDist);
                                var angleDeg = angleRad * (180 / Math.PI);
                                var color = (angleDeg > 15 || angleDeg < 2) ? "#ff5252" : "#00e676";

                                landHtml += "<div style='margin-top: 8px; border-top: 1px dashed #666; padding-top: 5px; font-size: 11px;'>" +
                                            "<span style='color: #ff9800; font-weight: bold;'>&#9992; İniş Açısı (WP" + i + "&rarr;WP" + (i+1) + "):</span><br>" +
                                            "<span style='color: " + color + "; font-size: 15px; font-weight: bold;'>" + angleDeg.toFixed(1) + "&deg;</span>" +
                                            "<span style='color: #aaa; font-size: 9px; float: right; margin-top:4px;'> (Mesafe: " + groundDist.toFixed(0) + "m)</span>" +
                                            "</div>";
                            }
                        }
                    }

                    if (farthestWpIndex !== -1) {
                        html += "<div style='color: #00e5ff; font-weight: bold; margin-top: 5px; font-size: 11px;'>" +
                                "En Uzak WP (" + (farthestWpIndex + 1) + "): " +
                                "<span style='float:right;'>" + maxDistFromHome.toFixed(1) + " m</span><br>" +
                                "<span style='color:#ccc; font-size:9px;'>(" + refNameM + " noktasına göre)</span>" + "</div>";
                    }

                    html += landHtml;
                    divInfo.innerHTML = html;
                }

                function updateDroneLoc(lat, lon, heading, centerMap, targetLat, targetLon) {
                    if (!droneHomePoint && lat !== 0 && lon !== 0) {
                        droneHomePoint = L.latLng(lat, lon);
                        homeMarker = L.marker([lat, lon], {icon: homeIcon, zIndexOffset: 900}).addTo(map);
                        updateDistances();
                    }
                    if (droneMarker === null) {
                        droneMarker = L.marker([lat, lon], {icon: planeIcon, zIndexOffset: 2000}).addTo(map);
                    } else { droneMarker.setLatLng([lat, lon]); }
                    var element = droneMarker.getElement();
                    if (element) {
                        var layer = element.querySelector('.plane-rotate-layer');
                        if (layer) { layer.style.transform = 'rotate(' + heading + 'deg)'; }
                    }

                    pathPoints.push([lat, lon]);
                    if (pathPoints.length > 150) pathPoints.shift();
                    trailPolyline.setLatLngs(pathPoints);

                    var dist = 0.0020; var rad = (heading * Math.PI) / 180;
                    var frontLat = lat + (dist * Math.cos(rad)); var frontLon = lon + (dist * Math.sin(rad));
                    headingLine.setLatLngs([[lat, lon], [frontLat, frontLon]]);

                    if (targetLat != 0 && targetLon != 0) { targetLine.setLatLngs([[lat, lon], [targetLat, targetLon]]); }
                    else { targetLine.setLatLngs([]); }
                    if (centerMap) { map.setView([lat, lon], 16); }
                }

                function setNewHome(lat, lon) {
                    droneHomePoint = L.latLng(lat, lon);
                    if (homeMarker) { homeMarker.setLatLng([lat, lon]); }
                    else { homeMarker = L.marker([lat, lon], {icon: homeIcon, zIndexOffset: 900}).addTo(map); }
                    updateDistances();
                }

                function removeDrone() { if (droneMarker) { safeRemove(droneMarker); droneMarker = null; } }

                function addWaypoint(lat, lon, notifyPython) {
                    var marker = createMarker(lat, lon);
                    marker.addTo(map); markers.push(marker); updateAll();
                    if (notifyPython) { document.title = "WP_ADD:" + lat.toFixed(7) + "|" + lon.toFixed(7); }
                }

                function insertWaypoint(index, lat, lon) {
                    var marker = createMarker(lat, lon);
                    marker.addTo(map); markers.splice(index + 1, 0, marker); updateAll();
                    document.title = "WP_INSERT:" + (index + 1) + "|" + lat.toFixed(7) + "|" + lon.toFixed(7);
                }

                function triggerDelete(index) {
                    if (index > -1) {
                        map.closePopup(); safeRemove(markers[index]); markers.splice(index, 1); updateAll();
                        document.title = "WP_DEL:" + index;
                    }
                }

                function deleteByIndex(index) {
                    if (index > -1 && index < markers.length) {
                        safeRemove(markers[index]); markers.splice(index, 1); updateAll();
                    }
                }

                function updateLinesOnly() {
                    var coords = markers.map(m => m.getLatLng());
                    polyline.setLatLngs(coords); updateDistances();
                }

                function clearMidpoints() {
                    midpoints.forEach(m => safeRemove(m));
                    midpoints = [];
                }

                function updateAll() {
                    updateLinesOnly(); clearMidpoints();
                    markers.forEach((m, index) => {
                        var id = index + 1;
                        m.setIcon(L.divIcon({ className: 'custom-div-icon', html: "<div class='wp-marker'>" + id + "</div>", iconSize: [22, 22], iconAnchor: [11, 11] }));
                        if (index < markers.length - 1) {
                            var p1 = m.getLatLng(); var p2 = markers[index + 1].getLatLng();
                            if (p1.distanceTo(p2) > 10) {
                                var midLat = (p1.lat + p2.lat) / 2; var midLon = (p1.lng + p2.lng) / 2;
                                var midIcon = L.divIcon({ className: 'mid-icon', html: "<div class='plus-marker'>+</div>", iconSize: [16, 16], iconAnchor: [8, 8] });
                                var midMarker = L.marker([midLat, midLon], {icon: midIcon, draggable: false}).addTo(map);
                                midMarker.on('click', function() { insertWaypoint(index, midLat, midLon); });
                                midpoints.push(midMarker);
                            }
                        }
                    });
                    updateDistances();
                }

                function sendMoveEvent(marker) {
                    var idx = markers.indexOf(marker);
                    if (idx > -1) {
                        var lat = marker.getLatLng().lat.toFixed(7); var lon = marker.getLatLng().lng.toFixed(7);
                        document.title = "WP_MOVE:" + idx + "|" + lat + "|" + lon;
                    }
                }

                function rebuildMapFromPython(dataString) {
                    markers.forEach(m => safeRemove(m)); markers = []; clearMidpoints();
                    if(!dataString || dataString === "") {
                        updateLinesOnly(); document.getElementById('dist-info').innerHTML = "<div>Görev Yok</div>"; return;
                    }
                    var points = dataString.split(";");
                    points.forEach(p => {
                        if(p.includes("|")) {
                            var parts = p.split("|");
                            var parsedAlt = parseFloat(parts[2]);
                            var finalAlt = isNaN(parsedAlt) ? 50 : parsedAlt;
                            var marker = createMarker(parseFloat(parts[0]), parseFloat(parts[1]), finalAlt, parts[3] || 'WAYPOINT');
                            marker.addTo(map); markers.push(marker);
                        }
                    });
                    updateAll();
                }

                function updateMarkerData(index, lat, lon, alt, cmd) {
                    if(markers[index]) {
                        markers[index].setLatLng([lat, lon]); markers[index].alt = alt; markers[index].cmd = cmd; updateAll();
                    }
                }
            </script>
        </body>
        </html>
        """
        self.map_view.setHtml(html_code)
        self.map_view.titleChanged.connect(self.handle_map_signal)

        # 2. Görev (Waypoint) Tablosu
        self.wp_table = QTableWidget(0, 5)
        self.wp_table.setHorizontalHeaderLabels(["KONTROL", "KOMUT", "ENLEM", "BOYLAM", "İRTİFA"])
        self.wp_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.wp_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.wp_table.setStyleSheet(
            f"""
            QTableWidget {{ background-color: #222; color: white; gridline-color: #444; }}
            QHeaderView::section {{ background-color: #333; color: {COLOR_ACCENT_BLUE}; font-weight: bold; }}
            QTableWidget::item:selected {{ background-color: {COLOR_ACCENT_BLUE}; color: white; }}
            """
        )
        self.wp_table.itemChanged.connect(self.handle_table_change)

        # 3. Görev ve Sınır Panelleri
        btn_style_base = "font-weight: bold; padding: 8px; border-radius: 4px; min-width: 120px;"

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(10, 10, 10, 10)
        btn_layout.setSpacing(10)

        self.btn_upload = QPushButton("UÇAĞA YÜKLE")
        self.btn_upload.setCursor(Qt.PointingHandCursor)
        self.btn_upload.setStyleSheet(f"background-color: {COLOR_ACCENT_GREEN}; color: black; {btn_style_base}")

        self.btn_clear_mission = QPushButton("PLANI SİL")
        self.btn_clear_mission.setCursor(Qt.PointingHandCursor)
        self.btn_clear_mission.setStyleSheet(f"background-color: #d32f2f; color: white; {btn_style_base}")

        self.btn_download = QPushButton("UÇAKTAN OKU")
        self.btn_download.setCursor(Qt.PointingHandCursor)
        self.btn_download.setStyleSheet(f"background-color: #ff9800; color: black; {btn_style_base}")

        btn_layout.addWidget(self.btn_upload)
        btn_layout.addWidget(self.btn_clear_mission)
        btn_layout.addWidget(self.btn_download)
        btn_layout.addStretch()

        self.bottom_stack = QStackedWidget()

        self.panel_mission = QWidget()
        layout_mission = QVBoxLayout(self.panel_mission)
        layout_mission.setContentsMargins(0, 0, 0, 0)
        layout_mission.addWidget(self.wp_table)
        layout_mission.addLayout(btn_layout)

        self.panel_fence = QWidget()
        layout_fence = QVBoxLayout(self.panel_fence)
        layout_fence.setContentsMargins(0, 0, 0, 0)

        self.fence_table = QTableWidget(0, 3)
        self.fence_table.setHorizontalHeaderLabels(["KONTROL", "ENLEM", "BOYLAM"])
        self.fence_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.fence_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.fence_table.setStyleSheet(self.wp_table.styleSheet())
        self.fence_table.itemChanged.connect(self.handle_fence_table_change)

        fence_btn_layout = QHBoxLayout()
        fence_btn_layout.setContentsMargins(10, 10, 10, 10)
        fence_btn_layout.setSpacing(10)

        self.btn_upload_fence = QPushButton("SINIRI YÜKLE")
        self.btn_upload_fence.setCursor(Qt.PointingHandCursor)
        self.btn_upload_fence.setStyleSheet(f"background-color: {COLOR_ACCENT_GREEN}; color: black; {btn_style_base}")

        self.btn_clear_fence = QPushButton("SINIRI SİL")
        self.btn_clear_fence.setCursor(Qt.PointingHandCursor)
        self.btn_clear_fence.setStyleSheet(f"background-color: #d32f2f; color: white; {btn_style_base}")

        self.btn_download_fence = QPushButton("SINIRI OKU")
        self.btn_download_fence.setCursor(Qt.PointingHandCursor)
        self.btn_download_fence.setStyleSheet(f"background-color: #ff9800; color: black; {btn_style_base}")

        fence_btn_layout.addWidget(self.btn_upload_fence)
        fence_btn_layout.addWidget(self.btn_clear_fence)
        fence_btn_layout.addWidget(self.btn_download_fence)
        fence_btn_layout.addStretch()

        layout_fence.addWidget(self.fence_table)
        layout_fence.addLayout(fence_btn_layout)

        self.btn_clear_fence.clicked.connect(self.action_clear_fence)

        self.bottom_stack.addWidget(self.panel_mission)
        self.bottom_stack.addWidget(self.panel_fence)

        # Harita Konteyneri ve Katman Seçimi
        map_container = QWidget()
        map_layout = QVBoxLayout(map_container)
        map_layout.setContentsMargins(0, 0, 0, 0)

        map_header = QHBoxLayout()
        self.combo_mission_map = QComboBox()
        self.combo_mission_map.addItems(["Hibrit (Google)", "Uydu (Esri)"])
        self.combo_mission_map.setStyleSheet(
            "background-color:#333; color:white; border:1px solid #555;"
            "font-weight:bold; margin-top:5px; margin-right:5px;"
        )
        self.combo_mission_map.currentIndexChanged.connect(
            lambda idx: self.map_view.page().runJavaScript(f"setType({idx});")
        )

        map_header.addStretch()
        map_header.addWidget(QLabel("Harita:", styleSheet="font-weight:bold; color:#ccc; margin-top:5px;"))
        map_header.addWidget(self.combo_mission_map)

        map_layout.addLayout(map_header)
        map_layout.addWidget(self.map_view)

        self.layout.addWidget(map_container, 65)
        self.layout.addWidget(self.bottom_stack, 35)
        self.setLayout(self.layout)

        self.is_updating_from_js = False
        self.map_centered = False

    def update_drone_position(self, lat, lon, heading, target_lat=0, target_lon=0):
        should_center = "false"
        if not self.map_centered and lat != 0 and lon != 0:
            should_center = "true"
            self.map_centered = True
        self.map_view.page().runJavaScript(
            f"updateDroneLoc({lat}, {lon}, {heading}, {should_center}, {target_lat}, {target_lon});"
        )

    def set_new_home_position(self, lat, lon):
        self.map_view.page().runJavaScript(f"setNewHome({lat}, {lon});")

    def remove_drone_icon(self):
        self.map_view.page().runJavaScript("removeDrone();")

    def handle_map_signal(self, title):
        if title.startswith("WP_ADD:"):
            lat, lon = title.replace("WP_ADD:", "").split("|")
            self.add_table_row(self.wp_table.rowCount(), lat, lon)
        elif title.startswith("WP_INSERT:"):
            idx, lat, lon = title.replace("WP_INSERT:", "").split("|")
            self.add_table_row(int(idx), lat, lon)
        elif title.startswith("WP_MOVE:"):
            idx, lat, lon = title.replace("WP_MOVE:", "").split("|")
            idx = int(idx)
            self.is_updating_from_js = True
            self.wp_table.item(idx, 2).setText(lat)
            self.wp_table.item(idx, 3).setText(lon)
            self.is_updating_from_js = False
        elif title.startswith("WP_DEL:"):
            idx = int(title.replace("WP_DEL:", ""))
            self.remove_table_row(idx)
        elif title.startswith("MODE_CHANGE:"):
            mode = title.replace("MODE_CHANGE:", "")
            self.bottom_stack.setCurrentIndex(0 if mode == "mission" else 1)
        elif title.startswith("FENCE_UPDATE:"):
            data = title.replace("FENCE_UPDATE:", "")
            self.current_fence_data = data
            self.fence_changed_signal.emit(data)
        elif title.startswith("FENCE_ADD:"):
            lat, lon = title.replace("FENCE_ADD:", "").split("|")
            self.add_fence_table_row(self.fence_table.rowCount(), lat, lon)
        elif title.startswith("FENCE_INSERT:"):
            idx, lat, lon = title.replace("FENCE_INSERT:", "").split("|")
            self.insert_fence_table_row(int(idx), lat, lon)
        elif title.startswith("FENCE_MOVE:"):
            idx, lat, lon = title.replace("FENCE_MOVE:", "").split("|")
            idx = int(idx)
            self.is_updating_from_js = True
            self.fence_table.item(idx, 1).setText(lat)
            self.fence_table.item(idx, 2).setText(lon)
            self.is_updating_from_js = False
        elif title.startswith("FENCE_DEL:"):
            idx = int(title.replace("FENCE_DEL:", ""))
            self.remove_fence_table_row(idx)

    def add_table_row(self, row_idx, lat, lon):
        self.is_updating_from_js = True
        self.wp_table.blockSignals(True)
        self.wp_table.insertRow(row_idx)
        self.create_control_buttons(row_idx)

        combo = NoScrollComboBox()
        combo.addItems(
            ["WAYPOINT", "TAKEOFF", "LAND", "RTL", "LOITER", "DO_LAND_START", "DO_CHANGE_SPEED"]
        )
        combo.setStyleSheet("background-color: #333; color: white; border: none;")
        combo.currentTextChanged.connect(lambda _: self.refresh_map_from_table())

        self.wp_table.setCellWidget(row_idx, 1, combo)
        self.wp_table.setItem(row_idx, 2, QTableWidgetItem(str(lat)))
        self.wp_table.setItem(row_idx, 3, QTableWidgetItem(str(lon)))
        self.wp_table.setItem(row_idx, 4, QTableWidgetItem("50"))
        self.wp_table.blockSignals(False)
        self.is_updating_from_js = False

    def remove_table_row(self, row_index):
        self.is_updating_from_js = True
        self.wp_table.blockSignals(True)
        self.wp_table.removeRow(row_index)
        for i in range(self.wp_table.rowCount()):
            self.create_control_buttons(i)
        self.wp_table.blockSignals(False)
        self.is_updating_from_js = False

    def create_control_buttons(self, row):
        cell_widget = QWidget()
        layout = QHBoxLayout(cell_widget)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        btn_up = QPushButton("▲")
        btn_up.setFixedSize(20, 20)
        btn_up.setStyleSheet("background-color: #444; color: white; border: none; border-radius: 2px;")
        btn_up.clicked.connect(lambda: self.move_row_up(cell_widget))

        btn_down = QPushButton("▼")
        btn_down.setFixedSize(20, 20)
        btn_down.setStyleSheet("background-color: #444; color: white; border: none; border-radius: 2px;")
        btn_down.clicked.connect(lambda: self.move_row_down(cell_widget))

        btn_del = QPushButton("X")
        btn_del.setFixedSize(20, 20)
        btn_del.setStyleSheet(
            "background-color: #d32f2f; color: white; border: none; border-radius: 2px; font-weight: bold;"
        )
        btn_del.clicked.connect(lambda: self.delete_row_btn(cell_widget))

        layout.addWidget(btn_up)
        layout.addWidget(btn_down)
        layout.addWidget(btn_del)
        layout.setAlignment(Qt.AlignCenter)
        self.wp_table.setCellWidget(row, 0, cell_widget)

    def delete_row_btn(self, widget):
        row = self.wp_table.indexAt(widget.pos()).row()
        if row > -1:
            self.map_view.page().runJavaScript(f"deleteByIndex({row});")
            self.remove_table_row(row)

    def move_row_up(self, widget):
        row = self.wp_table.indexAt(widget.pos()).row()
        if row > 0:
            self.swap_rows(row, row - 1)
            self.refresh_map_from_table()

    def move_row_down(self, widget):
        row = self.wp_table.indexAt(widget.pos()).row()
        if row < self.wp_table.rowCount() - 1:
            self.swap_rows(row, row + 1)
            self.refresh_map_from_table()

    def swap_rows(self, row1, row2):
        self.wp_table.blockSignals(True)
        w1 = self.wp_table.cellWidget(row1, 1)
        w2 = self.wp_table.cellWidget(row2, 1)
        if w1 and w2:
            idx1, idx2 = w1.currentIndex(), w2.currentIndex()
            w1.setCurrentIndex(idx2)
            w2.setCurrentIndex(idx1)
        for col in (2, 3, 4):
            item1 = self.wp_table.takeItem(row1, col)
            item2 = self.wp_table.takeItem(row2, col)
            self.wp_table.setItem(row2, col, item1)
            self.wp_table.setItem(row1, col, item2)
        self.wp_table.blockSignals(False)

    def refresh_map_from_table(self):
        coords_list = []
        try:
            for i in range(self.wp_table.rowCount()):
                item_lat = self.wp_table.item(i, 2)
                item_lon = self.wp_table.item(i, 3)
                item_alt = self.wp_table.item(i, 4)
                cmd_widget = self.wp_table.cellWidget(i, 1)
                if item_lat and item_lon and item_alt and cmd_widget:
                    coords_list.append(
                        f"{item_lat.text()}|{item_lon.text()}|{item_alt.text()}|{cmd_widget.currentText()}"
                    )
            data_string = ";".join(coords_list)
            self.map_view.page().runJavaScript(f"rebuildMapFromPython('{data_string}');")
        except Exception as e:
            print(f"Map refresh error: {e}")

    def handle_table_change(self, item):
        if self.is_updating_from_js:
            return
        row, col = item.row(), item.column()
        if col in (2, 3, 4):
            try:
                lat_val = float(self.wp_table.item(row, 2).text())
                lon_val = float(self.wp_table.item(row, 3).text())
                alt_val = float(self.wp_table.item(row, 4).text())
                cmd_widget = self.wp_table.cellWidget(row, 1)
                cmd = cmd_widget.currentText() if cmd_widget else "WAYPOINT"
                self.map_view.page().runJavaScript(
                    f"updateMarkerData({row}, {lat_val}, {lon_val}, {alt_val}, '{cmd}');"
                )
            except (ValueError, Exception):
                pass

    # --- Sınır (Geofence) Tablosu ---
    def add_fence_table_row(self, row_idx, lat, lon):
        self.is_updating_from_js = True
        self.fence_table.blockSignals(True)
        self.fence_table.insertRow(row_idx)

        cell_widget = QWidget()
        layout = QHBoxLayout(cell_widget)
        layout.setContentsMargins(2, 2, 2, 2)
        btn_del = QPushButton("X")
        btn_del.setFixedSize(20, 20)
        btn_del.setStyleSheet(
            "background-color: #d32f2f; color: white; border: none; border-radius: 2px; font-weight: bold;"
        )
        btn_del.clicked.connect(lambda: self.delete_fence_row_btn(cell_widget))
        layout.addWidget(btn_del)
        layout.setAlignment(Qt.AlignCenter)

        self.fence_table.setCellWidget(row_idx, 0, cell_widget)
        self.fence_table.setItem(row_idx, 1, QTableWidgetItem(str(lat)))
        self.fence_table.setItem(row_idx, 2, QTableWidgetItem(str(lon)))

        self.fence_table.blockSignals(False)
        self.is_updating_from_js = False

    def insert_fence_table_row(self, row_idx, lat, lon):
        self.add_fence_table_row(row_idx, lat, lon)

    def remove_fence_table_row(self, row_index):
        self.is_updating_from_js = True
        self.fence_table.blockSignals(True)
        self.fence_table.removeRow(row_index)
        self.fence_table.blockSignals(False)
        self.is_updating_from_js = False

    def delete_fence_row_btn(self, widget):
        row = self.fence_table.indexAt(widget.pos()).row()
        if row > -1:
            self.map_view.page().runJavaScript(f"deleteFenceByIndex({row});")
            self.remove_fence_table_row(row)

    def handle_fence_table_change(self, item):
        if self.is_updating_from_js:
            return
        row, col = item.row(), item.column()
        if col in (1, 2):
            try:
                lat_val = float(self.fence_table.item(row, 1).text())
                lon_val = float(self.fence_table.item(row, 2).text())
                self.map_view.page().runJavaScript(
                    f"updateFenceMarkerData({row}, {lat_val}, {lon_val});"
                )
            except Exception:
                pass

    def action_clear_fence(self):
        self.map_view.page().runJavaScript("clearFence();")
        self.fence_table.setRowCount(0)

    def closeEvent(self, event):
        self.map_view.setParent(None)
        super().closeEvent(event)
