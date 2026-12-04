"""Testes do arquivo e do JSON da entrega (briefing 2d-3, seções 1.3 e 1.4).
Tests for the delivery file and JSON (briefing 2d-3, sections 1.3 and 1.4).

Cobre o caminho da entrega, a leitura do arquivo (link simbólico, tamanho, BOM,
UTF-8), o JSON estrito e o texto dos erros. As regras de cada campo ficam em
`test_entrega.py`.
Covers the delivery path, file reading (symlink, size, BOM, UTF-8), strict JSON
and the error text. The per-field rules live in `test_entrega.py`.
"""
import json
import unittest

from roteador import entrega
from roteador.limpeza import limpar
from roteador.tests.apoio import PODE_CRIAR_LINK
from roteador.tests.apoio_entrega import (
    LIMITE_DA_ENTREGA, NOS, CenarioDeEntrega, da_conferencia, do_executor, esperado, reprovada,
)

SEM_LINK = unittest.skipUnless(
    PODE_CRIAR_LINK,
    "criar link simbolico exige privilegio neste sistema / creating symlinks needs a privilege here",
)
FINAL = "Corrija e grave a entrega de novo no mesmo caminho. Esta tentativa nao conta como volta."


class CaminhoDaEntrega(unittest.TestCase):
    def test_com_tarefa(self):
        self.assertEqual(
            entrega.caminho_entrega("executor", "backend", "T-012", 2),
            ".orquestra/entregas/executor-backend-T-012-r2.json",
        )

    def test_sem_tarefa_usa_issue(self):
        self.assertEqual(
            entrega.caminho_entrega("testes-aceite", "qa", None, 1),
            ".orquestra/entregas/testes-aceite-qa-issue-r1.json",
        )

    def test_recusa_o_que_nao_e_identificador(self):
        casos = (
            ("../x", "backend", None, 1), ("", "backend", None, 1),
            ("executor", "../qa", None, 1), ("executor", "", None, 1),
            ("executor", "backend", "T-1", 1), ("executor", "backend", "../T-001", 1),
            ("executor", "backend", None, 0), ("executor", "backend", None, -1),
            ("executor", "backend", None, True), ("executor", "backend", None, "1"),
        )
        for argumentos in casos:
            with self.subTest(argumentos=argumentos):
                with self.assertRaises(ValueError):
                    entrega.caminho_entrega(*argumentos)


class EsperadoIncoerenteComONo(CenarioDeEntrega):
    """Bug do roteador, não erro do agente: ValueError / Router bug, not an agent error: ValueError."""

    def recusa(self, esp):
        with self.assertRaises(ValueError):
            entrega.ler_entrega(self.worktree, esp, NOS)

    def test_no_desconhecido(self):
        self.recusa(esperado(no="inexistente"))

    def test_agente_que_o_no_nao_tem(self):
        self.recusa(esperado(agente="qa"))

    def test_tarefa_em_no_que_nao_leva_tarefa(self):
        self.recusa(esperado(no="conferencia", agente="qa", tarefa="T-001"))

    def test_sem_tarefa_em_no_que_leva_tarefa(self):
        self.recusa(esperado(tarefa=None))


class ArquivoDaEntrega(CenarioDeEntrega):
    def test_entrega_valida_devolve_o_conteudo(self):
        validada = self.assertValida(do_executor())
        self.assertEqual(validada, do_executor())

    def test_pasta_orquestra_ausente(self):
        validada, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertIsNone(validada)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"])

    def test_orquestra_que_e_arquivo(self):
        (self.worktree / ".orquestra").write_text("x", encoding="utf-8")
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"])

    def test_pasta_entregas_ausente(self):
        (self.worktree / ".orquestra").mkdir()
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"])

    def test_arquivo_da_entrega_ausente(self):
        (self.worktree / ".orquestra" / "entregas").mkdir(parents=True)
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"])

    def test_entrega_que_e_pasta(self):
        self.caminho(esperado()).mkdir(parents=True)
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"])

    def test_exatamente_16_kib_vale(self):
        corpo = json.dumps(do_executor())
        self.gravar_bruto(corpo + " " * (LIMITE_DA_ENTREGA - len(corpo)))
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual(erros, [])

    def test_16_kib_mais_um_byte_e_recusado_com_o_tamanho(self):
        corpo = json.dumps(do_executor())
        erros = self.assertBrutoRecusado(corpo + " " * (LIMITE_DA_ENTREGA + 1 - len(corpo)), "arquivo")
        self.assertIn(str(LIMITE_DA_ENTREGA + 1), erros[0].mensagem)

    def test_arquivo_muito_maior_que_o_limite_e_recusado_com_o_tamanho(self):
        erros = self.assertBrutoRecusado(b" " * (LIMITE_DA_ENTREGA * 4), "arquivo")
        self.assertIn(str(LIMITE_DA_ENTREGA * 4), erros[0].mensagem)

    def test_bom_tem_mensagem_propria(self):
        erros = self.assertBrutoRecusado(b"\xef\xbb\xbf" + json.dumps(do_executor()).encode(), "arquivo")
        self.assertIn("BOM", erros[0].mensagem)

    def test_utf8_invalido(self):
        self.assertBrutoRecusado(b'{"resumo": "\xff\xfe"}', "arquivo")

    def test_arquivo_vazio_e_json_invalido(self):
        self.assertBrutoRecusado(b"", "json")


