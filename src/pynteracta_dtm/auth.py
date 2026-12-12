# SPDX-License-Identifier: Apache-2.0
"""Autenticazione Google verso BigQuery: login, stato, chiusura e credenziali (spec 03).

Il login usa il client OAuth "Desktop" dell'ente (id nel profilo, secret custodito a parte) e
chiede gli scope :data:`SCOPES`. Consenso, ritorno e scambio del codice li fa ``pynteracta``;
qui si controlla che gli scope concessi bastino e si prova la sessione su BigQuery leggendo i
metadati del dataset di lettura del profilo. Solo se tutto riesce la sessione è salvata, nel
portachiavi o nel file indicati dal profilo; un login fallito lascia la sessione precedente com'è.

Nessuna funzione di questo modulo scrive sullo standard output o legge lo standard input: la
CLI fa prompt e stampa. I log non contengono token, segreti, indirizzi di consenso o email.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import requests
import structlog
from google.api_core import exceptions as api_exceptions
from google.auth.transport.requests import Request
from google.cloud import bigquery
from google.oauth2.credentials import Credentials
from pynteracta import google_oauth, google_session
from pynteracta.google_session import GoogleSignIn, ManualSignIn

from pynteracta_dtm import __version__
from pynteracta_dtm._session_store import (
    HINTS,
    KEYCHAIN_SERVICE,
    NO_SESSION,
    FileStore,
    KeychainStore,
    StoredSession,
    StoreKind,
    open_store,
    translate_errors,
)
from pynteracta_dtm.config import load_config, resolve_profile
from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, ConfigurationError

if TYPE_CHECKING:
    from collections.abc import Callable

    from pynteracta.transport import HttpTransport

    from pynteracta_dtm.config import ResolvedProfile

__all__ = [
    "KEYCHAIN_SERVICE",
    "SCOPES",
    "CheckResult",
    "LoginResult",
    "LogoutResult",
    "ManualLogin",
    "SessionInfo",
    "begin_manual_login",
    "bigquery_client",
    "complete_manual_login",
    "credentials",
    "login",
    "logout",
    "session_status",
]

BIGQUERY_SCOPE = "https://www.googleapis.com/auth/bigquery"
SCOPES: tuple[str, ...] = (BIGQUERY_SCOPE, "email")
"""Gli scope chiesti al consenso, in quest'ordine."""

_EMAIL_SCOPES = frozenset({"email", "https://www.googleapis.com/auth/userinfo.email"})
_PROBE_TIMEOUT = 30.0
_DEFAULT_LIFETIME = 3600
_EXPIRY_MARGIN = timedelta(seconds=60)
# google-auth rifiuta una scadenza a meno di 3 minuti e 45 secondi: sotto questa durata, margine
# compreso, il token non si potrebbe usare.
_MIN_LIFETIME = timedelta(minutes=5)
_USER_AGENT = f"pynteracta-dtm/{__version__}"

_log = structlog.get_logger("pynteracta_dtm.auth")


@dataclass(frozen=True)
class LoginResult:
    """Esito di un login riuscito; l'email dell'account non compare in ``repr``.

    Attributes:
        profile: nome del profilo.
        account: email dell'account, o ``None`` se Google non l'ha restituita.
        store: dove sta la sessione: ``keychain`` o ``file``.
        location: servizio e voce del portachiavi, o percorso del file.
    """

    profile: str
    account: str | None = field(repr=False)
    store: StoreKind
    location: str


@dataclass(frozen=True)
class ManualLogin:
    """Un login senza browser appena avviato, da concludere con :func:`complete_manual_login`.

    Attributes:
        auth_url: indirizzo di consenso da aprire nel browser di un'altra macchina. Contiene lo
            ``state`` del login, quindi resta fuori dal ``repr``.
    """

    auth_url: str = field(repr=False)
    _sign_in: ManualSignIn = field(repr=False)
    _client_id: str = field(repr=False)
    _client_secret: str = field(repr=False)


