"""Apoio dos testes do roteador, sem casos próprios.
Support for the router tests, with no cases of its own.

Monta uma raiz temporária com um catálogo alterado e os arquivos que ele cita,
para cada regra do catálogo ter um caso que reprova.
Builds a temporary root with a changed catalog and the files it cites, so every
catalog rule has a case that fails.
"""
import copy
import json
import os
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
CAMINHO_CATALOGO = RAIZ / "roteador" / "catalogo.toml"
CAMPOS_DE_CAMINHO = ("papel", "adendo")


def dados_do_repositorio():
    """Cópia do catálogo do repositório, pronta para alterar.
    Copy of the repository catalog, ready to be changed."""
    with CAMINHO_CATALOGO.open("rb") as arquivo:
        return copy.deepcopy(tomllib.load(arquivo))


def _valor_toml(valor):
    """Valor em TOML: texto, booleano, inteiro ou lista.
    TOML value: text, boolean, integer or list."""
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, int):
        return str(valor)
    if isinstance(valor, list):
        return "[" + ", ".join(_valor_toml(item) for item in valor) + "]"
    return json.dumps(valor)


def toml_de(dados):
    """Escreve o catálogo como TOML (um bloco por agente).
    Writes the catalog as TOML (one block per agent)."""
    linhas = []
    for chave, agente in dados["agentes"].items():
        linhas.append(f"[agentes.{chave}]")
        linhas.extend(f"{campo} = {_valor_toml(valor)}" for campo, valor in agente.items())
        linhas.append("")
    for bloco in dados:
        if bloco != "agentes":
            linhas.append(f"[{bloco}]")
    return "\n".join(linhas)


def _caminhos_citados(dados):
    """Todo caminho de arquivo que o catálogo cita.
    Every file path the catalog cites."""
    for agente in dados["agentes"].values():
        for campo in CAMPOS_DE_CAMINHO:
            if isinstance(agente.get(campo), str):
                yield agente[campo]
        anexos = agente.get("anexos")
        if isinstance(anexos, list):
            yield from (anexo for anexo in anexos if isinstance(anexo, str))


def montar_raiz(pasta, dados, ausentes=()):
    """Grava o catálogo e cria os arquivos citados, menos os ausentes.
    Writes the catalog and creates the cited files, except the absent ones."""
    raiz = Path(pasta)
    (raiz / "roteador").mkdir(parents=True, exist_ok=True)
    (raiz / "roteador" / "catalogo.toml").write_text(
        toml_de(dados), encoding="utf-8", newline="\n",
    )
    for caminho in _caminhos_citados(dados):
        if caminho in ausentes:
            continue
        alvo = Path(os.path.normpath(raiz / caminho))
        if not caminho or alvo.is_dir():
            continue
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text("# texto de teste / test text\n", encoding="utf-8", newline="\n")
    return raiz
