# Hendelser mellom uttaksløpene

Rediger **competitions/events.json** for å endre de fiktive hendelsene.
Trykk **Spill på nytt** for å lese endringene inn i en ny sesong. Eksisterende
sesonger beholder sin hendelsesbase. Eldre lagringer uten hendelsesbase
fortsetter som tidligere; start en ny sesong for å aktivere systemet.

Etter hvert uttaksløp trekkes en hendelse. Spilleren må velge før neste
løp eller laguttaket til 10MILA. Popupen kommer tilbake ved gjenåpning.
Valget lagres og kan ikke brukes to ganger. Historikken vises under Uttaksløp.

## Legg til en hendelse

Kopier et helt objekt i JSON-listen og endre:

- `id`: unik hendelses-ID.
- `title`: overskrift.
- `text`: beskrivelse; `{runner}` erstattes med den uttrukne løperens navn.
- `target`: `runner` for en tilfeldig aktiv NTNUI-løper, `team` for hele den aktive NTNUI-stallen.
- `weight`: positiv relativ trekksjanse (standard 1). 2 gir dobbelt så stor
  sjanse som 1 blant hendelsene som fortsatt kan trekkes.
- `choices`: minst to valg. Hvert valg har unik `id` innen hendelsen,
  `label` (knappetekst), `result` (rapport i historikken) og `effects`.
  Knappetekst og resultat kan bruke de samme plassholderne som beskrivelsen.
- `effects`: endringer i poeng for `form`, `fatigue`, `confidence`,
  `running` (løpsstyrke), `sprint` (sprintferdighet), `technique` (o-teknikk)
  og `night` (nattferdighet).
  Positive tall øker verdien, negative reduserer den. Andre stats avvises.

Eksempel på ett valg:

```json
{
  "id": "rest",
  "label": "Gi en ekstra hviledag",
  "result": "Hvilen gir mer overskudd.",
  "effects": {"fatigue": -12, "form": -0.5}
}
```

Hendelser trekkes uten gjentakelser til hele basen er brukt opp. Deretter
starter et nytt trekksett. Ny gjennomspilling får ny tilfeldig sesongseed.
Samme seed, base og valg gjenskaper samme forløp. Både hendelsen og eventuell
løper trekkes med lokale RNG-er, uavhengig av løpssimuleringens trekninger.

## Modell og enheter

Effekter gjelder umiddelbart resten av sesongen. Tidligere resultater endres
aldri. Hendelser kan endre løpsstyrke, sprintferdighet, o-teknikk og
nattferdighet i sesongens øyeblikksbilde. Databasen for neste sesongs løperstall endres ikke.
Ingen automatisk belastningsøkning, restitusjon eller tidsbegrensning er lagt til.
Verdier avgrenses til form [-15,15], fatigue [-50,100] og confidence, running, sprint, technique og night [0,100].
Hvile kan senke fatigue under 0. Negative verdier betyr overskudd. Ved fatigue −50 gir formelen
2 ekstra evnepoeng, tilsvarende 1,2 % av referansetiden før gulvet i tidsfaktoren.

Eksisterende prestasjonsformel er beholdt:
`evne += form + (confidence - 50) * 0.02 - fatigue * 0.04`.
Ett ekstra evnepoeng reduserer ren løpstid med 0,6 % av felles referansetid
før gulvet i tidsfaktoren. Sluttider avrundes til hele sekunder.
Effektene gjelder uttaksløp og 10MILA. Ustartede 10MILA-
øyeblikksbilder oppdateres ved valg; startet konkurranse beholder sine verdier.
Manageren ser hendelsens tekst og valg.

JSON valideres ved opprettelse av ny sesong. Ikke bruk kommentarer eller
komma etter siste element. Test med `python -m unittest discover -s tests -v`.


## Hendelser med to løpere

Bruk `"target": "pair"` for å trekke to forskjellige aktive NTNUI-løpere.
Se hendelsen `training_pair` i `competitions/events.json` som mal.
`{runner1}` og `{runner2}` erstattes med hvert sitt navn i beskrivelsen;
`{runner}` viser begge navnene samlet. Valgets `effects` gjelder likt for
begge løpere. Trekningen lagres, slik at sideoppdatering beholder paret.
Har stallen færre enn to aktuelle løpere, utelates parhendelser fra
trekningen. Hvis bare parhendelser finnes, kommer ingen hendelse den runden.


## Hendelser med O-kjøkken

Sett `"target": "kitchen"` og bruk `{kitchen}` i beskrivelsen eller i valgets
`result` for å vise navnet på det trukne kjøkkenet. Alle kjøkken med minst
én aktiv NTNUI-løper har lik trekksjanse, uavhengig av størrelse.
Valgets effekter gjelder alle aktive NTNUI-løpere på kjøkkenet i sesongen.
Uten aktuelle kjøkken utelates slike hendelser fra trekningen.

## Før Freidigstafetten

Etter valg av O-kjøkken trekkes én valgfri hendelse fra sesongens
hendelser med `"target": "kitchen"`. Trekningen bruker egen seed og
vektene i hendelsesbasen. Hendelser som allerede dukket opp etter et
uttaksløp, utelates så lenge det finnes andre kandidater.

Valget påvirker alle aktive NTNUI-løpere fra valgt O-kjøkken i
Freidigstafettens øyeblikksbilde. Effektene bruker de samme poenggrensene
som uttakshendelsene. Hvis spilleren bytter kjøkken før start, følger
hendelsen og valget med til det nye kjøkkenet. Første etappe avslutter
muligheten til å svare.

## O-teknikk og nattferdighet

Bruk for eksempel:

```json
"effects": {"technique": 2, "night": 3, "fatigue": 4}
```

Dette gir hver berørt løper 2 poeng o-teknikk, 3 poeng nattferdighet
og 4 poeng belastning. Negative verdier reduserer ferdighetene.
Ferdighetene avgrenses til 0–100 og gjelder resten av sesongen, inkludert
framtidige stafettprestasjoner. O-teknikk påvirker fart og bomrisiko;
nattferdighet brukes der løypens profil vektlegger natt. Ingen endring
i selve prestasjonsformlene er gjort. Endringer i hendelsesfilen leses
inn ved ny sesong. Eksempel: bytt `"form": 0.1` til `"night": 1` i
`reven` / `rev_1` dersom Nattreven skal gi ett poeng nattferdighet.
