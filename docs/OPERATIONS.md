# Beheerhandleiding

## Bestanden en rechten

- `~/.local/share/autodarts-wled/releases/<inhoudshash>`: eigen code en gecontroleerde binaries.
- `~/.local/share/autodarts-wled/current`: atomair verwisselde symlink naar actieve release.
- `~/.local/share/autodarts-wled/previous`: vorige release voor rollback.
- `~/.config/autodarts-wled/config.json`: instellingen; mode 0600.
- `~/.config/systemd/user/awled-*`: uitsluitend eigen user-services.
- `/etc/systemd/system/awled-poweroff.service`: optionele eigen shutdown-service.
- `~/.local/bin/autodarts-wled`: menu. Voeg `~/.local/bin` toe aan PATH voor het korte commando.

De installer moet als gewone gebruiker draaien. De systemd user-manager moet bereikbaar
zijn (bijvoorbeeld via een normale SSH-login, geen uitgeklede su-omgeving). Home-paden
met spaties of bijzondere tekens worden momenteel geweigerd. De installer neemt een
exclusieve lock, downloadt eerst naar staging en verandert pas daarna de actieve release.
Een download-/hashfout laat de actieve versie intact. Een identieke herinstallatie is
een no-op. Updates behouden configuratie en herstarten uitsluitend eerder actieve units.
Er wordt geen globale pip-installatie of `curl | bash` uitgevoerd.

## Migreren vanaf de bestaande V3.1-Pi

Na een gecontroleerde privé-herstelback-up is er een expliciet hulpmiddel:
`scripts/legacy_migration.py`. Dit is geen onderdeel van een automatische installatie.
Start het als de oorspronkelijke gebruiker met `retire --backup <back-upmap>`.
De map moet onder `~/darts-backups` staan en `integratie.tar.gz` plus
`integratie.tar.gz.sha256` bevatten, met de oorspronkelijke programma-, configuratie-
en unitpaden. Het hulpmiddel controleert de hash en bewaart de servicebestanden en hun
actief/ingeschakeld-status voordat het wijzigingen doet.

`retire` stopt alleen de oude integratie, schakelt haar autostart uit en verplaatst de
unitbestanden en drop-ins naar die privé-back-upmap. De oude programma's en tokens blijven
staan en Autodarts zelf wordt niet gestopt. Stoppen van de oude shutdown-unit schakelt
de verlichting uit. Bij een fout probeert het hulpmiddel de oude services terug te zetten.

Herstellen kan met hetzelfde script, `restore --backup <dezelfde back-upmap>`.
Als de nieuwe integratie inmiddels geïnstalleerd is, voer eerst haar uninstall uit om
conflicterende services te vermijden. Restore zet alleen de oude integratieservices terug;
het pakt niet de gehele back-up uit en schrijft geen tokens of Autodarts-configuratie over.
De oude WLED-service kan bij herstel wachten op de caller/proxy; het script probeert dit
maximaal 90 seconden opnieuw. Controleer altijd de services en de verlichting na herstel.
De root-geïnstalleerde shutdown-unit wordt bij herstel weer eigendom van root.

De handmatige route en overige beperkingen staan hieronder.

De installer weigert gevonden legacy-integratieservices of bezette poorten 8079/8088.
Hij stopt, verwijdert of overschrijft die niet. Maak eerst een volledige back-up van de
Pi en noteer de originele upstreamversies. Test bij voorkeur op een tweede systeem.

Als je bewust wilt migreren: bewaar en schakel de oude caller/WLED/proxy/auth-services
en oude poweroff-service handmatig uit; verplaats hun unitbestanden en drop-ins naar
een eigen back-up buiten de systemd-zoekpaden en voer daemon-reload uit. Controleer ook
user- én systeemunits. Verander **niet** de bestaande `autodarts.service`.
Controleer daarna dat poorten 8079/8088 vrij zijn. De nieuwe caller kan dezelfde bestaande
tokenlocatie gebruiken; maak daarvan uitsluitend een privéback-up en publiceer die nooit.
De nieuwe configuratie neemt persoonlijke gegevens niet automatisch uit de back-up over.

## Update

Pak een beoordeelde nieuwe projectversie uit in een aparte map. Controleer changelog en
manifest, en voer opnieuw uit:

```bash
bash install.sh --download-official
```

