/** Messages from Windar's Python side in Italian, by their English words. `{}` stands for any text. */
export const ITALIAN_MESSAGES: Record<string, string> = {
  // What can be undone
  "Add “{}”": "Aggiunta di “{}”",
  "Change “{}”": "Modifica di “{}”",
  "Delete “{}”": "Eliminazione di “{}”",
  "Complete “{}”": "Completamento di “{}”",
  "Reopen “{}”": "Riapertura di “{}”",
  "Answer to “{}”": "Risposta a “{}”",

  // Sync
  "{} was not saved, so there is nothing to undo.":
    "{}: non è stata salvata, quindi non c’è niente da annullare.",
  "{} was not saved. {}": "{}: non salvata. {}",
  "{} did not accept it.": "{} non l’ha accettata.",
  "{} unavailable": "{} non disponibile",
  "No connection to {}: try again later.": "Nessuna connessione a {}: riprova più tardi.",
  "Attachments need a connection. Remove them to save this event offline.":
    "Gli allegati richiedono una connessione. Rimuovili per salvare questo evento senza rete.",
  "Moving a new event to another calendar needs a connection.":
    "Per spostare un nuovo evento in un altro calendario serve una connessione.",
  "This series has a change waiting to be sent. Change it again once you are back online.":
    "Questa serie ha una modifica in attesa di essere inviata. Modificala di nuovo quando torni in linea.",
  "{} needs you to sign in again": "{}: accedi di nuovo",
  "GitHub needs a new token": "GitHub: serve un nuovo token",
  "GitHub did not accept this token": "GitHub non ha accettato questo token",
  "Windar only reads from GitHub. Open it there to change it.":
    "Windar legge soltanto da GitHub. Aprilo lì per modificarlo.",
  "An event cannot move to another account. Add it there and delete it here.":
    "Un evento non può passare a un altro account. Aggiungilo lì ed eliminalo qui.",
  "Windar cannot move an event to another calendar of this account. Add it there and delete it here.":
    "Windar non può spostare un evento in un altro calendario di questo account. Aggiungilo lì ed eliminalo qui.",
  "Files can only be attached to events of Google Calendar.":
    "Si possono allegare file solo agli eventi di Google Calendar.",
  "Windar asks when guests are free through Google Calendar only.":
    "Windar chiede quando gli invitati sono liberi solo tramite Google Calendar.",
  "Outlook always emails the guests about a change. Save it again and choose to tell them.":
    "Outlook avvisa sempre gli invitati di una modifica. Salva di nuovo e scegli di avvisarli.",
  "iCloud always tells the guests about a change. Save it again and choose to tell them.":
    "iCloud avvisa sempre gli invitati di una modifica. Salva di nuovo e scegli di avvisarli.",
  "Outlook cannot repeat an event this way.": "Outlook non può ripetere un evento in questo modo.",
  "Outlook cannot take back an answer. Answer again instead.":
    "Outlook non può annullare una risposta. Rispondi di nuovo.",
  "Windar cannot change the guests of an iCloud event. Do it on iCloud.com.":
    "Windar non può cambiare gli invitati di un evento di iCloud. Fallo su iCloud.com.",
  "Apple did not accept this. Use an app-specific password, not the one of your Apple Account.":
    "Apple non ha accettato questi dati. Usa una password specifica per l’app, non quella del tuo account Apple.",
  "Give your Apple Account address and an app-specific password":
    "Indica l’indirizzo del tuo account Apple e una password specifica per l’app",
  "{} is already connected.": "{} è già collegato.",
  "This account is no longer connected.": "Questo account non è più collegato.",
  "Disconnect this account and connect it again.": "Scollega questo account e collegalo di nuovo.",
  "This is not an application ID: it looks like {}": "Questo non è un ID applicazione: ha la forma {}",
  "Microsoft sign-in was not completed": "L’accesso a Microsoft non è stato completato",
  "The administrator of your work or school has to approve Windar first.":
    "L’amministratore della tua azienda o scuola deve prima approvare Windar.",
  "GitHub sign-in was not completed": "L’accesso a GitHub non è stato completato",
  "GitHub gave no code to sign in with": "GitHub non ha dato un codice per accedere",
  "Todoist sign-in was not completed": "L’accesso a Todoist non è stato completato",
  "The Todoist sign-in is already open in your browser": "L’accesso a Todoist è già aperto nel browser",
  "Todoist sign-in expired": "L’accesso a Todoist è scaduto",
  "Windar needs to change your tasks too. Sign in again and choose full access.":
    "Windar deve poter anche modificare le tue attività. Accedi di nuovo e scegli l’accesso completo.",
  "This copy of Windar needs a key of your own to sign in.":
    "Questa copia di Windar richiede una tua chiave per accedere.",
  "Windar needs permission to see and change your events. Sign in again and leave it ticked.":
    "Windar ha bisogno del permesso di vedere e modificare i tuoi eventi. Accedi di nuovo e lascialo selezionato.",
  "Windar needs permission to see the list of your calendars. Sign in again and leave it ticked.":
    "Windar ha bisogno del permesso di vedere l’elenco dei tuoi calendari. Accedi di nuovo e lascialo selezionato.",
  "Microsoft sign-in expired": "L’accesso a Microsoft è scaduto",
  "iCloud did not say where the calendars are": "iCloud non ha indicato dove sono i calendari",
  "{} answered with something unexpected": "{} ha dato una risposta inattesa",
  "{} answered with an unexpected address": "{} ha risposto con un indirizzo inatteso",
  "Events of a calendar link cannot be changed":
    "Gli eventi di un link di calendario non si possono modificare",
  "A change made offline could not be read and was not saved.":
    "Una modifica fatta senza rete non era leggibile e non è stata salvata.",
  "The {} of this {} changed elsewhere in the meantime. Close this form and open it again to see the latest version.":
    "Nel frattempo questo elemento è stato modificato altrove. Chiudi il modulo e riaprilo per vedere l’ultima versione.",
  "This item changed elsewhere in the meantime. Close this form and open it again.":
    "Nel frattempo questo elemento è stato modificato altrove. Chiudi il modulo e riaprilo.",

  // Google Calendar
  "Google sign-in is already open in the browser": "L’accesso a Google è già aperto nel browser",
  "Cannot reach Google to finish the sign-in": "Impossibile raggiungere Google per completare l’accesso",
  "This event changed elsewhere in the meantime.": "Nel frattempo questo evento è stato modificato altrove.",
  "This event no longer repeats. Close this form and open it again.":
    "Questo evento non si ripete più. Chiudi il modulo e riaprilo.",
  "This event repeats in a way Windar cannot move to another day. Change this event only, or move the series in Google Calendar.":
    "Questo evento si ripete in un modo che Windar non può spostare a un altro giorno. Modifica solo questo evento, o sposta la serie in Google Calendar.",
  "This event was deleted elsewhere, so it cannot be changed.":
    "Questo evento è stato eliminato altrove, quindi non si può modificare.",
  "This event was deleted elsewhere.": "Questo evento è stato eliminato altrove.",
  "This event was deleted or declined elsewhere, so it cannot be changed.":
    "Questo evento è stato eliminato o rifiutato altrove, quindi non si può modificare.",
  "You are not invited to this event.": "Non sei tra gli invitati a questo evento.",
  "Google Drive did not start the upload": "Google Drive non ha avviato il caricamento",
  "{} is larger than {} MB": "{} supera {} MB",
  "Put the OAuth client file at {}": "Metti il file client OAuth in {}",

  // Todoist
  "This task already has a later date, so it was not completed.":
    "Questa attività ha già una data successiva, quindi non è stata completata.",
  "This task was completed or deleted, so it cannot be changed.":
    "Questa attività è stata completata o eliminata, quindi non si può modificare.",
  "This task was deleted elsewhere, so it cannot be changed.":
    "Questa attività è stata eliminata altrove, quindi non si può modificare.",
  "This task's repetition is not written in English: remove its time in Todoist, or choose the repetition again here.":
    "La ripetizione di questa attività non è scritta in inglese: togli l’ora in Todoist, o scegli di nuovo la ripetizione qui.",
  "Todoist did not save the task: {}": "Todoist non ha salvato l’attività: {}",

  // Links and files
  "Calendar links are not available": "I link di calendari non sono disponibili",
  "Give the calendar a name and a color": "Dai al calendario un nome e un colore",
  "Use an http(s) or webcal link": "Usa un link http(s) o webcal",
  "This link has no host": "Questo link non ha un indirizzo valido",
  "This calendar is too large": "Questo calendario è troppo grande",
  "There are no events to export in these days.": "Non ci sono eventi da esportare in questi giorni.",
  "There are too many templates: delete one first.": "Ci sono troppi modelli: prima eliminane uno.",
  "Templates are not available": "I modelli non sono disponibili",
  "To see when guests are free, disconnect Google Calendar and connect it again.":
    "Per vedere quando gli invitati sono liberi, scollega Google Calendar e ricollegalo.",
  "{} could not be saved": "Impossibile salvare {}",
  "The link of {} is missing: add it again": "Manca il link di {}: aggiungilo di nuovo",
  "{} is not a valid iCal calendar": "{} non è un calendario iCal valido",
  "{} could not be opened": "Impossibile aprire {}",
  "{} has more than {} events: add it as a calendar link instead":
    "{} ha più di {} eventi: aggiungilo come link di calendario",
  "Open the file again": "Apri di nuovo il file",
  "Choose at least one event": "Scegli almeno un evento",
  "An attachment is no longer available: add it again":
    "Un allegato non è più disponibile: aggiungilo di nuovo",

  // Photos
  "Reading photos is not available": "La lettura delle foto non è disponibile",
  "Choose the photo again": "Scegli di nuovo la foto",
  "No event or task found in this photo": "Nessun evento o attività in questa foto",
  "This photo is too large (50 MB at most)": "Questa foto è troppo grande (massimo 50 MB)",
  "Windar cannot open HEIC photos. Save the photo as JPG and choose that file":
    "Windar non può aprire le foto HEIC. Salva la foto in JPG e scegli quel file",
  "Windar cannot open this file as a photo": "Windar non riesce ad aprire questo file come foto",
  "This is not a Claude API key": "Questa non è una chiave API di Claude",
  "This API key cannot use Claude Opus 5.6": "Questa chiave API non può usare Claude Opus 5.6",
  "Your Claude Console account has no credit left": "Il tuo account Claude Console ha esaurito il credito",
  "Claude is not available right now. Try again in a minute":
    "Claude non è disponibile adesso. Riprova tra un minuto",
  "Claude is receiving too many requests. Try again in a minute":
    "Claude sta ricevendo troppe richieste. Riprova tra un minuto",
  "Could not reach Claude. Check your connection and try again":
    "Impossibile raggiungere Claude. Controlla la connessione e riprova",

  // Settings
  "Settings are not available": "Le impostazioni non sono disponibili",
  "This setting is not valid": "Questa impostazione non è valida",
  "{} is already used by another program": "{} è già usato da un altro programma",
  "config.toml has a mistake, so nothing was saved: {}":
    "config.toml contiene un errore, quindi non è stato salvato nulla: {}",
  "config.toml could not be changed safely: set {} in it by hand":
    "Non è sicuro modificare config.toml da qui: imposta a mano {}",
  "Only Google Calendar and meeting links can be opened":
    "Si possono aprire solo i link di Google Calendar e delle riunioni",
  "The {} details are not valid": "Dati non validi",
};
