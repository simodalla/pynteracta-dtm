# SPDX-License-Identifier: Apache-2.0
"""Fixture dei test unitari: portachiavi e Google (spec 03), BigQuery e Interacta (spec 04), sito
della documentazione (spec 11).

Ogni test parte con un portachiavi che non si può usare: ``keyring`` ha come backend quello
``fail``, che ``pynteracta`` rifiuta. Così un test che dimentica di simulare il portachiavi non
legge né scrive mai quello vero di chi lancia i test. I test che servono un portachiavi usano
``memory_keychain``.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import sys
import webbrowser
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import bigquery_fakes
import google_fakes
import httpx
import interacta_fakes
import keyring
import keyring.backend
import keyring.backends.fail
import pytest
import respx
from pynteracta import keychain as pynteracta_keychain
from pynteracta.keychain import Keychain
from typer.testing import CliRunner

from pynteracta_dtm.config import ResolvedProfile, resolve_profile


class MemoryBackend:
    """Backend di ``keyring`` in memoria: voci per ``(servizio, voce)``."""

    def __init__(self) -> None:
        self.entries: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.entries.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.entries[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.entries.pop((service, username), None)


class RecordingKeyring(keyring.backend.KeyringBackend):
    """Backend di ``keyring`` che registra ogni accesso e non conserva nulla.

    Si imposta solo a mano (fixture ``recording_keyring``). Non è ``viable``: se ``keyring`` lo
    trovasse da sé, accanto a quello del sistema sceglierebbe il backend a catena, che
    ``pynteracta`` rifiuta, e i test di integrazione non vedrebbero il portachiavi.
    """

    priority = 1
    viable = False

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[str] = []

    def get_password(self, service: str, username: str) -> str | None:
        self.calls.append(f"get {service}")
        return None

    def set_password(self, service: str, username: str, password: str) -> None:
        self.calls.append(f"set {service}")

    def delete_password(self, service: str, username: str) -> None:
        self.calls.append(f"delete {service}")


@pytest.fixture(autouse=True)
def _no_system_keychain() -> Iterator[None]:
    """Mette ``keyring`` sul backend ``fail`` per la durata del test, poi ripristina."""
    previous = keyring.get_keyring()
    keyring.set_keyring(keyring.backends.fail.Keyring())
    try:
        yield
    finally:
        keyring.set_keyring(previous)


@pytest.fixture
def memory_keychain(monkeypatch: pytest.MonkeyPatch) -> MemoryBackend:
    """Un portachiavi in memoria al posto di quello di sistema, per ogni servizio."""
    backend = MemoryBackend()

    def open_service_keychain(service: str, **_: object) -> Keychain:
        return Keychain(backend, service)

    monkeypatch.setattr(pynteracta_keychain, "open_service_keychain", open_service_keychain)
    return backend


@pytest.fixture
def recording_keyring() -> RecordingKeyring:
    """Un backend di ``keyring`` che registra gli accessi, al posto di quello ``fail``."""
    backend = RecordingKeyring()
    keyring.set_keyring(backend)
    return backend


# --- Google, browser e BigQuery simulati (spec 03) -------------------------------------------


@pytest.fixture
def google() -> Iterator[respx.MockRouter]:
    """Gli endpoint OAuth di Google simulati; una richiesta non prevista fa fallire il test."""
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        router.post(google_fakes.TOKEN_URL).mock(return_value=google_fakes.token_response())
        router.get(google_fakes.USERINFO_URL).mock(return_value=google_fakes.userinfo_response())
        router.post(google_fakes.REVOKE_URL).mock(return_value=httpx.Response(200))
        yield router


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> google_fakes.FakeBrowser:
    """Il browser simulato: dà il consenso e segue il ritorno su loopback."""
    fake = google_fakes.FakeBrowser()
    monkeypatch.setattr(webbrowser, "open", fake)
    return fake


@dataclass
class ProbeRecorder:
    """Al posto della prova su BigQuery: registra le chiamate e solleva ``error`` se c'è."""

    calls: list[tuple[str, str, str | None]] = field(default_factory=list)
    error: Exception | None = None

    def __call__(self, project: str, dataset: str, credentials: Any) -> None:
        self.calls.append((project, dataset, credentials.token))
        if self.error is not None:
            raise self.error


@pytest.fixture
def bigquery_probe(monkeypatch: pytest.MonkeyPatch) -> ProbeRecorder:
    """La prova sui metadati del dataset di lettura, sostituita."""
    from pynteracta_dtm import auth  # noqa: PLC0415

    recorder = ProbeRecorder()
    monkeypatch.setattr(auth, "_probe_dataset", recorder)
    return recorder