Dependencies wijzigen alleen bij expliciet `--deps`. Er worden geen automatische
nightly/latest-updates opgehaald. Bij activatiefout probeert de installer de oude symlink,
unitbestanden en eerder actieve services terug te zetten. Bij een onderbroken stroomvoorziening
controleer je `current`, services en diagnostiek; dit is geen volledige filesystemtransactie.
Stagingmappen van afgebroken downloads worden niet automatisch als release gebruikt.

## Rollback

Kies Rollback in het menu, of:

```bash
cd ~/.local/share/autodarts-wled/current
python3 -m awled.linux rollback
```

Rollback herstelt de vorige softwareversie plus de instellingen van vóór de update.
Tokens blijven bewust buiten de rollback: de caller beheert geldige OAuth-tokens.
Er is geen vorige versie na de allereerste installatie. Instellingen zonder software-update
kun je apart terugzetten via Instellingen herstellen; kies daarna Start/herstart.
Een succesvolle rollback verbruikt het checkpoint. Een volgende update maakt weer een
nieuw checkpoint; dit is geen menu om willekeurig tussen alle oude versies te wisselen.

## Uninstall

Start `~/.local/bin/autodarts-wled`, kies **10 — Uninstall** en typ **VERWIJDER**.
Het menu toont vooraf wat wordt verwijderd en behouden.
Als het menu niet werkt, gebruik als dezelfde gewone installatiegebruiker:

```bash
cd ~/.local/share/autodarts-wled/current
python3 -m awled.linux uninstall
```

Deze rechtstreekse opdracht voert de deïnstallatie direct uit, zonder extra bevestiging.
Dit verwijdert alleen herkenbare eigen units en het menucommando. Configuratie, releases,
media en tokens blijven behouden. De shutdown-unit wordt eerst gestopt: dat schakelt WLED uit.
Linger blijft staan omdat andere user-services daarvan afhankelijk kunnen zijn.
Autodarts zelf en via apt geïnstalleerde gedeelde dependencies blijven behouden.
De uninstall heeft geen geldig instellingenbestand nodig. Onbekende servicebestanden of
een onbekend menucommando worden vóór stopacties geweigerd. Als stoppen mislukt blijven de
bestanden staan en wordt een fout gemeld. Opnieuw uitvoeren na herstel is mogelijk.
Voor een volledige opruiming kun je daarna uitsluitend de hierboven genoemde eigen
configuratie-/datamappen verwijderen. Verwijder niet de gedeelde darts-caller-tokenmap.

## Diagnostiek en herstel

Voor caller-media: stop de integratie via menuoptie 5, kies optie 11 en voer de absolute
paden naar bestaande voice-packs en eventueel gedeelde media in. Bij de oorspronkelijke
V3.1-indeling zijn dit `~/darts-tools/media` en `~/darts-tools/media-shared` (tilde wordt
uitgebreid). De inhoud wordt naar de eigen datamap gekopieerd; de bron blijft intact.
Een reeds gevuld doel wordt geweigerd. De eenvoudige aanwezigheidscontrole garandeert
niet dat upstream ieder aangeleverd pack als geldig herkent; controleer de daadwerkelijke start.

Als `journalctl --user` geen regels toont, lees het centrale journal met sudo en filter
op `_UID` en `_SYSTEMD_USER_UNIT`. Deel geen tokens of tijdelijke aanmeldgegevens.

Het menu meldt bereikbaarheid, led-aantal en status van eigen services, zonder tokens,
spelersnamen, Board ID of IP-adressen uit te schrijven. Voor eigen diepere analyse:

```bash
journalctl --user -u awled-proxy -u awled-caller -u awled-effects --since '-10 min'
```

Die upstream/runtime-logs kunnen spelersnamen of tijdelijke logininformatie bevatten;
deel ze niet onbewerkt. Een 401 leidt pas na bevestiging met dezelfde token tot caller-herstart.
DNS/netwerkfouten leiden niet tot een auth-herstart. De caller wacht maximaal 60 seconden
op tijdsynchronisatie en systemd probeert later opnieuw. Controleer NTP bij een herstartlus.
Bij boot blijft de animatie wachten tot caller/WLED, lokale bordstatus en cloudstatus
voldoende stabiel zijn. Een ontbrekende login kan dus bewust een blijvende bootanimatie geven.
