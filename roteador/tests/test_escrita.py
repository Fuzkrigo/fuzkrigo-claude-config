"""Testes da escrita segura em pasta de agente (briefing 2d-4, seção 1.1).
Tests for safe writing into an agent folder (briefing 2d-4, section 1.1).

Cada caso roda duas vezes: pelo caminho de `dir_fd` (Linux) e pelo caminho de
`lstat` (o do Windows, forçado aqui para o CI de Linux cobri-lo também).
Every case runs twice: through the `dir_fd` path (Linux) and through the `lstat`
path (the Windows one, forced here so the Linux CI covers it too).
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from roteador import escrita
from roteador.tests.apoio import PODE_CRIAR_LINK

SEM_LINK = unittest.skipUnless(
    PODE_CRIAR_LINK,
    "criar link simbolico exige privilegio neste sistema / creating symlinks needs a privilege here",
)
TEM_DIR_FD = (
    os.open in os.supports_dir_fd and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
)
ALVO = "conteudo que nao pode aparecer fora / content that must not appear outside"


class _Casos:
    """Os casos; as subclasses escolhem o caminho de gravação.
    The cases; the subclasses pick the writing path."""

    USA_DIR_FD = False

    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self._pasta.cleanup)
        base = Path(self._pasta.name).resolve()
        self.worktree = base / "worktree"
        self.fora = base / "fora"
        self.worktree.mkdir()
        self.fora.mkdir()
        patcher = mock.patch.object(escrita, "_usa_dir_fd", return_value=self.USA_DIR_FD)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _ler(self, relativo):
        return (self.worktree / relativo).read_text(encoding="utf-8")

    def _sem_sobras(self, pasta):
        return [p.name for p in pasta.iterdir() if p.name.endswith(".tmp")]

    def test_grava_e_le_de_volta(self):
        escrita.gravar(self.worktree, ".orquestra/roteador/a.md", "texto ação\n")
        self.assertEqual(self._ler(".orquestra/roteador/a.md"), "texto ação\n")

    def test_cria_a_pasta_que_falta_sem_sobras(self):
        escrita.gravar(self.worktree, ".orquestra/roteador/respostas/b.md", "x")
        self.assertEqual(self._sem_sobras(self.worktree / ".orquestra/roteador/respostas"), [])

    def test_substitui_arquivo_comum_existente(self):
        escrita.gravar(self.worktree, ".orquestra/a.md", "um")
        escrita.gravar(self.worktree, ".orquestra/a.md", "dois")
        self.assertEqual(self._ler(".orquestra/a.md"), "dois")

    @SEM_LINK
    def test_link_no_lugar_de_orquestra_recusa(self):
        os.symlink(self.fora, self.worktree / ".orquestra")
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree, ".orquestra/roteador/a.md", ALVO)
        self.assertEqual(list(self.fora.iterdir()), [])

    @SEM_LINK
    def test_link_no_lugar_de_orquestra_roteador_recusa(self):
        (self.worktree / ".orquestra").mkdir()
        os.symlink(self.fora, self.worktree / ".orquestra" / "roteador")
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree, ".orquestra/roteador/a.md", ALVO)
        self.assertEqual(list(self.fora.iterdir()), [])

    @SEM_LINK
    def test_link_no_lugar_de_subpasta_recusa(self):
        (self.worktree / ".orquestra" / "roteador").mkdir(parents=True)
        os.symlink(self.fora, self.worktree / ".orquestra" / "roteador" / "respostas")
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree, ".orquestra/roteador/respostas/a.md", ALVO)
        self.assertEqual(list(self.fora.iterdir()), [])

    @SEM_LINK
    def test_link_no_lugar_do_arquivo_final_e_trocado_e_o_alvo_fica_intacto(self):
        alvo = self.fora / "passwd"
        alvo.write_text("intacto", encoding="utf-8")
        (self.worktree / ".orquestra").mkdir()
        os.symlink(alvo, self.worktree / ".orquestra" / "a.md")
        escrita.gravar(self.worktree, ".orquestra/a.md", ALVO)
        final = self.worktree / ".orquestra" / "a.md"
        self.assertFalse(final.is_symlink())
        self.assertEqual(final.read_text(encoding="utf-8"), ALVO)
        self.assertEqual(alvo.read_text(encoding="utf-8"), "intacto")

    def test_pasta_no_lugar_do_arquivo_final_recusa(self):
        (self.worktree / ".orquestra" / "a.md").mkdir(parents=True)
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree, ".orquestra/a.md", "x")
        self.assertEqual(self._sem_sobras(self.worktree / ".orquestra"), [])

    def test_arquivo_comum_no_lugar_de_pasta_recusa(self):
        (self.worktree / ".orquestra").mkdir()
        (self.worktree / ".orquestra" / "roteador").write_text("x", encoding="utf-8")
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree, ".orquestra/roteador/a.md", "x")

    def test_relativo_fora_do_padrao_recusa(self):
        casos = (
            ".orquestra/../fora/a.md", ".orquestra/a/../b.md", "/etc/passwd.md",
            "a.md", "outra/a.md", ".orquestra/a.txt", ".orquestra/a", ".orquestra/",
            ".orquestra//a.md", ".orquestra/./a.md", ".orquestra/a b.md", ".orquestra/a\n.md",
            ".orquestra/a\\b.md", ".orquestra/\x1b[31ma.md", "", ".orquestra", 7, None,
        )
        for relativo in casos:
            with self.subTest(relativo=relativo):
                with self.assertRaises(escrita.EscritaRecusada):
                    escrita.gravar(self.worktree, relativo, "x")
        self.assertFalse((self.worktree / ".orquestra").exists())

    def test_mensagem_de_recusa_sai_limpa(self):
        with self.assertRaises(escrita.EscritaRecusada) as contexto:
            escrita.gravar(self.worktree, "\x1b[31mvermelho\n.md", "x")
        self.assertNotIn("\x1b", str(contexto.exception))
        self.assertNotIn("\n", str(contexto.exception))

    def test_falha_no_fsync_nao_deixa_temporario_nem_mexe_no_final(self):
        escrita.gravar(self.worktree, ".orquestra/a.md", "antigo")
        with mock.patch.object(escrita.os, "fsync", side_effect=OSError("corte")):
            with self.assertRaises(escrita.EscritaRecusada):
                escrita.gravar(self.worktree, ".orquestra/a.md", "novo")
        self.assertEqual(self._ler(".orquestra/a.md"), "antigo")
        self.assertEqual(self._sem_sobras(self.worktree / ".orquestra"), [])

    def test_worktree_que_nao_existe_recusa(self):
        with self.assertRaises(escrita.EscritaRecusada):
            escrita.gravar(self.worktree / "nao-existe", ".orquestra/a.md", "x")


@unittest.skipUnless(TEM_DIR_FD, "sem dir_fd neste sistema / no dir_fd on this system")
class EscritaPorDirFd(_Casos, unittest.TestCase):
    USA_DIR_FD = True


class EscritaPorLstat(_Casos, unittest.TestCase):
    USA_DIR_FD = False


class EscolhaDoCaminho(unittest.TestCase):
    @unittest.skipUnless(TEM_DIR_FD, "sem dir_fd neste sistema / no dir_fd on this system")
    def test_no_linux_usa_dir_fd(self):
        self.assertTrue(escrita._usa_dir_fd())

    def test_sem_dir_fd_no_sistema_usa_lstat(self):
        with mock.patch.object(escrita.os, "supports_dir_fd", set()):
            self.assertFalse(escrita._usa_dir_fd())


if __name__ == "__main__":
    unittest.main()
