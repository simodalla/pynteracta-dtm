# SPDX-License-Identifier: Apache-2.0
"""Profili e configurazione di ``pynteracta-dtm``.

Un profilo dice a quale progetto BigQuery e a quali dataset collegarsi, con quale client OAuth
dell'ente, dove sta la sessione Google, con quale tetto ai byte fatturabili, dove sta il
repository dei contenuti e dove si scrivono i file esportati. I profili stanno in un file
``config.toml`` proprio dello strumento; ogni campo si può sovrascrivere con una variabile
d'ambiente ``PYNTERACTA_DTM_<CAMPO>`` o con un override (le opzioni globali della CLI), con la
precedenza predefiniti < file < variabili d'ambiente < override.
"""

from __future__ import annotations

import os
import sys
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import platformdirs
import tomlkit
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import ErrorDetails

from pynteracta_dtm.exceptions import ConfigurationError

__all__ = [
    "FIELD_ENV_VARS",
    "FIELD_OPTIONS",
    "Config",
    "Profile",
    "ResolvedProfile",
    "Source",
    "add_profile",
    "config_file_path",
    "load_config",
    "read_file_values",
    "remove_profile",
    "resolve_profile",
    "resolve_profile_name",
    "set_profile_value",
    "use_profile",
]

DEFAULT_MAX_BYTES_BILLED = 1_073_741_824
"""Tetto predefinito ai byte fatturabili per query: 1 GiB."""

DEFAULT_MAX_ROWS = 100
"""Tetto predefinito alle righe mostrate a video: 100."""

ENV_PREFIX = "PYNTERACTA_DTM_"
CONFIG_FILE_ENV = f"{ENV_PREFIX}CONFIG_FILE"
PROFILE_ENV = f"{ENV_PREFIX}PROFILE"
DEFAULT_PROFILE = "default"
APP_NAME = "pynteracta-dtm"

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
        export_dir: cartella in cui ``export run`` scrive i file delle esportazioni dichiarate.
        pynteracta_profile: profilo di ``pynteracta`` da usare per le etichette dei campi.
        max_rows: tetto alle righe mostrate a video da ``query`` e ``preview``, maggiore di
            zero.
        hidden_columns: colonne di primo livello che l'anteprima non legge e non mostra; i
            nomi si confrontano senza distinguere maiuscole e minuscole. Come testo (comando
            ``config set``, variabile, opzione) si scrivono separati da virgola.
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
    export_dir: Path | None = None
    pynteracta_profile: NonEmptyText | None = None
    max_rows: int = Field(default=DEFAULT_MAX_ROWS, gt=0)
    hidden_columns: tuple[str, ...] = ()

    @field_validator("max_bytes_billed", "max_rows", mode="before")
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

    @field_validator("hidden_columns", mode="before")
    @classmethod
    def _column_names(cls, value: object) -> object:
        # Testo con virgole o elenco di testi; nomi ripuliti, vuoti scartati, doppioni tolti
        # senza distinguere maiuscole e minuscole (come BigQuery).
        if isinstance(value, str):
            value = value.split(",")
        if not isinstance(value, list | tuple):
            raise ValueError("must be a list of column names")
        names: list[str] = []
        seen: set[str] = set()
        for item in value:
            if not isinstance(item, str):
                raise ValueError("must be a list of column names")
            name = item.strip()
            if name and name.casefold() not in seen:
                seen.add(name.casefold())
                names.append(name)
        return tuple(names)

    @field_validator("session_dir", "content_dir", "export_dir", mode="before")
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


def _default_config_dir() -> Path:
    """Cartella di configurazione: XDG su Linux e macOS, quella della piattaforma su Windows."""
    if sys.platform == "win32":
        return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False))
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / APP_NAME


