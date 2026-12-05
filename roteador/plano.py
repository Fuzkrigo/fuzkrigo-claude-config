"""O plano das faixas: quem faz cada tarefa e como elas se agrupam.
The lane plan: who does each task and how they are grouped.

Vem do planejador (2d-6 e 2d-7), a partir do `tasks.md`, e é dado de agente: por isso é
validado ao criar e não se confia nele depois (fail fast).
It comes from the planner (2d-6 and 2d-7), from `tasks.md`, and it is agent data: so it
is validated on creation and not trusted afterwards (fail fast).
"""
from dataclasses import dataclass

from roteador.catalogo import EXECUTORES
from roteador.leitura import tem_controle
from roteador.perfis import PADRAO_DE_IDENTIFICADOR, PADRAO_DE_TAREFA

# Cabe com folga no prompt inicial de 500 caracteres (ver `mensagens`).
# Fits the 500-character initial prompt with room to spare (see `mensagens`).
TAMANHO_MAXIMO_DA_TAREFA = 16


class PlanoInvalido(ValueError):
    """O plano não obedece às regras / The plan does not follow the rules."""


@dataclass(frozen=True)
class TarefaDoPlano:
    """O agente executor e os arquivos que a tarefa pode tocar.
    The executor agent and the files the task may touch."""

    agente: str
    arquivos: tuple[str, ...]


def _conferir_tarefa(nome, tarefa):
    if not isinstance(nome, str) or not PADRAO_DE_TAREFA.fullmatch(nome) or len(nome) > TAMANHO_MAXIMO_DA_TAREFA:
        raise PlanoInvalido(f"tarefa fora do padrão T-001 (até {TAMANHO_MAXIMO_DA_TAREFA} caracteres)")
    if tarefa.agente not in EXECUTORES:
        raise PlanoInvalido(f"tarefa {nome}: agente {tarefa.agente!r} não é executor ({sorted(EXECUTORES)})")
    arquivos = tarefa.arquivos
    if (not isinstance(arquivos, tuple)
            or any(not isinstance(a, str) or not a or tem_controle(a) for a in arquivos)):
        raise PlanoInvalido(f"tarefa {nome}: arquivos deve ser uma tupla de textos não vazios, sem controle")


def _conferir_faixa(nome, ids, tarefas, vistas):
    if not isinstance(nome, str) or not PADRAO_DE_IDENTIFICADOR.fullmatch(nome):
        raise PlanoInvalido("faixa com nome fora do padrão de identificador")
    if not ids:
        raise PlanoInvalido(f"faixa {nome} vazia")
    for id_ in ids:
        if id_ not in tarefas:
            raise PlanoInvalido(f"faixa {nome}: a tarefa {id_} não existe no plano")
        if id_ in vistas:
            raise PlanoInvalido(f"tarefa {id_} em mais de um lugar; cada tarefa fica em exatamente uma faixa")
        vistas.add(id_)
    if len({tarefas[id_].agente for id_ in ids}) != 1:
        raise PlanoInvalido(f"faixa {nome}: um agente por faixa; achei mais de um")


@dataclass(frozen=True)
class Plano:
    """Tarefas (`T-xxx` -> agente e arquivos) e faixas (nome -> tarefas, em ordem).
    Tasks (`T-xxx` -> agent and files) and lanes (name -> tasks, in order)."""

    tarefas: dict
    faixas: dict

    def __post_init__(self):
        if not self.tarefas:
            raise PlanoInvalido("plano vazio: sem tarefas")
        for nome, tarefa in self.tarefas.items():
            _conferir_tarefa(nome, tarefa)
        vistas = set()
        for nome, ids in self.faixas.items():
            _conferir_faixa(nome, tuple(ids), self.tarefas, vistas)
        faltando = sorted(set(self.tarefas) - vistas)
        if faltando:
            raise PlanoInvalido(f"tarefas sem faixa: {faltando}; cada tarefa fica em exatamente uma faixa")

    @property
    def ids(self):
        return frozenset(self.tarefas)

    def agente_da_faixa(self, faixa):
        return self.tarefas[self.faixas[faixa][0]].agente

    def faixa_da_tarefa(self, tarefa):
        return next(nome for nome, ids in self.faixas.items() if tarefa in ids)

    def para_dict(self):
        """A forma gravada no estado / The form recorded in the state."""
        return {
            "tarefas": {n: {"agente": t.agente, "arquivos": list(t.arquivos)} for n, t in self.tarefas.items()},
            "faixas": {n: list(ids) for n, ids in self.faixas.items()},
        }

    @classmethod
    def de_dict(cls, bruto):
        """Reconstrói e revalida a partir do estado / Rebuilds and revalidates from the state."""
        return cls(
            {n: TarefaDoPlano(t["agente"], tuple(t["arquivos"])) for n, t in bruto["tarefas"].items()},
            {n: tuple(ids) for n, ids in bruto["faixas"].items()},
        )
