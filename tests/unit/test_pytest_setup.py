# SPDX-License-Identifier: Apache-2.0
"""Regole del giro dei test: marker dei criteri, test di integrazione, rete (spec 01).

Le regole stanno in ``pyproject.toml`` e in ``tests/conftest.py``. Qui si provano lanciando un
pytest annidato, in un altro processo, con la configurazione vera del progetto: si verifica il
comportamento (raccolta che fallisce, test deselezionati, connessione bloccata) e non solo che
la configurazione lo dichiari.
"""

import shutil
import socket
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = REPO_ROOT / "pyproject.toml"
CONFTEST = REPO_ROOT / "tests" / "conftest.py"

# Indirizzo riservato alla documentazione (TEST-NET-1, RFC 5737): non appartiene a nessuno.
EXTERNAL_ADDRESS = "192.0.2.1"
EXTERNAL_NAME = "example.com"


def _run_nested(pytester: pytest.Pytester, *args: str) -> pytest.RunResult:
    """Lancia pytest in un sottoprocesso con il ``pyproject.toml`` del progetto."""
    return pytester.runpytest_subprocess(
        "-c", str(PYPROJECT), "--rootdir", str(pytester.path), "-p", "no:cacheprovider", *args
    )


def _project_tree(pytester: pytest.Pytester) -> Path:
    """Prepara una cartella ``tests`` con una copia del ``conftest.py`` del progetto."""
    tests = pytester.mkdir("tests")
    shutil.copy(CONFTEST, tests / "conftest.py")
    (tests / "unit").mkdir()
    (tests / "integration").mkdir()
    (tests / "integration" / "test_real.py").write_text(
        "def test_uses_a_real_project():\n    pass\n", encoding="utf-8"
    )
    return tests


@pytest.mark.criterio("01-C06")
def test_criterio_marker_is_registered(pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.criterio("01-C99")
        def test_marked():
            pass
        """
    )

    result = _run_nested(pytester, "test_criterio_marker_is_registered.py")

    result.assert_outcomes(passed=1, warnings=0)
    assert result.ret == pytest.ExitCode.OK


@pytest.mark.criterio("01-C06")
def test_unregistered_marker_fails_collection(pytester):
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.criteri("01-C99")
        def test_marked():
            pass
        """
    )

    result = _run_nested(pytester, "test_unregistered_marker_fails_collection.py")

    result.assert_outcomes(errors=1)
    assert result.ret != pytest.ExitCode.OK
    result.stdout.fnmatch_lines(["*'criteri' not found in `markers` configuration option*"])


@pytest.mark.criterio("01-C07")
def test_normal_run_deselects_integration_and_blocks_network(pytester):
    tests = _project_tree(pytester)
    (tests / "unit" / "test_network.py").write_text(
        "import socket\n"
        "\n"
        "def test_reaches_an_external_host():\n"
        f"    socket.create_connection(({EXTERNAL_ADDRESS!r}, 443), timeout=1)\n",
        encoding="utf-8",
    )

    result = _run_nested(pytester, "-m", "not integration", "tests")

    result.assert_outcomes(failed=1, deselected=1)
    result.stdout.fnmatch_lines(["*NetworkAccessBlocked*"])
    result.stdout.no_fnmatch_line("*test_uses_a_real_project*")


@pytest.mark.criterio("01-C07")
def test_integration_run_selects_the_integration_folder(pytester):
    tests = _project_tree(pytester)
    (tests / "unit" / "test_plain.py").write_text("def test_plain():\n    pass\n", encoding="utf-8")

    result = _run_nested(pytester, "-m", "integration", "-v", "tests")

    result.assert_outcomes(passed=1, deselected=1)
    result.stdout.fnmatch_lines(["*test_uses_a_real_project*PASSED*"])


@pytest.mark.criterio("01-C07")
def test_connection_to_an_external_address_is_blocked():
    with pytest.raises(RuntimeError, match=EXTERNAL_ADDRESS) as excinfo:
        socket.create_connection((EXTERNAL_ADDRESS, 443), timeout=1)

    assert type(excinfo.value).__name__ == "NetworkAccessBlocked"


@pytest.mark.criterio("01-C07")
def test_resolution_of_an_external_name_is_blocked():
    with pytest.raises(RuntimeError, match=EXTERNAL_NAME) as excinfo:
        socket.getaddrinfo(EXTERNAL_NAME, 443)

    assert type(excinfo.value).__name__ == "NetworkAccessBlocked"


@pytest.mark.criterio("01-C07")
def test_loopback_stays_reachable():
    # La spec non vincola la macchina locale: una connessione al loopback non è bloccata.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        assert socket.getaddrinfo("localhost", port)
        with socket.create_connection(("127.0.0.1", port), timeout=1) as client:
            assert client.getpeername()[1] == port


def _coverage_tree(pytester: pytest.Pytester, *, with_untested_file: bool) -> None:
    """Prepara un progetto finto con il ``pyproject.toml`` vero e un pacchetto di due file.

    Il test del progetto finto carica ``covered.py`` per percorso: importare ``pynteracta_dtm``
    caricherebbe il pacchetto installato, non quello finto.
    """
    shutil.copy(PYPROJECT, pytester.path / "pyproject.toml")
    package = pytester.mkdir("src") / "pynteracta_dtm"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "covered.py").write_text("def answer():\n    return 42\n", encoding="utf-8")
    if with_untested_file:
        (package / "never_imported.py").write_text(
            "".join(f"VALUE_{index} = {index}\n" for index in range(20)), encoding="utf-8"
        )
    tests = pytester.mkdir("tests")
    (tests / "test_covered.py").write_text(
        "import importlib.util\n"
        "from pathlib import Path\n"
        "\n"
        "COVERED = Path(__file__).parents[1] / 'src' / 'pynteracta_dtm' / 'covered.py'\n"
        "\n"
        "def test_answer():\n"
        "    spec = importlib.util.spec_from_file_location('fake_covered', COVERED)\n"
        "    module = importlib.util.module_from_spec(spec)\n"
        "    spec.loader.exec_module(module)\n"
        "    assert module.answer() == 42\n",
        encoding="utf-8",
    )


def _run_coverage(pytester: pytest.Pytester) -> pytest.RunResult:
    """Lancia nel progetto finto il comando della copertura della Configurazione SDD."""
    return pytester.runpytest_subprocess(
        "-m", "not integration", "--cov", "--cov-report=term-missing", "-p", "no:cacheprovider"
    )


@pytest.mark.criterio("01-C08")
def test_coverage_report_lists_every_file_and_fails_under_threshold(pytester):
    _coverage_tree(pytester, with_untested_file=True)

    result = _run_coverage(pytester)

    result.assert_outcomes(passed=1)
    result.stdout.re_match_lines(
        [
            r"src/pynteracta_dtm/covered\.py\s+2\s+0\s+100%",
            r"src/pynteracta_dtm/never_imported\.py\s+20\s+20\s+0%\s+1-20",
            r"TOTAL\s+22\s+20\s+9%",
        ]
    )
    result.stdout.fnmatch_lines(["*Required test coverage of 85.0% not reached*"])
    assert result.ret != pytest.ExitCode.OK


@pytest.mark.criterio("01-C08")
def test_coverage_passes_when_every_file_is_tested(pytester):
    _coverage_tree(pytester, with_untested_file=False)

    result = _run_coverage(pytester)

    result.assert_outcomes(passed=1)
    result.stdout.re_match_lines([r"TOTAL\s+2\s+0\s+100%"])
    assert result.ret == pytest.ExitCode.OK
