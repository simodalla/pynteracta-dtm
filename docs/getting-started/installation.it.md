# Installazione { #installation }

## Requisiti { #requirements }

- Python 3.12 o successivo.
- [`uv`](https://docs.astral.sh/uv/) (consigliato), [`pipx`](https://pipx.pypa.io/) oppure `pip`.

## Installare il comando { #install-the-command }

`pynteracta-dtm` è pubblicato su [PyPI](https://pypi.org/project/pynteracta-dtm/).

Con `uv`, come strumento a sé disponibile nel `PATH`:

```bash
uv tool install pynteracta-dtm
```

Con `pipx`, che funziona allo stesso modo:

```bash
pipx install pynteracta-dtm
```

Con `pip`, dentro un ambiente virtuale. È anche il modo per usare la libreria dal proprio codice
Python:

```bash
python -m pip install pynteracta-dtm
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
uv tool install "pynteracta-dtm[export]"
pipx install "pynteracta-dtm[export]"
python -m pip install "pynteracta-dtm[parquet]"
```

Senza l'extra, un'esportazione in quel formato si ferma prima di qualunque query e dice cosa
installare; per i comandi `query` e `preview` si veda [lettura](../usage/reading.md#formats).

## Controllare l'installazione { #check-the-installation }

```bash
pynteracta-dtm --version
```

Il comando stampa il proprio nome e la versione, per esempio `pynteracta-dtm 0.2.0`.
`pynteracta-dtm --help` mostra le opzioni disponibili.

## Aggiornare o rimuovere { #upgrade-or-remove }

```bash
uv tool upgrade pynteracta-dtm
uv tool uninstall pynteracta-dtm
```

Le novità di ogni versione sono nel
[changelog](https://github.com/simodalla/pynteracta-dtm/blob/main/CHANGELOG.md). Prima della versione
1.0 una nuova versione minore, come la 0.3.0 dopo la 0.2.1, può contenere cambiamenti incompatibili.

### Da un'installazione fatta da git { #from-an-installation-made-from-git }

Prima della versione 0.2.0 il pacchetto si installava dal suo repository git. Per passare a PyPI si
chiede l'aggiornamento: senza `--upgrade`, `uv` tiene la versione che trova.

```bash
uv tool install --upgrade pynteracta-dtm
```

Chi aveva un extra lo indica di nuovo: `"pynteracta-dtm[export]"`. Profili e sessioni non cambiano.

## Installare una versione precisa su un server { #install-a-given-version-on-a-server }

Dove i comandi sono lanciati dai timer conviene installare una versione esatta, così cambia solo quando
lo si decide:

```bash
uv tool install "pynteracta-dtm==0.2.0"
```

`uv tool upgrade` non tocca una versione esatta. Per passare a un'altra, la si indica:

```bash
uv tool install "pynteracta-dtm==0.2.1"
```

Se qualcosa non funziona, si torna alla versione precedente allo stesso modo:

```bash
uv tool install "pynteracta-dtm==0.2.0"
```

Un extra si scrive prima della versione: `"pynteracta-dtm[export]==0.2.0"`. La versione esatta riguarda
solo `pynteracta-dtm`: ogni installazione prende le versioni delle dipendenze disponibili in quel
momento.

## Lavorare sul codice sorgente { #working-on-the-source-code }

Per preparare un ambiente di sviluppo si clona il repository e si segue `CONTRIBUTING.md`.
