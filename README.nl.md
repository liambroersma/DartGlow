<p align="center"><img src="dartglow/static/logo.svg" width="96" alt=""></p>

<h1 align="center">DartGlow</h1>

<p align="center"><a href="README.md">English</a> | Nederlands | <a href="README.de.md">Deutsch</a></p>

**Een lichtring die je Autodarts-spel volgt.** Groen als jij aan de beurt bent, geel terwijl je je
pijlen pakt, blauw voor je tegenstander, en een animatie bij een 180, een bust of een gewonnen
match. Je installeert het één keer op de computer van je Autodarts-bord (meestal een Raspberry Pi); daarna stel je
alles in vanaf je telefoon of computer.

<p align="center">
  <img src="docs/images/overview.png" width="49%" alt="Overzicht met statuslijst">
  <img src="docs/images/effect-sheet.png" width="49%" alt="Animatie, kleuren, snelheid en duur kiezen">
</p>

## Wat het doet

- **Direct zien wie er gooit.** De ring toont wiens beurt het is en wanneer je je pijlen pakt.
- **Effecten voor de grote momenten.** 180, high finish, bust, gewonnen leg en match, of elke score die je kiest.
  DartGlow speelt ze zelf af, rechtstreeks vanuit je Autodarts-spel.
  Kies een animatie, kleuren, snelheid en duur door te tikken; codes zijn niet nodig.
- **Zie elke pijl landen.** Optioneel: je ring dimt even en komt terug bij elke pijl.
- **Een opstartanimatie** terwijl het bord opstart, en lichten uit als die computer afsluit.
- **Herstelt zichzelf** na wifi-haperingen, Autodarts-aanmeldproblemen of een herstart van WLED.
- **Een eenvoudige webpagina** op je telefoon of computer, in het Nederlands, Engels of Duits.
- **Laat Autodarts met rust.** Je bestaande Autodarts-installatie en -instellingen blijven zoals ze zijn.

## Wat je nodig hebt

- De computer waarop **Autodarts** draait, voorlopig met Linux: 64-bit Raspberry Pi OS, Debian 12/13,
  Ubuntu 24.04/26.04, Fedora 43–45 of Arch Linux (zie *Ondersteunde systemen* in de Engelse README).
- Een **WLED**-lichtcontroller (bijvoorbeeld een ledring) op hetzelfde netwerk.
- Een telefoon of computer op hetzelfde wifi-netwerk.

## Installeren

Open een terminal op je Autodarts-computer (bij een Raspberry Pi meestal via SSH) als je normale gebruiker, niet als root.

**1. Downloaden.**

```bash
sudo apt-get update && sudo apt-get install -y git ca-certificates
git clone --branch main --single-branch https://github.com/liambroersma/DartGlow.git "$HOME/dartglow"
```

Op Fedora is de eerste regel `sudo dnf install -y git`, op Arch `sudo pacman -S --needed git`.

**2. Installeren.**

```bash
bash "$HOME/dartglow/install.sh" --deps --download-official
```

De installer controleert je systeem, installeert wat nodig is, kiest standaardinstellingen en
zorgt dat alles automatisch start als de computer opstart. Mogelijk vraagt hij één keer je wachtwoord (sudo).

**3. Open het adres dat hij toont**, op je telefoon of computer:

```text
  DartGlow is ready.

  On your phone or computer (same network as this computer), open:
      http://raspberrypi.local:8089
  or  http://192.168.1.20:8089

  Your one-time pairing code:  K7RM-4QXP
```

Dat is de laatste terminalstap voor dagelijks gebruik.

## Eerste setup (ongeveer twee minuten)

1. **Koppelen.** Kies rechtsboven *Nederlands*, vul de koppelcode in en kies een wachtwoord. Je browser onthoudt je.
2. **Vind je verlichting.** Tik op *Zoek in mijn netwerk* en kies je WLED, of typ het adres.
3. **Je bord.** DartGlow vindt je Autodarts Board ID zelf op de computer; controleer het en ga verder.
   (Plakken, of een link waarin het staat, werkt ook.)
