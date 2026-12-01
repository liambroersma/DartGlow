# Autodarts WLED

[English](README.md) | Nederlands

**Een lichtring die je dartspel volgt.** Groen als jij aan de beurt bent, geel terwijl je je
pijlen pakt, blauw voor je tegenstander, en een animatie bij een 180, een bust of een gewonnen
match. Je installeert het één keer op de Raspberry Pi van je Autodarts-bord; daarna stel je
alles in vanaf je telefoon of computer.

![Overzichtspagina: "Your board is ready" met een statuslijst](docs/images/overview.png)

## Wat het doet

- **Direct zien wie er gooit.** De ring toont wiens beurt het is en wanneer je je pijlen pakt.
- **Effecten voor de grote momenten.** 180, high finish, bust, gewonnen leg en match, of elke score die je kiest.
- **Een opstartanimatie** terwijl het bord opstart, en lichten uit als de Pi afsluit.
- **Herstelt zichzelf** na wifi-haperingen, Autodarts-aanmeldproblemen of een herstart van WLED.
- **Een eenvoudige webpagina** met kleurenwiel, testknoppen voor effecten en een statusoverzicht.
- **Laat Autodarts met rust.** Je bestaande Autodarts-installatie en -instellingen blijven zoals ze zijn.

## Wat je nodig hebt

- Een Raspberry Pi (of andere computer) met **Autodarts**, op 64-bit Raspberry Pi OS of Debian 12/13.
- Een **WLED**-lichtcontroller (bijvoorbeeld een ledring) op hetzelfde netwerk.
- Een **Darts-Caller-voicepack** (geluidsbestanden). Dat zit er niet bij; je importeert je eigen pack één keer.
- Een telefoon of computer op hetzelfde wifi-netwerk.

## Installeren

Open een terminal op de Pi (bijvoorbeeld via SSH) als je normale gebruiker, niet als root.

**1. Downloaden.** Zolang deze repository privé is, meld je je één keer aan bij GitHub:

```bash
sudo apt-get update && sudo apt-get install -y git gh ca-certificates
gh auth login --hostname github.com --git-protocol https --web
gh repo clone liambroersma/autodarts_wled "$HOME/autodarts-wled-source" -- --branch main --single-branch
```

**2. Installeren.**

```bash
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

De installer controleert je systeem, installeert wat nodig is, kiest standaardinstellingen en
zorgt dat alles automatisch start als de Pi opstart. Mogelijk vraagt hij één keer je wachtwoord (sudo).

**3. Open het adres dat hij toont**, op je telefoon of computer:

```text
  On your phone or computer (same Wi-Fi as the Pi), open:
      http://raspberrypi.local:8089
  or  http://192.168.1.20:8089

  Your one-time pairing code:  K7RM-4QXP
```

Dat is de laatste terminalstap voor dagelijks gebruik.

## Eerste setup (ongeveer twee minuten)

1. **Koppelen.** Vul de koppelcode in en kies een wachtwoord voor de pagina. Je browser onthoudt je.
2. **Vind je verlichting.** Tik op *Search my network* en kies je WLED, of typ het adres.
3. **Je bord.** Plak je Autodarts Board ID (een link waarin het staat werkt ook).
4. **Lichttest.** De ring wordt drie seconden groen. *Yes, it works* slaat alles op en start het.

Kleuren, helderheid, effecten en timers krijgen standaardwaarden; die pas je aan wanneer je wilt.

**Voicepack (eenmalig):** meldt het overzicht dat een voicepack ontbreekt, start dan op de Pi
`~/.local/bin/autodarts-wled` en kies **11** om je voicepackmap te importeren. Open daarna het
overzicht opnieuw en volg de stap die het toont (meestal *Sign in to Autodarts*).

## Dagelijks gebruik

| Pagina | Wat je er doet |
| --- | --- |
| **Overview** | Zien of je bord klaar is. Is er iets nodig, dan toont het de ene stap die je moet doen. |
| **Lights** | Helderheid en de kleur voor *My turn*, *Pick up darts*, *Opponent*, *Offline* en *Calibration*. |
| **Effects** | Animaties per score of gebeurtenis, plus de opstartanimatie. Alles heeft een *Test*-knop. |
| **Settings** | WLED-adres, Board ID en aantal leds. Timers en herstel staan ingeklapt onder *Advanced*. |
| **Maintenance** | Verlichting pauzeren of starten, systeemcontrole, terug naar vorige of standaardinstellingen, wachtwoord wijzigen. |

*Test* laat een wijziging drie seconden op je bord zien en zet daarna je verlichting terug,
zonder op te slaan. Tevreden? Eén knop — **Save & apply** — slaat het op en activeert het.

De webpagina is voorlopig Engelstalig; een Nederlandse taalkeuze staat gepland.

## Als iets niet werkt

- **De pagina opent niet.** Gebruik het adres met cijfers (het tweede adres van de installer).
  Controleer dat je telefoon op hetzelfde wifi zit als de Pi, niet op mobiele data.
- **Koppelcode of adres kwijt.** Op de Pi: `~/.local/bin/autodarts-wled web`
- **Wachtwoord vergeten.** Op de Pi: `~/.local/bin/autodarts-wled reset-password`, en koppel opnieuw.
- **Verlichting reageert niet.** Controleer stroom en wifi van de ring, dan *Settings → Search for WLED*.
- **Kom je er niet uit?** *Maintenance → Run system check* laat zien wat er niet werkt.

## Bijwerken

Bekijk op de Pi eerst wat er veranderd is en pas het daarna toe:

```bash
git -C "$HOME/autodarts-wled-source" fetch origin main &&
git -C "$HOME/autodarts-wled-source" diff HEAD..origin/main
```

```bash
git -C "$HOME/autodarts-wled-source" merge --ff-only origin/main &&
bash "$HOME/autodarts-wled-source/install.sh" --download-official
```

Je instellingen, wachtwoord en voicepack blijven behouden. Voeg `--deps` toe als afhankelijkheden veranderd zijn.

---

## Technische details

- **Beveiliging:** de webpagina is alleen bedoeld voor je **thuisnetwerk** en beschermd met je
  wachtwoord; de koppelcode werkt één keer en foute pogingen worden afgeremd. Binnen je netwerk gaat
  het verkeer via gewone HTTP, zoals bij de meeste thuisapparaten. Zet poort 8089 niet open in je
  router; gebruik een VPN naar huis als je van buitenaf wilt beheren.
- **Terminalmenu** voor gevorderden: `~/.local/bin/autodarts-wled` (snelle setup, diagnostiek,
  terugdraaien, verwijderen, voicepack importeren en alle instellingen).
- **Al de oude V3.1-services?** Volg eerst de [migratie](docs/OPERATIONS.md).
- **Upstream en gebruiksrechten:** lees [UPSTREAM](docs/UPSTREAM.md) vóór installatie.
- Volledige technische documentatie, teststatus en licentie-informatie staan in de
  [Engelse README](README.md#technical-details).

De repository blijft privé. Openbaar maken vereist aparte toestemming en een licentiekeuze.
Persoonlijke gegevens, back-ups, tokens, upstreambinaries en media zijn niet opgenomen.
