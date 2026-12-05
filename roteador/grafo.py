"""Carrega e valida o grafo de cada issue (briefing 2d-4, seção 1.3).
Loads and validates each issue's graph (briefing 2d-4, section 1.3).

Como o catálogo e os nós, o arquivo é entrada não confiável: cada chave e cada
valor é conferido, e qualquer desvio é erro com o campo na mensagem (fail fast).
Like the catalog and the nodes, the file is untrusted input: every key and value
is checked, and any deviation is an error naming the field.
"""
import tomllib
from dataclasses import dataclass
from pathlib import Path

CAMINHO_DO_GRAFO = "roteador/grafo.toml"

# O tipo que cada etapa precisa ter: o código do núcleo depende dele.
# The type each step must have: the core code depends on it.
TIPO_DA_ETAPA = {
    "spec": "agente", "contrato": "agente", "tarefas": "agente", "validar-faixas": "voce",
    "testes-aceite": "agente", "executores": "agente", "juncao": "roteador",
    "conferencia": "agente", "revisao": "agente", "seguranca": "agente",
    "docstrings": "agente", "documentacao": "agente", "gate": "roteador", "commits": "voce",
}
CONDICOES = frozenset({"pergunta"})
CHAVES_DO_TOPO = ("ordem", "recomeco", "limites", "fechamento", "etapas")
LIMITES_INTEIROS = (
    "voltas_por_tarefa", "erros_de_entrega_seguidos", "rodadas_com_pedido",
    "reprovacoes_para_consulta",
)
CHAVES_DOS_LIMITES = (*LIMITES_INTEIROS, "estabilidade_s")
CHAVES_DO_FECHAMENTO = ("executores_ao_aprovar", "fim_da_issue")
CHAVES_DA_ETAPA = ("tipo", "no", "condicao")


class GrafoInvalido(ValueError):
    """O arquivo do grafo não obedece às regras do briefing.
    The graph file does not follow the briefing rules."""


@dataclass(frozen=True)
class Etapa:
    """Uma etapa da issue / One step of the issue."""

    nome: str
    tipo: str
    no: str | None
    condicao: str | None


@dataclass(frozen=True)
class Limites:
    """Os limites do grafo / The graph limits."""

    voltas_por_tarefa: int
    erros_de_entrega_seguidos: int
    rodadas_com_pedido: int
    reprovacoes_para_consulta: int
    estabilidade_s: float


@dataclass(frozen=True)
class Grafo:
    """O grafo validado e imutável / The validated, immutable graph."""

    ordem: tuple[str, ...]
    etapas: dict
    limites: Limites
    recomeco: str
    executores_ao_aprovar: str
    fim_da_issue: frozenset

    def seguinte(self, nome):
        """A etapa depois de `nome`, ou None na última / The step after `nome`, or None on the last."""
        if nome not in self.etapas:
            raise KeyError(nome)
        indice = self.ordem.index(nome)
        return self.ordem[indice + 1] if indice + 1 < len(self.ordem) else None


def _erro(campo, motivo):
    return GrafoInvalido(f"grafo: campo '{campo}': {motivo}")


def _ler_toml(raiz):
    caminho = raiz / CAMINHO_DO_GRAFO
    try:
        with caminho.open("rb") as arquivo:
            return tomllib.load(arquivo)
    except OSError as erro:
        raise GrafoInvalido(f"arquivo do grafo ilegível em {caminho}: {erro}") from erro
    except tomllib.TOMLDecodeError as erro:
        raise GrafoInvalido(f"arquivo do grafo com TOML inválido em {caminho}: {erro}") from erro


def _chaves(bruto, campo, obrigatorias, opcionais=()):
    """Nem chave a mais, nem a menos / Neither extra nor missing keys."""
    if not isinstance(bruto, dict):
        raise _erro(campo, "deve ser uma tabela")
    for chave in bruto:
        if chave not in obrigatorias and chave not in opcionais:
            raise _erro(f"{campo}.{chave}" if campo else chave, "chave desconhecida")
    for chave in obrigatorias:
        if chave not in bruto:
            raise _erro(f"{campo}.{chave}" if campo else chave, "chave faltando")


