# 0001 – Colonne nascoste e tetto alle righe: il file del profilo fa da minimo

Data: 2026-12-14
Stato: accettato

## Contesto

RF-001 fissa per tutti i campi del profilo la stessa precedenza, come in `pynteracta`: valore
predefinito < file < variabile d'ambiente `PYNTERACTA_DTM_<CAMPO>` < opzione globale della CLI
(o override passato da Python). Ogni livello sostituisce quello sotto.

La spec 05 ha aggiunto al profilo `max_rows`, il tetto alle righe mostrate a video da `query` e
`preview`, e `hidden_columns`, le colonne che l'anteprima non legge né mostra. Servono a RNF-008:
quando lo strumento è usato da un agente, le righe mostrate arrivano al modello (PRD §6). Con la
precedenza di RF-001, chi lancia il comando può annullarli:

- `--hidden-columns ""` o `PYNTERACTA_DTM_HIDDEN_COLUMNS=,` sostituiscono l'elenco del file con
  uno vuoto, e le colonne nascoste ricompaiono;
- l'opzione globale `--max-rows` o la variabile alzano il tetto oltre il valore del file.

L'agente sceglie da sé gli argomenti dei comandi, quindi è proprio lui che può farlo. La spec 05
si contraddiceva: le sue Decisioni dicono che "il limite lo decide chi configura il profilo,
l'agente non lo scavalca", il criterio 05-C14 chiede la precedenza di RF-001 anche per questi due
campi. La revisione del codice della spec 05 l'ha segnalato.

## Decisione

Per `hidden_columns` e `max_rows` la variabile d'ambiente e l'opzione globale (o l'override da
Python) possono solo rendere il limite più stretto, mai più largo:

- `hidden_columns` effettivo è l'**unione** degli elenchi dati dal file, dalla variabile e
  dall'opzione, senza doppioni e senza distinguere maiuscole e minuscole. Variabile e opzione
  aggiungono colonne; non ne tolgono, e un valore vuoto non cambia nulla.
- `max_rows` effettivo è il **minimo** tra il valore del file (o il predefinito 100, se il file
  non lo imposta) e quelli della variabile e dell'opzione. Variabile e opzione lo abbassano; per
  alzarlo oltre 100 serve il file (`config set max_rows`).

Il file del profilo resta l'unico punto in cui si allentano. Per gli altri campi la precedenza di
RF-001 non cambia. Il `--max-rows` dei comandi `query` e `preview` continua a poter solo
abbassare.

È un guardrail contro l'esposizione per sbaglio o per scorciatoia, non una barriera di
sicurezza: chi può lanciare comandi può ancora riscrivere il profilo con `config set`, scegliere
un altro file o profilo con `--config-file` e `--profile`, o leggere le colonne con una `query`
libera, a cui `hidden_columns` non si applica (spec 05). La documentazione lo dice.

## Alternative considerate

- Togliere variabile e opzione globale per i due campi, lasciando solo il file: chiude la stessa
  strada, ma toglie la possibilità di aggiungere colonne nascoste o abbassare il tetto per un
  solo comando, e sul server, dove spesso si usano solo variabili, i due campi non si potrebbero
  più impostare.
- Lasciare la precedenza di RF-001 e dichiarare i due campi come valori predefiniti, non vincoli:
  costo minimo, ma RNF-008 resterebbe debole proprio nel caso per cui esiste.
- Applicare il minimo anche al predefinito senza eccezioni (nessuna sorgente oltre 100): impedisce
  al file stesso di alzare il tetto, cioè di fare la scelta che spetta a chi configura il profilo.

## Conseguenze

- PRD: RF-001 dichiara l'eccezione alla precedenza per i due campi; RNF-008 precisa che il limite
  si allenta solo nel file; riga nella storia del documento.
- `CLAUDE.md`: la regola non negoziabile "Anteprima limitata" aggiunge che variabile e opzioni non
  allentano i limiti del profilo.
- Spec 05, ancora aperta: si correggono il criterio 05-C14 e la riga delle Decisioni, poi codice
  (`config.resolve_profile`), test e documentazione (`docs/configuration.md`, `docs/reading.md`).
- `config show` deve far capire da dove viene il valore effettivo quando più sorgenti concorrono;
  la forma la decide la spec 05.
- Diventa più difficile togliere per sbaglio una protezione; per allentarla bisogna toccare il
  file del profilo, che è un'azione esplicita e visibile.