@dataclass(frozen=True)
class CheckResult:
    """Esito del controllo della sessione con la rete.

    Attributes:
        ok: rinnovo e prova su BigQuery riusciti.
        error: ``session`` (sessione assente o rifiutata: rifare il login) o ``bigquery``
            (BigQuery o la rete); ``None`` se ``ok``.
        message: il motivo, senza segreti; ``None`` se ``ok``.
    """

    ok: bool
    error: Literal["session", "bigquery"] | None = None
    message: str | None = None


@dataclass(frozen=True)
class SessionInfo:
    """Lo stato della sessione di un profilo; l'email dell'account non compare in ``repr``.

    Attributes:
        profile: nome del profilo.
        store: ``keychain`` o ``file``.
        location: servizio e voce del portachiavi, o percorso del file.
        session: se la sessione c'è; ``None`` se la custodia non è leggibile.
        account: email dell'account, se nota.
        login_at: data e ora del login, ISO 8601 in UTC.
        problem: perché la custodia non è leggibile, o perché la sessione risulta assente pur
            essendoci un contenuto non valido; altrimenti ``None``.
        check: esito del controllo con la rete, se chiesto.
    """

    profile: str
    store: StoreKind
    location: str
    session: bool | None
    account: str | None = field(default=None, repr=False)
    login_at: str | None = None
    problem: str | None = None
    check: CheckResult | None = None


@dataclass(frozen=True)
class LogoutResult:
    """Esito di una chiusura.

    Attributes:
        profile: nome del profilo.
        removed: la sessione c'era, anche non valida, ed è stata tolta.
        revoked: Google ha revocato la sessione.
        client_secret_removed: il client secret custodito è stato tolto.
        client_secret_shared_with: altri profili che usano lo stesso client OAuth con il
            portachiavi. Il secret sta in una sola voce per client, quindi è stato lasciato.
    """

    profile: str
    removed: bool
    revoked: bool
    client_secret_removed: bool
    client_secret_shared_with: tuple[str, ...] = ()


# --- Parti comuni -----------------------------------------------------------------------------


def _transport() -> HttpTransport:
    return google_oauth.google_transport(user_agent=_USER_AGENT)


def _required(resolved: ResolvedProfile) -> tuple[str, str, str]:
    """Id del client, progetto e dataset di lettura, o ``ConfigurationError`` prima di tutto."""
    client_id: str = resolved.require("google_client_id")
    project: str = resolved.require("project")
    dataset: str = resolved.require("read_dataset")
    return client_id, project, dataset


def _client_secret(
    store: KeychainStore | FileStore,
    client_id: str,
    *,
    client_file: str | Path | None,
    ask: Callable[[], str] | None,
    replace: bool,
) -> str:
    """Il client secret: dal file del client, dalla custodia o da ``ask``, in quest'ordine."""
    if client_file is not None:
        with translate_errors():
            client = google_oauth.read_client_file(client_file)
        if client.client_id != client_id:
            raise ConfigurationError(
                f"the OAuth client file belongs to another client: the profile uses "
                f"google_client_id '{client_id}'"
            )
        return client.client_secret
    if not replace:
        stored = store.read_client_secret(client_id)
        if stored:
            return stored
    if ask is None:
        raise ConfigurationError(
            "no client secret for the OAuth client of the profile: provide the client file "
            "(--client-file) or type the client secret"
        )
    secret = ask().strip()
    if not secret:
        raise ConfigurationError("the client secret is empty")
    return secret


def _check_scopes(granted: str | None) -> None:
    """Controlla che gli scope concessi comprendano :data:`SCOPES`, confrontati come insieme."""
    scopes = set((granted or "").split())
    missing = []
    if BIGQUERY_SCOPE not in scopes:
        missing.append("BigQuery")
    if not scopes & _EMAIL_SCOPES:
        missing.append("account email")
    if missing:
        raise AuthenticationError(
            f"Google did not grant all the requested scopes (missing: {', '.join(missing)}): "
            "sign in again and allow access to BigQuery and to the account email"
        )