def _ordem(valor):
    if not isinstance(valor, list) or not all(isinstance(item, str) for item in valor):
        raise _erro("ordem", "deve ser uma lista de textos")
    if len(set(valor)) != len(valor):
        raise _erro("ordem", "etapa repetida")
    if set(valor) != set(TIPO_DA_ETAPA):
        raise _erro("ordem", f"deve ter exatamente as etapas {sorted(TIPO_DA_ETAPA)}")
    return tuple(valor)


def _numero_positivo(campo, valor, inteiro):
    tipos = int if inteiro else (int, float)
    if isinstance(valor, bool) or not isinstance(valor, tipos) or valor <= 0:
        raise _erro(campo, f"deve ser {'inteiro' if inteiro else 'número'} maior que zero")
    return valor


def _limites(bruto):
    _chaves(bruto, "limites", CHAVES_DOS_LIMITES)
    valores = {
        chave: _numero_positivo(f"limites.{chave}", bruto[chave], chave in LIMITES_INTEIROS)
        for chave in CHAVES_DOS_LIMITES
    }
    return Limites(**valores)


def _etapa(nome, bruto, nos):
    campo = f"etapas.{nome}"
    _chaves(bruto, campo, ("tipo",), ("no", "condicao"))
    tipo = bruto["tipo"]
    if tipo != TIPO_DA_ETAPA[nome]:
        raise _erro(f"{campo}.tipo", f"a etapa {nome} deve ter o tipo {TIPO_DA_ETAPA[nome]!r}")
    no = bruto.get("no")
    if tipo == "agente" and (not isinstance(no, str) or no not in nos):
        raise _erro(f"{campo}.no", f"{no!r} não existe no nos.toml")
    if tipo != "agente" and no is not None:
        raise _erro(f"{campo}.no", "só etapa de agente leva nó")
    condicao = bruto.get("condicao")
    if condicao is not None and (not isinstance(condicao, str) or condicao not in CONDICOES):
        raise _erro(f"{campo}.condicao", f"{condicao!r} fora de {sorted(CONDICOES)}")
    return Etapa(nome, tipo, no, condicao)


def _etapas(bruto, nos):
    _chaves(bruto, "etapas", tuple(TIPO_DA_ETAPA))
    return {nome: _etapa(nome, bloco, nos) for nome, bloco in bruto.items()}


def _fechamento(bruto, etapas, catalogo):
    _chaves(bruto, "fechamento", CHAVES_DO_FECHAMENTO)
    ao_aprovar = bruto["executores_ao_aprovar"]
    if not isinstance(ao_aprovar, str) or ao_aprovar not in etapas or etapas[ao_aprovar].tipo != "agente":
        raise _erro("fechamento.executores_ao_aprovar", "deve ser uma etapa de agente")
    lista = bruto["fim_da_issue"]
    if (not isinstance(lista, list) or len(set(map(str, lista))) != len(lista)
            or any(not isinstance(item, str) or item not in catalogo for item in lista)):
        raise _erro("fechamento.fim_da_issue", "deve ser uma lista, sem repetição, de agentes do catálogo")
    return ao_aprovar, frozenset(lista)


def _recomeco(valor, ordem):
    if not isinstance(valor, str) or valor not in ordem or ordem.index(valor) <= ordem.index("juncao"):
        raise _erro("recomeco", "deve ser uma etapa depois da junção")
    return valor


def carregar(raiz, nos, catalogo):
    """Carrega e valida o grafo da raiz; `nos` e `catalogo` são os já carregados.
    Loads and validates the root's graph; `nos` and `catalogo` are the loaded ones."""
    dados = _ler_toml(Path(raiz))
    _chaves(dados, "", CHAVES_DO_TOPO)
    ordem = _ordem(dados["ordem"])
    etapas = _etapas(dados["etapas"], nos)
    ao_aprovar, fim = _fechamento(dados["fechamento"], etapas, catalogo)
    return Grafo(
        ordem=ordem, etapas=etapas, limites=_limites(dados["limites"]),
        recomeco=_recomeco(dados["recomeco"], ordem),
        executores_ao_aprovar=ao_aprovar, fim_da_issue=fim,
    )
