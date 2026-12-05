"""Testes do grafo como dado (briefing 2d-4, seção 1.3).
Tests for the graph as data (briefing 2d-4, section 1.3).

O `grafo.toml` do repositório tem de carregar; cada regra do carregador tem um caso
que reprova, com o arquivo escrito num diretório temporário.
The repository `grafo.toml` must load; every loader rule has a case that fails, with
the file written to a temporary directory.
"""
import dataclasses
import tempfile
import unittest
from pathlib import Path

from roteador import catalogo, grafo, nos
from roteador.tests.apoio import RAIZ
from roteador.tests.apoio_grafo import dados_do_grafo, gravar_grafo

CATALOGO = catalogo.carregar(RAIZ)
NOS = nos.carregar(RAIZ, CATALOGO)

ORDEM = (
    "spec", "contrato", "tarefas", "validar-faixas", "testes-aceite", "executores",
    "juncao", "conferencia", "revisao", "seguranca", "docstrings", "documentacao",
    "gate", "commits",
)


class GrafoDoRepositorio(unittest.TestCase):
    def setUp(self):
        self.g = grafo.carregar(RAIZ, NOS, CATALOGO)

    def test_a_ordem_das_etapas_e_a_do_briefing(self):
        self.assertEqual(self.g.ordem, ORDEM)

    def test_tipos_das_etapas(self):
        tipos = {nome: etapa.tipo for nome, etapa in self.g.etapas.items()}
        self.assertEqual({n for n, t in tipos.items() if t == "roteador"}, {"juncao", "gate"})
        self.assertEqual({n for n, t in tipos.items() if t == "voce"}, {"validar-faixas", "commits"})
        self.assertEqual(len([t for t in tipos.values() if t == "agente"]), 10)

    def test_etapas_de_agente_apontam_para_o_no_certo(self):
        self.assertEqual(self.g.etapas["executores"].no, "executor")
        self.assertEqual(self.g.etapas["spec"].no, "spec")
        self.assertIsNone(self.g.etapas["gate"].no)

    def test_documentacao_tem_a_condicao_pergunta(self):
        condicoes = {n: e.condicao for n, e in self.g.etapas.items() if e.condicao}
        self.assertEqual(condicoes, {"documentacao": "pergunta"})

    def test_limites_do_briefing(self):
        self.assertEqual(self.g.limites.voltas_por_tarefa, 3)
        self.assertEqual(self.g.limites.erros_de_entrega_seguidos, 3)
        self.assertEqual(self.g.limites.rodadas_com_pedido, 2)
        self.assertEqual(self.g.limites.reprovacoes_para_consulta, 2)
        self.assertEqual(self.g.limites.estabilidade_s, 3)

    def test_recomeco_e_fechamento(self):
        self.assertEqual(self.g.recomeco, "conferencia")
        self.assertEqual(self.g.executores_ao_aprovar, "conferencia")
        self.assertEqual(self.g.fim_da_issue, frozenset({"orquestrador", "qa"}))

    def test_seguinte(self):
        self.assertEqual(self.g.seguinte("spec"), "contrato")
        self.assertEqual(self.g.seguinte("gate"), "commits")
        self.assertIsNone(self.g.seguinte("commits"))

    def test_seguinte_de_etapa_desconhecida_falha(self):
        with self.assertRaises(KeyError):
            self.g.seguinte("nao-existe")

    def test_imutavel(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            self.g.recomeco = "revisao"


class RegrasDoCarregador(unittest.TestCase):
    def carregar(self, dados):
        with tempfile.TemporaryDirectory() as pasta:
            return grafo.carregar(gravar_grafo(pasta, dados), NOS, CATALOGO)

    def recusa(self, dados, *trechos):
        with self.assertRaises(grafo.GrafoInvalido) as contexto:
            self.carregar(dados)
        for trecho in trechos:
            self.assertIn(trecho, str(contexto.exception))

    def test_o_arquivo_sem_alteracao_carrega(self):
        self.assertEqual(self.carregar(dados_do_grafo()).ordem, ORDEM)

    def test_chave_desconhecida_no_topo(self):
        dados = dados_do_grafo()
        dados["intrusa"] = 1
        self.recusa(dados, "intrusa")

    def test_chave_faltando_no_topo_uma_por_uma(self):
        for chave in ("ordem", "recomeco", "limites", "fechamento", "etapas"):
            with self.subTest(chave=chave):
                dados = dados_do_grafo()
                del dados[chave]
                self.recusa(dados, chave)

    def test_ordem_com_etapa_repetida_faltando_ou_a_mais(self):
        for mudanca in (
            lambda o: o + ["spec"], lambda o: o[:-1], lambda o: o + ["inventada"],
            lambda o: [*o[:-1], 7],
        ):
            with self.subTest():
                dados = dados_do_grafo()
                dados["ordem"] = mudanca(dados["ordem"])
                self.recusa(dados, "ordem")

    def test_ordem_que_nao_e_lista(self):
        dados = dados_do_grafo()
        dados["ordem"] = "spec"
        self.recusa(dados, "ordem")

    def test_recomeco_fora_da_ordem_ou_antes_da_juncao(self):
        for valor in ("inventada", "spec", 3):
            with self.subTest(valor=valor):
                dados = dados_do_grafo()
                dados["recomeco"] = valor
                self.recusa(dados, "recomeco")

    def test_limites_chave_desconhecida_e_faltando(self):
        dados = dados_do_grafo()
        dados["limites"]["sobra"] = 1
        self.recusa(dados, "limites", "sobra")
        for chave in dados_do_grafo()["limites"]:
            with self.subTest(chave=chave):
                dados = dados_do_grafo()
                del dados["limites"][chave]
                self.recusa(dados, chave)

    def test_limites_inteiros_positivos(self):
        for chave in ("voltas_por_tarefa", "erros_de_entrega_seguidos", "rodadas_com_pedido",
                      "reprovacoes_para_consulta"):
            for valor in (0, -1, True, "3", 1.5):
                with self.subTest(chave=chave, valor=valor):
                    dados = dados_do_grafo()
                    dados["limites"][chave] = valor
                    self.recusa(dados, chave)

    def test_estabilidade_numero_positivo(self):
        for valor in (0, -1, True, "3"):
            with self.subTest(valor=valor):
                dados = dados_do_grafo()
                dados["limites"]["estabilidade_s"] = valor
                self.recusa(dados, "estabilidade_s")
        dados = dados_do_grafo()
        dados["limites"]["estabilidade_s"] = 0.5
        self.assertEqual(self.carregar(dados).limites.estabilidade_s, 0.5)

    def test_fechamento_chaves_e_valores(self):
        dados = dados_do_grafo()
        dados["fechamento"]["sobra"] = 1
        self.recusa(dados, "fechamento", "sobra")
        for chave in ("executores_ao_aprovar", "fim_da_issue"):
            dados = dados_do_grafo()
            del dados["fechamento"][chave]
            self.recusa(dados, chave)

    def test_executores_ao_aprovar_precisa_ser_etapa_de_agente(self):
        for valor in ("inventada", "gate", 3):
            with self.subTest(valor=valor):
                dados = dados_do_grafo()
                dados["fechamento"]["executores_ao_aprovar"] = valor
                self.recusa(dados, "executores_ao_aprovar")

    def test_fim_da_issue_com_agente_fora_do_catalogo_ou_repetido(self):
        for valor in (["inventado"], ["qa", "qa"], "qa", [3]):
            with self.subTest(valor=valor):
                dados = dados_do_grafo()
                dados["fechamento"]["fim_da_issue"] = valor
                self.recusa(dados, "fim_da_issue")

    def test_etapas_com_nome_a_mais_ou_faltando(self):
        dados = dados_do_grafo()
        dados["etapas"]["inventada"] = {"tipo": "voce"}
        self.recusa(dados, "etapas", "inventada")
        dados = dados_do_grafo()
        del dados["etapas"]["gate"]
        self.recusa(dados, "etapas", "gate")

    def test_etapa_chave_desconhecida_e_tipo_faltando(self):
        dados = dados_do_grafo()
        dados["etapas"]["spec"]["sobra"] = 1
        self.recusa(dados, "spec", "sobra")
        dados = dados_do_grafo()
        del dados["etapas"]["spec"]["tipo"]
        self.recusa(dados, "spec", "tipo")

    def test_tipo_fora_do_conjunto_ou_diferente_do_da_etapa(self):
        for etapa, tipo in (("spec", "inventado"), ("spec", "voce"), ("gate", "agente"),
                            ("commits", "roteador"), ("juncao", "voce"), ("spec", 3)):
            with self.subTest(etapa=etapa, tipo=tipo):
                dados = dados_do_grafo()
                dados["etapas"][etapa]["tipo"] = tipo
                self.recusa(dados, etapa, "tipo")

    def test_etapa_de_agente_precisa_de_no_que_exista(self):
        dados = dados_do_grafo()
        del dados["etapas"]["spec"]["no"]
        self.recusa(dados, "spec", "no")
        dados = dados_do_grafo()
        dados["etapas"]["spec"]["no"] = "nao-existe"
        self.recusa(dados, "spec", "nao-existe")

    def test_etapa_que_nao_e_de_agente_nao_leva_no(self):
        dados = dados_do_grafo()
        dados["etapas"]["gate"]["no"] = "spec"
        self.recusa(dados, "gate", "no")

    def test_condicao_fora_do_conjunto(self):
        for valor in ("sempre", 3):
            with self.subTest(valor=valor):
                dados = dados_do_grafo()
                dados["etapas"]["documentacao"]["condicao"] = valor
                self.recusa(dados, "documentacao", "condicao")

    def test_bloco_de_etapa_que_nao_e_tabela(self):
        dados = dados_do_grafo()
        dados["etapas"]["spec"] = "agente"
        self.recusa(dados, "spec")

    def test_arquivo_ausente(self):
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaises(grafo.GrafoInvalido):
                grafo.carregar(Path(pasta), NOS, CATALOGO)

    def test_toml_quebrado(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "roteador"
            destino.mkdir()
            (destino / "grafo.toml").write_text("ordem = [", encoding="utf-8")
            with self.assertRaises(grafo.GrafoInvalido):
                grafo.carregar(Path(pasta), NOS, CATALOGO)


if __name__ == "__main__":
    unittest.main()