def _probe_dataset(project: str, dataset: str, credentials: Any) -> None:
    """Legge i metadati del dataset: conferma che l'account ha accesso al datamart.

    Raises:
        BigQueryError: accesso negato, dataset non trovato, errore di BigQuery o di rete. Il
            messaggio nomina progetto e dataset, non riporta il testo di BigQuery.
    """
    where = f"dataset '{dataset}' of project '{project}'"
    try:
        client = bigquery.Client(project=project, credentials=credentials)
        try:
            client.get_dataset(
                f"{project}.{dataset}",
                retry=bigquery.DEFAULT_RETRY.with_timeout(_PROBE_TIMEOUT),
                timeout=_PROBE_TIMEOUT,
            )
        finally:
            client.close()
    except (AuthenticationError, ConfigurationError):
        raise
    except api_exceptions.Forbidden:
        raise BigQueryError(
            f"BigQuery denied access to the {where}: check that the account can read the datamart"
        ) from None
    except api_exceptions.NotFound:
        raise BigQueryError(f"BigQuery did not find the {where}") from None
    except Exception as exc:
        raise BigQueryError(
            f"BigQuery did not respond for the {where} ({type(exc).__name__})"
        ) from None


def _finish(  # noqa: PLR0913
    resolved: ResolvedProfile,
    store: KeychainStore | FileStore,
    signed: GoogleSignIn,
    *,
    client_id: str,
    client_secret: str,
    project: str,
    dataset: str,
) -> LoginResult:
    """Ultimi passi comuni ai due login: scope, prova su BigQuery, salvataggio."""
    _check_scopes(signed.scope)
    _probe_dataset(project, dataset, Credentials(token=signed.access_token))
    session = StoredSession(
        refresh_token=signed.refresh_token,
        email=signed.email,
        login_at=datetime.now(tz=UTC).isoformat(timespec="seconds"),
    )
    store.save(session, client_id, client_secret)
    _log.info("auth.login_succeeded", profile=resolved.name, store=store.kind)
    return LoginResult(
        profile=resolved.name, account=signed.email, store=store.kind, location=store.location
    )


# --- Login dal browser ------------------------------------------------------------------------


def login(  # noqa: PLR0913
    resolved: ResolvedProfile,
    *,
    client_file: str | Path | None = None,
    ask_client_secret: Callable[[], str] | None = None,
    replace_client_secret: bool = False,
    open_browser: bool = True,
    on_auth_url: Callable[[str], Any] | None = None,
    timeout: float = 300.0,
) -> LoginResult:
    """Login Google dal browser per il profilo ``resolved``.

    Args:
        resolved: il profilo risolto; servono ``google_client_id``, ``project`` e
            ``read_dataset``.
        client_file: il file JSON del client "Desktop", da cui leggere il secret.
        ask_client_secret: chiamata solo se il secret non viene dal file né dalla custodia (o
            se va sostituito); restituisce il secret.
        replace_client_secret: non usare il secret custodito.
        open_browser: ``False`` per non aprire il browser e passare l'indirizzo a
            ``on_auth_url``.
        on_auth_url: riceve l'indirizzo di consenso quando il browser non si apre.
        timeout: secondi di attesa del ritorno dal consenso.

    Returns:
        Profilo, account e dove sta la sessione.

    Raises:
        ConfigurationError: campo del profilo mancante, custodia non utilizzabile, file del
            client non valido o di un altro client, secret assente. Prima del browser.
        AuthenticationError: consenso negato, ``state`` diverso, tempo scaduto, client
            rifiutato da Google, scope concessi insufficienti.
        BigQueryError: la prova sul dataset di lettura fallisce, o la rete non risponde.
    """
    client_id, project, dataset = _required(resolved)
    store = open_store(resolved)
    secret = _client_secret(
        store,
        client_id,
        client_file=client_file,
        ask=ask_client_secret,
        replace=replace_client_secret,
    )
    with translate_errors(), _transport() as transport:
        signed = google_session.sign_in(
            transport,
            client_id=client_id,
            client_secret=secret,
            scopes=SCOPES,
            open_browser=open_browser,
            timeout=timeout,
            on_auth_url=on_auth_url,
            hints=HINTS,
        )
    return _finish(
        resolved,
        store,
        signed,
        client_id=client_id,
        client_secret=secret,
        project=project,
        dataset=dataset,
    )


