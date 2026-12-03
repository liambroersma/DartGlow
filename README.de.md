<p align="center"><img src="dartglow/static/logo.svg" width="96" alt=""></p>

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
  DartGlow spielt sie selbst ab, direkt aus deinem Autodarts-Spiel.
- **Jeden Dart treffen sehen.** Optional: Dein Ring dimmt bei jedem Dart kurz und kommt zurück.
- **Eine Startanimation** beim Hochfahren des Boards und Licht aus, wenn dieser Computer herunterfährt.
- **Erholt sich selbst** nach WLAN-Aussetzern, Autodarts-Anmeldeproblemen oder einem WLED-Neustart.
- **Eine einfache Webseite** auf Handy oder Computer, auf Deutsch, Englisch oder Niederländisch.
- **Lässt Autodarts in Ruhe.** Deine bestehende Autodarts-Installation und -Einstellungen bleiben unverändert.

## Was du brauchst

- Den Computer, auf dem **Autodarts** läuft, vorerst mit Linux: 64-Bit Raspberry Pi OS, Debian 12/13,
  Ubuntu 24.04/26.04, Fedora 43–45 oder Arch Linux (siehe *Supported systems* in der englischen README).
- Einen **WLED**-Lichtcontroller (zum Beispiel einen LED-Ring) im selben Netzwerk.
- Ein Handy oder einen Computer im selben WLAN.

## Installieren

Öffne ein Terminal auf deinem Autodarts-Computer (bei einem Raspberry Pi meist per SSH) als normaler Benutzer, nicht als root.

**1. Herunterladen.**

```bash
sudo apt-get update && sudo apt-get install -y git ca-certificates
git clone --branch main --single-branch https://github.com/liambroersma/DartGlow.git "$HOME/dartglow"
```

Unter Fedora lautet die erste Zeile `sudo dnf install -y git`, unter Arch `sudo pacman -S --needed git`.

**2. Installieren.**

```bash
bash "$HOME/dartglow/install.sh" --deps --download-official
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
3. **Dein Board.** DartGlow findet deine Autodarts-Board-ID selbst auf dem Computer; prüfe sie und mach weiter.
   (Einfügen, auch als Link, funktioniert ebenfalls.)
4. **Lichttest.** Der Ring leuchtet drei Sekunden grün. *Ja, es funktioniert* speichert und startet alles.

Farben, Helligkeit, Effekte und Zeiten beginnen mit Standardwerten; ändere sie, wann du willst.

**Caller-Stimme:** nichts zu tun. Ist noch keine Stimme installiert, lädt Darts-Caller beim ersten Start
selbst eine herunter. Um die Ansage zu hören, öffne `https://<dein-autodarts-computer>:8079` im Browser
(achte auf **https**) und drücke *Start*. Folge dann dem Schritt, den die Übersicht zeigt (meist *Bei
Autodarts anmelden*).

## Im Alltag

| Seite | Was du dort machst |
| --- | --- |
| **Übersicht** | Sehen, ob dein Board bereit ist und welche Caller-Stimme spielt. Ist etwas nötig, zeigt sie den einen Schritt, den du tun musst. Beleuchtung pausieren oder starten. |
| **Beleuchtung** | Helligkeit, die Farbe für *Mein Zug*, *Darts holen*, *Gegner*, *Offline* und *Kalibrierung*, eine Zugfarbe pro Spieler, und *Puls bei jedem Dart*. |
| **Effekte** | Tippe auf einen Moment (180, Bust, Leg gewonnen…) und wähle Animation, Farben, Geschwindigkeit und Dauer oder *Kein Effekt*. Eigene Punktzahlen und Bereiche hinzufügen oder entfernen, dazu Effekte für einzelne Darts (Triple 20, Bullseye), Kombinationen aus drei Darts und Cricket-Marks pro Aufnahme. |
| **Einstellungen** | WLED-Adresse, Board-ID und LED-Anzahl, und *Weitere Beleuchtung*: bis zu drei zusätzliche WLED-Controller (ein zweiter Ring oder ein Streifen) mit nur Statusfarben oder auch Effekten, wobei ein Moment dort einen eigenen Effekt bekommen kann. Verbindungs-Timing steckt unter *Erweitert*. |
| **Caller** | Eine Stimme für jedes Spiel oder jedes Spiel eine andere wählen, die Caller-Seite öffnen, über die Lautsprecher dieses Computers abspielen und ihren Tonausgang wählen, und die Stimmen verwalten: ansehen, entfernen, offizielle herunterladen, eigenes Paket als .zip hochladen. |
| **Wartung** | Updates, Systemprüfung, zurück zu vorherigen oder Standardeinstellungen, Passwort ändern. |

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
- **Kopplungscode oder Adresse verloren.** Auf deinem Autodarts-Computer: `~/.local/bin/dartglow web`
- **Passwort vergessen.** Auf deinem Autodarts-Computer: `~/.local/bin/dartglow reset-password`, dann neu koppeln.
- **Beleuchtung reagiert nicht.** Prüfe Strom und WLAN des Rings, dann *Einstellungen → WLED suchen*.
- **Kommst du nicht weiter?** *Wartung → Systemprüfung starten* zeigt, was nicht funktioniert.

