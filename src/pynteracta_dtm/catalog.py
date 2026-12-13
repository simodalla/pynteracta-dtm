# SPDX-License-Identifier: Apache-2.0
"""Catalogo del datamart: oggetti dei dataset, schemi e mappa dei campi (spec 04).

Si leggono solo metadati, con le chiamate ``list_tables`` e ``get_table`` di BigQuery: nessuna
query, nessun job, nessun costo (RNF-006), e le letture si ritentano da sole (RNF-005). Gli
errori arrivano come eccezioni di :mod:`pynteracta_dtm.exceptions`:

- :class:`~pynteracta_dtm.exceptions.ConfigurationError`: campo del profilo mancante;
- :class:`~pynteracta_dtm.exceptions.AuthenticationError`: sessione Google assente o rifiutata;
- :class:`~pynteracta_dtm.exceptions.BigQueryError`: dataset o oggetto negato o non trovato,
  errore di BigQuery o della rete.

Nessuna funzione scrive sullo standard output o legge lo standard input. I log riportano ruoli dei
dataset, nomi degli oggetti e conteggi, mai etichette o dati (RNF-007).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

import structlog
from google.cloud.bigquery import DatasetReference

from pynteracta_dtm import auth
from pynteracta_dtm._bigquery import READ_RETRY, READ_TIMEOUT, bigquery_errors

if TYPE_CHECKING:
    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "CatalogObject",
    "DatasetRole",
    "list_objects",
    "to_json",
]

type DatasetRole = Literal["read", "custom"]
"""Il ruolo di un dataset nel profilo: ``read`` (``read_dataset``) o ``custom``
(``custom_dataset``)."""

_ROLES: tuple[DatasetRole, ...] = ("read", "custom")

_log = structlog.get_logger("pynteracta_dtm.catalog")


@dataclass(frozen=True, slots=True)
class CatalogObject:
    """Una tabella o vista di un dataset del profilo.

    Attributes:
        dataset: ruolo del dataset: ``read`` o ``custom``.
        dataset_id: nome del dataset in BigQuery.
        name: nome dell'oggetto.
        type: tipo di BigQuery: ``TABLE``, ``VIEW``, ``MATERIALIZED_VIEW``, ``EXTERNAL``,
            ``SNAPSHOT``…
        created: data di creazione, in UTC; ``None`` se BigQuery non la dà.
    """

    dataset: DatasetRole
    dataset_id: str
    name: str
    type: str
    created: datetime | None


def to_json(obj: Any) -> dict[str, Any]:
    """Un oggetto del catalogo come dizionario adatto a ``json.dumps``.

    Le date diventano testi ISO 8601 con il fuso orario; le colonne annidate restano annidate.
    """
    if not dataclasses.is_dataclass(obj) or isinstance(obj, type):
        raise TypeError(f"not a catalog object: {type(obj).__name__}")
    return _jsonable(dataclasses.asdict(obj))


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _dataset_id(resolved: ResolvedProfile, role: DatasetRole) -> str:
    """Il nome del dataset del ruolo, o ``ConfigurationError`` se il profilo non lo ha."""
    dataset_id: str = resolved.require("read_dataset" if role == "read" else "custom_dataset")
    return dataset_id


def _where(project: str, dataset_id: str) -> str:
    return f"dataset '{dataset_id}' of project '{project}'"


def list_objects(
    resolved: ResolvedProfile, dataset: DatasetRole | None = None
) -> list[CatalogObject]:
    """Le tabelle e le viste dei dataset del profilo.

    Args:
        resolved: il profilo risolto; servono ``project`` e ``read_dataset``.
        dataset: ``read`` o ``custom`` per un solo dataset; ``None`` per tutti e due, o per il
            solo dataset di lettura se il profilo non ha ``custom_dataset``.

    Returns:
        Gli oggetti ordinati per dataset (lettura prima) e per nome.

    Raises:
        ConfigurationError: manca ``project``, ``read_dataset`` o, con ``dataset="custom"``,
            ``custom_dataset``. Prima di ogni richiesta.
        AuthenticationError: sessione Google assente o rifiutata.
        BigQueryError: uno dei dataset è negato, non esiste o non risponde; nessun elenco
            parziale.
    """
    project: str = resolved.require("project")
    resolved.require("read_dataset")
    if dataset is not None:
        roles: tuple[DatasetRole, ...] = (dataset,)
    else:
        roles = _ROLES if resolved.settings.custom_dataset is not None else ("read",)
    datasets = [(role, _dataset_id(resolved, role)) for role in roles]

    objects: list[CatalogObject] = []
    client = auth.bigquery_client(resolved)
    try:
        for role, dataset_id in datasets:
            with bigquery_errors(_where(project, dataset_id)):
                items = list(
                    client.list_tables(
                        DatasetReference(project, dataset_id),
                        retry=READ_RETRY,
                        timeout=READ_TIMEOUT,
                    )
                )
            objects += [
                CatalogObject(
                    dataset=role,
                    dataset_id=dataset_id,
                    name=str(item.table_id),
                    type=str(item.table_type),
                    created=item.created,
                )
                for item in items
            ]
            _log.info("catalog.listed", dataset=role, count=len(items))
    finally:
        client.close()
    return sorted(objects, key=lambda o: (_ROLES.index(o.dataset), o.name))