def config_file_path(config_file: Path | None = None) -> Path:
    """Il percorso del file di configurazione.

    Args:
        config_file: percorso esplicito; vince su tutto.

    Returns:
        ``config_file`` se dato, altrimenti il valore di ``PYNTERACTA_DTM_CONFIG_FILE`` se non
        vuoto, altrimenti ``$XDG_CONFIG_HOME/pynteracta-dtm/config.toml`` (con
        ``~/.config`` al posto di ``$XDG_CONFIG_HOME`` se la variabile manca) su Linux e macOS,
        o la cartella di configurazione dell'utente su Windows.
    """
    if config_file is not None:
        return Path(config_file).expanduser()
    env_file = os.environ.get(CONFIG_FILE_ENV, "").strip()
    if env_file:
        return Path(env_file).expanduser()
    return _default_config_dir() / "config.toml"


def _file_error(path: Path, error: ErrorDetails) -> str:
    """Descrive un errore di convalida del file: profilo, chiave e problema."""
    loc = [str(part) for part in error["loc"]]
    message = error["msg"].removeprefix("Value error, ")
    if loc[:1] == ["profiles"] and len(loc) >= 2:  # noqa: PLR2004
        where = f"profile '{loc[1]}'"
        if len(loc) >= 3:  # noqa: PLR2004
            where += f", key '{loc[2]}'"
        return f"{path}: {where}: {message}"
    key = loc[0] if loc else "?"
    return f"{path}: key '{key}': {message}"


def load_config(config_file: Path | None = None) -> Config:
    """Carica e convalida il file di configurazione.

    Args:
        config_file: percorso esplicito; ``None`` usa :func:`config_file_path`.

    Returns:
        La configurazione letta; vuota se il file non esiste.

    Raises:
        ConfigurationError: il file non è TOML valido, contiene una chiave sconosciuta o un
            valore che viola le regole di :class:`Profile`. Il messaggio nomina il file e,
            quando si conoscono, la riga, il profilo e la chiave.
    """
    path = config_file_path(config_file)
    if not path.exists():
        return Config()
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        # Il messaggio di tomllib porta già riga e colonna ("... (at line 2, column 3)").
        raise ConfigurationError(f"{path}: invalid TOML: {exc}") from None
    try:
        return Config.model_validate(raw)
    except ValidationError as exc:
        raise ConfigurationError(
            "; ".join(_file_error(path, error) for error in exc.errors())
        ) from None


def read_file_values(config_file: Path | None = None) -> tuple[Config, dict[str, Any]]:
    """Il file convalidato e i valori così come sono scritti, per mostrarli all'utente.

    Il secondo elemento è il TOML letto senza trasformazioni (per esempio i percorsi restano
    con ``~``); è vuoto se il file non esiste.

    Raises:
        ConfigurationError: il file non si legge (vedi :func:`load_config`).
    """
    path = config_file_path(config_file)
    config = load_config(path)
    if not path.exists():
        return config, {}
    return config, tomllib.loads(path.read_text(encoding="utf-8"))


def resolve_profile_name(profile: str | None = None, config_file: Path | None = None) -> str:
    """Il nome del profilo su cui lavorare.

    Args:
        profile: nome esplicito; vince su tutto.
        config_file: percorso del file; ``None`` usa :func:`config_file_path`.

    Returns:
        ``profile`` se dato, altrimenti ``PYNTERACTA_DTM_PROFILE`` se non vuota, altrimenti
        ``current_profile`` del file, altrimenti ``default``. Non controlla che il profilo
        esista: lo fa :func:`resolve_profile`.

    Raises:
        ConfigurationError: il file non si legge (vedi :func:`load_config`).
    """
    return _profile_name(profile, load_config(config_file))


def _profile_name(profile: str | None, config: Config) -> str:
    if profile:
        return profile
    env_profile = os.environ.get(PROFILE_ENV, "").strip()
    return env_profile or config.current_profile


