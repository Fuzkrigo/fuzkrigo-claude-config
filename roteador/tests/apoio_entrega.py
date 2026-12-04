"""Cenário comum dos testes da entrega, sem casos próprios.
Shared scenario for the delivery tests, with no cases of its own.

Cada teste ganha uma worktree temporária, os nós do repositório e entregas
válidas para três tipos de nó; o caso altera só o que quer provar.
Each test gets a temporary worktree, the repository nodes and valid deliveries
for three node types; the case changes only what it wants to prove.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from roteador import catalogo, entrega, nos
from roteador.tests.apoio import RAIZ

NOS = nos.carregar(RAIZ, catalogo.carregar(RAIZ))
PLANO = frozenset({"T-001", "T-002", "T-012"})
DETALHES = ".orquestra/T-012/backend-1.md"
LIMITE_DA_ENTREGA = 16 * 1024
LIMITE_DOS_DETALHES = 256 * 1024


def esperado(no="executor", agente="backend", tarefa="T-012", rodada=1, plano=PLANO):
    """Esperado do roteador; o padrão é o executor / Router expectation; default is the executor."""
    return entrega.Esperado(
        issue="42", no=no, agente=agente, tarefa=tarefa, rodada=rodada, tarefas_do_plano=plano,
    )


def do_executor(**mudancas):
    """Entrega válida do executor, com as mudanças / Valid executor delivery, with changes."""
    base = {
        "issue": "42", "no": "executor", "agente": "backend", "tarefa": "T-012",
        "rodada": 1, "status": "concluido", "resumo": "Endpoint de cadastro implementado",
        "detalhes": None, "devolver_para": [], "pedidos": [],
    }
    return {**base, **mudancas}


def da_conferencia(**mudancas):
    """Entrega válida da conferência, sem tarefa / Valid check delivery, no task."""
    base = do_executor(
        no="conferencia", agente="qa", tarefa=None, status="aprovado",
        resumo="Suite verde e cobertura acima do piso",
    )
    return {**base, **mudancas}


def reprovada(**mudancas):
    """Conferência reprovada, com detalhes e devolver_para / Failed check, with details and give-back."""
    base = {"status": "reprovado", "detalhes": DETALHES, "devolver_para": ["T-001"]}
    return da_conferencia(**{**base, **mudancas})


def esperado_da_conferencia():
    return esperado(no="conferencia", agente="qa", tarefa=None)


def sem(base, *campos):
    """Cópia da entrega sem os campos / Copy of the delivery without the fields."""
    copia = copy.deepcopy(base)
    for campo in campos:
        del copia[campo]
    return copia


class CenarioDeEntrega(unittest.TestCase):
    """Worktree temporária e atalhos de leitura / Temporary worktree and read shortcuts."""

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        self.worktree = Path(self._pasta.name) / "worktree"
        self.worktree.mkdir()
        self.fora = Path(self._pasta.name) / "fora"
        self.fora.mkdir()

    def caminho(self, esp):
        """Onde o roteador espera a entrega / Where the router expects the delivery."""
        return self.worktree / entrega.caminho_entrega(esp.no, esp.agente, esp.tarefa, esp.rodada)

    def gravar_bruto(self, conteudo, esp=None):
        """Grava bytes (ou texto) no caminho da entrega / Writes bytes (or text) at the delivery path."""
        destino = self.caminho(esp or esperado())
        destino.parent.mkdir(parents=True, exist_ok=True)
        dados = conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo
        destino.write_bytes(dados)
        return destino

    def gravar(self, dados, esp=None):
        """Grava a entrega como JSON / Writes the delivery as JSON."""
        return self.gravar_bruto(json.dumps(dados), esp)

    def md(self, caminho=DETALHES, tamanho=20):
        """Cria o .md dos detalhes / Creates the details .md."""
        destino = self.worktree / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"x" * tamanho)
        return destino

    def ler(self, dados, esp=None):
        """Grava e lê / Writes and reads."""
        esp = esp or esperado()
        self.gravar(dados, esp)
        return entrega.ler_entrega(self.worktree, esp, NOS)

    def campos(self, dados, esp=None):
        """Campos dos erros de uma entrega / Error fields of a delivery."""
        _, erros = self.ler(dados, esp)
        return [erro.campo for erro in erros]

    def assertCampos(self, dados, esperados, esp=None):
        """A entrega é recusada, e só com estes campos / Refused, and only with these fields."""
        validada, erros = self.ler(dados, esp)
        self.assertIsNone(validada)
        self.assertEqual([erro.campo for erro in erros], list(esperados), erros)
        return erros

    def assertValida(self, dados, esp=None):
        """A entrega passa sem erro / The delivery passes without errors."""
        validada, erros = self.ler(dados, esp)
        self.assertEqual(erros, [])
        self.assertIsNotNone(validada)
        return validada

    def assertBrutoRecusado(self, conteudo, campo, esp=None):
        """Conteúdo bruto recusado com um erro só, neste campo.
        Raw content refused with one error, in this field."""
        esp = esp or esperado()
        self.gravar_bruto(conteudo, esp)
        validada, erros = entrega.ler_entrega(self.worktree, esp, NOS)
        self.assertIsNone(validada)
        self.assertEqual([erro.campo for erro in erros], [campo], erros)
        return erros
