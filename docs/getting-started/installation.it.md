# Installazione { #installation }

## Requisiti { #requirements }

- Python 3.12 o successivo.
- [`uv`](https://docs.astral.sh/uv/) (consigliato) oppure `pip`.

## Installare il comando { #install-the-command }

`pynteracta-dtm` non è ancora pubblicato su PyPI: si installa dal repository GitHub.

Con `uv`, come strumento a sé disponibile nel `PATH`:

```bash
uv tool install git+https://github.com/simodalla/pynteracta-dtm
```

Con `pip`, dentro un ambiente virtuale:

```bash
python -m pip install git+https://github.com/simodalla/pynteracta-dtm
```

## Extra facoltativi { #optional-extras }

Esportare le righe in YAML o Parquet richiede una libreria in più, che si installa con un extra
del pacchetto; CSV e JSON non richiedono altro:

| Extra | Aggiunge | Per |
| --- | --- | --- |
| `[yaml]` | `ruamel.yaml` | `--export` verso file `.yaml` e `.yml` |
| `[parquet]` | `pyarrow` | `--export` verso file `.parquet` |
| `[export]` | entrambe | tutti i formati di esportazione |

```bash
uv tool install "pynteracta-dtm[export] @ git+https://github.com/simodalla/pynteracta-dtm"
python -m pip install "pynteracta-dtm[parquet] @ git+https://github.com/simodalla/pynteracta-dtm"
```

Senza l'extra, un'esportazione in quel formato si ferma prima di qualunque query e dice cosa
installare; per i comandi `query` e `preview` si veda [lettura](../usage/reading.md#formats).

## Controllare l'installazione { #check-the-installation }

```bash
pynteracta-dtm --version
```

Il comando stampa il proprio nome e la versione, per esempio `pynteracta-dtm 0.1.0`.
`pynteracta-dtm --help` mostra le opzioni disponibili.

## Aggiornare o rimuovere { #upgrade-or-remove }

```bash
uv tool upgrade pynteracta-dtm
uv tool uninstall pynteracta-dtm
```

## Lavorare sul codice sorgente { #working-on-the-source-code }

Per preparare un ambiente di sviluppo si clona il repository e si segue `CONTRIBUTING.md`.
