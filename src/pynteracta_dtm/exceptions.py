# SPDX-License-Identifier: Apache-2.0
"""Eccezioni del pacchetto.

Tutte derivano da :class:`DtmError`, così chi usa la libreria può catturare con una sola
clausola ogni errore che viene da ``pynteracta-dtm``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pynteracta_dtm.deploy import DeployReport
    from pynteracta_dtm.export_run import ExportReport
    from pynteracta_dtm.materialize import MaterializeReport

__all__ = [
    "AuthenticationError",
    "BigQueryError",
    "ConfigurationError",
    "CostLimitError",
    "DeclarationError",
    "DeployOptionError",
    "DeployPlanError",
    "DeployStoppedError",
    "DtmError",
    "ExportDeclarationError",
    "ExportFormatError",
    "ExportPlanError",
    "ExportStoppedError",
    "FieldSelectionError",
    "HiddenFieldsError",
    "MaterializePlanError",
    "MaterializeStoppedError",
    "PreviewError",
    "QueryRejectedError",
    "TaskFilterError",
    "TaskNotFoundError",
    "UncertainMaterializeError",
    "UncertainWriteError",
    "UnknownExportError",
    "UnknownTableError",
    "UnknownViewError",
    "ViewFileError",
    "ViewNameError",
    "ViewSchemaError",
]


class DtmError(Exception):
    """Base di tutte le eccezioni di ``pynteracta-dtm``."""


class ConfigurationError(DtmError):
    """Configurazione illeggibile, non valida o incompleta.

    Il messaggio dice cosa correggere: il file e, quando si conoscono, il profilo, la chiave, la
    variabile d'ambiente o l'opzione della CLI da cui viene il valore sbagliato. La CLI la
    traduce nel codice di uscita 3.
    """


class AuthenticationError(DtmError):
    """Login non riuscito, oppure sessione Google assente, scaduta o revocata.

    Comprende il consenso negato, lo ``state`` diverso, il tempo scaduto, gli scope concessi
    insufficienti e il client rifiutato da Google. Il rimedio è un nuovo login; non c'è ripiego
    su altre credenziali. La CLI la traduce nel codice di uscita 4.
    """


class BigQueryError(DtmError):
    """BigQuery ha rifiutato la richiesta, oppure la rete verso Google o BigQuery non risponde.

    Il messaggio nomina progetto e dataset quando si conoscono, mai token o dati personali. La
    CLI la traduce nel codice di uscita 5.
    """


class ViewNameError(DtmError, ValueError):
    """Il nome dato non è quello di una vista per community (``DATAMART_COMM<id>_POST_M``).

    È un errore d'uso, riconosciuto senza richieste a BigQuery: la CLI lo traduce nel codice di
    uscita 2.
    """


class QueryRejectedError(DtmError, ValueError):
    """Il SQL non è una sola istruzione di lettura, e non si esegue.

    Lo dicono il controllo locale del testo o la prova a secco di BigQuery; in tutti e due i casi
    nessun job viene eseguito. È un errore d'uso: la CLI lo traduce nel codice di uscita 2.

    Attributes:
        reason: il motivo del rifiuto, senza il testo SQL.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(f"the query was refused: {reason}")
        self.reason = reason


class CostLimitError(DtmError):
    """La query supera il tetto ai byte fatturabili del profilo, e non si esegue.

    La stima della prova a secco supera il tetto, oppure BigQuery ha fermato il job per il tetto
    (allora la stima non si conosce). La CLI la traduce nel codice di uscita 6.

    Attributes:
        estimated_bytes: i byte stimati dalla prova a secco, o ``None``.
        limit: il tetto ai byte fatturabili usato.
    """

    def __init__(self, estimated_bytes: int | None, limit: int) -> None:
        if estimated_bytes is None:
            message = f"BigQuery stopped the query at the limit of {limit} bytes billed"
        else:
            message = f"the query would process {estimated_bytes} bytes, over the limit of {limit}"
        super().__init__(
            f"{message}: raise max_bytes_billed in the profile or use --max-bytes-billed"
        )
        self.estimated_bytes = estimated_bytes
        self.limit = limit


class PreviewError(DtmError, ValueError):
    """L'anteprima non si può fare: tutte le colonne dell'oggetto sono nascoste.

    Nessuna riga viene letta. La CLI la traduce nel codice di uscita 2.
    """


class ExportFormatError(DtmError, ValueError):
    """Il formato di esportazione è sconosciuto o non si deduce dall'estensione del file.

    Riconosciuto prima di ogni richiesta di rete. La CLI la traduce nel codice di uscita 2.
    """


