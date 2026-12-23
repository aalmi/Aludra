# Aludra

Aludra macht aus einem günstigen x86-Tablet einen digitalen Bilderrahmen. Deine Fotos mit Ort und
Datum, die Uhrzeit, das Wetter und ein paar Dinge mehr, die du auswählst. Ohne Cloud, ohne Konto,
ohne Abo.

[English](README.md) · [Doku](docs/getting-started.md) ·
[Sicherheit](SECURITY.md) · [Mitmachen](CONTRIBUTING.md)

![Aludra quer: links ein Foto mit Ort und Datum, rechts Uhrzeit, Wetter und Nachrichten](website/assets/img/de/home-poster-1280.webp)

<sub>Aufnahme der echten Anzeige mit Beispieldaten. Kein echtes Foto, kein echter Ort, keine echte Person.</sub>

## Funktionen

- Eine Diashow, die zu jedem Foto Ort und Datum zeigt, gelesen aus dem Foto selbst.
- Auf Wunsch Fotos im Vollbild, mit langsamem Zoom und eingeblendeter Uhrzeit.
- Widgets neben dem Bild: Uhr, Wetter, Sonne und Mond, Erde, Regenradar, Nachthimmel, Nachrichten,
  Müllabfuhr, Aktien, Spritpreise, Familienkalender, Countdown, ein QR-Code für Gäste. Jedes ist ein
  Plugin.
- Widgets nach Land: Der Rahmen fragt einmal nach seinem Land, führt die Widgets, die dort laufen,
  zuerst auf und die anderen getrennt, und schaltet beim Wechsel des Landes aus, was nicht mehr passt.
  Nichts wird gelöscht, mit dem Land kommen sie wieder. Die Liste hat eine Suche und Filter, und
  jedes Widget hat eine Seite mit dem, was es tut, und den Quellen, die es nutzt.
- Nachrichten aus einer Liste von Quellen in sechs Sprachen, bis zu acht zugleich, oder aus bis zu fünf
  Feeds (RSS oder Atom), die du selbst einträgst. Nur tagesschau und BBC News Arabic zeigen
  ihre Bilder. Jede andere Quelle und jeder eigene Feed erscheint als Text-Karte ohne Foto. Die
  Handy-Seite listet die gezeigten Nachrichten mit einem Link auf jeden Artikel.
- Ein Dock für die Widgets: Ein Tipp auf den Bildschirm zeigt eine schwebende Glaspille mit einem
  Symbol je Widget mit großer Ansicht und am Ende den Einstellungen. Das Wischen nach oben und unten
  in einer großen Ansicht wechselt weiter das Widget, und ein Einstellungen-Symbol neben dem
  Schließen öffnet die Seite dieses Widgets.
- Ein kurzer Druck auf die Ein/Aus-Taste und die Nachtruhe schalten den Bildschirm ganz aus, samt
  Beleuchtung.
- Eine Seite fürs Handy, um Fotos hochzuladen und Einstellungen zu ändern. Kein Server von uns,
  kein Konto.
- Ein schreibgeschütztes System, das Daten ganz oder gar nicht schreibt und einen gezogenen
  Stecker übersteht.
- Ein versiegeltes System mit zwei Plätzen (A/B): Signierte Updates (RAUC) werden auf den Platz
  geschrieben, der nicht läuft, und das Tablet startet das vorige System wieder, wenn das neue nicht
  hochkommt. `aludra-backup` sichert Fotos und Einstellungen auf den Stick, bevor dessen Installer
  ein älteres System ersetzt. Gebaut und in einer virtuellen Maschine getestet, erstes Beta
  veröffentlicht ([docs/updates.md](docs/updates.md), englisch).
- Ein eigener Bau mit eigenen Schlüsseln und Updates kann auch auf einem Tablet laufen
  ([docs/own-software.md](docs/own-software.md), englisch).

| | | |
|---|---|---|
| ![Die große Ansicht des Wetters](website/assets/img/de/weather-poster-1280.webp) | ![Die große Ansicht der Nachrichten](website/assets/img/de/news-poster-1280.webp) | ![Sonne und Mond](website/assets/img/de/sky-poster-1280.webp) |

