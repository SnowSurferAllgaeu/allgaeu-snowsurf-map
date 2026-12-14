SnowSurfMap Allgäu – Overlay-Update
=====================================

Enthalten:
- index.html                 (2D-Karte)
- index_3d.html              (3D-Karte)
- wald.geojson
- gewaesser.geojson
- wanderwege.geojson
- strassen_wege.geojson
- gipfel_hoehenpunkte.geojson
- parkplaetze.geojson
- skitouren.geojson
- schneeschuhwege.geojson
- skipisten.geojson
- lifte.geojson
- tour_icons.geojson          (Tour-Symbole in ca. 1-km-Abständen)

Einbau:
1. Alle Dateien in den Hauptordner des GitHub-Pages-Repositories kopieren.
2. index.html und index_3d.html ersetzen.
3. Bestehende Dateien/Ordner schutzgebiete_bereinigt.geojson und tiles_extended/ NICHT löschen.
4. Commit und Push mit GitHub Desktop.

Standardansicht:
- Satellitenbild aktiv.
- Gipfel & Höhenpunkte aktiv.
- Alle anderen Overlays standardmäßig aus.
- OpenTopoMap bleibt als alternative Basiskarte auswählbar.
- Neue Einstellungsversion v2 verhindert, dass alte Browser-Einstellungen die neuen Startwerte überschreiben.
- Einstellungen werden zwischen 2D und 3D geteilt.

OSM-Daten:
© OpenStreetMap-Mitwirkende, ODbL 1.0.
Die Geometrien und Tags stammen aus dem bereitgestellten Overpass-Export.
Die Vollständigkeit und Genauigkeit der Objekte hängt von der OSM-Erfassung ab.

Hinweise:
- Höhenlinien und Exposition sind in diesem Paket noch nicht enthalten: Der ZIP-Upload enthält dafür keine DEM-/Rasterdaten. Dafür muss im nächsten Schritt das bereits lokal vorhandene Mapterhorn-DEM bzw. dessen Verarbeitung wiedergefunden werden.
- Ski- und Schneeschuhtouren sind nur dort sichtbar, wo sie in OSM entsprechend erfasst/getaggt sind. Die Tour-Symbole liegen ungefähr alle 1 km entlang der erfassten Linien.
- Skipisten werden nach OSM-Schwierigkeitsgrad eingefärbt (leicht grün, mittel blau, schwer rot, Experte schwarz; Freeride violett).
- Waldflächen zeigen nur polygonale Waldobjekte (keine Waldgrenzen-Linien).
- Lifte: Stützen und Güterseilbahnen werden nicht als normale Liftlinie dargestellt.
