"""Testes do catálogo de agentes (briefing 2d-2, seção 1.2).
Tests for the agent catalog (briefing 2d-2, section 1.2).

O catálogo do repositório tem de carregar com os 15 agentes; cada regra da
tabela tem um caso que reprova, com o catálogo escrito num diretório temporário.
The repository catalog must load with the 15 agents; every rule in the table has
a case that fails, with the catalog written to a temporary directory.
"""
import dataclasses
import os
import tempfile
import unittest
from pathlib import Path

from roteador import catalogo
from roteador.tests.apoio import RAIZ, dados_do_repositorio, montar_raiz



def _pode_criar_link_simbolico():
    """No Windows, criar link exige privilégio; sem ele o caso é pulado.
    On Windows, creating a link needs a privilege; without it the case is skipped."""
    with tempfile.TemporaryDirectory() as pasta:
        try:
            os.symlink(Path(pasta) / "alvo", Path(pasta) / "link")
        except (OSError, NotImplementedError):
            return False
    return True


PODE_CRIAR_LINK = _pode_criar_link_simbolico()

CHAVES = {
    "orquestrador", "analista-spec", "arquiteto", "qa", "frontend", "backend",
    "dados", "code-reviewer", "seguranca", "docstrings", "documentacao",
    "project-manager", "integrador", "depurador", "pesquisador",
}

# chave: (cli, modelo, esforco, prazo_min) / key: (cli, model, effort, deadline)
ESPERADO = {
    "orquestrador": ("claude", "sonnet", "high", 20),
    "analista-spec": ("claude", "sonnet", "high", 25),
    "arquiteto": ("claude", "opus", "max", 30),
    "qa": ("claude", "sonnet", "high", 40),
    "frontend": ("codex", "gpt-6.2-sol", "medium", 45),
    "backend": ("codex", "gpt-6.2-sol", "medium", 45),
    "dados": ("codex", "gpt-6.2-sol", "medium", 45),
    "code-reviewer": ("claude", "opus", "high", 25),
    "seguranca": ("claude", "opus", "high", 25),
    "docstrings": ("agy", "gemini-4-hydrogen-medium", "", 25),
    "documentacao": ("claude", "sonnet", "high", 30),
    "project-manager": ("claude", "sonnet", "medium", 30),
    "integrador": ("codex", "gpt-6.2-sol", "high", 30),
    "depurador": ("codex", "gpt-6.2-sol", "high", 30),
    "pesquisador": ("agy", "gemini-4-hydrogen-medium", "", 20),
}