# --- Login senza browser ----------------------------------------------------------------------


def begin_manual_login(
    resolved: ResolvedProfile,
    *,
    client_file: str | Path | None = None,
    ask_client_secret: Callable[[], str] | None = None,
    replace_client_secret: bool = False,
) -> ManualLogin:
    """Avvia un login senza browser: nessuna rete, nessun ascolto, nessuna scrittura.

    Chi chiama mostra ``auth_url`` alla persona, che lo apre nel browser di un'altra macchina e
    dà il consenso; il browser non riesce a caricare la pagina di ritorno, e la persona ne
    copia l'indirizzo dalla barra. Il login si conclude con :func:`complete_manual_login`.

    Args:
        resolved: il profilo risolto, come per :func:`login`.
        client_file: il file JSON del client "Desktop".
        ask_client_secret: come per :func:`login`.
        replace_client_secret: non usare il secret custodito.

    Raises:
        ConfigurationError: come :func:`login`, prima di ogni altro passo.
    """
    client_id, _, _ = _required(resolved)
    store = open_store(resolved)
    secret = _client_secret(
        store,
        client_id,
        client_file=client_file,
        ask=ask_client_secret,
        replace=replace_client_secret,
    )
    with translate_errors():
        sign_in = google_session.begin_manual_sign_in(client_id=client_id, scopes=SCOPES)
    return ManualLogin(
        auth_url=sign_in.auth_url, _sign_in=sign_in, _client_id=client_id, _client_secret=secret
    )


def complete_manual_login(
    resolved: ResolvedProfile, manual: ManualLogin, pasted_url: str
) -> LoginResult:
    """Conclude un login senza browser con l'indirizzo di ritorno incollato dalla persona.

    L'indirizzo deve essere quello di ritorno atteso, con lo ``state`` di questo login e il
    codice; spazi e a capo intorno sono ignorati. Poi il login prosegue come quello dal
    browser: scambio del codice, scope, prova su BigQuery, salvataggio.

    Raises:
        AuthenticationError: indirizzo non valido (senza richieste e senza riportarne il
            testo), consenso negato, client rifiutato, scope insufficienti.
        BigQueryError: la prova sul dataset di lettura fallisce, o la rete non risponde.
        ConfigurationError: campo del profilo mancante, custodia non utilizzabile.
    """
    _, project, dataset = _required(resolved)
    store = open_store(resolved)
    sign_in = manual._sign_in
    with translate_errors():
        code = google_oauth.read_redirect_url(
            pasted_url, redirect_uri=sign_in.redirect_uri, state=sign_in.pkce.state
        )
    with translate_errors(), _transport() as transport:
        signed = google_session.complete_sign_in(
            transport,
            code=code,
            verifier=sign_in.pkce.verifier,
            client_id=manual._client_id,
            client_secret=manual._client_secret,
            redirect_uri=sign_in.redirect_uri,
            hints=HINTS,
        )
    return _finish(
        resolved,
        store,
        signed,
        client_id=manual._client_id,
        client_secret=manual._client_secret,
        project=project,
        dataset=dataset,
    )


# --- Credenziali per BigQuery -----------------------------------------------------------------


