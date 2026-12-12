# SPDX-License-Identifier: Apache-2.0
"""Custodia della sessione Google di un profilo: portachiavi o file (spec 03). Modulo privato.

Una sessione contiene refresh token, email dell'account e data del login. Accanto c'è il client
secret del client OAuth del profilo. Due custodie, scelte da ``session_store`` del profilo:

- portachiavi di sistema, attraverso le funzioni pubbliche di ``pynteracta``;
- file ``<session_dir>/<profilo>.json`` a permessi ``0600``, dentro una cartella ``0700``.
  Prima di ogni lettura o scrittura si controllano permessi e proprietario; se sono più larghi
  la custodia si rifiuta di proseguire e non li corregge (RNF-002).

Nessun messaggio di questo modulo contiene token, secret o email (RNF-001, RNF-007).
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from pynteracta import exceptions as pynteracta_errors
from pynteracta import google_oauth, google_session
from pynteracta import keychain as pynteracta_keychain
from pynteracta.google_oauth import GoogleTokens, LoginHints
from pynteracta.google_session import GoogleSignIn

from pynteracta_dtm.exceptions import AuthenticationError, BigQueryError, ConfigurationError

if TYPE_CHECKING:
    from pynteracta.transport import HttpTransport

    from pynteracta_dtm.config import ResolvedProfile

KEYCHAIN_SERVICE = "pynteracta-dtm"
"""Il servizio del portachiavi in cui stanno sessioni e client secret di ``pynteracta-dtm``."""

NO_SESSION = "No saved Google session"

FILE_FORMAT = 1
_DIR_MODE = 0o700
_FILE_MODE = 0o600

StoreKind = Literal["keychain", "file"]

HINTS = LoginHints(
    replace_secret="run 'pynteracta-dtm auth login --replace-client-secret'.",
    install_keyring="reinstall pynteracta-dtm, which needs the keyring package.",
    no_keychain=(
        "set session_store = 'file' and session_dir in the profile to keep the session "
        "in a file with owner-only permissions."
    ),
)
"""Suggerimenti di ``pynteracta-dtm`` nei messaggi d'errore di ``pynteracta``.