![Die Startansicht nach einem Tipp: die Bedienleiste über dem Foto und darunter das Dock, ein Symbol je Widget und am Ende das Einstellungs-Symbol](docs/images/dock.webp)

## Sprachen

**Deutsch · English · Español · Italiano · Français · العربية**

Eine Einstellung wechselt die Sprache am Tablet, auf der Handy-Seite und in jedem Widget. Arabisch
spiegelt das ganze Layout. Eine Sprache hinzufügen: [docs/translations.md](docs/translations.md)
(englisch).

![Dieselbe Ansicht auf Arabisch, gespiegelt](website/assets/img/ar/home-poster-1280.webp)

## Handy-Seite

Im Heimnetz bietet der Rahmen eine Seite für Handy und Rechner an. Ein Handy wird einmal mit einem
Code oder einem QR-Code gekoppelt, den der Rahmen zeigt.

| | | |
|---|---|---|
| ![Die Handy-Seite: die Fotos des Rahmens](website/assets/img/de/phone-photos-390.webp) | ![Die Handy-Seite: die Widgets und ihre Reihenfolge](website/assets/img/de/phone-widgets-390.webp) | ![Die Einstellungen des Rahmens mit dem QR-Code zum Koppeln](website/assets/img/de/settings-pairing-link-1280.webp) |

## Getestet auf

Aludra läuft täglich auf einem Tablet. Andere wurden nicht getestet.

| Gerät | Prozessor | Speicher | Bildschirm |
|---|---|---|---|
| Odys Winpad X9 | Intel Atom Z3735F (Bay Trail, 32-Bit-UEFI) | 2 GB | 800 × 1280 |

