# Autodarts WLED — FINAL V3.1 integration manager

Lokaal voorbereid GitHub-project op basis van de daadwerkelijke FINAL V3.1-back-up.
**Release candidate: basismigratie getest op een echte Raspberry Pi met Debian 13 arm64 en WLED.**
Alle 56 regressietests slagen op de Pi. De eigenaar bevestigt groen statuslicht, een werkend
bord, shutdown, bootanimatie en de handmatige takeout-fix. Overige acceptatiepunten en
beperkingen staan in [TESTING.md](docs/TESTING.md).

## Wat zit erin?

- V3.1-proxy met takeout-fix: tegenstander heeft voorrang op vastgelopen takeout.
- Automatische takeout, lokale statuskleuren, cloud-WebSocket met HTTP-terugval.
- Bootanimatie (Lighthouse, Meteor als fallback), DNS-herstel zonder DNS-cache,
  verbindingherstel, auth-watchdog met dubbele 401-controle en cooldown.
- WLED-heartbeat en aparte shutdown-service.
- Menu voor WLED IPv4, Board UUID, led-autodetect/override, RGB, helderheid,
  bootanimatie, score-/eventeffecten, timers, diagnostiek en tijdelijke preview.
- Eigen services, vastgezette officiële downloads met SHA256 en ELF-architectuurcontrole,
  versieopslag, update, rollback en behoudende uninstall.

## Ondersteuningsgrens

Doelplatform: Debian 12/13 en Raspberry Pi OS 64-bit, systemd, Python 3.11+.
arm64 is het eerste doel; amd64-assets bestaan eveneens. Andere distributies en armv7
worden expliciet geweigerd. Geen Windows-runtime of Windows-installer.
Een **bestaande, werkende Autodarts-installatie** en WLED-controller zijn nodig.
Op een schone Linux-installatie kan dit pakket dependencies en de integratie installeren;
Autodarts zelf moet via de eigen officiële procedure worden geïnstalleerd.
De installer wijzigt geen Autodarts-programma's, configuratie of services.

## Installeren op de Pi

Kopieer deze projectmap naar de Pi en open daar een terminal als de gewone gebruiker
die de integratie gaat draaien. Gebruik geen `sudo bash install.sh`.

```bash
bash install.sh --deps --download-official
~/.local/bin/autodarts-wled
```

`--deps` installeert via apt Python, aiohttp, requests, CA-certificaten, curl en ALSA.
Alleen daarvoor vraagt sudo om beheerdersrechten. Zonder `--deps` controleert het script
de dependencies en stopt bij ontbrekende onderdelen.
Lees vooraf [upstream en gebruiksrechten](docs/UPSTREAM.md): de downloadkeuze haalt
vastgezette binaries rechtstreeks bij de uitgever op. Er worden geen binaries meegeleverd.

1. Kies **Setup / alle instellingen**. Vul WLED IP en de Board UUID in. `led_count=0`
   leest het aantal leds uit WLED; een positieve waarde is een bewuste override.
2. Importeer via **11 — Caller-media importeren** je bestaande voice-packmap en eventueel
   media-shared. De bron blijft intact; een gevuld doel wordt niet overschreven. Ook zonder
   lokale geluidsweergave heeft deze Caller-versie media nodig. Op een schone installatie
   moet je een geldig voice-pack aanleveren; automatische media-download is nog niet ingericht.
   Kies daarna **Start/herstart**. Open `https://<IP-van-de-Pi>:8079` op je eigen netwerk en volg
   de officiële Autodarts-device-login. Het menu toont ook deze uitleg.
3. Kies **Diagnostiek**, daarna een **Preview/test**. Preview stopt tijdelijk alleen
   de actieve eigen services, toont drie seconden licht en herstelt WLED en services.
4. Kies **Opstart zonder login + shutdown installeren** om user-linger en de aparte
   poweroff-service te activeren. Deze stap gebruikt sudo. Zonder deze stap is starten
   bij boot zonder login en de expliciete shutdown-opdracht niet ingericht.
5. Voer de [praktijkacceptatie](docs/TESTING.md) uit voordat je dit als vervanging gebruikt.

Na wijzigingen kies je Start/herstart. De proxy luistert uitsluitend op `127.0.0.1:8088`.
De caller gebruikt zijn upstream-webinterface op 8079; stel die niet bloot aan internet.
Tokens blijven bij de caller onder `~/.config/darts-caller/tokens.json`.

## Effecten en kleuren

Statuskleuren zijn RGB-triplets. De V3.1-prioriteit blijft: offline/gestopt → oranje,
kalibratie → paars, tegenstander tijdens takeout → blauw, eigen takeout → geel,
eigen normale beurt → groen. Tijdens boot blijven score-effecten geblokkeerd.
Score-effecten worden alleen tijdens de eigen beurt doorgelaten, zoals in V3.1.

Het menu bewaart alle oorspronkelijke effecten (0, 26, 100–139, 140–179, 180,
high finish, bust, game won, match won) en kan een extra score 0–180 toevoegen.
Effectteksten gebruiken de Darts-WLED-notatie, bijvoorbeeld `rainbow|d6`.
De preview ondersteunt de standaardnotaties en statuskleuren; complexere upstreamnotaties
moeten met een echte game getest worden. De preview meldt dat expliciet.
Effectbeschikbaarheid en prioriteit tussen overlappende scores/ranges zijn upstreamgedrag.

## Beheer

- [Installatie, migratie, update, rollback en uninstall](docs/OPERATIONS.md)
- [Bronherkomst en wijzigingen](docs/PROVENANCE.md)
- [Upstream-releases en distributierechten](docs/UPSTREAM.md)
- [Architectuur en veiligheid](docs/ARCHITECTURE.md)
- [Tests en nog uit te voeren controles](docs/TESTING.md)
- [Voorbeeldinstellingen](examples/config.example.json)

Lokaal testen: `python3 -m unittest discover -s tests -v`. CI is voorbereid; een lokale
test is geen bewijs dat GitHub Actions of de Pi-installatie al uitgevoerd is.

## Publiceren

De gekozen repository is `liambroersma/autodarts_wled`, uitsluitend prive.
Openbaar maken vereist afzonderlijke toestemming en controle van de gewenste
licentie voor het eigen integratieproject. Dit pakket verleent geen rechten op upstreamsoftware.
Persoonlijke Board ID, IP-adres, gebruikerspaden en tokens zijn niet opgenomen.