@dataclass(frozen=True)
class ResolvedProfile:
    """Il profilo risolto: valori effettivi e provenienza di ciascuno.

    Attributes:
        name: nome del profilo.
        config_file: percorso del file di configurazione usato.
        settings: valori effettivi, convalidati.
        sources: per ogni campo, da dove viene il valore (``default``, ``file``, ``env``,
            ``cli``); ``None`` per un campo senza valore e senza predefinito.
    """

    name: str
    config_file: Path
    settings: Profile
    sources: Mapping[str, Source | None]

    def require(self, field: str) -> Any:
        """Il valore di un campo necessario.

        Args:
            field: nome del campo del profilo.

        Returns:
            Il valore del campo.

        Raises:
            KeyError: ``field`` non è un campo del profilo.
            ConfigurationError: il campo non ha un valore; il messaggio dice con quale chiave,
                variabile d'ambiente e opzione impostarlo.
        """
        if field not in Profile.model_fields:
            raise KeyError(field)
        value = getattr(self.settings, field)
        if value is None:
            raise ConfigurationError(
                f"profile '{self.name}' has no value for '{field}': set it with "
                f"'pynteracta-dtm config set {field} VALUE', the {FIELD_ENV_VARS[field]} "
                f"environment variable or the {FIELD_OPTIONS[field]} option"
            )
        return value


def _describe_source(field: str, source: Source | None, path: Path, name: str) -> str:
    if source == "env":
        return f"{field} from {FIELD_ENV_VARS[field]}"
    if source == "cli":
        return f"{field} from {FIELD_OPTIONS[field]}"
    if source == "file":
        return f"{field} from {path}, profile '{name}'"
    return f"{field} from the default value"


def _resolution_error(
    error: ErrorDetails, sources: Mapping[str, Source | None], path: Path, name: str
) -> str:
    message = error["msg"].removeprefix("Value error, ")
    if error["loc"]:
        field = str(error["loc"][0])
        origin = _describe_source(field, sources.get(field), path, name)
        return f"invalid value for '{field}' ({origin}): {message}"
    # Regola tra campi: si nominano i campi coinvolti, che il messaggio della regola cita.
    involved = [field for field in Profile.model_fields if field in message]
    origins = ", ".join(_describe_source(f, sources.get(f), path, name) for f in involved)
    return f"profile '{name}': {message} ({origins})"


# Campi che variabile e opzione possono solo stringere (ADR 0001): le sorgenti si combinano.
_NARROWING_FIELDS = ("max_rows", "hidden_columns")


def _layer_value(field: str, value: object, source: Source, path: Path, name: str) -> Any:
    """Il valore di una sola sorgente, convalidato con le regole del campo."""
    try:
        return getattr(Profile.model_validate({field: value}), field)
    except ValidationError as exc:
        raise ConfigurationError(
            "; ".join(
                _resolution_error(error, {field: source}, path, name) for error in exc.errors()
            )
        ) from None


def _narrowed(
    field: str, layers: list[tuple[Source, object]], path: Path, name: str
) -> tuple[Any, Source]:
    """Combina le sorgenti di un campo che si può solo stringere, con la sua provenienza.

    ``layers`` va dalla più debole alla più forte e comincia sempre dalla base: il file o il
    predefinito. ``max_rows`` prende il minimo (a parità la sorgente più debole);
    ``hidden_columns`` l'unione, con la provenienza della più forte che ha aggiunto un nome.
    """
    values = [(source, _layer_value(field, value, source, path, name)) for source, value in layers]
    base_source, combined = values[0]
    source = base_source
    if field == "max_rows":
        for layer_source, value in values[1:]:
            if value < combined:
                combined, source = value, layer_source
        return combined, source
    names = list(combined)
    seen = {item.casefold() for item in names}
    for layer_source, value in values[1:]:
        added = [item for item in value if item.casefold() not in seen]
        if added:
            names.extend(added)
            seen.update(item.casefold() for item in added)
            source = layer_source
    return tuple(names), source