Aludra braucht ein Tablet mit Intel-Prozessor (Bay Trail und ähnliche), das per UEFI von USB
startet, egal ob es mit Windows oder Android kam. Die meisten ARM-Tablets (fast alle
Android-Tablets, iPads) gehen nicht. Dazu zählen auch Samsung-Galaxy-Tablets: Ihr Bootloader ist
gesperrt und nimmt nur von Samsung signierte Firmware an, darum kann weder der Stick noch ein
Flash-Programm wie Odin Aludra dort installieren, und der Prozessor ist ARM. Warum nur x86 und was ein Port auf andere Hardware verlangt:
[docs/getting-started.md](docs/getting-started.md#other-hardware) (englisch). Ein anderes x86-Tablet braucht eine eigene Gerätedatei in
`service/devices/`: [docs/getting-started.md](docs/getting-started.md#tested-on) (englisch).

## Schnellstart

Das erste Beta, [0.1.0~beta1](https://github.com/aalmi/Aludra/releases/tag/v0.1.0-beta1), ist
veröffentlicht. Die Dateien sind signiert und haben Prüfsummen (`SHA256SUMS`), dazu kommen das
Update-Bündel, die Paketliste und der Quelltext der Debian-Pakete. Das Installationsimage dort ist
für virtuelle Maschinen und zum Prüfen des Baus gedacht. Für einen Stick baust du das Image vorerst
selbst, du brauchst also Docker, git und einen Mac, um den USB-Stick zu schreiben.

```sh
git clone https://github.com/aalmi/Aludra.git
cd Aludra
build/run.sh
diskutil list external
sudo ./write-stick.sh diskN install
```

![Die sechs Schritte: Image bauen, USB-Stick schreiben, WLAN ergänzen (optional), Stick ins Tablet stecken, etwa 6 Minuten warten, der Rahmen ist fertig und du koppelst dein Handy](docs/images/install.webp)

`diskN` ist der Name deines USB-Sticks in der Liste (zum Beispiel `disk4`, auf jedem Mac anders).
Prüfe die Größe, bevor du ihn eintippst. **Die Installation löscht das Tablet vollständig, auch Windows.** Alle Schritte, Optionen und die
Dateien auf der Karte: [docs/getting-started.md](docs/getting-started.md) (englisch).

## Dokumentation

Die Dokumente sind englisch.

| Seite | Inhalt |
|---|---|
| [docs/getting-started.md](docs/getting-started.md) | bauen, Stick schreiben, installieren, getestete Geräte |
| [docs/architecture.md](docs/architecture.md) | Dienst, Anzeige, Handy-Seite, die API |
| [docs/plugins.md](docs/plugins.md) | ein Plugin schreiben |
| [docs/translations.md](docs/translations.md) | Sprachen und wie man eine hinzufügt |
| [docs/testing.md](docs/testing.md) | `./check` und die Prüfungen außerhalb |
| [docs/updates.md](docs/updates.md) | das versiegelte System, Updates, Umzug älterer Geräte |
| [docs/own-software.md](docs/own-software.md) | eigener Bau, eigene Schlüssel und Updates auf einem Tablet mit einer Veröffentlichung |
| [docs/data-sources.md](docs/data-sources.md) | welche Quellen gefragt werden, zu welchen Bedingungen |
| [docs/renaming.md](docs/renaming.md) | dem Projekt oder einem Fork einen anderen Namen geben |
| [service/](service/README.md), [display/](display/README.md), [remote/](remote/README.md), [tests/](tests/README.md) | die README der Teile |

## Datenschutz

Der Rahmen spricht nur für das mit dem Internet, was du einschaltest, dazu die Uhrzeit (NTP) und
ein Ort, den du suchst. Ortsnamen von Fotos werden mit gerundeter Position nachgeschlagen, und nur,
wenn du es erlaubst. Die Nachrichtenquellen erlauben nur den privaten, nicht kommerziellen Gebrauch
im eigenen Haushalt: kein Rahmen mit Nachrichten in Laden, Praxis, Büro oder an einem anderen
öffentlichen Ort. Einen eigenen Nachrichten-Feed ruft der Rahmen selbst ab, die Seite sieht dabei
die Adresse deines Internetanschlusses. Quellen und Bedingungen: [docs/data-sources.md](docs/data-sources.md).

## Wie es entsteht

Den größten Teil des Codes hat ein KI-Assistent (Claude Code) geschrieben, unter der Leitung des
Besitzers des Projekts. Der Besitzer hat Teile des Codes stichprobenartig geprüft und probiert das System
an einem echten Tablet aus, hat aber nicht jede Zeile gelesen. Die Entwicklungsgeschichte vor dem ersten
Release ist nicht veröffentlicht, dieses Repository beginnt mit einem Commit. Aller Code läuft durch
dieselben automatischen Tests, egal wer ihn geschrieben hat. Die Tests gehören zu dem, was das Repository
zur Prüfung anbietet.

## Lizenz

Aludra ist freie Software unter der GNU General Public License, Version 3 oder später
([LICENSE](LICENSE), [NOTICE](NOTICE)). Name und Logo gehören nicht zu dieser Lizenz
([TRADEMARKS.md](TRADEMARKS.md)). Die Schriften bleiben unter der SIL Open Font License, die
Karten von Erde und Mond sind Werke der NASA. Einzelheiten in [THIRD-PARTY.md](THIRD-PARTY.md) (englisch).

Ein Image enthält außerdem Debian mit vielen Programmen unter ihren eigenen Lizenzen und Firmware
der Hersteller, die keine freie Software ist. Jede Veröffentlichung trägt neben dem Image
`packages.txt` mit jedem Debian-Paket und seiner Version und `debian-sources.tar` mit dem
Quellpaket jedes dieser Pakete, vom selben Stand von snapshot.debian.org
([THIRD-PARTY.md](THIRD-PARTY.md#source-code)).

Die Anzeige bindet Qt 6 dynamisch ein. Qt steht unter der GNU Lesser General Public License,
Version 3 ([LGPL-3.0](https://www.gnu.org/licenses/lgpl-3.0.html), sie baut auf der
[GPL-3.0](https://www.gnu.org/licenses/gpl-3.0.html) auf). Sein Quelltext liegt in
`debian-sources.tar`, und das Image trägt beide Texte unter `/usr/share/common-licenses/` und die
Lizenz jedes Pakets unter `/usr/share/doc/<Paket>/copyright`. Das Image einer Veröffentlichung
sperrt root. Wie du eine eigene Fassung auf dein Tablet bringst, steht in
[docs/own-software.md](docs/own-software.md) (englisch).
