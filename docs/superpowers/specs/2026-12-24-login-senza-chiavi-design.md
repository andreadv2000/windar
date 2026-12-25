# Login senza chiavi: progetto

Stato: bozza da approvare. Data: 24 dicembre 2026. Nessuna modifica al codice è stata fatta.

## Obiettivo

Chi installa Windar preme "Accedi con Google" o "Accedi con Microsoft", approva nel browser e vede i propri
eventi. Non deve più creare progetti, chiavi o registrazioni.

Perché: Windar va distribuito al pubblico, e oggi la configurazione di Google e Outlook richiede passaggi da
sviluppatore.

**È riuscito se** una persona che non conosce Google Cloud né Azure collega il proprio calendario senza guida.

### Fa parte del progetto

- Login con un clic per Google e Microsoft, con una registrazione unica di Windar.
- Una prova tecnica del login di Todoist e, se riesce, il suo pulsante.
- Sito statico con homepage e privacy policy; verifica dell'app da parte di Google.
- Meno richieste a Google, perché la quota diventa comune a tutti gli utenti.

### Non ne fa parte

- Un account Windar, un server, la sincronizzazione delle impostazioni tra PC.
- Login con un clic per iCloud e per la lettura delle foto con Claude.
- Firma dell'installer e aggiornamenti automatici: servono prima del lancio, ma sono un progetto separato.
- Verifica dell'editore presso Microsoft: rimandata.

### Non deve succedere

- Eventi o token degli utenti che passano da un sistema del proprietario di Windar.
- Account già collegati che smettono di funzionare dopo l'aggiornamento.
- Chiavi di Windar pubblicate nel repository.

## Strade considerate

| Strada | Pro | Contro |
|---|---|---|
| **1. Solo app, senza server (scelta)** | Nessun costo di gestione; i dati restano tra il PC e i servizi | Il segreto Google è estraibile dall'app; quota comune |
| 2. App più funzione cloud per lo scambio dei codici | Il segreto resta fuori dall'app | I token passano dalla funzione; va mantenuta e dichiarata nella privacy policy |
| 3. Backend con account Windar | Permette sincronizzazione e abbonamenti | Responsabilità sui token di tutti; costi; sproporzionato per i soli login |

La strada 1 basta perché Google e Microsoft prevedono app desktop senza segreto riservato. La strada 2 si
riconsidera solo per Todoist, se la prova fallisce, e con una nuova decisione.

## Come funziona

La registrazione identifica **l'app** ed è uguale per tutti. Il login identifica **la persona**: produce un
token valido solo per il suo account, conservato in Windows Credential Manager sul suo PC.

1. L'utente preme "Accedi con Google".
2. Si apre il browser sulla pagina di Google, dove sceglie l'account e approva.
3. Google rimanda il browser a un indirizzo locale su cui Windar è in ascolto.
4. Windar ottiene il token, lo salva e carica gli eventi.

Il codice fa già i passaggi 2-4 (`services/google_auth.py`, `services/microsoft.py`): cambia da dove arriva
l'identificativo dell'app.

## Cosa vede l'utente

| Servizio | In "I miei calendari" |
|---|---|
| Google | Pulsante di accesso e poche righe sui permessi richiesti |
| Outlook | Pulsante di accesso e una nota: con account aziendali o scolastici può servire l'amministratore |
| Todoist | Pulsante, se la prova riesce; altrimenti la guida attuale per il token |
| iCloud | Guida attuale, password specifica per app |
| Moodle e link iCal | Guida attuale |
| Foto con Claude | Richiesta della chiave, come oggi |

"Usa una chiave tua" resta per Google e Outlook come opzione avanzata: un link alla documentazione, il pulsante
per scegliere il file Google e il campo per l'ID Microsoft. I passaggi completi stanno in
`docs/connect-accounts.md`. I testi sono in inglese e in italiano.

Errori da spiegare in modo chiaro:

- **Login chiuso o rifiutato:** si può riprovare, e nulla cambia negli altri account.
- **Permesso indispensabile non concesso:** l'account non viene collegato, e Windar dice quale permesso manca.
  Per Google sono indispensabili `calendar.events` e `calendar.calendarlist.readonly`.
- **Permesso facoltativo non concesso:** l'account funziona. Senza `drive.file` non si allegano file, senza
  `calendar.freebusy` non si vedono gli orari occupati degli invitati.
- **Approvazione dell'amministratore richiesta (Microsoft):** Windar lo dice, invece di un errore generico.
- **Accesso scaduto o revocato:** Windar chiede di accedere di nuovo e continua a mostrare gli eventi salvati.

## Regole per le chiavi

1. **Account già collegati:** continuano con la chiave con cui sono nati. Un token vale solo per l'app che lo ha
   ottenuto, quindi Windar non cambia mai chiave a un account esistente.
