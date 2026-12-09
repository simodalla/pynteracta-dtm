# SPDX-License-Identifier: Apache-2.0
"""Profili e configurazione di ``pynteracta-dtm``.

Un profilo dice a quale progetto BigQuery e a quali dataset collegarsi, con quale client OAuth
dell'ente, dove sta la sessione Google, con quale tetto ai byte fatturabili e dove sta il
repository dei contenuti. I profili stanno in un file ``config.toml`` proprio dello strumento;
ogni campo si può sovrascrivere con una variabile d'ambiente ``PYNTERACTA_DTM_<CAMPO>`` o con
un override (le opzioni globali della CLI), con la precedenza
predefiniti < file < variabili d'ambiente < override.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

__all__ = [
    "FIELD_ENV_VARS",
    "FIELD_OPTIONS",
    "Config",
    "Profile",
    "Source",
]

DEFAULT_MAX_BYTES_BILLED = 1_073_741_824
"""Tetto predefinito ai byte fatturabili per query: 1 GiB."""

ENV_PREFIX = "PYNTERACTA_DTM_"

Source = Literal["default", "file", "env", "cli"]
"""Provenienza del valore di un campo del profilo risolto."""

_PROJECT_PATTERN = r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$"
_DATASET_PATTERN = r"^[A-Za-z0-9_]+$"

ProjectId = Annotated[str, Field(pattern=_PROJECT_PATTERN)]
DatasetName = Annotated[str, Field(pattern=_DATASET_PATTERN, max_length=1024)]
NonEmptyText = Annotated[str, Field(min_length=1)]


class Profile(BaseModel):
    """Un profilo di connessione al datamart, così come sta nel file di configurazione.

    Le chiavi fuori dall'elenco dei campi sono rifiutate: nel file non può finire per errore un
    segreto. Il client secret, i token e la sessione non sono mai campi del profilo.

    Attributes:
        project: id del progetto BigQuery del datamart.
        read_dataset: dataset di lettura, con le viste fornite da Interacta.
        custom_dataset: dataset personalizzato dell'ente; diverso da ``read_dataset``.
        google_client_id: id del client OAuth "Desktop" dell'ente (non è un segreto).
        session_store: dove sta la sessione Google: ``keychain`` o ``file``.
        session_dir: cartella della sessione; obbligatoria con ``session_store = "file"``,
            ignorata con ``keychain``.
        max_bytes_billed: tetto ai byte fatturabili per query, maggiore di zero.
        content_dir: cartella del repository dei contenuti.
        pynteracta_profile: profilo di ``pynteracta`` da usare per le etichette dei campi.
    """

    model_config = ConfigDict(extra="forbid")

    project: ProjectId | None = None
    read_dataset: DatasetName | None = None
    custom_dataset: DatasetName | None = None
    google_client_id: NonEmptyText | None = None
    session_store: Literal["keychain", "file"] = "keychain"
    session_dir: Path | None = None
    max_bytes_billed: int = Field(default=DEFAULT_MAX_BYTES_BILLED, gt=0)
    content_dir: Path | None = None
    pynteracta_profile: NonEmptyText | None = None

    @field_validator("max_bytes_billed", mode="before")
    @classmethod
    def _integer_only(cls, value: object) -> object:
        # Un intero vero o un testo di sole cifre: niente float, niente booleani.
        if isinstance(value, bool):
            raise ValueError("must be an integer")
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            text = value.strip()
            if text.lstrip("-").isdecimal():
                return int(text)
        raise ValueError("must be an integer")

    @field_validator("session_dir", "content_dir", mode="before")
    @classmethod
    def _expand_user(cls, value: object) -> object:
        if isinstance(value, str | Path):
            return Path(value).expanduser()
        return value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.read_dataset is not None and self.read_dataset == self.custom_dataset:
            raise ValueError("read_dataset and custom_dataset must be different datasets")
        if self.session_store == "file" and self.session_dir is None:
            raise ValueError("session_store = 'file' requires session_dir")
        return self


class Config(BaseModel):
    """Il contenuto del file di configurazione: profilo corrente e profili per nome."""

    model_config = ConfigDict(extra="forbid")

    current_profile: str = "default"
    profiles: dict[str, Profile] = {}


FIELD_ENV_VARS: dict[str, str] = {
    name: f"{ENV_PREFIX}{name.upper()}" for name in Profile.model_fields
}
"""Nome della variabile d'ambiente di ogni campo del profilo."""

FIELD_OPTIONS: dict[str, str] = {
    name: "--" + name.replace("_", "-") for name in Profile.model_fields
}
"""Nome dell'opzione globale della CLI di ogni campo del profilo."""
