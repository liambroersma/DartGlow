<p align="center"><img src="docs/images/logo.svg" width="96" alt=""></p>

<h1 align="center">DartGlow</h1>

<p align="center"><a href="README.md">English</a> | <a href="README.nl.md">Nederlands</a> | Deutsch</p>

**Ein Lichtring, der deinem Autodarts-Spiel folgt.** Grün, wenn du dran bist, gelb, während du deine
Darts holst, blau für deinen Gegner, und eine Animation bei einer 180, einem Bust oder einem
gewonnenen Match. Du installierst es einmal auf dem Computer deines Autodarts-Boards (meist ein Raspberry Pi); danach
richtest du alles vom Handy oder Computer aus ein.

<p align="center">
  <img src="docs/images/overview.png" width="49%" alt="Übersicht mit Statusliste">
  <img src="docs/images/effect-sheet.png" width="49%" alt="Animation, Farben, Geschwindigkeit und Dauer wählen">
</p>

## Was es kann

- **Sofort sehen, wer dran ist.** Der Ring zeigt, wer wirft und wann du deine Darts holst.
- **Effekte für die großen Momente.** 180, High Finish, Bust, gewonnenes Leg und Match oder jede
  Punktzahl, die du wählst. Animation, Farben, Geschwindigkeit und Dauer per Fingertipp; kein Code nötig.
- **Jeden Dart treffen sehen.** Optional: Dein Ring dimmt bei jedem Dart kurz und kommt zurück.
- **Eine Startanimation** beim Hochfahren des Boards und Licht aus, wenn dieser Computer herunterfährt.
- **Erholt sich selbst** nach WLAN-Aussetzern, Autodarts-Anmeldeproblemen oder einem WLED-Neustart.
- **Eine einfache Webseite** auf Handy oder Computer, auf Deutsch, Englisch oder Niederländisch.
- **Lässt Autodarts in Ruhe.** Deine bestehende Autodarts-Installation und -Einstellungen bleiben unverändert.

## Was du brauchst

- Den Computer, auf dem **Autodarts** läuft, vorerst mit Linux: 64-Bit Raspberry Pi OS oder Debian 12/13.
- Einen **WLED**-Lichtcontroller (zum Beispiel einen LED-Ring) im selben Netzwerk.
- Ein Handy oder einen Computer im selben WLAN.

## Installieren

Öffne ein Terminal auf deinem Autodarts-Computer (bei einem Raspberry Pi meist per SSH) als normaler Benutzer, nicht als root.

**1. Herunterladen.** Solange dieses Repository privat ist, meldest du dich einmal bei GitHub an:

```bash
sudo apt-get update && sudo apt-get install -y git gh ca-certificates
gh auth login --hostname github.com --git-protocol https --web
gh repo clone liambroersma/autodarts_wled "$HOME/autodarts-wled-source" -- --branch main --single-branch
```

**2. Installieren.**

```bash
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

Der Installer prüft dein System, installiert, was nötig ist, wählt Standardeinstellungen und sorgt
dafür, dass alles beim Start des Computers automatisch läuft. Eventuell fragt er einmal nach deinem Passwort (sudo).

**3. Öffne die angezeigte Adresse** auf Handy oder Computer:

```text
  DartGlow is ready.

  On your phone or computer (same network as this computer), open:
      http://raspberrypi.local:8089
  or  http://192.168.1.20:8089

  Your one-time pairing code:  K7RM-4QXP
