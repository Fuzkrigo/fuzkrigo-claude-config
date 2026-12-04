"""Carrega e valida os nós do grafo que recebem entrega de agente.
Loads and validates the graph nodes that receive an agent delivery.

O arquivo é entrada não confiável, como o catálogo: cada bloco é conferido contra
a tabela do briefing 2d-3 e qualquer desvio é erro com o nó e o campo na mensagem
(fail fast).
The file is untrusted input, like the catalog: every block is checked against the
briefing 2d-3 table and any deviation is an error naming the node and the field.
"""
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

CAMINHO_DOS_NOS = "roteador/nos.toml"

# Mesma regra que o `perfis.Contexto` aplica ao campo `no`.
# Same rule `perfis.Contexto` applies to the `no` field.
PADRAO_DE_NOME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,31}")
STATUS_POSSIVEIS = frozenset({"concluido", "bloqueado", "aprovado", "reprovado", "precisa_de_voce"})
PEDIDOS_POSSIVEIS = frozenset({"pesquisador", "depurador"})
CHAVES = ("agentes", "status", "tarefa", "pedidos")


class NosInvalidos(ValueError):
    """O arquivo dos nós não obedece à tabela do briefing.
    The nodes file does not follow the briefing table."""


@dataclass(frozen=True)
class No:
    """Um nó que recebe entrega, imutável; listas viram tuplas.
    A node that receives a delivery, immutable; lists become tuples."""

    nome: str
    agentes: tuple[str, ...]
    status: tuple[str, ...]
    tarefa: bool
    pedidos: tuple[str, ...]


def _erro(nome, campo, motivo):
    """Erro com o nó e o campo / Error naming the node and the field."""
    return NosInvalidos(f"nó '{nome}': campo '{campo}': {motivo}")


def _lista(nome, campo, valor, permitidos, vazia_vale=False):
    """Lista de textos sem repetição, todos dentro de `permitidos`.
    List of texts without repeats, all inside `permitidos`."""
    if not isinstance(valor, list) or not all(isinstance(item, str) for item in valor):
        raise _erro(nome, campo, "deve ser uma lista de textos")
    if not valor and not vazia_vale:
        raise _erro(nome, campo, "não pode ser vazia")
    if len(set(valor)) != len(valor):
        raise _erro(nome, campo, "item repetido")
    for item in valor:
        if item not in permitidos:
            raise _erro(nome, campo, f"{item!r} fora de {sorted(permitidos)}")
    return tuple(valor)


def _validar_no(nome, bruto, agentes_do_catalogo):
    """Valida um bloco e devolve o No / Validates a block and returns the No."""
    if not PADRAO_DE_NOME.fullmatch(nome):
        raise NosInvalidos(f"nome de nó inválido: {nome!r} não casa {PADRAO_DE_NOME.pattern}")
    if not isinstance(bruto, dict):
        raise _erro(nome, "(bloco)", "deve ser uma tabela")
    for campo in bruto:
        if campo not in CHAVES:
            raise _erro(nome, campo, "chave desconhecida")
    for campo in CHAVES:
        if campo not in bruto:
            raise _erro(nome, campo, "chave faltando")
    if not isinstance(bruto["tarefa"], bool):
        raise _erro(nome, "tarefa", "deve ser booleano")
    return No(
        nome=nome,
        agentes=_lista(nome, "agentes", bruto["agentes"], agentes_do_catalogo),
        status=_lista(nome, "status", bruto["status"], STATUS_POSSIVEIS),
        tarefa=bruto["tarefa"],
        pedidos=_lista(nome, "pedidos", bruto["pedidos"], PEDIDOS_POSSIVEIS, vazia_vale=True),
    )


def _ler_toml(raiz):
    """Lê o TOML; arquivo ausente ou quebrado é erro explícito.
    Reads the TOML; a missing or broken file is an explicit error."""
    caminho = raiz / CAMINHO_DOS_NOS
    try:
        with caminho.open("rb") as arquivo:
            return tomllib.load(arquivo)
    except OSError as erro:
        raise NosInvalidos(f"arquivo dos nós ilegível em {caminho}: {erro}") from erro
    except tomllib.TOMLDecodeError as erro:
        raise NosInvalidos(f"arquivo dos nós com TOML inválido em {caminho}: {erro}") from erro


def carregar(raiz, catalogo):
    """Carrega e valida os nós da raiz; devolve nome -> No. `catalogo` é o
    resultado de `catalogo.carregar`: os agentes de um nó têm de estar nele.
    Loads and validates the root's nodes; returns name -> No. `catalogo` is the
    result of `catalogo.carregar`: a node's agents must be in it."""
    dados = _ler_toml(Path(raiz))
    desconhecidos = sorted(set(dados) - {"nos"})
    if desconhecidos:
        raise NosInvalidos(f"bloco desconhecido nos nós: {desconhecidos}")
    blocos = dados.get("nos")
    if not isinstance(blocos, dict) or not blocos:
        raise NosInvalidos("o arquivo precisa do bloco [nos.<nome>]")
    return {nome: _validar_no(nome, bruto, set(catalogo)) for nome, bruto in blocos.items()}
