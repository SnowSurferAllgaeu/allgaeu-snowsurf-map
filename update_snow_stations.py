
import json
import re
import sys
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path


# Standardmäßig liegt die JSON-Datei im selben Ordner wie dieses Skript.
# Für GitHub Actions kann über SNOW_OUTPUT ein anderer Pfad gesetzt werden.
import os

OUTPUT = Path(os.environ.get(
    "SNOW_OUTPUT",
    str(Path(__file__).resolve().parent / "schneestationen.json")
))

STATIONS = [
    {
        "name": "Hörmoos 2",
        "elevation_m": 1280,
        "lat": 47.491659,
        "lon": 10.005775,
        "url": "https://www.hnd.bayern.de/schnee/iller_lech/hoermoos-2-40113000",
    },
    {
        "name": "Nebelhorn",
        "elevation_m": 2070,
        "lat": 47.419869,
        "lon": 10.347097,
        "url": "https://www.hnd.bayern.de/schnee/iller_lech/nebelhorn-2070m-40512000",
    },
    {
        "name": "Fellhorn",
        "elevation_m": 1610,
        "lat": 47.340891,
        "lon": 10.224328,
        "url": "https://www.hnd.bayern.de/schnee/iller_lech/fellhorn-40522000",
    },
    {
        "name": "Schwarzenberg",
        "elevation_m": 1355,
        "lat": 47.428309,
        "lon": 10.410789,
        "url": "https://www.hnd.bayern.de/schnee/iller_lech/schwarzenberg-40811000",
    },
]


class TableParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.rows = []
        self.current_row = None
        self.current_cell = None
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_row = []

        elif tag in ("td", "th"):
            self.current_cell = []

    def handle_data(self, data):
        self.text_parts.append(data)

        if self.current_cell is not None:
            self.current_cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if self.current_row is not None:
                cell = "".join(self.current_cell or [])
                self.current_row.append(" ".join(cell.split()))

            self.current_cell = None

        elif tag == "tr":
            if self.current_row:
                self.rows.append(self.current_row)

            self.current_row = None

    def get_text(self):
        return " ".join(" ".join(self.text_parts).split())


def fetch_html(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 AllgaeuSnowMap/1.0"
        }
    )

    with urllib.request.urlopen(request, timeout=45) as response:
        return response.read().decode("utf-8", errors="replace")


def parse_snow_value(value):
    value = value.strip().replace(",", ".")

    if not value:
        return None, None

    if value.startswith("<"):
        return None, value + " cm"

    try:
        number = float(value)
        return number, value + " cm"
    except ValueError:
        return None, None


def fetch_station(station):

    history_url = station["url"].rstrip("/") + "/tabelle"

    print("  Lade historische Tabelle ...")

    html = fetch_html(history_url)

    parser = TableParser()
    parser.feed(html)

    history = []

    for row in parser.rows:

        if len(row) < 2:
            continue

        date_match = re.fullmatch(
            r"(\d{2}\.\d{2}\.\d{4})\s+(\d{2}:\d{2})",
            row[0].strip()
        )

        if not date_match:
            continue

        date_text = date_match.group(1)
        time_text = date_match.group(2)

        try:
            measurement_datetime = datetime.strptime(
                date_text + " " + time_text,
                "%d.%m.%Y %H:%M"
            )
        except ValueError:
            continue

        snow_value, snow_display = parse_snow_value(row[1])

        history.append({
            "time": measurement_datetime.isoformat(timespec="minutes"),
            "time_display": date_text + " " + time_text,
            "snow_depth_cm": snow_value,
            "snow_depth_display": snow_display
        })

    if len(history) < 10:
        raise ValueError(
            "Zu wenige historische Messwerte gefunden: "
            + str(len(history))
        )

    # Neueste Messung zuerst
    history.sort(
        key=lambda item: item["time"],
        reverse=True
    )

    # Aktualisierungszeitpunkt aus der offiziellen Seite lesen
    full_text = parser.get_text()

    update_match = re.search(
        r"Letzte Datenaktualisierung:\s*"
        r"((?:Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag)"
        r"\s+\d{1,2}\.\s+[A-Za-zÄÖÜäöüß]+\s+\d{4},\s+\d{2}:\d{2})"
        r"\s*Uhr",
        full_text,
        re.IGNORECASE
    )

    if not update_match:
        raise ValueError(
            "Aktualisierungszeitpunkt nicht gefunden"
        )

    latest = next(
        (
            item for item in history
            if item["snow_depth_cm"] is not None
            or item["snow_depth_display"] is not None
        ),
        None
    )

    if latest is None:
        raise ValueError("Kein gültiger Schneehöhenwert gefunden")

    # Chronologische Reihenfolge für die spätere Diagrammanzeige
    history.reverse()

    return {
        "name": station["name"],
        "elevation_m": station["elevation_m"],
        "lat": station["lat"],
        "lon": station["lon"],

        "snow_depth_display": latest["snow_depth_display"],
        "snow_depth_cm": latest["snow_depth_cm"],
        "measurement_time": latest["time_display"],

        "last_updated": update_match.group(1) + " Uhr",

        "history_count": len(history),
        "history": history,

        "source": "Bayerischer Hochwassernachrichtendienst",
        "source_url": station["url"],
        "history_url": history_url
    }


def main():

    print("=" * 60)
    print("ALLGAEU SCHNEESTATIONEN - HISTORISCHER DATENABRUF")
    print("=" * 60)

    results = []
    errors = []

    for station in STATIONS:

        print()
        print("Station:", station["name"])

        try:
            result = fetch_station(station)
            results.append(result)

            print("  Aktuelle Schneehöhe:",
                  result["snow_depth_display"])

            print("  Messzeitpunkt:",
                  result["measurement_time"])

            print("  Zuletzt aktualisiert:",
                  result["last_updated"])

            print("  Historische Messpunkte:",
                  result["history_count"])

            print("  Ältester Messpunkt:",
                  result["history"][0]["time_display"])

            print("  Neuester Messpunkt:",
                  result["history"][-1]["time_display"])

        except Exception as error:

            errors.append(
                station["name"] + ": " + str(error)
            )

            print("  FEHLER:", error)

    print()
    print("=" * 60)

    if errors:

        print("ABBRUCH: Nicht alle Stationen waren erfolgreich.")

        for error in errors:
            print(" -", error)

        print()
        print("Die bisherige JSON-Datei bleibt unverändert.")

        sys.exit(1)

    data = {
        "generated_at": datetime.now().astimezone().isoformat(
            timespec="seconds"
        ),
        "station_count": len(results),
        "history_interval_minutes": 10,
        "stations": results
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    temporary_file = OUTPUT.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    temporary_file.replace(OUTPUT)

    print("ERFOLGREICH!")
    print("Stationen:", len(results))
    print("Ausgabedatei:", OUTPUT)
    print("=" * 60)


if __name__ == "__main__":
    main()
