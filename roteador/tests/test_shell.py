"""Prova da linha de shell com o agentes.bash de verdade (briefing 2d-2, 1.7).
Shell-line proof with the real agentes.bash (briefing 2d-2, 1.7).

O ai-jail é falso: grava os argumentos recebidos separados por NUL. A linha vai
a um bash que carrega o maquina/agentes.bash, e o que o ai-jail recebe é
comparado com o argv esperado, com o texto do papel recuperado inteiro.
ai-jail is a fake: it prints the arguments it received separated by NUL. The
line goes to a bash that loads maquina/agentes.bash, and what ai-jail receives is
compared with the expected argv, with the role text recovered whole.
"""
import json
import re
import tomllib
import unittest
import uuid
from pathlib import Path

from maquina.tests import shell_sandbox
from roteador import catalogo, perfis
from roteador.tests.apoio import RAIZ

AGENTES = catalogo.carregar(RAIZ)

# Fake que imprime cada argumento seguido de NUL; só builtins do sh.
# Fake that prints each argument followed by NUL; sh builtins only.
FAKE_AI_JAIL_NUL = "#!/bin/sh\nprintf '%s\\0' \"$@\"\n"

# O texto do papel do teste: tudo que um shell poderia interpretar.
# The test's role text: everything a shell could interpret.
TEXTO_HOSTIL = "\n".join([
    "--começa com traço",
    "aspas 'simples' e \"duplas\", $HOME, ${HOME}, `id`, $(echo pwn), $((1+1))",
    "barra \\ invertida, \\n literal, \\\\ dupla, \\$HOME",
    "tab\taqui, sino \x07, esc \x1b[0m, emoji \U0001F600, acento ação",
    "curinga * ? [a-z], til ~, bang !!, ponto e vírgula ; rm -rf /, pipe | e & e > /tmp/x",
    "'\"$(cat /etc/passwd)\"'",
    "heredoc <<EOF e EOF",
    "fim",
])


class ProvaDaLinhaDeShell(shell_sandbox.ShellSandbox):
    def setUp(self):
        super().setUp()
        fake = self.bin / "ai-jail"
        fake.write_text(FAKE_AI_JAIL_NUL, encoding="utf-8", newline="\n")
        fake.chmod(0o755)
        # Pasta hostil: espaço, aspas, cifrão, crase e parênteses.
        # Hostile folder: space, quotes, dollar sign, backtick and parentheses.
        self.pasta_textos = self.root / "textos $(echo pwn) 'q' `x`"

    def contexto(self, agente):
        return perfis.Contexto(
            issue="42", no="revisao", tarefa=None, rodada=1,
            id_sessao=str(uuid.uuid4()) if agente.cli == "claude" else None,
            prompt_inicial="Sessao de medicao: leia 'x' e $(responda) OK.",
            home=self.home, pasta_textos=self.pasta_textos,
        )

    def roda(self, chave):
        """Devolve (argumentos recebidos pelo ai-jail, argv esperado, textos, linha).
        Returns (arguments ai-jail received, expected argv, texts, line)."""
        agente = AGENTES[chave]
        contexto = self.contexto(agente)
        argv = perfis.montar_argv(agente, contexto)
        textos = perfis.gravar_texto_do_papel(agente, contexto, TEXTO_HOSTIL)
        linha = perfis.linha_de_shell(argv, textos)
        processo = self.run_bash(linha, merge_stderr=True)
        self.assertEqual(processo.returncode, 0, processo.stdout)
        recebido = processo.stdout.split("\0")[:-1]
        esperado = ["--"]
        for item in argv:
            if perfis.MARCADOR_PAPEL in item:
                conteudo = textos[perfis.MARCADOR_PAPEL].read_text(encoding="utf-8")
                item = item.replace(perfis.MARCADOR_PAPEL, conteudo)
            esperado.append(item)
        return recebido, esperado, textos, linha

    def test_claude_recebe_o_texto_do_papel_inteiro(self):
        recebido, esperado, _, _ = self.roda("code-reviewer")
        self.assertEqual(recebido, esperado)
        self.assertEqual(recebido[recebido.index("--append-system-prompt") + 1], TEXTO_HOSTIL)
        self.assertEqual(recebido[0], "--")
        self.assertEqual(recebido[1], "claude")
        self.assertEqual(recebido[-1], "Sessao de medicao: leia 'x' e $(responda) OK.")

    def test_claude_o_settings_chega_como_json_valido(self):
        recebido, _, _, _ = self.roda("code-reviewer")
        config = json.loads(recebido[recebido.index("--settings") + 1])
        self.assertIn("$HOME/.claude/hooks/check_style_prohibitions.py",
                      config["hooks"]["PreToolUse"][0]["hooks"][0]["command"])

    def test_codex_recebe_a_string_toml_que_volta_ao_texto(self):
        recebido, esperado, _, _ = self.roda("backend")
        self.assertEqual(recebido, esperado)
        argumento = recebido[-2]
        self.assertTrue(argumento.startswith("developer_instructions="))
        valor = tomllib.loads("x = " + argumento.split("=", 1)[1])["x"]
        self.assertEqual(valor, TEXTO_HOSTIL)
        self.assertIn('web_search="disabled"', recebido)

    def test_antigravity_recebe_o_argv_sem_texto_de_papel(self):
        recebido, esperado, textos, _ = self.roda("docstrings")
        self.assertEqual(recebido, esperado)
        self.assertEqual(textos, {})

    def test_a_linha_e_uma_linha_so_sem_controle(self):
        for chave in ("code-reviewer", "backend", "docstrings"):
            with self.subTest(chave=chave):
                _, _, _, linha = self.roda(chave)
                self.assertIsNone(re.search(r"[\x00-\x1f\x7f-\x9f  ]", linha), repr(linha))
                self.assertTrue(linha.startswith("_jail -- "))

    def test_o_texto_hostil_nao_aparece_literal_na_linha(self):
        _, _, _, linha = self.roda("code-reviewer")
        self.assertNotIn("começa com traço", linha)
        self.assertLess(len(linha), 4000)

    def test_nada_foi_executado_pelo_shell(self):
        """O $(echo pwn) do texto, do prompt e da pasta nunca roda.
        The $(echo pwn) in the text, the prompt and the folder never runs."""
        recebido, _, _, _ = self.roda("code-reviewer")
        self.assertIn("$(echo pwn)", TEXTO_HOSTIL)
        self.assertIn("$(echo pwn)", recebido[recebido.index("--append-system-prompt") + 1])
        self.assertTrue(Path(self.pasta_textos).is_dir())

    def test_marcador_sem_arquivo_e_erro_antes_do_shell(self):
        agente = AGENTES["code-reviewer"]
        argv = perfis.montar_argv(agente, self.contexto(agente))
        with self.assertRaises(perfis.PerfilInvalido):
            perfis.linha_de_shell(argv, {})

    def test_argumento_com_quebra_de_linha_e_recusado(self):
        for argumento in ("a\nb", "a\x00b", "a\x1bb", "a b"):
            with self.subTest(argumento=argumento):
                with self.assertRaises(perfis.PerfilInvalido):
                    perfis.linha_de_shell(["claude", argumento], {})


if __name__ == "__main__":
    unittest.main()