## Aktualisieren

**Am einfachsten:** in der Web-App über *Wartung → Nach Updates suchen → Update installieren*. Du
siehst vorher, was sich ändert, und mit *Zur vorherigen Version zurück* nimmst du ein Update zurück.

Oder im Terminal:

Sieh dir auf deinem Autodarts-Computer zuerst die Änderungen an und wende sie dann an:

```bash
git -C "$HOME/dartglow" fetch origin main &&
git -C "$HOME/dartglow" diff HEAD..origin/main
```

```bash
git -C "$HOME/dartglow" merge --ff-only origin/main &&
bash "$HOME/dartglow/install.sh" --download-official
```

Einstellungen, Passwort und Voicepack bleiben erhalten. Füge `--deps` hinzu, wenn sich Abhängigkeiten geändert haben.

## Credits

DartGlow ist ein unabhängiges Projekt, nicht von Autodarts, WLED oder dem Macher von Darts-Caller
erstellt oder unterstützt. Es arbeitet zusammen mit:

- [Autodarts](https://autodarts.io), das deine Darts erkennt.
- [Darts-Caller](https://github.com/Peschi90/darts-caller) von Peschi90 (ursprünglich lbormann), das
  dein Board bei Autodarts anmeldet und dein Spiel ansagt.
- [WLED](https://kno.wled.ge), das auf deinem Lichtcontroller läuft.

DartGlow lädt das offizielle Release von Darts-Caller bei der Installation herunter und liefert oder
verändert es nicht selbst. Dafür ist keine Lizenz veröffentlicht, daher gelten die eigenen
Bedingungen; siehe [Upstream und Nutzungsrechte](docs/UPSTREAM.md). Voicepacks lädt Darts-Caller
selbst herunter.

Frühere Versionen nutzten [Darts-WLED](https://github.com/Peschi90/darts-wled) von Peschi90
(ursprünglich lbormann) für die Effekte. DartGlow spielt sie jetzt selbst ab, mit eigenem Code; das
Format der Effektcodes und die Standardeffekte stammen von Darts-WLED und dessen Community-Profilen,
vor allem dem von Tullaris.

---

## Technische Details

- **Sicherheit:** Die Webseite ist nur für dein **Heimnetz** gedacht und mit deinem Passwort
  geschützt; der Kopplungscode funktioniert einmal und Fehlversuche werden gebremst. Im Netzwerk
  läuft der Verkehr über normales HTTP, wie bei den meisten Heimgeräten. Gib Port 8089 im Router
  nicht frei; nutze ein VPN nach Hause, wenn du von außen verwalten willst.
- **Name:** alles heißt DartGlow: der Befehl `dartglow`, die Dienste `dartglow-*` und die Ordner
  `~/.config/dartglow` und `~/.local/share/dartglow`. Installationen von vor der Umbenennung
  (`autodarts-wled` / `awled-*`) ziehen beim nächsten Update automatisch um; die alten Ordnernamen
  verweisen dann auf die neuen, damit ein Zurücksetzen weiter funktioniert. DartGlow ist ein
  unabhängiges Projekt, nicht von Autodarts erstellt oder mit Autodarts verbunden.
- **Pläne:** siehe [Roadmap](docs/ROADMAP.md) und
  [Issues](https://github.com/liambroersma/DartGlow/issues), unter anderem Windows und weitere Linux-Systeme.
- **Terminalmenü** für Fortgeschrittene: `~/.local/bin/dartglow` (Schnelleinrichtung,
  Diagnose, Zurücksetzen, Deinstallieren, Voicepack importieren und alle Einstellungen).
- **Upstream und Nutzungsrechte:** Lies [UPSTREAM](docs/UPSTREAM.md) vor der Installation.
- Vollständige technische Dokumentation, Teststatus und Lizenzinformationen stehen in der
  [englischen README](README.md#technical-details).

DartGlow ist Open Source unter der [MIT-Lizenz](LICENSE), © 2026 Liam Broersma. Sie gilt nur für
DartGlow selbst: Autodarts, Darts-Caller, WLED und Voicepacks haben eigene Bedingungen und sind nicht
enthalten. Ideen und Verbesserungen sind willkommen, siehe [CONTRIBUTING](CONTRIBUTING.md); melde
Sicherheitsprobleme privat wie in [SECURITY](SECURITY.md) beschrieben.