@SEM_LINK
class LinksSimbolicosNaEntrega(CenarioDeEntrega):
    """Link no lugar de pasta ou de arquivo faria o roteador ler fora da worktree.
    A link in place of a folder or file would make the router read outside the worktree."""

    def entrega_fora(self):
        """Pasta fora da worktree, com uma entrega válida.
        Folder outside the worktree, with a valid delivery."""
        alvo = self.fora / ".orquestra" / "entregas"
        alvo.mkdir(parents=True)
        arquivo = alvo / entrega.caminho_entrega("executor", "backend", "T-012", 1).rsplit("/", 1)[1]
        arquivo.write_text(json.dumps(do_executor()), encoding="utf-8")
        return arquivo

    def recusado(self):
        validada, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertIsNone(validada)
        self.assertEqual([erro.campo for erro in erros], ["arquivo"], erros)
        return erros

    def test_orquestra_como_link(self):
        self.entrega_fora()
        (self.worktree / ".orquestra").symlink_to(self.fora / ".orquestra", target_is_directory=True)
        self.assertIn(".orquestra e um link simbolico", self.recusado()[0].mensagem)

    def test_entregas_como_link(self):
        self.entrega_fora()
        (self.worktree / ".orquestra").mkdir()
        (self.worktree / ".orquestra" / "entregas").symlink_to(
            self.fora / ".orquestra" / "entregas", target_is_directory=True,
        )
        self.assertIn("entregas e um link simbolico", self.recusado()[0].mensagem)

    def test_arquivo_da_entrega_como_link(self):
        original = self.entrega_fora()
        destino = self.caminho(esperado())
        destino.parent.mkdir(parents=True)
        destino.symlink_to(original)
        self.assertIn("link simbolico", self.recusado()[0].mensagem)


class JsonDaEntrega(CenarioDeEntrega):
    def test_topo_que_e_lista(self):
        self.assertBrutoRecusado("[]", "json")

    def test_topo_que_e_texto(self):
        self.assertBrutoRecusado('"x"', "json")

    def test_json_quebrado(self):
        self.assertBrutoRecusado('{"issue": ', "json")

    def test_chave_repetida_no_topo(self):
        self.assertBrutoRecusado('{"issue": "1", "issue": "2"}', "json")

    def test_chave_repetida_dentro_de_um_pedido(self):
        corpo = '{"pedidos": [{"agente": "pesquisador", "agente": "depurador"}]}'
        self.assertBrutoRecusado(corpo, "json")

    def test_nan_infinity_e_menos_infinity(self):
        for constante in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constante=constante):
                self.assertBrutoRecusado('{"rodada": %s}' % constante, "json")

    def test_aninhamento_profundo_nao_derruba_o_roteador(self):
        self.assertBrutoRecusado("[" * 5000 + "]" * 5000, "json")

    def test_inteiro_gigante_nao_derruba_o_roteador(self):
        self.assertBrutoRecusado('{"rodada": %s}' % ("9" * 5000), "json")


