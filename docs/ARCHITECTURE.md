# Architectuur en grenzen

```text
Autodarts lokaal :3180 + Autodarts cloud
                |                 |
          Darts-Caller       V3.1 statusproxy
                |                 |
          Darts-WLED --> loopback :8088 --> WLED
                                  |
                         heartbeat / boot / recovery
```

- `config.py`: validatie, atomische configuratieopslag, WLED HTTP en led-detectie.
- `proxy.py`: bewezen async V3.1-statuslogica en effectfilter.
- `auth.py`: bestaande authentificatieherstelprocedure.
- `runtime.py`: upstream-argumenten en processtart zonder shell; shutdown-opdracht.
- `linux.py`: uitsluitend platformzaken: apt-bootstrap, systemd, releases en rollback.
- `cli.py`: setup, wijzigingsmenu, diagnose, preview met herstel in finally.

Windows later vraagt een eigen lifecycle-adapter voor servicebeheer, boot-identiteit,
runtime/cooldownpaden, authenticatieopslag, shutdown-ordering en upstreamargumenten.
De proxy gebruikt nu nog Linux boot-id en systemd-herstel. Een Windows-port is dus geen
simpele installerwissel. Unit-tests op Windows zijn geen claim van Windows-ondersteuning.

## Veiligheidskeuzes

Eigen services draaien als de aanmeldgebruiker, met NoNewPrivileges en umask 0077.
De root-geïnstalleerde shutdown-unit voert zijn stopactie expliciet als diezelfde gebruiker uit.
Alleen dependencies, linger en de eigen shutdown-unit gebruiken sudo. Geen firewall-,
DNS-, netwerk-, Autodarts- of WLED-firmwareconfiguratie wordt aangepast.
WLED lichtstate en de bestaande nightlight-heartbeat worden wel geschreven.

Configuratie en CLI-argumenten worden niet als shellcode uitgevoerd. WLED-invoer is een
IPv4-adres, Board ID een UUID; numerieke waarden en RGB worden begrensd. De configuratie
is schema-gecontroleerd. Tokens worden nooit naar projectbestanden of diagnostiek gekopieerd.
De proxy luistert lokaal; gewone WLED-HTTP/WebSocket blijft zoals het origineel onversleuteld
op het lokale netwerk. Caller TLS/authenticatie is upstreamverantwoordelijkheid.

Releases zijn inhoudsgeadresseerd. Downloads worden vóór omschakelen gecontroleerd.
Installeracties zijn vergrendeld, maar pas menu-instellingen niet gelijktijdig toe tijdens
een update. Updates van distro-pakketten vallen buiten de rollback van dit project.
Een eigen gebruiker kan zijn eigen installatie aanpassen; de eigen releasebestanden zijn
geen beveiligingsgrens tegen diezelfde gebruiker.
