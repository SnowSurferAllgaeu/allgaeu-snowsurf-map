SnowSurfMap Allgäu – Overlay-Update v3

Änderungen:
- Parkplätze: kleine blaue P-Symbole (2D und 3D) statt neutraler Punkte.
- Skitouren: nur blaue gestrichelte Linien, keine Tour-Symbole.
- Schneeschuhtouren: nur blaue gepunktete Linien, keine Tour-Symbole.
- Lifte: nur schwarze, durchgezogene Linien; Stations-/Pylonenpunkte werden nicht dargestellt.

Einbau:
1. index.html und index_3d.html im GitHub-Repository ersetzen.
2. Die zehn GeoJSON-Dateien in den Repository-Hauptordner kopieren/ersetzen.
3. Bestehende Dateien schutzgebiete_bereinigt.geojson und tiles_extended NICHT löschen.
4. Commit und Push in GitHub Desktop.

Hinweis: tour_icons.geojson wird nicht mehr benötigt und kann im Repository verbleiben oder gelöscht werden; die Karten laden es nicht mehr.