class ViewFileError(DtmError, ValueError):
    """Un file del repository dei contenuti non è un file di vista valido.

    Il nome non può essere quello di una vista, il testo non è UTF-8 o l'intestazione è
    sbagliata. Il controllo delle viste la riporta come esito, non come errore.

    Attributes:
        name: il nome del file senza estensione.
        reason: il motivo, senza il contenuto del file.
    """

    def __init__(self, name: str, reason: str) -> None:
        super().__init__(f"'{name}' is not a valid view file: {reason}")
        self.name = name
        self.reason = reason


class UnknownViewError(DtmError, ValueError):
    """Un nome dato non corrisponde a un file di vista o a una vista pubblicata.

    Riconosciuto prima di scrivere file e di ogni prova a secco. È un errore d'uso: la CLI lo
    traduce nel codice di uscita 2.

    Attributes:
        names: i nomi non trovati.
    """

    def __init__(self, names: Iterable[str], what: str) -> None:
        self.names = tuple(names)
        super().__init__(f"no {what} named {', '.join(repr(name) for name in self.names)}")


class DeployOptionError(DtmError, ValueError):
    """Le opzioni che sostituiscono una vista protetta sono date senza i nomi delle viste.

    Riconosciuto prima di ogni altro controllo. È un errore d'uso: la CLI lo traduce nel codice di
    uscita 2.
    """


class DeployPlanError(DtmError, ValueError):
    """Un piano non si può pubblicare: ha viste non valide o rifiutate, o è di un altro dataset.

    Nessuna richiesta è partita.
    """


class DeployStoppedError(DtmError):
    """La pubblicazione si è fermata prima della fine; ciò che è già pubblicato resta.

    La CLI la traduce nel codice di uscita che corrisponde al motivo, dopo il resoconto.

    Attributes:
        report: che cosa è stato fatto, vista per vista, e perché la pubblicazione si è fermata.
    """

    def __init__(self, message: str, report: DeployReport) -> None:
        super().__init__(message)
        self.report = report


class UncertainWriteError(DeployStoppedError):
    """La pubblicazione si è fermata perché non si sa se una scrittura è avvenuta.

    Non si ritenta da sola: prima di rilanciare conviene guardare la vista, che nel resoconto ha
    l'esito ``uncertain`` e ciò che ha dato la rilettura. La CLI la traduce nel codice di uscita 10.
    """


class DeclarationError(DtmError, ValueError):
    """Un file di ``tables/`` non è una dichiarazione di tabella valida.

    Il nome non può essere quello di una tabella, il testo non è UTF-8 o TOML, manca una chiave o
    un valore ha la forma sbagliata. Il controllo delle tabelle la riporta come esito, non come
    errore.

    Attributes:
        name: il nome del file senza estensione.
        reason: il motivo, senza il contenuto del file.
    """

    def __init__(self, name: str, reason: str) -> None:
        super().__init__(f"'{name}' is not a valid table declaration: {reason}")
        self.name = name
        self.reason = reason


class UnknownTableError(DtmError, ValueError):
    """Un nome dato non corrisponde a una dichiarazione di ``tables/``.

    Riconosciuto prima di ogni richiesta di rete. È un errore d'uso: la CLI lo traduce nel codice
    di uscita 2.

    Attributes:
        names: i nomi non trovati.
    """

    def __init__(self, names: Iterable[str]) -> None:
        self.names = tuple(names)
        listed = ", ".join(repr(name) for name in self.names)
        super().__init__(f"no table declaration named {listed}")


class MaterializePlanError(DtmError, ValueError):
    """Un piano non si può eseguire: ha tabelle non valide, rifiutate od oltre il tetto, o è di
    un altro dataset.

    Nessuna richiesta è partita.
    """


class MaterializeStoppedError(DtmError):
    """La materializzazione si è fermata prima della fine; ciò che è già scritto resta.

    La CLI la traduce nel codice di uscita che corrisponde al motivo, dopo il resoconto.

    Attributes:
        report: che cosa è stato fatto, tabella per tabella, e perché ci si è fermati.
    """

    def __init__(self, message: str, report: MaterializeReport) -> None:
        super().__init__(message)
        self.report = report


class UncertainMaterializeError(MaterializeStoppedError):
    """La materializzazione si è fermata perché non si sa se una scrittura è avvenuta.

    Non si ritenta da sola: prima di rilanciare conviene guardare il job e la tabella, che nel
    resoconto ha l'esito ``uncertain`` e ciò che ha dato la rilettura del job. La CLI la traduce
    nel codice di uscita 10.
    """


class ExportDeclarationError(DtmError, ValueError):
    """Un file di ``exports/`` non è una dichiarazione di esportazione valida.

    Il nome non può essere quello di un'esportazione, il testo non è UTF-8 o TOML, manca una
    chiave o un valore ha la forma sbagliata. Il controllo delle esportazioni la riporta come
    esito, non come errore.

    Attributes:
        name: il nome del file senza estensione.
        reason: il motivo, senza il contenuto del file.
    """

    def __init__(self, name: str, reason: str) -> None:
        super().__init__(f"'{name}' is not a valid export declaration: {reason}")
        self.name = name
        self.reason = reason


