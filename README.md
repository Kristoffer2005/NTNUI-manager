# NTNUI Orientering Manager

Et managerspill med separate spill per nettleser, bygget med NiceGUI, Python og SQLite. Ingen innlogging eller betalte tjenester.

## Start (Python 3.11 eller nyere)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Med aktivert virtuelt miljø kan du bruke `python main.py`. Åpne http://127.0.0.1:8080.

Spill uttaksløpene, vurder resultatene og ta ut lag manuelt til 10MILA. Neste hendelse simulerer neste uttaksløp eller stafettetappe, eller åpner laguttaket. Data lagres i `data/game.sqlite3`.

10MILA-etappene og simuleringsinnstillingene konfigureres i `competitions/10mila_2027.json`. Endringer brukes fra neste sesong. Eksempeldataene bruker fiktive løpere og motstandere.

## Kjør på Render

Velg **New → Blueprint** i Render og koble til dette GitHub-repoet.
`render.yaml` oppretter en Python-webtjeneste på gratisplanen. Hvis du
allerede har opprettet tjenesten manuelt, bruk `pip install -r requirements.txt`
som build-kommando og `python main.py` som startkommando. Render kjører
spillet på sin server og gir tjenesten en egen nettadresse.

På Render opprettes SQLite-databasen ved oppstart. Du kan bruke en privat
Excel-fil ved å legge filens Base64-innhold inn som en **Secret File** med
navnet `runners.xlsx.b64` under **Environment** i Render. Spillet leser
filen ved nye spill og nullstilling. En `runners.xlsx` i tjenestens
datamappe har forrang. De innebygde fiktive løperne brukes som standard.
[Render om private konfigurasjonsfiler](https://render.com/docs/configure-environment-variables#secret-files)

Gratisplanen egner seg til testing. Render kan slette SQLite-lagringen ved
oppdatering, omstart eller hvilemodus. For å beholde lagringene på Render,
bruk en betalt webtjeneste med en persistent disk montert på `/var/data`
og sett `NTNUI_DATA_DIR=/var/data` i tjenestens miljøinnstillinger.
[Render om gratisplanen](https://render.com/docs/free) ·
[Render om persistent disk](https://render.com/docs/disks)

## Jupyter / spillmotor

Kjør notebook fra prosjektmappen eller legg mappen til Python sin søkesti. Motoren importerer ikke NiceGUI og bruker bare standardbiblioteket:

```python
from engine import examples, new_season, simulate_trial, pending_incident, resolve_incident
sesong = new_season(examples(), seed=2026)
for _ in sesong['trial_courses']:
    simulate_trial(sesong)
    hendelse = pending_incident(sesong)
    if hendelse:
        valg = hendelse['event']['choices'][0]['id']  # Velg manuelt i eget grensesnitt.
        resolve_incident(sesong, hendelse['after_trial'], valg)
# Bruk ensure_event, confirm_event_lineup og simulate_event_stage for 10MILA.
```

Formlene er dokumentert i `performance` i `engine/racing.py`. Alle på samme løype bruker samme referansetid. Tider avrundes til hele sekunder før summering. Sesongform er stabil gjennom sesongen; dagsform og press trekkes per konkurranse. Grunnferdigheter endres ikke. Samme database, konfigurasjon og seed gir samme resultater. Uttaksoversikten viser plassering i egen klasse for hvert løp og gjennomsnittet over løp der løperen har resultat.

## Tester

```powershell
python -m unittest discover -s tests -v
```

MVP-en har ikke trening, økonomi eller kart. Kjør én serverprosess. Hver nettleser har egen sesong, løperdatabase og arkiv, identifisert med en signert informasjonskapsel. Samme nettleser fortsetter sitt spill. En annen nettleser eller enhet, privat nettleservindu eller sletting av informasjonskapsler gir et nytt spill. Neste fase kan gi bedre resultatgrafer, flere konkurranser og finjustering av modellparametere. Ingen automatiske lagforslag er implementert.

Trykk **Spill på nytt** på Dashboard for en ny gjennomspilling med ny tilfeldig seed og gjeldende konfigurasjonsfiler. Forrige sesong arkiveres automatisk.


**Nullstill mitt spill** på Dashboard gjenoppretter eksempeldata, seed 2026 og tomt arkiv for bare din spiller. Handlingen må bekreftes. Nye spillere starter alltid fra denne starttilstanden. Tidligere felles lagringer beholdes, men brukes ikke av nye spillere. Signeringshemmeligheten lagres i SQLite slik at identiteten beholdes etter serveromstart. Behold databasefilen mellom utrullinger.


## Felles løperdatasett i Excel

Rediger `data/runners.xlsx` i Excel. Arket **Runners** har en løper per rad; arket **Veiledning** forklarer kolonnene. Behold kolonnenavnene. `id` og `name` er påkrevd, andre tomme felt bruker modellens standardverdier. Bruk unike ID-er, fiktive løpere og tall mellom 0 og 100 for ferdigheter. `active` kan være TRUE/FALSE eller ja/nei. Formler støttes ikke.

Lagre og lukk filen. Nye spillere og **Nullstill mitt spill** leser filen på nytt uten serveromstart. Eksisterende lagringer endres ikke automatisk. Importen valideres før spillet opprettes eller nullstilles; feil viser radnummer, og en mislykket nullstilling beholder det gamle spillet. Mangler filen, brukes de innebygde eksempeldataene. På Render kan startdatasettet settes som en privat fil.

For Jupyter: `from engine.excel import read_roster_excel; roster = read_roster_excel("data/runners.xlsx")`.


## 10MILA 2027

Spill Damkavlen (7 etapper) og Herrekavlen (10 etapper) fra de nye fanene **10MILA uttak** og **10MILA konkurranse**. Fullfør alle uttaksløpene først. Ta ut ett eller flere lag manuelt og simuler etappevis. Begge stafettene lagres i sesonghistorikken; standardstafetten er fjernet. Se [spillveiledning, formler og kjente begrensninger](docs/10MILA_2027.md). Jaktstart og klyngeløping er tydelig merkede spillmodeller.


## Redigere uttaksloepene

De fem uttaksloepene defineres i `competitions/trials.json`: `name` er navn, `terrain` er ferdighetsprofil (`sprint`, `middle`, `long` eller `night`), `km` er distanse i kilometer og `minutes` er felles referansetid i minutter. Motoren leser programmet i `engine/trials.py`, og simulerer hvert loep med `simulate_trial()` i `engine/racing.py`. Resultatlistene vises separat for damer og herrer, med klassevis plassering og tid bak. Alle uttaksloep maa vaere gjennomfoert foer laguttak bekreftes. Lagre JSON-filen og trykk Spill paa nytt for aa bruke programmet i en ny sesong. Eldre sesonger beholder sine tre opprinnelige loep. Denne veiledningen erstatter tidligere omtale av tre uttaksloep for nye sesonger.


## Hendelser mellom uttaksløpene

Rediger hendelser og valg i `competitions/events.json`. Trykk **Spill på nytt** for å bruke endringene. Se [veiledning og effektmodell](docs/events.md).


Neste hendelse ligger til venstre for Dashboard. Knappen simulerer neste uttaksløp eller bekreftede 10MILA-etappe direkte, og åpner manuelt laguttak når det trengs. Standardstafettens grensesnitt, modell og etappeeditor er fjernet. Gamle lagringer kan fortsatt åpnes; historiske data beholdes, men brukes ikke av 10MILA.


## Hengefaktor på uttaksløp

Hver aktiv NTNUI-løper har 3 % sannsynlighet per uttaksløp for å få 120 sekunder bedre tid. Trekningen er separat og seed-basert per løper og løp. Sluttiden er minst 1 sekund; plassering og tid bak beregnes etter fratrekket. Hengefaktoren gjelder kun uttaksløp, ikke stafetter. Allerede simulerte resultater beholdes.


## Freidigstafetten

Excel-kolonnen `o-kjøkken` (også `o-køkken`) angir kjøkkentilhørighet; internt og i JSON heter feltet `kitchen`. Tom celle betyr ingen deltakelse. Bare aktive NTNUI-løpere deltar. Nye spill og **Nullstill mitt spill** leser det oppdaterte Excel-datasettet. Pågående sesonger endres ikke.

I fanen Freidigstafetten velger spilleren kjøkken og tar ut tre etapper manuelt. Motstanderne er de andre kjøkkenene fra samme sesongdatasett, med lokale seed-baserte tilfeldige uttak. Hvert kjøkken må ha minst tre aktive løpere og bruker tre forskjellige. Kjøkken med færre enn tre aktive løpere kan ikke delta. Damer og herrer kan løpe alle etapper. Uttak og kjøkken låses ved første etappe. Stafetten kan spilles uavhengig av 10MILA og uttaksløpene.

Etappene konfigureres i `competitions/freidig.json` og kopieres ved sesongstart: 5 km / 35 min, 5 km / 35 min, 6 km / 40 min. Dag/mellomdistanseprofilen bruker samme prestasjonsformel som uttaksløp, uten uttaksløpenes særskilte hengebonus. Kilometertallet er distanseinformasjon; referansetiden i minutter ganger 60 er felles utgangspunkt for alle løpere på samme etappe. Sekunder avrundes til heltall, og totaltid er summen av etappetidene. Resultater lagres og arkiveres med sesongen.