2. **Nuovi account:** usano la registrazione di Windar, salvo che l'utente scelga la propria.
3. **Secondo account Google:** oggi copia la chiave del primo. Deve invece usare quella di Windar, perché una
   chiave per uso personale vale solo per chi l'ha creata.
4. **Passare dalla chiave propria a quella di Windar:** l'utente scollega l'account e accede di nuovo.
5. **Primo account Google:** `client_secret.json` presente significa chiave propria; assente, chiave di Windar.
   Se quell'account si scollega e l'utente sceglie l'accesso normale, il vecchio file non deve essere usato.
6. **Microsoft:** l'ID usato resta salvato insieme all'account, come oggi.

### Dove stanno le chiavi di Windar

- In un file locale escluso da git. `scripts/build.ps1` lo include nell'app distribuita.
- La build destinata al pubblico si ferma se il file manca o contiene le chiavi di prova.
- Chi compila dal codice senza quel file vede solo l'opzione con la chiave propria.
- L'ID Microsoft non è segreto. Il segreto Google dell'app desktop è estraibile, e Google stesso considera
  queste app incapaci di custodirlo: tenerlo fuori dal repository riduce gli abusi, non li impedisce.

## Registrazioni

Le crea il proprietario di Windar con i propri account.

### Google

- Due progetti: uno di prova e uno pubblico, ciascuno con un client "Desktop app".
- API da attivare: Google Calendar e Google Drive.
- Permessi, gli stessi di oggi: `calendar.events`, `calendar.calendarlist.readonly`, `calendar.freebusy`,
  `drive.file`. Vanno considerati definitivi prima della richiesta di verifica.
- `drive.file` è classificato da Google come non sensibile. La classe degli altri si legge nella pagina Data
  Access della console e va controllata lì prima della richiesta.

### Microsoft

- Registrazione in un tenant Entra, con un account di lavoro o scuola di quel tenant: un'app registrata con un
  account Microsoft personale non potrà essere verificata in futuro.
- Account ammessi: qualsiasi tenant Entra e account Microsoft personali. Client pubblico, senza segreto.
- Ritorno: `http://localhost`, tra le applicazioni desktop. Permessi: `offline_access`, `User.Read`,
  `Calendars.ReadWrite`.
- Al lancio si dichiarano supportati gli account personali. Le organizzazioni possono bloccare app di editori
  non verificati.

### Todoist: prova prima di decidere

La documentazione prevede client senza segreto con PKCE, ma indica `localhost` solo "for testing". La prova deve
rispondere a tre domande:

1. Il ritorno a un indirizzo locale funziona, e con una porta qualsiasi o solo con una fissa?
2. Una sola registrazione può servire tutti gli utenti?
3. Il rinnovo dell'accesso funziona? I token durano un'ora e ogni rinnovo sostituisce il precedente.

Se una risposta è no, resta il token manuale. Se si procede, prima del lancio conviene chiedere conferma a
Todoist sull'uso di `localhost` in produzione.

## Sito e privacy policy

Due pagine statiche sullo stesso dominio, di proprietà del titolare e verificato in Google Search Console:

- **Homepage:** che cos'è Windar, a cosa servono i dati richiesti, link al download e alla privacy policy.
- **Privacy policy:** quali dati legge, perché, dove restano, a chi vengono inviati, come revocare l'accesso e
  cancellarli, un contatto. Deve corrispondere a ciò che fa l'app e dichiarare il rispetto delle regole di
  Google sull'uso dei dati degli utenti.

La bozza della privacy policy va riletta e approvata dal proprietario, che ne è responsabile.

## Verifica di Google

Serve per togliere l'avviso "app non verificata" e il limite di 100 nuovi utenti. Occorrono:

- dominio verificato, homepage e privacy policy pubbliche;
- una motivazione scritta per ogni permesso sensibile;
- un video su YouTube, "non in elenco", che mostra il login e l'uso di ogni permesso.

Google indica fino a 10 giorni, ma i tempi possono allungarsi. La data di lancio non va annunciata prima
dell'esito.

## Quota e aggiornamenti

La quota di Google Calendar è di 10.000 richieste al minuto per progetto. Oggi ogni aggiornamento, ogni 5
minuti, fa una richiesta per l'elenco dei calendari e di solito una per ogni calendario visibile. Con 5
calendari il massimo teorico è circa 8.300 utenti collegati insieme; la stima prudente è 4.000.

Cambiamenti:

- con il PC bloccato o inattivo, un aggiornamento ogni 15 minuti; al ritorno dell'utente, subito;
- elenco dei calendari riletto una volta all'ora, all'aggiornamento manuale e quando si collega un account;
- un piccolo ritardo casuale, per evitare che molti PC chiedano nello stesso istante;
- quando Google limita le richieste, attese crescenti prima di riprovare.

