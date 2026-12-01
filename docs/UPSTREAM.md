# Upstream-verificatie — 1 december 2026

De oude lbormann-repositories melden verhuizing. De huidige uitgeverspagina's zijn
[Peschi90/darts-caller](https://github.com/Peschi90/darts-caller) en
[Peschi90/darts-wled](https://github.com/Peschi90/darts-wled).

| Component | Vastgezette release | Type | Linux-assets |
| --- | --- | --- | --- |
| Darts-Caller | [v3.0.1.15](https://github.com/Peschi90/darts-caller/releases/tag/v3.0.1.15) | release | darts-caller-arm64, darts-caller |
| Darts-WLED | [b2.0.1.8](https://github.com/Peschi90/darts-wled/releases/tag/b2.0.1.8) | prerelease | darts-wled-arm64, darts-wled |

De GitHub API is bij voorbereiding daadwerkelijk geraadpleegd. De latest-endpoint voor
Darts-WLED gaf 404; de releases-lijst bevatte bovenstaande prerelease. Daarom gebruiken
we geen verzonnen latest-URL. De caller-README noemt een assetnaam die niet overeenkomt
met deze release; het manifest volgt de feitelijke release-assets.

`upstream.lock.json` bevat URLs en SHA256-digests uit de officiële GitHub-releasegegevens
voor beide architecturen. De downloader controleert HTTPS, repo/tag, toegestane
GitHub-redirecthosts, maximale grootte, hash en ELF64 little-endian e_machine.
Er is geen automatische sprong naar een toekomstige nieuwste versie. Een gewijzigde
asset onder dezelfde URL faalt als de vastgezette digest niet meer overeenkomt.
GitHub-digests bieden integriteitscontrole; dit is geen onafhankelijke handtekeningcontrole.
Darts-WLED vereist daarnaast zijn officiële manifest/signature-asset bij de executable.
De eerdere installer liet dit bestand ten onrechte weg: de echte start faalde daardoor.
De installer haalt nu het architectuurspecifieke bestand op uit dezelfde release,
controleert de vastgezette SHA256 en bewaart de originele bytes als `manifest.sig.json`.
Elke component krijgt een eigen map onder bin; het manifest kan zo niet bij een andere
executable terechtkomen. De uitvoerbare bestanden behouden hun officiële assetnaam.
We claimen geen zelfstandige handtekeningverificatie: de upstreamsoftware voert haar
eigen authenticatiecontrole uit. Geen manifest, signature of licentie wordt gegenereerd.

## Licentie en distributie

Beide officiële repositorymetadata gaven `license: null`; de bekeken repositorylijsten
bevatten geen LICENSE. Daarmee is **geen expliciete algemene herdistributietoestemming
vastgesteld**. Publiek downloadbaar betekent niet dat we een open-sourcelicentie mogen
toekennen. De Darts-WLED-README meldt bovendien dat direct uitvoeren uit bron niet meer
wordt ondersteund. Upstreambron is niet gekopieerd of opnieuw verpakt.

Dit project bevat geen Darts-Caller/WLED-binaries, bronbundels, media, licentiesleutels
of upstream-documentatiekopieën. `--download-official` laat de gebruiker officiële
uitvoerbare bestanden voor lokaal gebruik ophalen. Eventuele runtimevoorwaarden of
betaalde functies blijven van de uitgever; er wordt niets omzeild of geactiveerd.
Voor herdistributie van die bestanden is aparte toestemming of een toepasselijke
licentie nodig. Het eigen project blijft een lokale publicatiekandidaat totdat de
eigenaar een eigen licentie kiest; zie LICENSE.md.

De V3.1-back-up vermeldt niet welke versies van de upstreambinaries op de Pi stonden.
Compatibiliteit van deze nieuw gecontroleerde releases met die back-up is daarom nog
een praktijktest, geen bewezen gelijkheid aan de oorspronkelijke installatie.