```

Das ist der letzte Terminal-Schritt für den Alltag.

## Erste Einrichtung (etwa zwei Minuten)

1. **Koppeln.** Wähle oben rechts *Deutsch*, gib den Kopplungscode ein und wähle ein Passwort. Dein Browser merkt sich dich.
2. **Beleuchtung finden.** Tippe auf *Mein Netzwerk durchsuchen* und wähle dein WLED, oder gib die Adresse ein.
3. **Dein Board.** Füge deine Autodarts-Board-ID ein (ein Link, der sie enthält, funktioniert auch).
4. **Lichttest.** Der Ring leuchtet drei Sekunden grün. *Ja, es funktioniert* speichert und startet alles.

Farben, Helligkeit, Effekte und Zeiten beginnen mit Standardwerten; ändere sie, wann du willst.

**Caller-Stimme:** Darts-Caller lädt beim ersten Start selbst eine Stimme herunter. Die Sprache wählst
du unter *Einstellungen → Caller-Stimme*. Hast du schon ein eigenes Voicepack? Importiere es einmal mit
Option **11** in `~/.local/bin/autodarts-wled`. Folge dann dem Schritt, den die Übersicht zeigt (meist *Bei Autodarts anmelden*).

## Im Alltag

| Seite | Was du dort machst |
| --- | --- |
| **Übersicht** | Sehen, ob dein Board bereit ist. Ist etwas nötig, zeigt sie den einen Schritt, den du tun musst. |
| **Beleuchtung** | Helligkeit, die Farbe für *Mein Zug*, *Darts holen*, *Gegner*, *Offline* und *Kalibrierung*, und *Puls bei jedem Dart*. |
| **Effekte** | Tippe auf einen Moment (180, Bust, Leg gewonnen…) und wähle Animation, Farben, Geschwindigkeit und Dauer oder *Kein Effekt*. Eigene Punktzahlen hinzufügen oder entfernen. |
| **Einstellungen** | WLED-Adresse, Board-ID und LED-Anzahl. Verbindungs-Timing steckt unter *Erweitert*. |
| **Wartung** | Beleuchtung pausieren oder starten, Systemprüfung, zurück zu vorherigen oder Standardeinstellungen, Passwort ändern. |

*Testen* zeigt eine Änderung drei Sekunden auf deinem Board und stellt danach deine Beleuchtung
wieder her, ohne zu speichern. Zufrieden? Ein Knopf — **Speichern & anwenden** — speichert und aktiviert es.

<p align="center"><img src="docs/images/effects.png" width="70%" alt="Effektseite mit Vorschau pro Moment"></p>

### Puls bei jedem Dart

Schalte ihn unter *Beleuchtung* ein. Trifft während deines Zugs ein Dart, dimmt der Ring kurz und
kommt zurück, damit du den Treffer siehst. Mit *Stärke* und *Geschwindigkeit* stellst du das Gefühl
ein; *Puls testen* zeigt ihn dreimal. Die Kameras deines Boards sehen den Ring auch: Werden Darts
verpasst, während der Puls aktiv ist, stelle ihn dezenter ein. Die Übersicht zeigt, ob dein Board
einzelne Darts meldet.

## Wenn etwas nicht klappt

- **Die Seite öffnet sich nicht.** Nutze die Adresse mit Zahlen (die zweite vom Installer).
  Achte darauf, dass dein Handy im selben Netzwerk wie dein Autodarts-Computer ist, nicht in mobilen Daten.
- **Kopplungscode oder Adresse verloren.** Auf deinem Autodarts-Computer: `~/.local/bin/autodarts-wled web`
- **Passwort vergessen.** Auf deinem Autodarts-Computer: `~/.local/bin/autodarts-wled reset-password`, dann neu koppeln.
- **Beleuchtung reagiert nicht.** Prüfe Strom und WLAN des Rings, dann *Einstellungen → WLED suchen*.
- **Kommst du nicht weiter?** *Wartung → Systemprüfung starten* zeigt, was nicht funktioniert.

## Aktualisieren

Sieh dir auf deinem Autodarts-Computer zuerst die Änderungen an und wende sie dann an:

```bash
git -C "$HOME/autodarts-wled-source" fetch origin main &&
git -C "$HOME/autodarts-wled-source" diff HEAD..origin/main
```

```bash
git -C "$HOME/autodarts-wled-source" merge --ff-only origin/main &&
bash "$HOME/autodarts-wled-source/install.sh" --download-official
```

Einstellungen, Passwort und Voicepack bleiben erhalten. Füge `--deps` hinzu, wenn sich Abhängigkeiten geändert haben
(einmal nötig für *DartGlow spielt die Effekte*).

## Credits

DartGlow ist ein unabhängiges Projekt, nicht von Autodarts, WLED oder den Machern von Darts-Caller
und Darts-WLED erstellt oder unterstützt. Es arbeitet zusammen mit:

- [Autodarts](https://autodarts.io), das deine Darts erkennt.
- [Darts-Caller](https://github.com/Peschi90/darts-caller) von Peschi90 (ursprünglich lbormann), das
  dein Spiel ansagt und seine Ereignisse teilt.
- [Darts-WLED](https://github.com/Peschi90/darts-wled) von Peschi90 (ursprünglich lbormann), das
  aus Spielereignissen WLED-Effekte macht. Optional: DartGlow kann die Effekte auch selbst
  abspielen (*Einstellungen → Wer spielt die Effekte*).
- [WLED](https://kno.wled.ge), das auf deinem Lichtcontroller läuft.

DartGlow lädt die offiziellen Releases von Darts-Caller und Darts-WLED bei der Installation herunter
und liefert oder verändert sie nicht selbst. Diese Projekte haben keine Lizenz veröffentlicht, daher
gelten ihre eigenen Bedingungen; siehe [Upstream und Nutzungsrechte](docs/UPSTREAM.md). Voicepacks
lädt Darts-Caller selbst herunter. Die Standardeffekte basieren teilweise auf den Community-Profilen
in der Darts-WLED-README, vor allem dem von Tullaris.

---

## Technische Details

- **Sicherheit:** Die Webseite ist nur für dein **Heimnetz** gedacht und mit deinem Passwort
  geschützt; der Kopplungscode funktioniert einmal und Fehlversuche werden gebremst. Im Netzwerk
  läuft der Verkehr über normales HTTP, wie bei den meisten Heimgeräten. Gib Port 8089 im Router
  nicht frei; nutze ein VPN nach Hause, wenn du von außen verwalten willst.
- **Name:** DartGlow ist der Produktname; Repository, der Befehl `autodarts-wled` und die Dienste
  behalten ihre technischen Namen, damit bestehende Installationen weiterlaufen. DartGlow ist ein
  unabhängiges Projekt, nicht von Autodarts erstellt oder mit Autodarts verbunden.
- **Terminalmenü** für Fortgeschrittene: `~/.local/bin/autodarts-wled` (Schnelleinrichtung,
  Diagnose, Zurücksetzen, Deinstallieren, Voicepack importieren und alle Einstellungen).
- **Noch die alten V3.1-Dienste?** Folge zuerst der [Migration](docs/OPERATIONS.md).
- **Upstream und Nutzungsrechte:** Lies [UPSTREAM](docs/UPSTREAM.md) vor der Installation.
- Vollständige technische Dokumentation, Teststatus und Lizenzinformationen stehen in der
  [englischen README](README.md#technical-details).

Das Repository bleibt privat. Eine Veröffentlichung erfordert eine separate Zustimmung und eine
Lizenzwahl. Persönliche Daten, Backups, Tokens, Upstream-Binaries und Medien sind nicht enthalten.