class UnknownExportError(DtmError, ValueError):
    """Un nome dato non corrisponde a una dichiarazione di ``exports/``.

    Riconosciuto prima di ogni richiesta di rete. È un errore d'uso: la CLI lo traduce nel codice
    di uscita 2.

    Attributes:
        names: i nomi non trovati.
    """

    def __init__(self, names: Iterable[str]) -> None:
        self.names = tuple(names)
        listed = ", ".join(repr(name) for name in self.names)
        super().__init__(f"no export declaration named {listed}")


class ExportPlanError(DtmError, ValueError):
    """Un piano di esportazioni non si può eseguire: ha esportazioni non valide od oltre il tetto,
    o è di un altro progetto, dataset o cartella dei file esportati.

    Nessuna richiesta è partita e nessun file è stato scritto.
    """


class ExportStoppedError(DtmError):
    """Le esportazioni si sono fermate prima della fine; i file già scritti restano.

    Succede quando la sessione Google non vale più o con un'interruzione da tastiera. La CLI la
    traduce nel codice di uscita che corrisponde al motivo, dopo il resoconto.

    Attributes:
        report: che cosa è stato fatto, esportazione per esportazione, e perché ci si è fermati.
    """

    def __init__(self, message: str, report: ExportReport) -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True, slots=True)
class ColumnProblem:
    """Una colonna di una vista globale che non è come la lettura tipizzata la attende.

    Non è un'eccezione: la riporta :class:`ViewSchemaError`. Il modulo :mod:`pynteracta_dtm.tasks`
    la espone tra i suoi nomi pubblici.

    Attributes:
        view: il nome della vista.
        column: il nome della colonna.
        expected: il tipo atteso (``INTEGER``, ``STRING``, ``DATETIME``…).
        found: il tipo trovato, o ``None`` se la colonna manca.
    """

    view: str
    column: str
    expected: str
    found: str | None

    def __str__(self) -> str:
        if self.found is None:
            return f"column '{self.column}' missing (expected {self.expected})"
        return f"column '{self.column}' is {self.found} (expected {self.expected})"


class ViewSchemaError(DtmError):
    """Una vista globale letta con un modello tipizzato non ha lo schema atteso.

    Lo dice il controllo degli schemi, prima di ogni query, o la conversione delle righe (una
    colonna obbligatoria vuota, un valore del tipo sbagliato, un task ripetuto). Il messaggio nomina
    viste e colonne, mai i valori. La CLI la traduce nel codice di uscita 7.

    Attributes:
        problems: le colonne in difetto trovate dal controllo degli schemi; vuoto per un problema
            delle righe.
    """

    def __init__(self, message: str, problems: Iterable[ColumnProblem] = ()) -> None:
        super().__init__(message)
        self.problems = tuple(problems)

    @classmethod
    def from_problems(cls, problems: Iterable[ColumnProblem]) -> ViewSchemaError:
        """L'errore per le colonne in difetto, raggruppate per vista nell'ordine dato."""
        found = tuple(problems)
        views: dict[str, list[str]] = {}
        for problem in found:
            views.setdefault(problem.view, []).append(str(problem))
        parts = [
            f"the view '{view}' does not have the expected schema: {'; '.join(items)}"
            for view, items in views.items()
        ]
        return cls(". ".join(parts), found)


class TaskNotFoundError(DtmError, LookupError):
    """Nessun task ha l'id chiesto. La CLI la traduce nel codice di uscita 1.

    Attributes:
        task_id: l'id cercato.
    """

    def __init__(self, task_id: int) -> None:
        super().__init__(f"task {task_id} not found")
        self.task_id = task_id


class TaskFilterError(DtmError, ValueError):
    """Un filtro dei task non è valido: date senza fuso, intervallo rovesciato, id non intero.

    Il messaggio nomina il filtro, mai il valore. Riconosciuto prima di ogni richiesta di rete: la
    CLI la traduce nel codice di uscita 2.
    """


class HiddenFieldsError(DtmError, ValueError):
    """Tutti i campi di una lettura tipizzata sono nascosti da ``hidden_columns``.

    Nessuna riga viene letta. La CLI la traduce nel codice di uscita 2.
    """


class FieldSelectionError(DtmError, ValueError):
    """La scelta dei campi da leggere non è valida.

    Un campo non esiste, è nascosto da ``hidden_columns`` o è un nome che non è stato chiesto,
    oppure la scelta è vuota. Il messaggio nomina tutti i campi rifiutati con il motivo, mai valori
    delle righe. Nessuna riga viene letta. La CLI la traduce nel codice di uscita 2.
    """
