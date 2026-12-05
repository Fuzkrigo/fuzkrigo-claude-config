"""Testes do plano das faixas (briefing 2d-4, seção 1.5).
Tests for the lane plan (briefing 2d-4, section 1.5).
"""
import unittest

from roteador.plano import Plano, PlanoInvalido, TarefaDoPlano


def tarefas(**mudancas):
    base = {
        "T-001": TarefaDoPlano("backend", ("src/a.py",)),
        "T-002": TarefaDoPlano("backend", ("src/b.py",)),
        "T-003": TarefaDoPlano("frontend", ("web/c.js",)),
    }
    return {**base, **mudancas}


FAIXAS = {"api": ("T-001", "T-002"), "tela": ("T-003",)}


class PlanoValido(unittest.TestCase):
    def test_cria_e_responde(self):
        plano = Plano(tarefas(), FAIXAS)
        self.assertEqual(plano.agente_da_faixa("api"), "backend")
        self.assertEqual(plano.faixa_da_tarefa("T-003"), "tela")
        self.assertEqual(plano.ids, frozenset({"T-001", "T-002", "T-003"}))
        self.assertEqual(plano.faixas["api"], ("T-001", "T-002"))

    def test_vai_e_volta_pelo_dicionario(self):
        plano = Plano(tarefas(), FAIXAS)
        self.assertEqual(Plano.de_dict(plano.para_dict()), plano)

    def test_de_dict_valida_como_o_construtor(self):
        bruto = Plano(tarefas(), FAIXAS).para_dict()
        bruto["faixas"]["api"] = ["T-001"]
        with self.assertRaises(PlanoInvalido):
            Plano.de_dict(bruto)


class PlanoInvalido_(unittest.TestCase):
    def recusa(self, ts, fs, trecho):
        with self.assertRaises(PlanoInvalido) as contexto:
            Plano(ts, fs)
        self.assertIn(trecho, str(contexto.exception))

    def test_tarefa_fora_do_padrao(self):
        for nome in ("T-1", "t-001", "../T-001", "T-001\n", "T-" + "9" * 20):
            with self.subTest(nome=nome):
                self.recusa({nome: TarefaDoPlano("backend", ())}, {"api": (nome,)}, "tarefa")

    def test_agente_que_nao_e_executor(self):
        self.recusa(tarefas(**{"T-001": TarefaDoPlano("qa", ())}), FAIXAS, "agente")

    def test_tarefa_sem_faixa(self):
        self.recusa(tarefas(), {"api": ("T-001", "T-002")}, "T-003")

    def test_tarefa_em_duas_faixas(self):
        self.recusa(tarefas(), {"api": ("T-001", "T-002"), "tela": ("T-003", "T-001")}, "T-001")

    def test_tarefa_repetida_na_mesma_faixa(self):
        self.recusa(tarefas(), {"api": ("T-001", "T-001", "T-002"), "tela": ("T-003",)}, "T-001")

    def test_faixa_com_tarefa_que_nao_existe(self):
        self.recusa(tarefas(), {**FAIXAS, "x": ("T-999",)}, "T-999")

    def test_faixa_vazia(self):
        self.recusa(tarefas(), {**FAIXAS, "vazia": ()}, "vazia")

    def test_faixa_com_dois_agentes(self):
        self.recusa(tarefas(), {"api": ("T-001", "T-003"), "tela": ("T-002",)}, "um agente por faixa")

    def test_nome_de_faixa_fora_do_padrao(self):
        self.recusa(tarefas(), {"../x": ("T-001", "T-002"), "tela": ("T-003",)}, "faixa")

    def test_plano_sem_tarefas(self):
        self.recusa({}, {}, "vazio")

    def test_arquivos_invalidos(self):
        for arquivos in (("",), ("a\nb",), (3,), "a.py"):
            with self.subTest(arquivos=arquivos):
                self.recusa(tarefas(**{"T-001": TarefaDoPlano("backend", arquivos)}), FAIXAS, "arquivos")


if __name__ == "__main__":
    unittest.main()
