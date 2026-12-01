# Autodarts WLED — FINAL V3.1 integration manager

[English](README.md) | Nederlands

Release candidate met bevestigde werking op een Raspberry Pi met Debian 13 arm64 en WLED.
De standaarddocumentatie, menu’s, diagnostiek en scriptmeldingen zijn Engels.
Dit is de Nederlandse introductie; de volledige beheerhandleidingen zijn Engels.

## Wat zit erin?

De echte V3.1-proxy met takeout-fix, automatische takeout, statuskleuren, bootanimatie,
DNS-/verbindingsherstel, auth-watchdog, heartbeat en shutdown. Het menu biedt instellingen
voor WLED IP, Board ID, leds, RGB, helderheid, score-/eventanimaties, timers en preview.
De installer beheert alleen eigen services; de bestaande Autodarts-installatie blijft intact.

Ondersteund: Debian 12/13 en Raspberry Pi OS 64-bit, arm64/amd64, systemd en Python 3.11+.
Autodarts en WLED moeten al werken. Een geldig Caller-voice-pack moet je zelf aanleveren.
Er is geen Windows-runtime of automatische media-download.

## Rechtstreeks installeren vanaf GitHub

Voer dit **op de Pi** uit als gewone gebruiker. Kopiëren vanaf Windows is niet nodig.
Omdat de repository privé is, moet je GitHub-account toegang hebben:

```bash
sudo apt-get update && sudo apt-get install -y git gh ca-certificates
gh auth login --hostname github.com --git-protocol https --web
```

Daarna:

```bash
gh repo clone liambroersma/autodarts_wled "$HOME/autodarts-wled-source" -- --branch main --single-branch &&
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

GitHub CLI kan de aanmelding op een Pi zonder credential store in een bestand bewaren.
Zet geen token in de URL of in scripts. De clone overschrijft geen bestaande gevulde map.
Lees vooraf [upstream en gebruiksrechten](docs/UPSTREAM.md). De publieke installatieroute
zonder aanmelding staat in de [Engelse README](README.md#install-directly-from-github);
die werkt pas zonder toegang nadat de repository openbaar is gemaakt.

Heb je nog de oude V3.1-services? Volg eerst [migratie](docs/OPERATIONS.md).
Is de nieuwe integratie al geïnstalleerd? Gebruik [update](README.md#update).
Start `install.sh` niet met sudo. `--deps` installeert benodigde systeempakketten via apt;
`--download-official` haalt vastgezette officiële binaries en manifesten op.

## Menu

Er is ook **[websetup met kleurenwiel en testknoppen](docs/WEB-SETUP.md)**.
Start `~/.local/bin/autodarts-wled web`, of kies menuoptie **12 — Web setup**.
Open op je pc een SSH-tunnel met `ssh -N -L 8089:127.0.0.1:8089 <gebruiker>@<pi-ip>`
(vervang de placeholders door je eigen gegevens). Open daarna de volledige sessielink
uit de Pi-terminal in je pc-browser. Laat beide terminals open. De sessielink is prive.
De webinterface is Engels; instellingen worden gedeeld met het terminalmenu.

Open `~/.local/bin/autodarts-wled`:

1. **Setup / all settings**: WLED IP, Board UUID en instellingen. `led_count=0` is autodetect.
2. **Diagnostics**: bereikbaarheid en servicestatus zonder persoonlijke gegevens.
3. **Preview/test**: drie seconden licht; herstelt daarna lichtstate en actieve services.
4. **Start/restart**: starten of instellingen toepassen.
5. **Stop**: integratieservices stoppen.
6. **Enable startup without login + shutdown**: opstarten zonder login en shutdown instellen.
7. **Authentication instructions**: uitleg voor Autodarts-aanmelding.
8. **Restore settings**: vorige instellingen terugzetten.
9. **Roll back to previous software version**: vorige software en instellingen herstellen.
10. **Uninstall**: typ **REMOVE**; eigen services/menu weg, instellingen/media/tokens behouden.
11. **Import caller media**: bestaande voice-packs en optioneel media-shared kopiëren.
12. **Web setup**: alle instellingen, kleurenwiel, RGB/hex, LED-detectie en effecttests in de browser.

Voor een nieuwe Autodarts-login: start na setup de services, open `https://<PI-IP>:8079`
op je eigen netwerk en volg de device-login. Controleer dat je jouw Pi bezoekt en deel
geen tokens of tijdelijke aanmeldcode. Stel deze webinterface niet bloot aan internet.

Kleuren: gestopt/offline = oranje, kalibratie = paars, tegenstander = blauw,
eigen takeout = geel, eigen normale beurt = groen. Boot blokkeert score-effecten.
Effectvoorbeelden: `rainbow|d6` en `blink|red1`. Complexere effecten test je tijdens een game.

## Teststatus en openbaar maken

De eigenaar bevestigde bordwerking, takeout-fix, shutdown en bootanimatie op de Pi.
De eerste GitHub-tests zijn geslaagd met Python 3.11 en 3.13, inclusief ShellCheck.
Zie [teststatus en openstaande praktijktests](docs/TESTING.md), waaronder een volledig
schone installatie zonder bestaande tokens/media en nog niet alle hardware-foutscenario’s.

De repository blijft privé. Openbaar maken vereist aparte toestemming en een licentiekeuze.
Persoonlijke gegevens, back-ups, tokens, upstreambinaries en media zijn niet opgenomen.