4. **Lichttest.** De ring wordt drie seconden groen. *Ja, het werkt* slaat alles op en start het.

Kleuren, helderheid, effecten en timers krijgen standaardwaarden; die pas je aan wanneer je wilt.

**Caller-stem:** niets aan doen. Is er nog geen stem, dan downloadt Darts-Caller er bij de eerste start
zelf een. Wil je de omroep horen, open dan `https://<je-autodarts-computer>:8079` in een browser (let op
de **https**) en druk op *Start*. Volg daarna de stap die het overzicht toont (meestal *Meld je aan bij
Autodarts*).

## Dagelijks gebruik

| Pagina | Wat je er doet |
| --- | --- |
| **Overzicht** | Zien of je bord klaar is en welke caller-stem speelt. Is er iets nodig, dan toont het de ene stap die je moet doen. Verlichting pauzeren of starten. |
| **Verlichting** | Helderheid, de kleur voor *Mijn beurt*, *Pijlen pakken*, *Tegenstander*, *Offline* en *Kalibratie*, een beurtkleur per speler, en *Puls bij elke pijl*. |
| **Effecten** | Tik op een moment (180, bust, leg gewonnen…) en kies animatie, kleuren, snelheid en duur, of *Geen effect*. Voeg eigen scores en scorebereiken toe of verwijder ze, effecten voor één pijl (triple 20, bullseye) of combinaties van drie pijlen, en Cricket-marks per beurt. |
| **Instellingen** | WLED-adres, Board ID en aantal leds, en *Meer verlichting*: tot drie extra WLED-controllers (een tweede ring of een strip) met alleen statuskleuren of ook effecten, waarbij je een moment daar een eigen effect kunt geven. Verbindingstimers staan ingeklapt onder *Geavanceerd*. |
| **Caller** | Eén stem kiezen voor elke wedstrijd of elke wedstrijd een andere, de Caller-pagina openen, afspelen via de speakers van deze computer en hun geluidsuitgang kiezen, en de stemmen beheren: bekijken, verwijderen, officiële downloaden, je eigen pakket als .zip uploaden. |
| **Onderhoud** | Updates, systeemcontrole, terug naar vorige of standaardinstellingen, wachtwoord wijzigen. |

*Test* laat een wijziging drie seconden op je bord zien en zet daarna je verlichting terug,
zonder op te slaan. Tevreden? Eén knop — **Opslaan & toepassen** — slaat het op en activeert het.

<p align="center"><img src="docs/images/effects.png" width="70%" alt="Effectenpagina met een voorbeeld per moment"></p>

### Puls bij elke pijl

Zet hem aan onder *Verlichting*. Landt er tijdens jouw beurt een pijl, dan dimt de ring even en
komt terug, zodat je de treffer ziet. Met *Sterkte* en *Snelheid* stel je het gevoel in; *Test de
puls* laat het drie keer zien. De camera's van je bord zien de ring ook: worden er pijlen gemist
terwijl de puls aan staat, maak hem dan subtieler. Het overzicht laat zien of je bord losse pijlen meldt.

## Als iets niet werkt

- **De pagina opent niet.** Gebruik het adres met cijfers (het tweede adres van de installer).
  Controleer dat je telefoon op hetzelfde netwerk zit als je Autodarts-computer, niet op mobiele data.
- **Koppelcode of adres kwijt.** Op je Autodarts-computer: `~/.local/bin/dartglow web`
- **Wachtwoord vergeten.** Op je Autodarts-computer: `~/.local/bin/dartglow reset-password`, en koppel opnieuw.
- **Verlichting reageert niet.** Controleer stroom en wifi van de ring, dan *Instellingen → Zoek WLED*.
- **Kom je er niet uit?** *Onderhoud → Systeemcontrole uitvoeren* laat zien wat er niet werkt.

## Bijwerken

**Het makkelijkst:** in de webapp via *Onderhoud → Zoek naar updates → Update installeren*. Je ziet
eerst wat er verandert, en met *Terug naar de vorige versie* draai je een update terug als hij problemen geeft.

Of via de terminal:

Bekijk op je Autodarts-computer eerst wat er veranderd is en pas het daarna toe:

```bash
git -C "$HOME/dartglow" fetch origin main &&
git -C "$HOME/dartglow" diff HEAD..origin/main
```

```bash
git -C "$HOME/dartglow" merge --ff-only origin/main &&
bash "$HOME/dartglow/install.sh" --download-official
```

Je instellingen, wachtwoord en voicepack blijven behouden. Voeg `--deps` toe als afhankelijkheden veranderd zijn.

## Credits

DartGlow is een onafhankelijk project, niet gemaakt of goedgekeurd door Autodarts, WLED of de maker
van Darts-Caller. Het werkt samen met:

- [Autodarts](https://autodarts.io), dat je pijlen herkent.
- [Darts-Caller](https://github.com/Peschi90/darts-caller) van Peschi90 (oorspronkelijk lbormann), dat
  je bord bij Autodarts aanmeldt en je spel omroept.
- [WLED](https://kno.wled.ge), dat op je lichtcontroller draait.

DartGlow downloadt tijdens de installatie de officiële release van Darts-Caller en levert of wijzigt
die niet zelf. Daarvoor is geen licentie gepubliceerd, dus de eigen voorwaarden gelden; zie
[upstream en gebruiksrechten](docs/UPSTREAM.md). Voicepacks downloadt Darts-Caller zelf.

Eerdere versies gebruikten [Darts-WLED](https://github.com/Peschi90/darts-wled) van Peschi90
(oorspronkelijk lbormann) voor de effecten. DartGlow speelt ze nu zelf af, met eigen code; het
formaat van de effectcodes en de standaardeffecten komen van Darts-WLED en de communityprofielen
daarvan, vooral dat van Tullaris.

---

## Technische details

- **Beveiliging:** de webpagina is alleen bedoeld voor je **thuisnetwerk** en beschermd met je
  wachtwoord; de koppelcode werkt één keer en foute pogingen worden afgeremd. Binnen je netwerk gaat
  het verkeer via gewone HTTP, zoals bij de meeste thuisapparaten. Zet poort 8089 niet open in je
  router; gebruik een VPN naar huis als je van buitenaf wilt beheren.
- **Naam:** alles heet DartGlow: het commando `dartglow`, de services `dartglow-*` en de mappen
  `~/.config/dartglow` en `~/.local/share/dartglow`. Installaties van vóór de naamswijziging
  (`autodarts-wled` / `awled-*`) verhuizen bij hun volgende update vanzelf; de oude mapnamen verwijzen
  dan naar de nieuwe, zodat terugdraaien blijft werken. DartGlow is een onafhankelijk project, niet
  gemaakt door of verbonden aan Autodarts.
- **Windows (preview):** DartGlow draait ook naast Autodarts Desktop op Windows 10 en 11, met een
  gewoon installatieprogramma, een icoon bij de klok en *Starten en stoppen met Autodarts*. Zie
  [DartGlow op Windows](docs/WINDOWS.md) (Engels).
- **Plannen:** zie de [roadmap](docs/ROADMAP.md) en de
  [issues](https://github.com/liambroersma/DartGlow/issues), onder andere updates vanuit de webapp op
  Windows en meer Linux-systemen.
- **Terminalmenu** voor gevorderden: `~/.local/bin/dartglow` (snelle setup, diagnostiek,
  terugdraaien, verwijderen, voicepack importeren en alle instellingen).
- **Upstream en gebruiksrechten:** lees [UPSTREAM](docs/UPSTREAM.md) vóór installatie.
- Volledige technische documentatie, teststatus en licentie-informatie staan in de
  [Engelse README](README.md#technical-details).

DartGlow is open source onder de [MIT-licentie](LICENSE), © 2026 Liam Broersma. Die geldt alleen
voor DartGlow zelf: Autodarts, Darts-Caller, WLED en voicepacks hebben hun eigen voorwaarden en zitten
er niet in. Ideeën en verbeteringen zijn welkom, zie [CONTRIBUTING](CONTRIBUTING.md); meld
beveiligingsproblemen privé zoals beschreven in [SECURITY](SECURITY.md).
