# PerformancePilot AI: Roadmap zur Portfolio-Demo

**Produktziel:** Verstehen, was einen Windows-Rechner gerade belastet. Live-Messwerte und fiktive Beispiele bleiben klar getrennt. Es gibt keine automatische Systemoptimierung und kein Versprechen einer Leistungssteigerung.

| Etappe | Umfang der v0.1.0-Vorschau | Später oder gesondert abzunehmen |
| --- | --- | --- |
| PP-01 · Startbasis | Lokale Browser-App, `start.bat` mit Prüf- und Headless-Modus, freier Loopback-Port, lokaler Healthcheck und kurz gehaltene Startdiagnose. | Reproduzierbarer Start auf einem frischen Windows-System mit vorinstalliertem Python; fehlende Voraussetzungen kontrolliert melden. |
| PP-02 · Messung | Lesende CPU-Stichprobe, RAM, Kapazität des Projektlaufwerks, optionale NVIDIA-Telemetrie und getrennte CUDA-Hinweise. | Keine Prozessübersicht, keine Datenträgeraktivität und keine Messwerte für AMD/Intel in dieser Vorschau. Für jede erweiterte Messquelle Abweichungen und fehlende Werte separat prüfen. |
| PP-03 · Befunde | Feste Regeln und manuelle Empfehlungen, z. B. für knappen Arbeitsspeicher oder hohen VRAM-Verbrauch. | Eine optionale lokale Modellerklärung ist Zukunftsumfang. Keine automatische Anwendung vorgeschlagener Maßnahmen. |
| PP-04 · Portfolio-Ablauf | Live-Werte oder fiktive Offline-Demo ansehen, Hinweise lesen und zwei Stichproben derselben Quelle vergleichen. | Keine Zeitreihe und kein Berichtsexport in diesem Umfang. |
| PP-05 · Freigabe und Übergabe | MIT-Lizenz, README, Release-Notizen und eine festgelegte Dateiliste für das Windows-ZIP. | Windows-Laufprobe aus dem frisch entpackten ZIP, Live-/Demo-Pfad, fehlende NVIDIA-Daten, Loopback-Schutz und SHA-256 vor der Veröffentlichung prüfen. Nur bestätigte Ergebnisse als bestanden dokumentieren. |

CPU und RAM verwenden dokumentierte Windows-Schnittstellen: [GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes) und [GlobalMemoryStatusEx](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-globalmemorystatusex). Die optionale NVIDIA-Abfrage ist lesend. Die [NVIDIA-Referenz](https://docs.nvidia.com/deploy/nvidia-smi/) unterscheidet den angezeigten CUDA-Treiberstand von der tatsächlich installierten Toolkit- und Anwendungsumgebung.

**Sicherheitsgrenzen:** Keine Registry-Bereinigung, kein Abschalten von Diensten, Autostarts oder Schutzfunktionen, kein automatisches Beenden von Prozessen, keine Löschung und keine Treiber- oder Toolkit-Installation. Eine spätere Änderung am System braucht einen eigenen Freigabe-, Rückgängig- und Testpfad.