Manca quello del login: l'invito a rifare il login lo aggiunge la CLI, che conosce il profilo.
"""


@contextmanager
def translate_errors() -> Generator[None]:
    """Traduce gli errori di ``pynteracta`` nelle eccezioni di ``pynteracta-dtm``.

    I messaggi di ``pynteracta`` non contengono token, segreti né l'indirizzo incollato
    (spec 19 di ``pynteracta``): si riportano così come sono. La catena si interrompe, così
    l'eccezione originale non accompagna quella nuova.
    """
    try:
        yield
    except pynteracta_errors.ConfigurationError as exc:
        raise ConfigurationError(str(exc)) from None
    except pynteracta_errors.AuthenticationError as exc:
        raise AuthenticationError(str(exc)) from None
    except pynteracta_errors.InteractaError as exc:
        # Trasporto (timeout, rete) e risposte 5xx di Google.
        raise BigQueryError(f"Google did not respond correctly: {exc}") from None


@dataclass(frozen=True)
class StoredSession:
    """Una sessione custodita; refresh token ed email non compaiono in ``repr``."""

    refresh_token: str = field(repr=False)
    email: str | None = field(repr=False)
    login_at: str


class SessionStore(Protocol):
    """Le operazioni comuni alle due custodie."""

    kind: StoreKind
    location: str

    def read_session(self) -> StoredSession | None: ...

    def content_problem(self) -> str | None: ...

    def save(self, session: StoredSession, client_id: str, client_secret: str) -> None: ...

    def delete_session(self) -> bool: ...

    def read_client_secret(self, client_id: str) -> str | None: ...

    def delete_client_secret(self, client_id: str) -> bool: ...

    def renew(self, transport: HttpTransport, client_id: str) -> GoogleTokens: ...

    def revoke(self, transport: HttpTransport) -> bool: ...


def _session_from(data: object) -> StoredSession | None:
    if not isinstance(data, dict) or not isinstance(data.get("refresh_token"), str):
        return None
    email = data.get("email")
    login_at = data.get("login_at")
    return StoredSession(
        refresh_token=data["refresh_token"],
        email=email if isinstance(email, str) else None,
        login_at=login_at if isinstance(login_at, str) else "",
    )


class FileStore:
    """Sessione e client in ``<session_dir>/<profilo>.json``, a permessi stretti.

    Raises:
        ConfigurationError: su Windows, dove la custodia su file non è disponibile.
    """

    kind: StoreKind = "file"

    def __init__(self, session_dir: Path, profile: str) -> None:
        if sys.platform == "win32":
            raise ConfigurationError(
                "session_store = 'file' is not available on Windows: use the system keychain"
            )
        self._dir = Path(session_dir)
        self._path = self._dir / f"{profile}.json"
        self.location = str(self._path)

    # --- Controlli ------------------------------------------------------------------------

    def _refuse(self, path: Path, problem: str) -> ConfigurationError:
        return ConfigurationError(f"{path}: {problem}; the session file is not used")

    def _check_owner(self, path: Path, info: os.stat_result) -> None:
        if info.st_uid != os.getuid():
            raise self._refuse(path, "owned by another user, expected the current user")

    def _check(self) -> None:
        """Controlla cartella e file, se esistono; non legge il file e non cambia nulla."""
        if not self._dir.exists():
            return
        info = self._dir.stat()
        if not stat.S_ISDIR(info.st_mode):
            raise self._refuse(self._dir, "session_dir is not a directory")
        self._check_owner(self._dir, info)
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o077:
            raise self._refuse(
                self._dir, f"permissions {mode:04o}, expected {_DIR_MODE:04o} (owner only)"
            )
        if not self._path.exists():
            return
        info = self._path.stat()
        if not stat.S_ISREG(info.st_mode):
            raise self._refuse(self._path, "not a regular file")
        self._check_owner(self._path, info)
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o177:
            raise self._refuse(
                self._path,
                f"permissions {mode:04o}, expected {_FILE_MODE:04o} (owner read and write only)",
            )

    # --- Lettura e scrittura --------------------------------------------------------------

    def _read(self) -> dict[str, Any] | None:
        """Il contenuto del file, o ``None`` se manca o non è leggibile."""
        self._check()
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            return None
        if (
            not isinstance(data, dict)
            or data.get("format") != FILE_FORMAT
            or not isinstance(data.get("client_id"), str)
            or not isinstance(data.get("client_secret"), str)
        ):
            return None
        return data

    def _ensure_dir(self) -> None:
        if self._dir.exists():
            return
        previous = os.umask(0o077)
        try:
            self._dir.mkdir(parents=True, mode=_DIR_MODE)
        finally:
            os.umask(previous)

    def _write(self, data: dict[str, Any]) -> None:
        """Scrive con un file temporaneo nella stessa cartella e ``os.replace``."""
        self._check()
        self._ensure_dir()
        self._check()
        descriptor, temporary = tempfile.mkstemp(
            dir=self._dir, prefix=f".{self._path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self._path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def read_session(self) -> StoredSession | None:
        """La sessione custodita, o ``None``."""
        data = self._read()
        return None if data is None else _session_from(data.get("session"))

    def content_problem(self) -> str | None:
        """Perché la sessione risulta assente pur essendoci il file, o ``None``.

        Il messaggio nomina il file, non ne riporta il contenuto.
        """
        if not self._path.exists():
            return None
        data = self._read()
        if data is None:
            problem = "not a valid session file"
        elif data.get("session") is not None and _session_from(data["session"]) is None:
            problem = "the session in the file is not valid"
        else:
            return None
        return f"{self._path}: {problem}; sign in again to replace it"

    def save(self, session: StoredSession, client_id: str, client_secret: str) -> None:
        """Scrive sessione e client al posto di quelli presenti."""
        self._write(
            {
                "format": FILE_FORMAT,
                "client_id": client_id,
                "client_secret": client_secret,
                "session": {
                    "refresh_token": session.refresh_token,
                    "email": session.email,
                    "login_at": session.login_at,
                },
            }
        )

    def update_refresh_token(self, refresh_token: str) -> None:
        """Sostituisce il solo refresh token, dopo un rinnovo che ne ha dato uno nuovo."""
        data = self._read()
        current = None if data is None else _session_from(data.get("session"))
        if data is None or current is None:
            return
        data["session"]["refresh_token"] = refresh_token
        self._write(data)

    def delete_session(self) -> bool:
        """Toglie la sessione, anche se non valida, e lascia il client; ``True`` se c'era."""
        data = self._read()
        if data is None or data.get("session") is None:
            return False
        data["session"] = None
        self._write(data)
        return True

    def read_client_secret(self, client_id: str) -> str | None:
        """Il secret custodito per ``client_id``, o ``None``."""
        data = self._read()
        if data is None or data["client_id"] != client_id:
            return None
        secret: str = data["client_secret"]
        return secret

    def delete_client_secret(self, client_id: str) -> bool:
        """Elimina il file, con sessione e client, se è di ``client_id``; ``True`` se c'era.

        Un file di un altro client resta, e così uno in un formato di un'altra versione. Un file
        illeggibile, di cui non si sa il client, si elimina: non serve a nessun profilo.
        """
        self._check()
        if not self._path.exists():
            return False
        data = self._read()
        if data is None and self._other_format():
            return False
        if data is not None and data["client_id"] != client_id:
            return False
        self._path.unlink()
        return True

    def _other_format(self) -> bool:
        """Il file è un oggetto JSON con un ``format`` diverso da quello di questa versione."""
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(raw, dict) and "format" in raw and bool(raw["format"] != FILE_FORMAT)

    def renew(self, transport: HttpTransport, client_id: str) -> GoogleTokens:
        """Un access token nuovo dalla sessione (una richiesta, nessun nuovo tentativo).

        Se Google restituisce un refresh token nuovo, il file è aggiornato.

        Raises:
            AuthenticationError: sessione o secret assenti (nessuna richiesta), sessione o
                client rifiutati da Google.
            BigQueryError: timeout o rete.
        """
        session = self.read_session()
        if session is None:
            raise AuthenticationError(f"{NO_SESSION}.")
        secret = self.read_client_secret(client_id)
        if secret is None:
            raise AuthenticationError(
                f"the client secret of the OAuth client '{client_id}' is not saved"
            )
        with translate_errors():
            tokens = google_oauth.refresh_access_token(
                transport,
                refresh_token=session.refresh_token,
                client_id=client_id,
                client_secret=secret,
                hints=HINTS,
            )
        if tokens.refresh_token is not None and tokens.refresh_token != session.refresh_token:
            self.update_refresh_token(tokens.refresh_token)
        return tokens

    def revoke(self, transport: HttpTransport) -> bool:
        """Revoca presso Google e toglie comunque la sessione dal file.

        Returns:
            ``True`` se Google ha revocato; ``False``, senza richieste, se la sessione manca.

        Raises:
            AuthenticationError, BigQueryError: la revoca è fallita; la sessione è già tolta.
            ConfigurationError: il file non si può aggiornare; se anche la revoca è fallita, il
                messaggio lo dice.
        """
        session = self.read_session()
        if session is None:
            return False
        try:
            with translate_errors():
                google_oauth.revoke(transport, session.refresh_token, hints=HINTS)
        except (AuthenticationError, BigQueryError) as failure:
            try:
                self.delete_session()
            except ConfigurationError as exc:
                # Non si nasconde la revoca fallita dietro l'errore della custodia.
                raise ConfigurationError(
                    f"{exc}; the revocation at Google may not have happened either: {failure}"
                ) from None
            raise
        self.delete_session()
        return True


