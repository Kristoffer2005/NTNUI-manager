# Utviklingsprinsipper

- Python er hovedspråk. NiceGUI håndterer bare presentasjon og brukerhandlinger.
- `engine/` har ingen NiceGUI-avhengighet og kan importeres i Jupyter.
- Datamodeller, randomisering, løpssimulering, uttaksvalidering, sesong og SQLite er tydelig navngitte funksjoner/klasser. Del i flere filer når omfanget øker.
- Dokumenter formler, enheter og modellendringer. Sekunder er heltall; total er sum av etappetider.
- Bruk lokale seed-baserte RNG-er, aldri global random eller Python hash som seed.
- Samme løype har samme referansetid for alle deltakere.
- Ingen løper kan brukes mer enn én gang; aktive NTNUI-løpere og etappens klassekrav valideres i motoren.
- Uttak er manuelt. Managergrensesnittet viser resultater; administrasjon viser eksakte ferdigheter.
- Sesongdata er øyeblikksbilder. Databaseendringer gjelder neste sesong.
- Kun fiktive eksempeldata. Ikke hardkod ekte stafettregler.
- Kjør `python -m unittest discover -s tests -v` etter motorendringer.
