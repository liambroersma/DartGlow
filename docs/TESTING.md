# Teststatus

## Bevestigd op de Raspberry Pi

De eigenaar voerde de opdrachten uit en leverde terminaluitvoer en waarnemingen aan.
Platform: Debian 13, aarch64. Geen algemene garantie voor alle Pi-/WLED-combinaties.

- Alle 56 regressietests geslaagd, zonder skips (56 tests in 0.416s, OK).
- Prive-herstelback-up gemaakt; SHA256 op Windows gecontroleerd.
- Legacy-services apart gezet; bestaande Autodarts-user-service bleef draaien.
- Installer met apt-dependencies en officiele arm64-downloads geslaagd.
- WLED bereikbaar, led-override 153, lokale Autodarts bereikbaar, tokenbestand aanwezig.
- Na correctie van media/manifest: caller, proxy, effects en auth-timer actief.
- Media en media-shared gekopieerd, oorspronkelijke bestanden behouden.
- Paarse bootanimatie eindigt in groen; eigenaar bevestigt dat het bord weer werkt.
- Opstart zonder login en shutdown ingeschakeld via menuoptie 6.
- Normale reboot: licht uit bij afsluiten, bootanimatie, groen, werkend bord.
- Handmatig wisselen naar tegenstander tijdens actieve takeout en terug naar eigen beurt:
  eigenaar bevestigt de expliciet gevraagde V3.1-controle als werkend.

De reboot was aangevraagd zonder tussentijdse SSH-login. De waargenomen volgorde is bevestigd;
het uitblijven van een SSH-login is niet afzonderlijk vastgelegd.

## Bevestigd op Debian amd64 in WSL

- Suites van 42 en 43 tests geslaagd; de latere suite van 56 is op de Pi getest.
- Installatie met dependencies en gecontroleerde officiele binaries.
- Herinstallatie: dezelfde release en configuratiehash behouden.
- Uninstall en herhaalde uninstall; eigen units/menu weg, configuratie/release behouden.
- Opnieuw installeren herstelt eigen units en menu.
- Update naar een projectkopie met een extra testbestand en rollback: releasepad verandert
  en keert terug; configuratiehash blijft gelijk; services blijven loaded/inactive.
- Beide binaries starten met --help; menu opent.

Deze beheerproeven betroffen inactieve services. Ze bewijzen niet de gehele procedure
onder belasting of met een geinstalleerde shutdown-unit.

## Geautomatiseerde tests

Statusprioriteit/takeout, dubbele 401/tokenvergelijking/cooldown, configuratievalidatie,
led-autodetect/override met nagebootste antwoorden, argumentopbouw, manifest/hash/architectuur,
fouten voor activatie, Linux-releasewissels, previewherstel met nagebootst WLED,
uninstall-eigendom en stopfouten, legacy-migratie en beschermde media-import.
Systemd/netwerk zijn grotendeels nagebootst. Compileall en bash-syntaxcontrole slaagden.
GitHub Actions en ShellCheck zijn voorbereid, maar niet op GitHub uitgevoerd.

## Gevonden en herstelde integratiefouten

De eerste echte start mislukte: caller-media en het officiele WLED-manifest ontbraken.
Correctie: media-import, aparte componentmappen, originele executable-assetnamen en
architectuurspecifieke manifestdownload met vastgezette SHA256. De caller had al
favoured.txt en banned.txt in de lege doelmap gezet; deze doelmappen zijn bij de migratie
prive apart bewaard voor de import. De huidige importfunctie weigert een gevuld doel en
doet dit bewaren/vervangen niet automatisch. Een helpschermtest bleek onvoldoende om
volledige werking te bewijzen; de gecorrigeerde versie werkt nu op de genoemde Pi.

## Nog niet afzonderlijk bevestigd

- Schone installatie zonder bestaande tokens/media; een geldig voice-pack is vereist.
- Nieuwe OAuth-device-login en geforceerde tokenverversing.
- Alle normale takeout-, status-, score-, bust-, win- en high-finishanimaties afzonderlijk.
- Echte led-autodetect (op de Pi is override 153 gebruikt), RGB-aanpassingen en preview/herstel.
- DNS-/netwerkuitval, geforceerde 401, reconnect en watchdog-timeout op hardware.
- Stroomverlies; reboot test normale shutdown, geen plotseling wegvallen van voeding.
- Bootanimatie blijft eenmalig na alleen een proxyherstart.
- Update/rollback/uninstall met actieve services en echte shutdown-unit; terugkeer naar de
  oude Pi-integratie na de definitieve migratie. Herstelcode is wel met mocks getest.
- Debian 12, andere WLED-firmware/hardware en volledige amd64-gameplay.
- Onafhankelijke handtekeningverificatie van upstreammanifesten door dit project.

De upstreamsoftware voert haar eigen manifest/auth-controles uit. Geen Windows-runtime
ondersteund. Er is niets gepubliceerd; kies een eigen licentie en bevestig GitHub-account,
repositorynaam en zichtbaarheid voor publicatie.