class TextoDosErros(CenarioDeEntrega):
    def test_mensagem_de_status_diz_o_valor_e_o_que_usar(self):
        erros = self.assertCampos(do_executor(status="feito"), ["status"])
        self.assertEqual(
            entrega.texto_dos_erros(erros).splitlines()[1],
            'campo status: "feito" nao e aceito no no executor; '
            "use concluido, bloqueado ou precisa_de_voce",
        )

    def test_mensagem_de_devolver_para_lista_as_tarefas_do_plano(self):
        esp = esperado(no="conferencia", agente="qa", tarefa=None, plano=frozenset({"T-001", "T-002"}))
        self.md()
        erros = self.assertCampos(reprovada(devolver_para=["T-099"]), ["devolver_para"], esp)
        self.assertEqual(
            entrega.texto_dos_erros(erros).splitlines()[1],
            "campo devolver_para: T-099 nao existe no plano; as tarefas do plano sao T-001, T-002",
        )

    def test_mensagem_de_detalhes_obrigatorio(self):
        erros = self.assertCampos(
            da_conferencia(status="reprovado", devolver_para=["T-001"]), ["detalhes"],
            esperado(no="conferencia", agente="qa", tarefa=None),
        )
        self.assertEqual(
            entrega.texto_dos_erros(erros).splitlines()[1],
            "campo detalhes: obrigatorio quando o status e reprovado",
        )

    @SEM_LINK
    def test_mensagem_de_link_simbolico(self):
        (self.fora / "entregas").mkdir()
        (self.worktree / ".orquestra").symlink_to(self.fora, target_is_directory=True)
        _, erros = entrega.ler_entrega(self.worktree, esperado(), NOS)
        self.assertEqual(
            entrega.texto_dos_erros(erros).splitlines()[1],
            "arquivo: .orquestra e um link simbolico; grave a entrega numa pasta comum",
        )

    def test_varios_erros_voltam_juntos(self):
        dados = do_executor(issue="43", status="feito", resumo="", rodada=True)
        _, erros = self.ler(dados)
        self.assertEqual(
            sorted(erro.campo for erro in erros), ["issue", "resumo", "rodada", "status"],
        )

    def test_texto_tem_titulo_uma_linha_por_erro_e_a_linha_final(self):
        erros = [entrega.Erro("status", "a"), entrega.Erro("arquivo", "b"), entrega.Erro("json", "c")]
        linhas = entrega.texto_dos_erros(erros).splitlines()
        self.assertEqual(linhas[0], entrega.TITULO_DOS_ERROS)
        self.assertEqual(linhas[1:-1], ["campo status: a", "arquivo: b", "json: c"])
        self.assertEqual(linhas[-1], FINAL)

    def test_nenhuma_linha_tem_caractere_de_controle(self):
        dados = do_executor(status="\x1b[31mfeito\x1b[0m\x9b\n", issue="\x07\ttrocada")
        dados["\x1b[31mx\u0085"] = 1
        _, erros = self.ler(dados)
        texto = entrega.texto_dos_erros(erros)
        self.assertGreater(len(erros), 2)
        for linha in texto.splitlines():
            self.assertEqual(limpar(linha), linha)
            self.assertNotIn("\t", linha)

    def test_campo_desconhecido_com_nome_hostil_sai_limpo(self):
        dados = do_executor()
        dados["\x1b[31mx"] = 1
        erros = self.assertCampos(dados, ["x"])
        self.assertNotIn("\x1b", entrega.texto_dos_erros(erros))

    def test_campo_desconhecido_cujo_nome_some_na_limpeza(self):
        dados = do_executor()
        dados["\x1b[31m"] = 1
        erros = self.assertCampos(dados, ["(sem nome)"])
        self.assertNotIn("\x1b", entrega.texto_dos_erros(erros))

    def test_nome_de_campo_desconhecido_e_cortado_em_40(self):
        dados = do_executor()
        dados["y" * 100] = 1
        _, erros = self.ler(dados)
        self.assertEqual(erros[0].campo, "y" * 40 + "...")


class SanitizacaoDaMensagem(CenarioDeEntrega):
    """A limpeza vale no `Erro.mensagem`, não só no `texto_dos_erros`.
    The cleaning holds in `Erro.mensagem`, not only in `texto_dos_erros`."""

    def assertLimpa(self, mensagem):
        self.assertNotIn("\x1b", mensagem)
        self.assertEqual(limpar(mensagem), mensagem)

    def test_status_com_escape_e_100_caracteres_sai_cortado_em_60(self):
        erros = self.assertCampos(do_executor(status="\x1b[31m" + "x" * 100), ["status"])
        mensagem = erros[0].mensagem
        self.assertLimpa(mensagem)
        self.assertIn('"' + "x" * 60 + '..."', mensagem)
        self.assertNotIn("x" * 61, mensagem)

    def test_chave_json_repetida_com_escape(self):
        corpo = '{"a\\u001b[31mb": 1, "a\\u001b[31mb": 2}'
        erros = self.assertBrutoRecusado(corpo, "json")
        self.assertLimpa(erros[0].mensagem)
        self.assertIn("chave repetida: ab", erros[0].mensagem)

    def test_pedido_com_chave_extra_com_escape(self):
        self.md(".orquestra/pedido-1.md")
        pedido = {"agente": "pesquisador", "detalhes": ".orquestra/pedido-1.md", "\x1b[31mx": 1}
        erros = self.assertCampos(do_executor(pedidos=[pedido]), ["pedidos[0]"])
        self.assertLimpa(erros[0].mensagem)
        self.assertIn("'x'", erros[0].mensagem)

    def test_texto_dos_erros_com_escape_e_quebra_no_meio_da_linha(self):
        texto = entrega.texto_dos_erros([entrega.Erro("status", "a\x1b[31mb\nc")])
        self.assertNotIn("\x1b", texto)
        linhas = texto.splitlines()
        self.assertEqual(len(linhas), 3)
        self.assertEqual(linhas[1], "campo status: abc")


if __name__ == "__main__":
    unittest.main()