def _source_values(
    file_profile: Profile | None, overrides: Mapping[str, object | None] | None
) -> list[tuple[Source, str, object]]:
    """I valori dati da file, ambiente e override, dal più debole al più forte."""
    values: list[tuple[Source, str, object]] = []
    if file_profile is not None:
        values += [("file", f, getattr(file_profile, f)) for f in file_profile.model_fields_set]
    for field, variable in FIELD_ENV_VARS.items():
        value = os.environ.get(variable, "").strip()
        if value:
            values.append(("env", field, value))
    for field, value in (overrides or {}).items():
        if field not in Profile.model_fields:
            raise ConfigurationError(f"unknown profile field '{field}'")
        if value is not None:
            values.append(("cli", field, value))
    return values


def resolve_profile(
    profile: str | None = None,
    *,
    config_file: Path | None = None,
    overrides: Mapping[str, object | None] | None = None,
) -> ResolvedProfile:
    """Risolve un profilo con la precedenza predefiniti < file < ambiente < override.

    ``max_rows`` e ``hidden_columns`` fanno eccezione (ADR 0001): ambiente e override possono
    solo stringerli. ``max_rows`` è il minimo tra il valore del file (o il predefinito) e quelli
    di ambiente e override; ``hidden_columns`` è l'unione dei loro elenchi. La provenienza è la
    sorgente che determina il valore.

    Args:
        profile: nome del profilo; ``None`` lo sceglie come :func:`resolve_profile_name`.
        config_file: percorso del file; ``None`` usa :func:`config_file_path`.
        overrides: valori del livello più alto, per campo (le opzioni globali della CLI); i
            valori ``None`` sono ignorati.

    Returns:
        Il profilo risolto, con la provenienza di ogni campo.

    Raises:
        ConfigurationError: il file non si legge; il profilo nominato non esiste e non è
            ``default``; un campo o un override sconosciuto; un valore, da qualunque
            provenienza, viola le regole di :class:`Profile`. Il messaggio nomina il file, la
            variabile o l'opzione da cui viene il valore sbagliato.
    """
    path = config_file_path(config_file)
    config = load_config(path)
    name = _profile_name(profile, config)
    if name not in config.profiles and name != DEFAULT_PROFILE:
        raise ConfigurationError(f"profile '{name}' not found in {path}")

    merged: dict[str, object] = {}
    sources: dict[str, Source | None] = {}
    layers: dict[str, list[tuple[Source, object]]] = {
        field: [("default", Profile.model_fields[field].default)] for field in _NARROWING_FIELDS
    }
    for source, field, value in _source_values(config.profiles.get(name), overrides):
        merged[field] = value
        sources[field] = source
        if field in layers:
            # Il file sostituisce il predefinito come base; ambiente e override si aggiungono.
            layers[field] = [*([] if source == "file" else layers[field]), (source, value)]
    for field, field_layers in layers.items():
        merged[field], sources[field] = _narrowed(field, field_layers, path, name)
    for field, info in Profile.model_fields.items():
        if field not in sources:
            sources[field] = None if info.default is None else "default"

    try:
        settings = Profile.model_validate(merged)
    except ValidationError as exc:
        raise ConfigurationError(
            "; ".join(_resolution_error(error, sources, path, name) for error in exc.errors())
        ) from None
    return ResolvedProfile(name=name, config_file=path, settings=settings, sources=sources)


# --- Scritture -----------------------------------------------------------------------------
#
# Ogni scrittura carica e convalida prima tutto il file con load_config: un file che non si
# legge non viene mai riscritto. Le modifiche passano da tomlkit, che conserva commenti e
# formattazione, e arrivano sul disco con una scrittura atomica.

_PATH_FIELDS = frozenset({"session_dir", "content_dir", "export_dir"})


def _load_document(path: Path) -> Any:
    if path.exists():
        return tomlkit.parse(path.read_text(encoding="utf-8"))
    return tomlkit.document()


def _profiles_table(doc: Any) -> Any:
    if "profiles" not in doc:
        doc["profiles"] = tomlkit.table(is_super_table=True)
    return doc["profiles"]


