# PerformancePilot AI

**Lokale Windows-Diagnose von MausOrbit.** Sieh auf einen Blick, wie stark dein Rechner ausgelastet ist und welchen nächsten Schritt du selbst ausprobieren kannst. Das Tool verändert weder Windows-Einstellungen noch Programme.

## In einer Minute starten

1. ZIP vollständig in einen **lokalen** Ordner entpacken. Eine vorhandene Installation von **Python 3.12 oder neuer** muss über `python.exe` oder `py.exe` erreichbar sein. Die Vorschau braucht nur die Python-Standardbibliothek.
2. **`start.bat`** doppelklicken. Nach erfolgreicher lokaler Startprüfung öffnet sich der Browser. Falls nicht, die im Fenster angezeigte Adresse öffnen. Standard ist `http://127.0.0.1:18430/`; bei einem belegten Port nimmt die App einen freien lokalen Ausweichport.
3. **Live messen**, um aktuelle Werte zu sehen. Für eine Vorführung ohne echte Systemdaten stattdessen **Demo** wählen: Die Beispielwerte sind ausdrücklich fiktiv. Zwei unterschiedliche Stichproben derselben Quelle lassen sich im selben Tab vergleichen. Bei sehr schnellen Wiederholungen kann der Dienst dieselbe Stichprobe erneut liefern; warte dann kurz und miss noch einmal.
4. Zum Beenden im Starter-Fenster **Strg+C** drücken. Das Schließen des Browser-Tabs stoppt den lokalen Dienst nicht.

| Befehl | Wirkung |
| --- | --- |
| `start.bat --check-only` | Prüft Python und die mitgelieferten Oberflächendateien; startet keinen Dienst und schreibt kein Startprotokoll. |
| `start.bat --no-browser` | Startet den lokalen Dienst, ohne den Browser zu öffnen. |
| `start.bat --help` | Zeigt die Startoptionen, ohne Python zu starten. |

Die Vorschau richtet sich an Windows 11. Sie benötigt keine Administratorrechte, kein Konto, kein Docker und kein KI-Modell. Der Starter installiert und aktualisiert nichts; fehlende Voraussetzungen werden gemeldet.

## Was die Vorschau misst

- **Prozessor:** kurze Stichprobe der gesamten CPU-Auslastung; zusätzlich die Zahl logischer Prozessoren. Eine Stichprobe ist kein Benchmark.
- **Arbeitsspeicher:** Gesamtkapazität und verfügbarer Speicher.
- **Projektlaufwerk:** freie und gesamte Kapazität des Laufwerks, auf dem die App liegt. Das misst keine Datenträgeraktivität.
- **NVIDIA:** soweit ein vorhandenes `nvidia-smi` die Werte liefert, GPU-Auslastung, VRAM, Temperatur und Treiberversion pro erfasstem Gerät. Fehlende Werte bleiben als nicht verfügbar gekennzeichnet.
- **CUDA:** Treiber-Kompatibilität aus `nvidia-smi` und getrennt davon, ob `nvcc` im lokalen Suchpfad erkannt wurde. Das Tool prüft weder eine vollständige Toolkit-Installation noch die CUDA-Nutzung durch eine konkrete App.
- **Prozesse:** bis zu acht von Windows gemeldete Prozesse nach ihrem RAM-Arbeitssatz, also den momentan im physischen Speicher liegenden Seiten. Gemeinsam genutzte Seiten können mehrfach enthalten sein. Namen und Werte erscheinen nur im lokalen Dashboard; es werden keine Pfade, Prozess-IDs oder Benutzerkonten in die Messung übernommen, angezeigt oder protokolliert.
- **Hinweise:** feste, nachvollziehbare Regeln für beobachtete Engpässe. Die Vorschau nutzt dafür kein Sprachmodell, keine Cloud und keine kostenpflichtige API.

## Was die Aktionen tatsächlich tun

| Aktion | Tatsächliches Verhalten |
| --- | --- |
| Laufzeitstatus prüfen | Fragt den lokalen Dienst und seine Version ab; startet keine Messung. |
| Live messen | Liest bei jedem Aufruf aktuelle, verfügbare Systemwerte. Beim Öffnen erfolgt ein erster Aufruf; es gibt keinen Dauerscan. |
| Messungen vergleichen | Vergleicht CPU, verfügbaren RAM und freien Platz der letzten zwei Live-Stichproben im aktuellen Browser-Tab. Die Werte werden nicht dauerhaft gespeichert. |
| Messhinweise lesen | Wendet feste Schwellenwerte auf die aktuelle Stichprobe an und schlägt ausschließlich manuelle nächste Schritte vor. |

Eine Demo- oder Ersatzdatenquelle ist nicht enthalten. Wenn eine Messquelle nicht verfügbar ist, wird sie als nicht verfügbar angezeigt; sie wird nicht durch Beispielwerte ersetzt.

Die Vorschau liefert keine GPU-Telemetrie für AMD oder Intel, keine Rangliste nach Prozess-CPU-Last und kein automatisches Tuning. Sie beendet keine Prozesse und ändert weder Treiber noch Takt-, Spannungs- oder Sicherheitseinstellungen. Ein Unterschied zwischen zwei Stichproben allein belegt keine Leistungssteigerung.

## Lokal und nachvollziehbar

Der Dienst lauscht nur auf `127.0.0.1`. Eine Live-Messung startet beim Öffnen, weitere Messungen nur auf Knopfdruck, nicht als Dauerscan. Es gibt keine fiktiven Werte als Ersatz für nicht verfügbare Messquellen. Im lokalen App-Profil unter `%LOCALAPPDATA%\STUDIO-M360\PerformancePilot-AI\` liegen das Startprotokoll und das Kurzprofil der zuletzt erfolgreich gestarteten Version. Das Startprofil ist keine aktuelle Dashboard-Messung. Es werden keine Messwerte an einen externen Dienst übertragen.

Für Entwicklung und Abnahme: `python -B -m unittest discover -s tests -v` im Projektordner. Die Tests liegen im Quellcode, nicht im gebrauchsfertigen ZIP.

[Versionshinweise](RELEASE-NOTES.md) · [Roadmap](ROADMAP.md) · [MIT-Lizenz](LICENSE) · [MausOrbit](https://mausorbitde.netlify.app/)
