# 0002 – Viste e colonne della piattaforma si possono citare

Data: 2026-12-21
Stato: accettato

## Contesto

RNF-003 e la regola "Nulla di un ente nel repository" del `CLAUDE.md` vietano in codice, test,
esempi e documenti credenziali, client OAuth, id di progetto, id di community, nomi di campi e
indirizzi reali. Finora il pacchetto ha conosciuto solo forme generiche: lo schema del nome delle
viste per community (`DATAMART_COMM<id>_POST_M`) e quello delle colonne dei campi
(`id_<id>_<nome>`, `wf_<id>_<nome>`), con valori finti nei test (spec 04).

La spec 10 (RF-012) introduce le letture tipizzate sulle viste globali del datamart, a partire da
quella dei task. Un modello esplicito deve conoscere il nome della vista e delle sue colonne, e
quelli delle viste di utenti, gruppi e stati dei post da cui prende community e nomi. Sono viste
fornite dalla piattaforma Interacta, con gli stessi nomi presso ogni cliente: non sono dati
dell'ente. Il testo di RNF-003 ("nomi di campi … reali") però non distingue, e letto alla lettera
vieterebbe anche questi nomi.

## Decisione

I nomi delle viste globali fornite dalla piattaforma e delle loro colonne, uguali per ogni
cliente, si possono scrivere in codice, test, esempi e documentazione.

Restano vietati, come prima:

- nomi di progetto e di dataset;
- id di community e nomi delle viste per community con un id reale;
- id e nomi dei campi di un ente, cioè le colonne `id_<id>_<nome>` e `wf_<id>_<nome>` delle viste
  per community, che vengono dalle definizioni dei post dell'ente;
- credenziali, client OAuth, indirizzi;
- qualunque valore letto dal datamart: id, nomi, email, titoli, date.

Nei test le righe restano finte e riconoscibili anche quando le colonne hanno i nomi reali della
piattaforma.

## Alternative considerate

- Nomi reali solo nel codice, nomi finti in test e documenti: i test non proverebbero la
  corrispondenza tra modello e vista, cioè proprio ciò che può rompersi quando la piattaforma
  cambia una colonna; la documentazione non potrebbe dire da quale vista viene un campo.
- Corrispondenza colonna → campo dichiarata nel repository dei contenuti dell'ente: il pacchetto
  resterebbe senza nomi, ma ogni ente dovrebbe riscrivere la stessa mappa per viste uguali per
  tutti, e il modello tipizzato non sarebbe più del pacchetto.

## Conseguenze

- PRD: RNF-003 precisa che nomi di viste e colonne della piattaforma si possono citare e quali
  nomi restano vietati; riga nella storia del documento.
- `CLAUDE.md`: la regola "Nulla di un ente nel repository" e la voce della checklist su RNF-003
  dicono la stessa cosa.
- Spec 10: modello, test e documentazione usano i nomi reali della vista dei task e delle viste
  collegate, con valori finti.
- Le spec successive di RF-012 (post, storico degli stati) seguono la stessa regola.
- Diventa necessario distinguere, in revisione, una vista della piattaforma da una dell'ente: nel
  dubbio (per esempio una vista del dataset personalizzato) il nome resta fuori.