def _write_document(path: Path, doc: Any) -> None:
    """Scrive ``doc`` in ``path`` con un file temporaneo nella stessa cartella e ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        handle.write(tomlkit.dumps(doc))
        temporary = Path(handle.name)
    try:
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def set_profile_value(
    key: str,
    value: str,
    *,
    profile: str | None = None,
    config_file: Path | None = None,
) -> str:
    """Scrive un campo nel profilo del file, creando file, cartella e profilo se mancano.

    Args:
        key: nome del campo del profilo.
        value: valore come testo; un intero si scrive come intero TOML, un percorso così come
            è dato (con ``~``).
        profile: profilo da modificare; ``None`` lo sceglie come :func:`resolve_profile_name`.
        config_file: percorso del file; ``None`` usa :func:`config_file_path`.

    Returns:
        Il nome del profilo modificato.

    Raises:
        ConfigurationError: il file non si legge, la chiave non è un campo del profilo o il
            profilo che ne risulterebbe viola le regole di :class:`Profile`. In questi casi il
            file non viene toccato.
    """
    path = config_file_path(config_file)
    config = load_config(path)
    if key not in Profile.model_fields:
        raise ConfigurationError(
            f"unknown key '{key}': valid keys are {', '.join(Profile.model_fields)}"
        )
    name = _profile_name(profile, config)
    current = config.profiles.get(name)
    candidate: dict[str, object] = {}
    if current is not None:
        candidate = {field: getattr(current, field) for field in current.model_fields_set}
    candidate[key] = value
    try:
        validated = Profile.model_validate(candidate)
    except ValidationError as exc:
        reasons = "; ".join(error["msg"].removeprefix("Value error, ") for error in exc.errors())
        raise ConfigurationError(
            f"{path}, profile '{name}': invalid value for '{key}': {reasons}"
        ) from None

    stored: object = value
    if key not in _PATH_FIELDS and not isinstance(getattr(validated, key), str):
        stored = getattr(validated, key)
        if isinstance(stored, tuple):
            stored = list(stored)
    doc = _load_document(path)
    profiles = _profiles_table(doc)
    if name not in profiles:
        profiles[name] = tomlkit.table()
    profiles[name][key] = stored
    _write_document(path, doc)
    return name


def add_profile(name: str, *, config_file: Path | None = None) -> None:
    """Crea un profilo vuoto.

    Raises:
        ConfigurationError: il file non si legge o il profilo esiste già.
    """
    path = config_file_path(config_file)
    config = load_config(path)
    if name in config.profiles:
        raise ConfigurationError(f"profile '{name}' already exists in {path}")
    doc = _load_document(path)
    _profiles_table(doc)[name] = tomlkit.table()
    _write_document(path, doc)


def remove_profile(name: str, *, config_file: Path | None = None) -> bool:
    """Toglie un profilo; se era quello corrente, ``current_profile`` torna a ``default``.

    Returns:
        ``True`` se il profilo tolto era quello corrente.

    Raises:
        ConfigurationError: il file non si legge o il profilo non esiste.
    """
    path = config_file_path(config_file)
    config = load_config(path)
    if name not in config.profiles:
        raise ConfigurationError(f"profile '{name}' not found in {path}")
    doc = _load_document(path)
    del doc["profiles"][name]
    was_current = config.current_profile == name
    if was_current:
        doc["current_profile"] = DEFAULT_PROFILE
    _write_document(path, doc)
    return was_current


def use_profile(name: str, *, config_file: Path | None = None) -> None:
    """Imposta il profilo corrente.

    Raises:
        ConfigurationError: il file non si legge o il profilo non esiste nel file.
    """
    path = config_file_path(config_file)
    config = load_config(path)
    if name not in config.profiles:
        raise ConfigurationError(f"profile '{name}' not found in {path}")
    doc = _load_document(path)
    doc["current_profile"] = name
    _write_document(path, doc)