class _RefreshHandler:
    """Il ``refresh_handler`` delle credenziali: rinnova attraverso ``pynteracta``.

    Il refresh token non entra mai nelle credenziali di ``google-auth``: sta nella custodia, e
    il rinnovo passa dal trasporto di ``pynteracta``, che registra le chiamate senza i corpi.
    """

    def __init__(self, store: KeychainStore | FileStore, client_id: str, profile: str) -> None:
        self._store = store
        self._client_id = client_id
        self._profile = profile

    def __call__(self, request: object, scopes: object = None) -> tuple[str, datetime]:
        with _transport() as transport:
            tokens = self._store.renew(transport, self._client_id)
        seconds = _DEFAULT_LIFETIME if tokens.expires_in is None else tokens.expires_in
        lifetime = timedelta(seconds=seconds)
        if lifetime < _MIN_LIFETIME:
            raise BigQueryError(
                f"Google returned an access token that expires too soon ({seconds} seconds)"
            )
        # google-auth confronta la scadenza con un datetime UTC senza fuso.
        expiry = datetime.now(tz=UTC).replace(tzinfo=None) + lifetime - _EXPIRY_MARGIN
        _log.debug("auth.token_refreshed", profile=self._profile, store=self._store.kind)
        return tokens.access_token, expiry


def credentials(resolved: ResolvedProfile) -> Credentials:
    """Le credenziali ``google-auth`` della sessione del profilo.

    Nascono senza access token: il primo uso lo ottiene rinnovando la sessione custodita, e
    ogni rinnovo successivo avviene da sé alla scadenza. Non c'è ripiego su altre credenziali
    (``gcloud``, credenziali predefinite dell'ambiente).

    Raises:
        ConfigurationError: ``google_client_id`` mancante, custodia non utilizzabile.
        AuthenticationError: nessuna sessione custodita (senza richieste); al rinnovo, sessione
            o client rifiutati da Google.
        BigQueryError: al rinnovo, timeout o rete.
    """
    client_id: str = resolved.require("google_client_id")
    store = open_store(resolved)
    if store.read_session() is None:
        raise AuthenticationError(f"{NO_SESSION} for profile '{resolved.name}'.")
    if store.read_client_secret(client_id) is None:
        raise AuthenticationError(
            f"the client secret of the OAuth client '{client_id}' is not saved for profile "
            f"'{resolved.name}'"
        )
    return Credentials(
        token=None,
        scopes=list(SCOPES),
        refresh_handler=_RefreshHandler(store, client_id, resolved.name),
    )


def bigquery_client(resolved: ResolvedProfile) -> bigquery.Client:
    """Un client BigQuery del progetto del profilo, autenticato con la sua sessione.

    Raises:
        ConfigurationError: ``project`` o ``google_client_id`` mancanti, custodia non
            utilizzabile.
        AuthenticationError: nessuna sessione custodita.
    """
    project: str = resolved.require("project")
    return bigquery.Client(project=project, credentials=credentials(resolved))


# --- Stato e chiusura -------------------------------------------------------------------------


def _location(resolved: ResolvedProfile) -> str:
    """Dove sta (o starebbe) la sessione, anche quando la custodia non si apre."""
    settings = resolved.settings
    if settings.session_store == "file" and settings.session_dir is not None:
        return str(settings.session_dir / f"{resolved.name}.json")
    return f"{KEYCHAIN_SERVICE} / google-session:{resolved.name}"


def _check(resolved: ResolvedProfile) -> CheckResult:
    """Rinnova l'access token e ripete la prova su BigQuery del login."""
    _, project, dataset = _required(resolved)
    try:
        creds = credentials(resolved)
        with requests.Session() as http:
            creds.refresh(Request(http))
        _probe_dataset(project, dataset, creds)
    except AuthenticationError as exc:
        return CheckResult(ok=False, error="session", message=str(exc))
    except BigQueryError as exc:
        return CheckResult(ok=False, error="bigquery", message=str(exc))
    return CheckResult(ok=True)


