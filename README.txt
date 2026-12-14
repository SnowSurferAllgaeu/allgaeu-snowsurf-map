SnowSurfMap Allgäu – Overlay-Update v4

Änderungen:
- Gipfel werden erst ab Zoom 13 eingeblendet und bis Zoom 15 weich vollständig sichtbar.
- Gipfel-Layer enthält nur benannte natural=peak-Objekte; namenlose Objekte und generische "Gipfel"-Einträge sind entfernt.
- Schneeschuhtouren sind heller blau (#69bfff), Skitouren bleiben dunkler blau.
- 2D/3D-Ansichtswechsel überträgt den aktuellen Ebenenstatus zusätzlich in der URL und speichert ihn in localStorage.
- Neue Gipfeldaten-Datei: gipfel.geojson.

Einbau:
- index.html und index_3d.html ersetzen.
- gipfel.geojson zusätzlich in den Repository-Hauptordner legen.
- Die übrigen GeoJSON-Dateien können unverändert bleiben.
- schutzgebiete_bereinigt.geojson und tiles_extended unbedingt behalten.