@dataclass
class Fakes:
    """Google, browser e prova su BigQuery simulati, insieme."""

    google: respx.MockRouter
    browser: google_fakes.FakeBrowser
    probe: ProbeRecorder


@pytest.fixture
def fakes(
    google: respx.MockRouter, browser: google_fakes.FakeBrowser, bigquery_probe: ProbeRecorder
) -> Fakes:
    """Le tre simulazioni del login, in un solo argomento."""
    return Fakes(google=google, browser=browser, probe=bigquery_probe)


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    """Un ``config.toml`` con i profili ``example`` (corrente) e ``other``, valori finti.

    I due profili usano client OAuth diversi: il secret di uno non è anche dell'altro.
    """
    path = tmp_path / "config.toml"
    profile = f'project = "{google_fakes.PROJECT}"\nread_dataset = "{google_fakes.READ_DATASET}"\n'
    example = f'{profile}google_client_id = "{google_fakes.CLIENT_ID}"\n'
    other = f'{profile}google_client_id = "{google_fakes.OTHER_CLIENT_ID}"\n'
    text = f'current_profile = "example"\n\n[profiles.example]\n{example}\n'
    path.write_text(f"{text}[profiles.other]\n{other}", encoding="utf-8")
    return path


@pytest.fixture(params=["keychain", "file"])
def store_kind(request: pytest.FixtureRequest) -> str:
    """Parametrizza un test sulle due custodie."""
    return request.param


@pytest.fixture
def resolve(
    request: pytest.FixtureRequest, config_file: Path, tmp_path: Path
) -> Callable[..., ResolvedProfile]:
    """Risolve un profilo del ``config_file``, con la custodia di ``store_kind`` se usato.

    Con la custodia nel portachiavi attiva ``memory_keychain``; con quella su file usa la
    cartella ``tmp_path/sessions``.
    """
    kind = (
        request.getfixturevalue("store_kind")
        if "store_kind" in request.fixturenames
        else ("keychain")
    )
    if kind == "keychain":
        request.getfixturevalue("memory_keychain")

    def _resolve(profile: str = "example", **overrides: object) -> ResolvedProfile:
        if kind == "file":
            overrides = {
                "session_store": "file",
                "session_dir": str(tmp_path / "sessions"),
                **overrides,
            }
        return resolve_profile(profile, config_file=config_file, overrides=overrides)

    return _resolve


# --- BigQuery simulato per il catalogo (spec 04) ---------------------------------------------


@pytest.fixture
def fake_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery del profilo sostituito da quello finto; ``built`` conta le costruzioni."""
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient()

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@pytest.fixture
def reading_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery finto con le letture permesse (spec 05): query e ``list_rows``."""
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient(reads=True)

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@pytest.fixture
def tasks_bigquery(
    reading_bigquery: bigquery_fakes.FakeBigQueryClient,
) -> bigquery_fakes.FakeBigQueryClient:
    """Il client delle letture (spec 05) con le quattro viste dei task nel dataset di lettura.

    Gli schemi sono quelli attesi; il risultato della query si programma nel test (spec 10).
    """
    import tasks_helpers  # noqa: PLC0415

    tasks_helpers.add_views(reading_bigquery)
    return reading_bigquery