class KeychainStore:
    """Sessione e client secret nel portachiavi di sistema, servizio ``pynteracta-dtm``.

    La sessione sta alla voce ``google-session:<profilo>``, il client secret nella voce legata
    all'id del client; formato e portachiavi accettati sono quelli di ``pynteracta``.

    Raises:
        ConfigurationError: ``keyring`` non installato o portachiavi non accettato, con il
            suggerimento di usare la custodia su file in modo esplicito. Nessun ripiego.
    """

    kind: StoreKind = "keychain"

    def __init__(self, profile: str) -> None:
        self.entry = f"google-session:{profile}"
        self.location = f"{KEYCHAIN_SERVICE} / {self.entry}"
        with translate_errors():
            self.keychain = pynteracta_keychain.open_service_keychain(
                KEYCHAIN_SERVICE,
                install_hint=HINTS.install_keyring,
                unavailable_hint=HINTS.no_keychain,
            )

    def read_session(self) -> StoredSession | None:
        """La sessione custodita, o ``None``."""
        with translate_errors():
            session = google_session.read_session(self.keychain, self.entry)
        if session is None:
            return None
        return StoredSession(
            refresh_token=session.refresh_token, email=session.email, login_at=session.login_at
        )

    def content_problem(self) -> str | None:
        """Perché la sessione risulta assente pur essendoci la voce, o ``None``.

        Il messaggio nomina la voce, non ne riporta il contenuto.
        """
        with translate_errors():
            raw = self.keychain.get(self.entry)
            session = google_session.read_session(self.keychain, self.entry)
        if raw is None or session is not None:
            return None
        return f"{self.location}: not a valid session entry; sign in again to replace it"

    def save(self, session: StoredSession, client_id: str, client_secret: str) -> None:
        """Salva client secret e sessione; la data del login è quella del salvataggio."""
        signed_in = GoogleSignIn(
            access_token="", refresh_token=session.refresh_token, email=session.email
        )
        with translate_errors():
            google_session.save_client_secret(self.keychain, client_id, client_secret)
            google_session.save_session(self.keychain, self.entry, signed_in)

    def delete_session(self) -> bool:
        """Toglie la sessione e lascia il client secret; ``True`` se c'era."""
        with translate_errors():
            return google_session.delete_session(self.keychain, self.entry)

    def read_client_secret(self, client_id: str) -> str | None:
        """Il secret custodito per ``client_id``, o ``None``."""
        with translate_errors():
            return google_session.read_client_secret(self.keychain, client_id)

    def delete_client_secret(self, client_id: str) -> bool:
        """Elimina il secret di ``client_id``; ``True`` se c'era."""
        with translate_errors():
            return google_session.delete_client_secret(self.keychain, client_id)

    def renew(self, transport: HttpTransport, client_id: str) -> GoogleTokens:
        """Un access token nuovo dalla sessione; un refresh token ruotato è salvato.

        Raises:
            AuthenticationError: sessione o secret assenti (nessuna richiesta), sessione o
                client rifiutati da Google.
            BigQueryError: timeout o rete.
        """
        with translate_errors():
            return google_session.renew_session(
                transport, self.keychain, self.entry, client_id=client_id, hints=HINTS
            )

    def revoke(self, transport: HttpTransport) -> bool:
        """Revoca presso Google e toglie comunque la sessione dal portachiavi.

        Returns:
            ``True`` se Google ha revocato; ``False``, senza richieste, se la sessione manca.

        Raises:
            AuthenticationError, BigQueryError: la revoca è fallita; la sessione è già tolta.
        """
        with translate_errors():
            return google_session.revoke_session(transport, self.keychain, self.entry, hints=HINTS)


def open_store(resolved: ResolvedProfile) -> KeychainStore | FileStore:
    """La custodia indicata da ``session_store`` del profilo.

    Raises:
        ConfigurationError: portachiavi non utilizzabile, custodia su file su Windows o senza
            ``session_dir``.
    """
    settings = resolved.settings
    if settings.session_store == "file":
        # Le regole del profilo lo garantiscono già; il controllo resta anche con ``python -O``.
        if settings.session_dir is None:
            raise ConfigurationError("session_store = 'file' needs session_dir in the profile")
        return FileStore(settings.session_dir, resolved.name)
    return KeychainStore(resolved.name)
