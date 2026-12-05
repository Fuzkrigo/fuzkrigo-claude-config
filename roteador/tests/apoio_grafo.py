"""Apoio dos testes do grafo, sem casos próprios.
Support for the graph tests, with no cases of its own.

Escreve um `grafo.toml` alterado numa raiz temporária, para cada regra do
carregador ter um caso que reprova.
Writes a changed `grafo.toml` in a temporary root, so every loader rule has a
case that fails.
"""
import copy
import json
import tomllib
from pathlib import Path

from roteador.tests.apoio import RAIZ, _valor_toml

CAMINHO_GRAFO = RAIZ / "roteador" / "grafo.toml"


def dados_do_grafo():
    """Cópia do grafo do repositório, pronta para alterar.
    Copy of the repository graph, ready to be changed."""
    with CAMINHO_GRAFO.open("rb") as arquivo:
        return copy.deepcopy(tomllib.load(arquivo))


def toml_do_grafo(dados):
    """Escreve o grafo como TOML: escalares, depois uma tabela por bloco.
    Writes the graph as TOML: scalars first, then one table per block."""
    linhas = [f"{chave} = {_valor_toml(valor)}" for chave, valor in dados.items()
              if not isinstance(valor, dict)]
    for chave, valor in dados.items():
        if not isinstance(valor, dict):
            continue
        if chave == "etapas":
            continue
        linhas.append(f"[{chave}]")
        linhas.extend(f"{campo} = {_valor_toml(item)}" for campo, item in valor.items())
    etapas = dados.get("etapas", {})
    soltas = {nome: valor for nome, valor in etapas.items() if not isinstance(valor, dict)}
    if soltas:
        linhas.append("[etapas]")
        linhas.extend(f"{json.dumps(nome)} = {_valor_toml(valor)}" for nome, valor in soltas.items())
    for nome, etapa in etapas.items():
        if not isinstance(etapa, dict):
            continue
        linhas.append(f"[etapas.{json.dumps(nome)}]")
        linhas.extend(f"{campo} = {_valor_toml(item)}" for campo, item in etapa.items())
    return "\n".join(linhas) + "\n"


def gravar_grafo(pasta, dados):
    """Grava `roteador/grafo.toml` na raiz temporária / Writes `roteador/grafo.toml` in the temp root."""
    destino = Path(pasta) / "roteador"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "grafo.toml").write_text(toml_do_grafo(dados), encoding="utf-8", newline="\n")
    return Path(pasta)