Il piano standard di Google non genera costi: oltre il limite rallenta. Per quote maggiori serve il piano
superiore, che dal 1° aprile 2027 si paga oltre 1 milione di richieste al giorno.

## Ordine dei lavori

| Fase | Chi | Finita quando |
|---|---|---|
| 1. Dominio, homepage, privacy policy | Proprietario; testi e pagine preparati da Claude | Le pagine sono pubbliche e il dominio è verificato |
| 2. Registrazioni Google e Microsoft; prova di Todoist | Proprietario, guidato; prova fatta da Claude | Esistono le chiavi di prova e l'esito su Todoist è scritto |
| 3. Modifiche all'app | Claude | I test passano e il login funziona con le chiavi di prova |
| 4. Beta con meno di 100 persone | Proprietario | Google e Outlook provati con account veri |
| 5. Richiesta di verifica a Google | Proprietario; testi e scaletta del video da Claude | Google approva |
| 6. Rilascio pubblico | Proprietario | Installer con chiavi pubbliche, documentazione aggiornata |

Le fasi 1 e 2 possono procedere insieme. Le guide Google attuali restano visibili nell'app fino all'esito della
verifica, perché la chiave propria è l'alternativa per chi resta fuori dai 100 posti.

La beta consuma i 100 posti del progetto con cui si accede: va fatta con il progetto di prova. Al
rilascio chi ha partecipato deve accedere di nuovo a Google, perché cambia il progetto: va detto in anticipo.

## Come si verifica

**Test automatici**, con servizi simulati:

- un account esistente con chiave propria continua a rinnovare l'accesso con quella chiave;
- un nuovo account usa la chiave di Windar, anche se il primo account ne ha una propria;
- senza chiavi di Windar compare solo l'opzione con la chiave propria;
- permesso indispensabile mancante: l'account non viene salvato; facoltativo mancante: l'account funziona;
- il segreto e i token non compaiono nei log;
- la frequenza degli aggiornamenti cambia con il PC inattivo e dopo un rifiuto per quota.

**Prove manuali**, con account veri: Gmail, Google Workspace, Outlook.com e, se disponibile, Microsoft 365;
due account Google insieme; revoca dell'accesso dal sito del servizio; aggiornamento da una versione con chiave
propria; installazione su un PC pulito.

## Documentazione da aggiornare al rilascio

- `README.md`: tabella dei servizi, limiti noti, link alla privacy policy.
- `docs/connect-accounts.md`: prima l'accesso con un clic, poi la chiave propria.
- `docs/development.md`: come compilare con e senza le chiavi di Windar.

## Rischi

| Rischio | Risposta |
|---|---|
| Google chiede correzioni o tarda | Beta entro 100 utenti; chiave propria come alternativa |
| Qualcuno estrae e abusa della chiave Google | Controllare l'uso nella console; sostituire la chiave, sapendo che tutti dovranno accedere di nuovo |
| Quota superata | Aggiornamenti più radi; poi il piano superiore |
| Aziende e scuole bloccano Outlook | Nota nell'app; verifica dell'editore in seguito |
| Un login si rompe dopo il lancio | Aggiornamenti automatici, dal progetto separato, prima del rilascio |

## Decisioni aperte

1. **Dominio:** quale usare. Blocca la fase 1.
2. **Windar gratuito:** il documento lo presuppone, ma non è confermato. Se diventa commerciale, il meteo di
   Open-Meteo richiede il piano a pagamento.
3. **Tenant Entra:** se il proprietario ne ha già uno utilizzabile o va creato.

## Scelte proposte da Claude, da controllare

- Aggiornamento ogni 15 minuti con PC inattivo ed elenco dei calendari una volta all'ora.
- Due progetti Google separati, prova e pubblico.
- Account Google collegato anche senza i permessi facoltativi.
- Il secondo account Google usa la chiave di Windar, non più quella del primo.
- Verifica dell'editore Microsoft rimandata a dopo il lancio.

## Fonti

Consultate il 24 dicembre 2026:

- [Google: login per app desktop](https://developers.google.com/identity/protocols/oauth2/native-app)
- [Google: verifica dei permessi sensibili](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification)
- [Google: app non verificate](https://support.google.com/cloud/answer/7454865)
- [Google: permessi di Drive](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)
- [Google: quote di Calendar](https://developers.google.com/workspace/calendar/api/guides/quota)
- [Microsoft: verifica dell'editore](https://learn.microsoft.com/en-us/entra/identity-platform/publisher-verification-overview)
- [Microsoft: tipi di client](https://learn.microsoft.com/en-us/entra/identity-platform/msal-client-applications)
- [Todoist: autorizzazione](https://developer.todoist.com/api/v1/authorization.md)
