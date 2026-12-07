# Wellen-Radar Aktien

Mobile Web-App zur technischen Analyse: Elliott-Wellen (groß/klein) mit Projektion der nächsten Punkte, Konfluenz-Zonen, Konstellations-Hinweise, Wenn-Dann-Szenarien, Preisalarm-Marken für Trade Republic, Positionsrechner, Nachrichten und Quartalszahlen-Termine. Auf Wunsch prüft Claude die Analyse einer Aktie als Zweitmeinung.

- `index.html` Aufbau und Gestaltung, `app.js` Oberfläche und Daten, `engine.js` Analyse, `lwc.js` TradingView Lightweight Charts™ v4.2.0 (Apache License 2.0).
- Kursdaten: Twelve Data (eigener Schlüssel), Nachrichten: Finnhub (optional). Schlüssel bleiben im Browser.
- Claude fragen (optional): eigener Anthropic-API-Schlüssel aus der Claude Console. `vendor/anthropic-sdk.js` ist das offizielle Anthropic TypeScript SDK 1.17.0, für den Browser gebündelt (Apache License 2.0, Lizenztext in `vendor/`). Der Schlüssel geht nur an api.anthropic.com.
- Ohne Schlüssel: Demo-Daten (erfundener Verlauf).

Keine Anlageberatung.
