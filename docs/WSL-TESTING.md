# Volgende stap: Debian-testomgeving met systemd

De gewone Docker-container heeft de regressietests uitgevoerd, inclusief Linux-symlinks.
Voor installatie en echte user-services gebruiken we een afzonderlijke Debian-omgeving
in WSL 2. Dit test de Linux-software op deze Windows-pc; het is geen Windows-port van het project.
Fysieke Pi-reboots, arm64 en WLED-shutdown blijven aparte acceptatietests.

## 1. Debian toevoegen

Voer in PowerShell uit:

```powershell
wsl --install -d Debian
```

Maak bij de eerste start een gewone Linux-gebruiker aan, bijvoorbeeld `awledtest`,
met een eigen wachtwoord. Het wachtwoord is alleen lokaal nodig voor sudo; deel het niet.
Een reeds bestaande Debian-installatie mag niet verwijderd of overschreven worden:
gebruik die niet als wegwerptestomgeving zonder eerst de inhoud te controleren.
Dit staat los van de bestaande Docker Desktop-distributie. De Pi wordt niet gebruikt.

## 2. Eerst de omgeving controleren

Voer in de Debian-terminal uit en controleer de resultaten vóór installatie:

```bash
cat /etc/os-release
uname -m
ps -p 1 -o comm=
systemctl --user show-environment >/dev/null && echo 'User-services bereikbaar'
```

Verwacht Debian 12 of 13, x86_64 op een gewone Intel/AMD-pc, en `systemd` als proces 1.
Als systemd ontbreekt: volg de officiële Microsoft-handleiding, voeg de instelling
`systemd=true` onder `[boot]` toe aan `/etc/wsl.conf` met behoud van bestaande instellingen.
Herstart daarna alleen deze distributie vanuit PowerShell met `wsl --terminate Debian`
en open haar opnieuw met `wsl -d Debian`. Stop Docker Desktop niet onnodig met een globale
WSL-shutdown. Controleer de user-manager opnieuw voordat je verdergaat.

## 3. Uit te voeren installatieproef

Deze stappen worden pas uitgevoerd na controle van bovenstaande omgeving:

1. Kopieer de projectmap naar de Linux-home, zodat tests niet op Windows-bestandsrechten leunen.
2. Voer alle 42 regressietests uit.
3. Draai install.sh als gewone gebruiker met dependencies en officiële downloads.
4. Controleer echte unitbestanden, dependencies en onveranderde configuratie na herinstallatie.
5. Test services met lokale testvoorzieningen; configureer geen echte Board ID of WLED IP
   voor deze installatietest en voer geen echte OAuth-login uit.
6. Test een update en rollback en controleer welke services opnieuw starten.
7. Test uninstall, bewaarde instellingen, herhaalde uninstall en opnieuw installeren.

WSL-servicebeheer moet eerst werken; een fout in de testomgeving is geen bewijs van een
installerfout. Een geslaagde WSL-proef vervangt evenmin de hardwareacceptatie op een Pi.

Officiële bronnen:
- [WSL-opdrachten en installatie](https://learn.microsoft.com/en-us/windows/wsl/basic-commands)
- [Systemd in WSL](https://learn.microsoft.com/en-us/windows/wsl/systemd/)