def session_status(resolved: ResolvedProfile, *, check: bool = False) -> SessionInfo:
    """Lo stato della sessione del profilo.

    Senza ``check`` non fa richieste di rete e non solleva per una custodia non leggibile: il
    motivo è in ``problem``. Con ``check`` rinnova l'access token e prova BigQuery; l'esito è
    in ``check``.

    Raises:
        ConfigurationError: solo con ``check``: campo del profilo mancante o custodia non
            utilizzabile.
    """
    kind: StoreKind = resolved.settings.session_store
    try:
        store = open_store(resolved)
        session = store.read_session()
        problem = store.content_problem() if session is None else None
    except ConfigurationError as exc:
        if check:
            raise
        return SessionInfo(
            profile=resolved.name,
            store=kind,
            location=_location(resolved),
            session=None,
            problem=str(exc),
        )
    return SessionInfo(
        profile=resolved.name,
        store=store.kind,
        location=store.location,
        session=session is not None,
        account=session.email if session is not None else None,
        login_at=(session.login_at or None) if session is not None else None,
        problem=problem,
        check=_check(resolved) if check else None,
    )


def _profiles_sharing_secret(resolved: ResolvedProfile, client_id: str) -> tuple[str, ...]:
    """Gli altri profili del file che userebbero la stessa voce del secret nel portachiavi.

    I profili si risolvono come farebbe un comando senza opzioni (file e ambiente); un profilo
    che non si risolve non conta.
    """
    names = sorted(load_config(resolved.config_file).profiles)
    sharing = []
    for name in names:
        if name == resolved.name:
            continue
        try:
            other = resolve_profile(name, config_file=resolved.config_file)
        except ConfigurationError:
            continue
        settings = other.settings
        if settings.session_store == "keychain" and settings.google_client_id == client_id:
            sharing.append(name)
    return tuple(sharing)


def logout(
    resolved: ResolvedProfile, *, revoke: bool = False, forget_client_secret: bool = False
) -> LogoutResult:
    """Chiude la sessione del profilo.

    Senza ``revoke`` toglie la sessione dalla custodia, senza rete. Con ``revoke`` la revoca
    anche presso Google: la revoca annulla il consenso dato al client OAuth, quindi fa decadere
    anche le sessioni dello stesso account con lo stesso client tenute da altri strumenti
    (``pynteracta`` compreso) o su altre postazioni. Il client secret resta, salvo
    ``forget_client_secret``. Nel portachiavi il secret sta in una voce per client OAuth, non
    per profilo: se un altro profilo usa lo stesso client con il portachiavi, il secret resta
    e quei profili sono in ``client_secret_shared_with``.

    Raises:
        ConfigurationError: custodia non utilizzabile; ``google_client_id`` mancante con
            ``forget_client_secret``.
        BigQueryError: la revoca è fallita; la sessione è comunque tolta (e il secret, se
            chiesto).
    """
    client_id: str | None = resolved.require("google_client_id") if forget_client_secret else None
    store = open_store(resolved)
    valid = store.read_session() is not None
    removed = valid
    revoked = False
    failure: str | None = None
    if revoke and valid:
        try:
            with _transport() as transport:
                revoked = store.revoke(transport)
        except (AuthenticationError, BigQueryError) as exc:
            failure = str(exc)
    else:
        # Anche una sessione non valida si toglie: senza refresh token non c'è nulla da revocare.
        removed = store.delete_session()
    shared_with: tuple[str, ...] = ()
    if client_id is not None and store.kind == "keychain":
        shared_with = _profiles_sharing_secret(resolved, client_id)
    secret_removed = (
        store.delete_client_secret(client_id)
        if client_id is not None and not shared_with
        else False
    )
    _log.info("auth.session_removed", profile=resolved.name, store=store.kind, revoked=revoked)
    if failure is not None:
        raise BigQueryError(
            "the session was removed, but the revocation at Google may not have happened: "
            f"{failure}"
        )
    return LogoutResult(
        profile=resolved.name,
        removed=removed,
        revoked=revoked,
        client_secret_removed=secret_removed,
        client_secret_shared_with=shared_with,
    )
