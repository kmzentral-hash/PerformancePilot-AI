# PerformancePilot AI v0.2.0 · Windows-Vorschau

- Beim Öffnen werden einmalig echte Systemwerte gemessen. Keine fiktiven Demo-Werte im Dashboard.
- Bis zu acht sichtbare Prozesse werden nach tatsächlichem RAM-Arbeitssatz angezeigt. Unverfügbare Messquellen werden als solche angezeigt.
- Weiterhin keine Änderungen an System, Prozessen, Treibern oder Einstellungen.
- Die Demo-Messquelle aus v0.1.0 wurde entfernt. Die aktuelle Oberfläche vergleicht ausschließlich Live-Stichproben.

# PerformancePilot AI v0.1.1

- Schnell wiederholte Live-Abfragen zählen nicht doppelt als zwei Messungen.
- Wenn die NVIDIA-Abfrage fehlt oder nicht funktioniert, wird sie als nicht verfügbar angezeigt. Das ist keine Aussage darüber, welche GPU eingebaut ist.

# PerformancePilot AI v0.1.0 · Windows-Vorschau

PerformancePilot AI zeigt lokale Windows-Messwerte im Browser und gibt anhand nachvollziehbarer Regeln Hinweise. Die App verändert keine Systemeinstellungen.

- Start über `start.bat`; Python 3.12 oder neuer muss bereits installiert sein.
- Live-Messungen für CPU, RAM und Kapazität des Projektlaufwerks.
- Optionale NVIDIA-Daten für Auslastung, VRAM und Temperatur, soweit das System sie liefert. CUDA-Treiber-Kompatibilität und erkanntes `nvcc` werden getrennt angezeigt.
- Fiktive Demo für Vorführungen ohne echte Systemwerte. Zwei Stichproben derselben Quelle lassen sich vergleichen.
- Keine automatische Optimierung, keine nicht-NVIDIA-GPU-Messungen, keine Prozess-Rangliste, keine KI-Modelle und keine automatischen Installationen oder Updates.

**ZIP prüfen:** `Get-FileHash -LiteralPath .\PerformancePilot-AI-v0.1.1-windows.zip -Algorithm SHA256` in PowerShell ausführen und den SHA-256-Wert mit der veröffentlichten Prüfsumme vergleichen. Die Prüfsumme erkennt eine Abweichung zur veröffentlichten Datei; sie ersetzt keine Signatur. Danach vollständig in einen lokalen Ordner entpacken und `start.bat` öffnen.

Weitere Einzelheiten: [README](README.md) und [MIT-Lizenz](LICENSE).