class CatalogoDoRepositorio(unittest.TestCase):
    """O catálogo real / The real catalog."""

    @classmethod
    def setUpClass(cls):
        cls.agentes = catalogo.carregar(RAIZ)

    def test_carrega_os_15_agentes(self):
        self.assertEqual(set(self.agentes), CHAVES)

    def test_cli_modelo_esforco_e_prazo_de_cada_agente(self):
        for chave, esperado in ESPERADO.items():
            with self.subTest(chave=chave):
                agente = self.agentes[chave]
                real = (agente.cli, agente.modelo, agente.esforco, agente.prazo_min)
                self.assertEqual(real, esperado)

    def test_agente_e_imutavel_e_sem_lista_mutavel(self):
        agente = self.agentes["qa"]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            agente.prazo_min = 1
        for campo in ("anexos", "ferramentas", "mcp", "skills"):
            self.assertIsInstance(getattr(agente, campo), tuple, campo)

    def test_chave_do_agente_acompanha_o_catalogo(self):
        for chave, agente in self.agentes.items():
            self.assertEqual(agente.chave, chave)

    def test_so_o_project_manager_tem_mcp(self):
        com_mcp = {c for c, a in self.agentes.items() if a.mcp}
        self.assertEqual(com_mcp, {"project-manager"})
        self.assertEqual(self.agentes["project-manager"].mcp, ("linear",))

    def test_so_o_pesquisador_tem_web_e_a_ferramenta_de_busca(self):
        com_web = {c for c, a in self.agentes.items() if a.web}
        self.assertEqual(com_web, {"pesquisador"})
        com_busca = {c for c, a in self.agentes.items() if "search_web" in a.ferramentas}
        self.assertEqual(com_busca, {"pesquisador"})

    def test_executores_tem_faixa_e_os_outros_nao(self):
        for chave, agente in self.agentes.items():
            esperada = chave if chave in {"frontend", "backend", "dados"} else None
            self.assertEqual(agente.faixa, esperada, chave)

    def test_ferramentas_do_antigravity_e_do_codex(self):
        self.assertEqual(
            self.agentes["docstrings"].ferramentas, ("read_file", "edit_file", "write_file"),
        )
        self.assertEqual(
            self.agentes["pesquisador"].ferramentas, ("read_file", "write_file", "search_web"),
        )
        for chave in ("frontend", "backend", "dados", "integrador", "depurador"):
            self.assertEqual(self.agentes[chave].ferramentas, (), chave)

    def test_papeis_que_escrevem_a_entrega_tem_write(self):
        """Code Reviewer e Segurança gravam a entrega; quem garante que não
        alteram código é o diff do roteador, não a lista de ferramentas.
        Code Reviewer and Security write the delivery; the router's diff, not the
        tool list, guarantees they do not change code."""
        for chave in ("code-reviewer", "seguranca"):
            self.assertIn("Write", self.agentes[chave].ferramentas, chave)

    def test_papeis_vem_de_agents_ou_de_papeis(self):
        self.assertEqual(self.agentes["code-reviewer"].papel, "agents/code-reviewer.md")
        self.assertEqual(self.agentes["seguranca"].papel, "agents/security-reviewer.md")
        self.assertEqual(self.agentes["docstrings"].papel, "agents/docstrings-manager.md")
        self.assertEqual(self.agentes["documentacao"].papel, "agents/project-documentation.md")
        self.assertEqual(self.agentes["project-manager"].papel, "agents/project-manager.md")
        self.assertEqual(self.agentes["frontend"].papel, "roteador/papeis/executor.md")
        self.assertEqual(self.agentes["qa"].adendo, None)
        self.assertEqual(
            self.agentes["seguranca"].adendo, "roteador/papeis/adendos/seguranca.md",
        )

    def test_anexos(self):
        self.assertEqual(self.agentes["arquiteto"].anexos, ("PATTERNS.md",))
        for chave in ("qa", "frontend", "backend", "dados", "code-reviewer", "integrador"):
            self.assertEqual(self.agentes[chave].anexos, ("CODIGO.md",), chave)
        for chave in ("seguranca", "depurador", "pesquisador", "docstrings"):
            self.assertEqual(self.agentes[chave].anexos, (), chave)


