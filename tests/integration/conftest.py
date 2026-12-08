# SPDX-License-Identifier: Apache-2.0
"""Test di integrazione: usano un progetto BigQuery reale e non fanno parte del giro normale.

Ogni test di questa cartella riceve da solo il marker ``integration`` (lo assegna
``tests/conftest.py``), quindi ``pytest -m "not integration"`` non lo raccoglie e la guardia di
rete non lo riguarda. Si lanciano solo su richiesta esplicita, con ``pytest -m integration``, e
prendono progetto e dataset da variabili d'ambiente non versionate (RNF-009).

La cartella nasce vuota: fixture e variabili d'ambiente arrivano con la spec che scrive il primo
test di integrazione.
"""
