# Testverslag — 1 december 2026

## Huidige uitkomst

De basismigratie werkt op de Raspberry Pi van de eigenaar: Debian 13, arm64, bestaande
Autodarts-installatie en WLED met 153 leds. Terminaluitvoer is door de eigenaar aangeleverd
en door de assistent gecontroleerd. Hardwaregedrag is door de eigenaar bevestigd.

| Controle | Bewijs / uitkomst |
| --- | --- |
| Volledige suite op Pi | 56 tests in 0.416s; OK, geen skips |
| Herstelback-up | Archiefcontrole op Pi en overeenkomende SHA256 op Windows |
| Legacy apart zetten | Hulpmiddel meldt gereed; Autodarts blijft actief |
| Nieuwe installatie | Dependencies en officiele arm64-assets geinstalleerd |
| Gecorrigeerde manifestinstallatie | Installer voltooit download/hashcontrole; effects start daarna |
| Media-import | Media en media-shared gekopieerd; oorspronkelijke en vorige doelmappen behouden |
| Diensten | Caller, proxy, effects en auth-timer alle vier active |
| Diagnostiek | WLED en lokale Autodarts bereikbaar; 153 leds; tokenbestand aanwezig |
| Speelstatus | Eigenaar meldt groen en werkend bord |
| Boot/shutdown | Licht uit, bootanimatie, groen en werkend bord na reboot |
| Handmatige takeout-fix | Eigenaar bevestigt de expliciet gevraagde wisselcontrole met 'werkt' |

Opstart zonder login en shutdown zijn via het menu ingeschakeld. Voor de reboot was
gevraagd niet via SSH in te loggen; de eigenaar bevestigde het gedrag, maar benoemde
het uitblijven van een SSH-login niet afzonderlijk. Dit onderscheid staat in TESTING.md.

## Eerdere installatieproeven

Op Debian 13 amd64 in WSL: 42 en vervolgens 43 regressietests geslaagd. Installatie,
herinstallatie, uninstall, herhaalde uninstall, opnieuw installeren, update en rollback
zijn met echte unitbestanden en officiele downloads uitgevoerd. De update gebruikte een
extra testbestand als nieuwe release. Configuratiehash en releasepaden zijn voor/na
gecontroleerd; alle units waren loaded/inactive. Geen actieve servicebelasting in die proef.

Eerder op Docker Debian Bookworm/Python 3.11: 36 tests in 0.135s, OK zonder skips.
Image-digest: sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1.
Op Windows zijn gerichte tests en compileall uitgevoerd. Bash-syntaxcontrole slaagde via
Git Bash. Windows-asyncio had in de beperkte uitvoering problemen; de oorspronkelijke
tests zijn daarbuiten opnieuw uitgevoerd en slaagden. Latere volledige suites liepen op Linux.

## Fouten tijdens de praktijkproef

- High-finish-maximum gecorrigeerd van 180 naar 170 volgens upstream-help.
- Caller-herstartlus door lege media, ondanks geslaagde --help-starttest.
- Effects-herstartlus door ontbrekend manifest.sig.json, ondanks geslaagde --help-starttest.
- Media-import blokkeerde terecht op bestaande favoured.txt/banned.txt; deze doelmappen
  zijn apart bewaard voordat de oorspronkelijke voice-packmap werd gekopieerd.

Na de correcties zijn alle 56 tests op de Pi geslaagd, media geimporteerd, de nieuwe release
geinstalleerd en de diensten succesvol gestart. De Pi bevestigt vervolgens boot, shutdown,
groene status en handmatige takeout-fix. De arm64-caller uit release v3.0.1.15 meldt zelf
versie 3.0.1.14; de identiteit blijft de officiele release-URL plus vastgezette SHA256.

## Grenzen

Release candidate met bevestigde werking op een bestaande Pi-installatie. Geen volledige
nieuwe OAuth-login of installatie zonder bestaande media uitgevoerd. Niet alle animaties,
fout-/netwerkscenario's of beheeracties met actieve services zijn op hardware getest.
Zie TESTING.md. Dit lokale rapport bevestigt geen GitHub Actions-run.
De repository is bedoeld voor privepublicatie; Windows-productondersteuning ontbreekt.

Priveback-ups, tokens, persoonlijke Board ID, IP-adressen en upstreambinaries zijn niet
opgenomen in de project-ZIP. De ZIP krijgt een nieuwe integriteitscontrole bij verpakking.