class RegrasDoCatalogo(unittest.TestCase):
    """Cada regra reprova, com mensagem que diz o agente e o campo.
    Every rule fails, with a message naming the agent and the field."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        self.dados = dados_do_repositorio()
        self.agentes = self.dados["agentes"]

    def carrega(self, ausentes=()):
        return catalogo.carregar(montar_raiz(self.pasta, self.dados, ausentes))

    def recusa(self, agente, campo, ausentes=()):
        """O catálogo alterado reprova e a mensagem cita agente e campo.
        The changed catalog fails and the message cites agent and field."""
        with self.assertRaises(catalogo.CatalogoInvalido) as erro:
            self.carrega(ausentes)
        mensagem = str(erro.exception)
        self.assertIn(f"'{agente}'", mensagem)
        self.assertIn(f"'{campo}'", mensagem)

    def test_catalogo_sem_alteracao_carrega(self):
        self.assertEqual(set(self.carrega()), CHAVES)

    def test_chave_a_mais(self):
        self.agentes["qa"]["extra"] = "x"
        self.recusa("qa", "extra")

    def test_chave_a_menos_em_cada_campo_obrigatorio(self):
        obrigatorios = (
            "nome", "cli", "modelo", "esforco", "papel", "anexos", "ferramentas",
            "mcp", "web", "skills", "prazo_min",
        )
        for campo in obrigatorios:
            with self.subTest(campo=campo):
                self.setUp()
                del self.agentes["qa"][campo]
                self.recusa("qa", campo)

    def test_adendo_e_faixa_sao_opcionais(self):
        self.assertNotIn("adendo", self.agentes["qa"])
        self.assertNotIn("faixa", self.agentes["qa"])
        self.assertEqual(self.carrega()["qa"].adendo, None)

    def test_bool_nao_vale_como_inteiro_no_prazo(self):
        self.agentes["qa"]["prazo_min"] = True
        self.recusa("qa", "prazo_min")

    def test_prazo_fora_de_1_a_240(self):
        for prazo in (0, -5, 241):
            with self.subTest(prazo=prazo):
                self.agentes["qa"]["prazo_min"] = prazo
                self.recusa("qa", "prazo_min")
        for prazo in (1, 240):
            with self.subTest(prazo=prazo):
                self.agentes["qa"]["prazo_min"] = prazo
                self.assertEqual(self.carrega()["qa"].prazo_min, prazo)

    def test_tipo_errado(self):
        casos = (
            ("qa", "nome", 5), ("qa", "ferramentas", "Read"), ("qa", "anexos", "CODIGO.md"),
            ("qa", "web", "false"), ("qa", "skills", [1]), ("qa", "mcp", "linear"),
            ("qa", "prazo_min", "30"), ("qa", "papel", 7), ("qa", "adendo", 7),
            ("qa", "modelo", 3), ("qa", "cli", ["claude"]), ("qa", "esforco", 1),
        )
        for agente, campo, valor in casos:
            with self.subTest(campo=campo):
                self.setUp()
                self.agentes[agente][campo] = valor
                self.recusa(agente, campo)

    def test_cli_desconhecida(self):
        self.agentes["qa"]["cli"] = "gemini"
        self.recusa("qa", "cli")

    def test_modelo_fora_do_padrao(self):
        for modelo in ("Sonnet", "-sonnet", "sonnet 4", "sonnet;ls", "", "a\nb", "sonnet\n"):
            with self.subTest(modelo=modelo):
                self.agentes["qa"]["modelo"] = modelo
                self.recusa("qa", "modelo")

    def test_esforco_invalido_para_a_cli(self):
        casos = (
            ("qa", "minimal"), ("qa", ""), ("qa", "altissimo"),
            ("frontend", "max"), ("frontend", ""),
            ("docstrings", "high"), ("docstrings", "low"),
        )
        for agente, esforco in casos:
            with self.subTest(agente=agente, esforco=esforco):
                self.setUp()
                self.agentes[agente]["esforco"] = esforco
                self.recusa(agente, "esforco")

    def test_esforco_valido_por_cli(self):
        for valor in ("low", "medium", "high", "xhigh", "max"):
            self.agentes["qa"]["esforco"] = valor
            self.assertEqual(self.carrega()["qa"].esforco, valor)
        for valor in ("minimal", "low", "medium", "high", "xhigh"):
            self.agentes["frontend"]["esforco"] = valor
            self.assertEqual(self.carrega()["frontend"].esforco, valor)

    def test_ferramenta_fora_da_lista_do_antigravity(self):
        for ferramenta in ("run_command", "invoke_subagent", "swarm", "Read", "edit_files"):
            with self.subTest(ferramenta=ferramenta):
                self.setUp()
                self.agentes["docstrings"]["ferramentas"] = ["read_file", ferramenta]
                self.recusa("docstrings", "ferramentas")

    def test_ferramenta_fora_da_lista_do_claude(self):
        for ferramenta in ("WebFetch", "read_file", "bash", "Task", ""):
            with self.subTest(ferramenta=ferramenta):
                self.setUp()
                self.agentes["qa"]["ferramentas"] = ["Read", ferramenta]
                self.recusa("qa", "ferramentas")

    def test_codex_nao_tem_ferramentas(self):
        self.agentes["frontend"]["ferramentas"] = ["Read"]
        self.recusa("frontend", "ferramentas")

    def test_ferramentas_repetidas(self):
        self.agentes["qa"]["ferramentas"] = ["Read", "Read"]
        self.recusa("qa", "ferramentas")

    def test_search_web_num_agente_sem_web(self):
        self.agentes["docstrings"]["ferramentas"] = ["read_file", "search_web"]
        self.recusa("docstrings", "ferramentas")

    def test_search_web_com_web(self):
        self.agentes["docstrings"]["ferramentas"] = ["read_file", "search_web"]
        self.agentes["docstrings"]["web"] = True
        with self.assertRaises(catalogo.CatalogoInvalido) as erro:
            self.carrega()
        self.assertIn("'web'", str(erro.exception))

    def test_mcp_em_outro_agente(self):
        self.agentes["qa"]["mcp"] = ["linear"]
        self.recusa("qa", "mcp")

    def test_mcp_desconhecido_no_project_manager(self):
        self.agentes["project-manager"]["mcp"] = ["linear", "notion"]
        self.recusa("project-manager", "mcp")

    def test_web_em_outro_agente(self):
        self.agentes["qa"]["web"] = True
        self.recusa("qa", "web")

    def test_faixa_fora_dos_executores(self):
        self.agentes["qa"]["faixa"] = "backend"
        self.recusa("qa", "faixa")

    def test_faixa_invalida_ou_faltando_no_executor(self):
        self.agentes["backend"]["faixa"] = "mobile"
        self.recusa("backend", "faixa")
        del self.agentes["backend"]["faixa"]
        self.recusa("backend", "faixa")

    def test_caminho_com_dois_pontos(self):
        """O alvo existe e fica dentro da raiz: só a regra do '..' reprova.
        The target exists and stays inside the root: only the '..' rule fails."""
        self.agentes["qa"]["papel"] = "roteador/../roteador/papeis/qa.md"
        self.recusa("qa", "papel")

    def test_caminho_com_dois_pontos_para_fora_da_raiz(self):
        self.agentes["qa"]["anexos"] = ["../CODIGO.md"]
        self.recusa("qa", "anexos")

    def test_caminho_absoluto(self):
        self.agentes["qa"]["papel"] = f"{self.pasta}/roteador/papeis/qa.md"
        self.recusa("qa", "papel")

    @unittest.skipUnless(
        PODE_CRIAR_LINK,
        "sem privilégio para criar link simbólico / no privilege to create symlinks",
    )
    def test_papel_que_e_link_simbolico_para_fora_da_raiz(self):
        """O link existe e aponta para um arquivo real, mas fora da raiz.
        The link exists and points to a real file, but outside the root."""
        raiz = montar_raiz(self.pasta, self.dados)
        with tempfile.TemporaryDirectory() as fora:
            alvo = Path(fora) / "fora.md"
            alvo.write_text("# fora da raiz / outside the root\n", encoding="utf-8")
            link = raiz / self.agentes["qa"]["papel"]
            link.unlink()
            link.symlink_to(alvo)
            with self.assertRaises(catalogo.CatalogoInvalido) as erro:
                catalogo.carregar(raiz)
        mensagem = str(erro.exception)
        self.assertIn("'qa'", mensagem)
        self.assertIn("'papel'", mensagem)
        self.assertIn("link simbólico", mensagem)

    def test_caminho_com_barra_invertida(self):
        self.agentes["qa"]["papel"] = "roteador\\papeis\\qa.md"
        self.recusa("qa", "papel")

    def test_caminho_vazio(self):
        self.agentes["qa"]["adendo"] = ""
        self.recusa("qa", "adendo")

    def test_arquivo_inexistente(self):
        self.agentes["qa"]["papel"] = "roteador/papeis/nao-existe.md"
        self.recusa("qa", "papel", ausentes={"roteador/papeis/nao-existe.md"})

    def test_anexo_inexistente(self):
        self.agentes["arquiteto"]["anexos"] = ["NAO-EXISTE.md"]
        self.recusa("arquiteto", "anexos", ausentes={"NAO-EXISTE.md"})

    def test_caminho_que_e_pasta(self):
        self.agentes["qa"]["papel"] = "roteador"
        self.recusa("qa", "papel")

    def test_agente_a_mais(self):
        self.agentes["extra"] = dict(self.agentes["qa"])
        with self.assertRaises(catalogo.CatalogoInvalido) as erro:
            self.carrega()
        self.assertIn("extra", str(erro.exception))

    def test_agente_a_menos(self):
        del self.agentes["dados"]
        with self.assertRaises(catalogo.CatalogoInvalido) as erro:
            self.carrega()
        self.assertIn("dados", str(erro.exception))

    def test_bloco_de_topo_desconhecido(self):
        self.dados["outro"] = {}
        with self.assertRaises(catalogo.CatalogoInvalido):
            self.carrega()

    def test_catalogo_ausente_ou_toml_invalido(self):
        with tempfile.TemporaryDirectory() as vazia:
            with self.assertRaises(catalogo.CatalogoInvalido):
                catalogo.carregar(vazia)
        raiz = montar_raiz(self.pasta, self.dados)
        (raiz / "roteador" / "catalogo.toml").write_text("[agentes\n", encoding="utf-8")
        with self.assertRaises(catalogo.CatalogoInvalido):
            catalogo.carregar(raiz)

    def test_nome_para_mostrar_sem_controle(self):
        for nome in ("", "a\nb", "x" * 61):
            with self.subTest(nome=nome):
                self.agentes["qa"]["nome"] = nome
                self.recusa("qa", "nome")


if __name__ == "__main__":
    unittest.main()
