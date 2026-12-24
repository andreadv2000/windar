<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/design/app-icon-dark.svg">
  <img src="docs/design/app-icon-light.svg" width="96" alt="Icona di Windar">
</picture>

# Windar

**Un calendario per Windows 11 che vive anche sul desktop.**

Google Calendar, Outlook, iCloud e Todoist insieme, in un'app completa e in un widget sempre visibile.

[English](README.md)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/cover-dark.webp">
  <img src="docs/images/cover-light.webp" alt="La finestra principale di Windar nella vista Settimana, con il widget accanto">
</picture>

## Cosa fa

- Mostra più account insieme e permette di creare, spostare ed eliminare gli eventi.
- Tiene un widget sul desktop, visibile anche con Win+D.
- Offre le viste giorno, 3 giorni, settimana lavorativa, settimana, mese, anno e agenda.
- Capisce frasi come "Pranzo con Anna domani alle 13".
- Affianca le attività di Todoist agli eventi: trascinale su un giorno per pianificarle.
- Funziona anche senza connessione e invia le modifiche quando torna.
- È in italiano e in inglese, con tema chiaro e scuro.

## Installazione

La prima versione pronta non è ancora uscita: quando ci sarà, troverai l'installer nella pagina
[Releases](https://github.com/andreadv2000/windar/releases). Nel frattempo puoi
[crearlo dal codice](docs/development.md#build-the-installer) (guida in inglese).

1. Avvia `Windar-Setup-<versione>.exe`. Non servono i permessi di amministratore.
2. L'installer non è ancora firmato, quindi Windows può mostrare "PC protetto da Windows". Se hai preso il
   file da questa pagina, scegli **Ulteriori informazioni › Esegui comunque**.
3. Apri il menu in alto a sinistra, scegli **I miei calendari** e collega un servizio seguendo la guida.

Serve Windows 11 a 64 bit. Per Google e Microsoft devi creare una tua chiave: la guida nell'app ti
accompagna. I collegamenti a Outlook e iCloud sono in beta, provati finora solo con servizi simulati.

## Privacy

Windar non ha un proprio server, non ha pubblicità e non raccoglie dati sull'uso. Comunica solo con i servizi
che colleghi, con OpenStreetMap quando cerchi un luogo, con Open-Meteo se scegli una città per il meteo
(riceve il nome che cerchi, le coordinate della città e il fuso orario, mai i tuoi eventi) e con Anthropic se
usi la lettura delle foto, che è facoltativa.

Il meteo è di [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)),
con le città di [GeoNames](https://www.geonames.org/), ed è gratuito solo per uso non commerciale.

Accessi, password e link privati restano in Gestione credenziali di Windows. La chiave Google, le
impostazioni e la copia degli eventi per l'uso senza connessione sono file nella tua cartella utente, che
Windar non cripta.

## Aiuto

- [Guida completa](docs/user-guide.md) e [collegamento degli account](docs/connect-accounts.md) (in inglese).
- Se qualcosa non funziona, [apri una segnalazione](https://github.com/andreadv2000/windar/issues). Prima di
  allegare il log, rileggilo.

## Licenza

[MIT](LICENSE) © 2026 Andrea Di Vincenzo. Windar è un progetto indipendente, non affiliato a Google,
Microsoft, Apple, Doist, Moodle o Anthropic.