@pytest.fixture
def views_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery finto delle viste (spec 06): metadati e prove a secco, nient'altro.

    Il dataset personalizzato esiste ed è vuoto.
    """
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient(dry_runs_only=True)
    client.datasets[bigquery_fakes.CUSTOM_DATASET] = {}

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@pytest.fixture
def deploy_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery finto della pubblicazione (spec 07): in più scrive le viste.

    Il dataset personalizzato esiste ed è vuoto.
    """
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient(view_writes=True)
    client.datasets[bigquery_fakes.CUSTOM_DATASET] = {}

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@pytest.fixture
def tables_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery finto della materializzazione (spec 08): scrive solo tabelle.

    Il dataset personalizzato esiste ed è vuoto.
    """
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient(table_writes=True)
    client.datasets[bigquery_fakes.CUSTOM_DATASET] = {}

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@pytest.fixture
def exports_bigquery(monkeypatch: pytest.MonkeyPatch) -> bigquery_fakes.FakeBigQueryClient:
    """Il client BigQuery finto delle esportazioni (spec 09): metadati, prove a secco e letture.

    Ogni scrittura è vietata. Il dataset personalizzato esiste ed è vuoto.
    """
    from pynteracta_dtm import auth  # noqa: PLC0415

    client = bigquery_fakes.FakeBigQueryClient(reads=True)
    client.datasets[bigquery_fakes.CUSTOM_DATASET] = {}

    def bigquery_client(resolved: ResolvedProfile) -> bigquery_fakes.FakeBigQueryClient:
        client.built += 1
        return client

    monkeypatch.setattr(auth, "bigquery_client", bigquery_client)
    return client


@dataclass
class Clock:
    """L'istante che la materializzazione e le esportazioni vedono come adesso (spec 08 e 09)."""

    now: datetime


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Un orologio fermo al 18 dicembre 2026 alle 10 UTC, che i test possono spostare."""
    from pynteracta_dtm import _exports, materialize  # noqa: PLC0415

    found = Clock(datetime(2026, 12, 18, 10, tzinfo=UTC))
    monkeypatch.setattr(materialize, "_now", lambda: found.now)
    monkeypatch.setattr(_exports, "now", lambda: found.now)
    return found


@dataclass
class ContentRepo:
    """Un repository dei contenuti temporaneo, con il profilo che lo indica (spec 06)."""

    path: Path
    config: Path

    @property
    def views(self) -> Path:
        return self.path / "views"

    def profile(self, **overrides: object) -> ResolvedProfile:
        return resolve_profile(config_file=self.config, overrides=overrides)

    def write(self, name: str, text: str) -> Path:
        """Scrive ``views/<name>.sql`` con ``text``, byte per byte."""
        self.views.mkdir(exist_ok=True)
        path = self.views / f"{name}.sql"
        path.write_bytes(text.encode())
        return path

    @property
    def tables(self) -> Path:
        return self.path / "tables"

    def write_table(self, name: str, text: str) -> Path:
        """Scrive ``tables/<name>.toml`` con ``text``, byte per byte."""
        self.tables.mkdir(exist_ok=True)
        path = self.tables / f"{name}.toml"
        path.write_bytes(text.encode())
        return path

    @property
    def exports(self) -> Path:
        return self.path / "exports"

    def write_export(self, name: str, text: str) -> Path:
        """Scrive ``exports/<name>.toml`` con ``text``, byte per byte."""
        self.exports.mkdir(exist_ok=True)
        path = self.exports / f"{name}.toml"
        path.write_bytes(text.encode())
        return path

    def files(self) -> list[str]:
        return sorted(path.name for path in self.views.iterdir()) if self.views.exists() else []

    def run(
        self, *args: str, output: str = "table", answer: str | None = None, terminal: bool = False
    ) -> Any:
        """Lancia la CLI con il profilo del repository.

        ``terminal`` simula un terminale interattivo, e ``answer`` è ciò che la persona scrive.
        """
        from pynteracta_dtm.cli import _common, app  # noqa: PLC0415

        options = ["--config-file", str(self.config), "--output", output]
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(_common, "interactive", lambda: terminal)
            return CliRunner().invoke(app, [*options, *args], input=answer)


@pytest.fixture
def content_repo(catalog_config: Path, tmp_path: Path) -> ContentRepo:
    """Un repository vuoto, senza ``views/``, indicato dal profilo ``example``."""
    path = tmp_path / "content"
    path.mkdir()
    text = catalog_config.read_text(encoding="utf-8").replace(
        "[profiles.example]\n", f"[profiles.example]\ncontent_dir = '{path}'\n", 1
    )
    catalog_config.write_text(text, encoding="utf-8")
    return ContentRepo(path, catalog_config)


@pytest.fixture
def no_extra(monkeypatch: pytest.MonkeyPatch) -> Callable[[str], None]:
    """Rende non importabile una libreria facoltativa (``pyarrow``, ``ruamel.yaml``)."""

    def _block(name: str) -> None:
        for module in [m for m in sys.modules if m == name or m.startswith(f"{name}.")]:
            monkeypatch.delitem(sys.modules, module)
        monkeypatch.setitem(sys.modules, name, None)

    return _block


@pytest.fixture
def catalog_config(tmp_path: Path) -> Path:
    """Un ``config.toml`` per il catalogo, valori finti.

    - ``example`` (corrente): progetto, dataset di lettura e personalizzato;
    - ``nocustom``: senza ``custom_dataset``;
    - ``noproject`` e ``noread``: senza ``project`` o ``read_dataset``.
    """
    project = f'project = "{bigquery_fakes.PROJECT}"\n'
    read = f'read_dataset = "{bigquery_fakes.READ_DATASET}"\n'
    custom = f'custom_dataset = "{bigquery_fakes.CUSTOM_DATASET}"\n'
    client = f'google_client_id = "{google_fakes.CLIENT_ID}"\n'
    path = tmp_path / "catalog.toml"
    path.write_text(
        'current_profile = "example"\n\n'
        f"[profiles.example]\n{project}{read}{custom}{client}\n"
        f"[profiles.nocustom]\n{project}{read}{client}\n"
        f"[profiles.noproject]\n{read}{custom}{client}\n"
        f"[profiles.noread]\n{project}{custom}{client}\n",
        encoding="utf-8",
    )
    return path


@pytest.fixture
def catalog_profile(catalog_config: Path) -> Callable[..., ResolvedProfile]:
    """Risolve un profilo di ``catalog_config``."""

    def _resolve(profile: str = "example", **overrides: object) -> ResolvedProfile:
        return resolve_profile(profile, config_file=catalog_config, overrides=overrides)

    return _resolve


# --- Interacta simulato per le etichette (spec 04) -------------------------------------------


@pytest.fixture
def pynteracta_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """La configurazione di ``pynteracta`` in ``tmp_path``, con il profilo ``example-interacta``.

    Toglie le variabili ``PYNTERACTA_*`` di chi lancia i test (non quelle di ``pynteracta-dtm``),
    così ``pynteracta`` non legge mai la configurazione vera.
    """
    for name in [n for n in os.environ if n.startswith("PYNTERACTA_")]:
        monkeypatch.delenv(name)
    path = tmp_path / "pynteracta.toml"
    path.write_text(
        f"[profiles.{interacta_fakes.PYNTERACTA_PROFILE}]\n"
        'base_url = "https://interacta.example.invalid"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("PYNTERACTA_CONFIG_FILE", str(path))
    return path


@pytest.fixture
def fake_interacta(
    monkeypatch: pytest.MonkeyPatch, pynteracta_config: Path
) -> interacta_fakes.FakeInteracta:
    """Il client di Interacta delle etichette sostituito da quello finto."""
    from pynteracta_dtm import _labels  # noqa: PLC0415

    fake = interacta_fakes.FakeInteracta()
    monkeypatch.setattr(_labels, "_client_factory", fake)
    return fake


@pytest.fixture
def labels_config(catalog_config: Path) -> Path:
    """``catalog_config`` con ``pynteracta_profile`` nel profilo ``example``."""
    text = catalog_config.read_text(encoding="utf-8").replace(
        "[profiles.example]\n",
        f'[profiles.example]\npynteracta_profile = "{interacta_fakes.PYNTERACTA_PROFILE}"\n',
        1,
    )
    catalog_config.write_text(text, encoding="utf-8")
    return catalog_config


# --- Sito della documentazione (spec 11) ----------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS_SITE_SCRIPT = REPO_ROOT / "scripts" / "docs_site.py"
RELEASE_SCRIPT = REPO_ROOT / "scripts" / "release.py"


def _load_script(monkeypatch: pytest.MonkeyPatch, path: Path) -> ModuleType:
    """Carica un file di ``scripts/`` per nome: la cartella non è un pacchetto."""
    spec = importlib.util.spec_from_file_location(f"{path.stem}_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # registrato solo per la durata del test: ``dataclass`` cerca il modulo in ``sys.modules``
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def load_docs_site_script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Carica ``scripts/docs_site.py``."""
    return _load_script(monkeypatch, DOCS_SITE_SCRIPT)


@pytest.fixture
def release_script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Lo script del workflow di rilascio, caricato per il test (spec 14)."""
    return _load_script(monkeypatch, RELEASE_SCRIPT)


@pytest.fixture
def docs_site(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Lo script del sito della documentazione, caricato per il test."""
    return load_docs_site_script(monkeypatch)


@dataclass
class BuiltSite:
    """Copia del sito del repository costruita da ``docs_site.py build``."""

    root: Path
    exit_code: int
    output: str

    @property
    def site(self) -> Path:
        return self.root / "site"


@pytest.fixture(scope="session")
def built_site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[BuiltSite]:
    """Il sito del repository, costruito una volta per sessione con il comando unico."""
    root = tmp_path_factory.mktemp("repo_site")
    for name in ("docs", "overrides", "src"):
        shutil.copytree(REPO_ROOT / name, root / name)
    for name in ("mkdocs.yml", "README.md", "README.it.md"):
        if (REPO_ROOT / name).exists():
            shutil.copy(REPO_ROOT / name, root / name)
    with pytest.MonkeyPatch.context() as patch:
        module = load_docs_site_script(patch)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            exit_code = module.main(["build", "--root", str(root)])
        yield BuiltSite(root=root, exit_code=exit_code, output=stderr.getvalue())
