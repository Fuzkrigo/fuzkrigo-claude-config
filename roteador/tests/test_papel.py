"""Testes da montagem do texto de cada papel (briefing 2d-2, seção 1.3).
Tests for the assembly of each role's text (briefing 2d-2, section 1.3).

A ordem é: regras comuns, papel (sem o cabeçalho YAML), adendo, linha de skills,
linha da faixa e anexos, separados por uma linha em branco.
The order is: common rules, role (without the YAML header), addendum, skills
line, lane line and attachments, separated by one blank line.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from roteador import catalogo, papel
from roteador.tests.apoio import RAIZ, dados_do_repositorio, montar_raiz

LIMITE = 100_000


def escreve(raiz, caminho, texto):
    alvo = Path(raiz) / caminho
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(texto, encoding="utf-8", newline="\n")


class MontagemDoTexto(unittest.TestCase):
    """Com uma raiz temporária de conteúdo reconhecível.
    With a temporary root whose content is recognizable."""

    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.dados = dados_do_repositorio()
        self.agentes = self.dados["agentes"]
        self.pasta = pasta.name

    def monta(self, chave):
        """Agente da raiz temporária, com conteúdo marcado em cada arquivo.
        Agent of the temporary root, with marked content in every file."""
        raiz = montar_raiz(self.pasta, self.dados)
        escreve(raiz, "roteador/papeis/_comum.md", "COMUM\n")
        agente = catalogo.carregar(raiz)[chave]
        return raiz, agente

    def test_ordem_das_partes_e_separador(self):
        self.agentes["code-reviewer"]["skills"] = ["fuzkrigo-spec-driven", "iniciar-projeto"]
        raiz, agente = self.monta("code-reviewer")
        escreve(raiz, agente.papel, "---\nname: x\n---\n# PAPEL\ncorpo\n")
        escreve(raiz, agente.adendo, "# ADENDO\n")
        escreve(raiz, "CODIGO.md", "# CODIGO\nregras\n")
        esperado = "\n\n".join([
            "COMUM", "# PAPEL\ncorpo", "# ADENDO",
            "Skills que você usa: fuzkrigo-spec-driven, iniciar-projeto",
            "## Anexo: CODIGO.md\n\n# CODIGO\nregras",
        ])
        self.assertEqual(papel.texto_do_papel(agente, raiz), esperado)

    def test_cabecalho_yaml_removido_so_no_inicio(self):
        raiz, agente = self.monta("code-reviewer")
        escreve(raiz, agente.papel, "---\nname: x\ntools: Read\n---\ncorpo\n\n---\n\nrodape\n")
        texto = papel.texto_do_papel(agente, raiz)
        self.assertNotIn("name: x", texto)
        self.assertNotIn("tools: Read", texto)
        self.assertIn("corpo\n\n---\n\nrodape", texto)

    def test_papel_sem_cabecalho_fica_inteiro(self):
        raiz, agente = self.monta("qa")
        escreve(raiz, agente.papel, "# QA\nlinha\n")
        self.assertIn("# QA\nlinha", papel.texto_do_papel(agente, raiz))

    def test_cabecalho_sem_fechamento_e_erro(self):
        raiz, agente = self.monta("code-reviewer")
        escreve(raiz, agente.papel, "---\nname: x\ncorpo sem fechar\n")
        with self.assertRaises(papel.PapelInvalido):
            papel.texto_do_papel(agente, raiz)

    def test_anexo_com_titulo_do_nome_do_arquivo(self):
        raiz, agente = self.monta("arquiteto")
        escreve(raiz, "PATTERNS.md", "padroes\n")
        texto = papel.texto_do_papel(agente, raiz)
        self.assertTrue(texto.endswith("## Anexo: PATTERNS.md\n\npadroes"))

    def test_sem_adendo_sem_skills_sem_anexo(self):
        raiz, agente = self.monta("depurador")
        escreve(raiz, agente.papel, "# DEPURADOR\n")
        self.assertEqual(papel.texto_do_papel(agente, raiz), "COMUM\n\n# DEPURADOR")

    def test_linha_da_faixa_so_nos_executores(self):
        raiz, backend = self.monta("backend")
        texto = papel.texto_do_papel(backend, raiz)
        self.assertIn("\n\nSua faixa: backend\n\n", texto)
        for chave in ("qa", "integrador", "depurador"):
            _, outro = self.monta(chave)
            self.assertNotIn("Sua faixa:", papel.texto_do_papel(outro, raiz), chave)

    def test_faixa_vem_antes_dos_anexos(self):
        raiz, backend = self.monta("backend")
        texto = papel.texto_do_papel(backend, raiz)
        self.assertLess(texto.index("Sua faixa:"), texto.index("## Anexo: CODIGO.md"))

    def test_limite_de_100000_bytes_em_utf8(self):
        raiz, agente = self.monta("depurador")
        escreve(raiz, agente.papel, "x")
        base = len(papel.texto_do_papel(agente, raiz).encode("utf-8"))
        escreve(raiz, agente.papel, "x" * (LIMITE - base + 1))
        self.assertEqual(len(papel.texto_do_papel(agente, raiz).encode("utf-8")), LIMITE)
        escreve(raiz, agente.papel, "x" * (LIMITE - base + 2))
        with self.assertRaises(papel.PapelInvalido) as erro:
            papel.texto_do_papel(agente, raiz)
        self.assertIn(str(LIMITE + 1), str(erro.exception))

    def test_limite_conta_bytes_e_nao_caracteres(self):
        raiz, agente = self.monta("depurador")
        escreve(raiz, agente.papel, "é" * 60_000)
        with self.assertRaises(papel.PapelInvalido):
            papel.texto_do_papel(agente, raiz)

    def test_acentos_e_emoji_passam_inteiros(self):
        raiz, agente = self.monta("depurador")
        escreve(raiz, agente.papel, "Atenção: ação \U0001F600\n")
        self.assertIn("Atenção: ação \U0001F600", papel.texto_do_papel(agente, raiz))

    def test_arquivo_ausente_e_erro_claro(self):
        raiz, agente = self.monta("depurador")
        (raiz / "roteador/papeis/_comum.md").unlink()
        with self.assertRaises(papel.PapelInvalido) as erro:
            papel.texto_do_papel(agente, raiz)
        self.assertIn("_comum.md", str(erro.exception))

    def test_nunca_le_de_claude_agents_na_home(self):
        """Um HOME falso com um code-reviewer diferente não pode vazar para o texto.
        A fake HOME with a different code-reviewer must not leak into the text."""
        raiz, agente = self.monta("code-reviewer")
        escreve(raiz, agente.papel, "# DA RAIZ\n")
        home = Path(self.pasta) / "home-falsa"
        escreve(home, ".claude/agents/code-reviewer.md", "# DA HOME FALSA\n")
        escreve(home, ".claude/CODIGO.md", "# CODIGO DA HOME FALSA\n")
        ambiente = {"HOME": home.as_posix(), "USERPROFILE": str(home)}
        with mock.patch.dict(os.environ, ambiente):
            texto = papel.texto_do_papel(agente, raiz)
        self.assertIn("# DA RAIZ", texto)
        self.assertNotIn("FALSA", texto)


class TextosDoRepositorio(unittest.TestCase):
    """Os 15 textos reais / The 15 real texts."""

    @classmethod
    def setUpClass(cls):
        cls.agentes = catalogo.carregar(RAIZ)

    def test_todos_montam_dentro_do_limite(self):
        for chave, agente in self.agentes.items():
            with self.subTest(chave=chave):
                texto = papel.texto_do_papel(agente, RAIZ)
                self.assertLessEqual(len(texto.encode("utf-8")), LIMITE)
                self.assertTrue(texto.startswith("# Regras comuns do grafo"))

    def test_papel_de_agents_vem_sem_cabecalho(self):
        texto = papel.texto_do_papel(self.agentes["code-reviewer"], RAIZ)
        self.assertNotIn("\nname: code-reviewer", texto)
        self.assertIn("# Revisão de Código", texto)
        self.assertIn("# Adendo do grafo: Code Reviewer", texto)

    def test_executores_levam_a_faixa_e_o_codigo_md(self):
        for chave in ("frontend", "backend", "dados"):
            texto = papel.texto_do_papel(self.agentes[chave], RAIZ)
            self.assertIn(f"Sua faixa: {chave}", texto)
            self.assertIn("## Anexo: CODIGO.md", texto)

    def test_nenhum_texto_tem_emoji_de_papel_novo(self):
        for chave in ("orquestrador", "qa", "frontend", "depurador", "pesquisador"):
            texto = papel.texto_do_papel(self.agentes[chave], RAIZ)
            self.assertFalse(any(ord(c) >= 0x1F000 for c in texto), chave)


if __name__ == "__main__":
    unittest.main()
