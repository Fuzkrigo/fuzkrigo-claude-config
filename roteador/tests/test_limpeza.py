"""Testes da limpeza de caracteres de controle (briefing 2d-3, seção 1.1).
Tests for the control-character cleaning (briefing 2d-3, section 1.1).

Os casos do motor (`stripControl`, PR #19) repetem entradas e saídas, para as
duas implementações não divergirem.
The engine cases (`stripControl`, PR #19) repeat inputs and outputs, so the two
implementations do not diverge.
"""
import unittest

from roteador.limpeza import limpar, linha_segura

# Emoji fora do plano básico, em escape: vale 1 ponto de código e 2 unidades UTF-16.
# Emoji outside the basic plane, escaped: 1 code point and 2 UTF-16 units.
EMOJI = "\U0001F600"


class LimparComoOMotor(unittest.TestCase):
    """Mesmos casos de `test/conferir-faixa.test.mjs` e `fluxo.test.mjs`.
    Same cases as `test/conferir-faixa.test.mjs` and `fluxo.test.mjs`."""

    def test_tira_quebra_de_linha_e_retorno_de_carro(self):
        self.assertEqual(limpar("a\nfaixa-1: ok\r.js"), "afaixa-1: ok.js")

    def test_tira_escapes_de_7_bits_e_o_nulo(self):
        entrada = "\u001b[31mcor\u001b[0m \u001b]0;título\u0007fim\u001bc\u0000"
        self.assertEqual(limpar(entrada), "cor fim")

    def test_mantem_tabulacao_acento_e_simbolos(self):
        texto = "tab\tacento ção → ✘"
        self.assertEqual(limpar(texto), texto)

    def test_nome_hostil_de_8_bits(self):
        self.assertEqual(limpar("src/\u009b31mcommitado\u0090\u007f.js"), "src/commitado.js")

    def test_osc_terminado_por_bel_e_c1_isolado(self):
        entrada = "\u001b]0;titulo\u0007falha\u009b31m\u0085"
        self.assertEqual(limpar(entrada), "falha")

    def test_osc_de_8_bits_terminado_por_st(self):
        self.assertEqual(limpar("a\u009d0;titulo\u009cb"), "ab")

    def test_osc_terminado_por_esc_barra(self):
        self.assertEqual(limpar("a\u001b]0;titulo\u001b\\b"), "ab")

    def test_texto_vazio(self):
        self.assertEqual(limpar(""), "")

    def test_u009f_e_removido(self):
        """U+009F é o limite de cima do intervalo C1; sem ele a mutação passaria.
        U+009F is the upper bound of the C1 range; without it the mutation would survive."""
        self.assertEqual(limpar("a\u009fb"), "ab")

    def test_todo_o_intervalo_c1_e_removido(self):
        """U+009B e U+009D abrem sequências (CSI e OSC) e têm caso próprio acima.
        U+009B and U+009D open sequences (CSI and OSC) and have their own cases above."""
        for codigo in range(0x80, 0xA0):
            if codigo in (0x9B, 0x9D):
                continue
            with self.subTest(codigo=f"U+{codigo:04X}"):
                self.assertEqual(limpar("a" + chr(codigo) + "\u00e7"), "a\u00e7")

    def test_vizinhos_do_intervalo_ficam(self):
        """~ (U+007E) vem antes do DEL e U+00A0 (espaço sem quebra) vem depois do C1.
        ~ (U+007E) comes before DEL and U+00A0 (no-break space) comes after C1."""
        self.assertEqual(limpar("~\u00a0"), "~\u00a0")


class LinhaSegura(unittest.TestCase):
    """Uma linha só, sem controle, com limite de pontos de código.
    A single line, without controls, capped in code points."""

    def test_troca_tabulacao_por_espaco(self):
        self.assertEqual(linha_segura("a\tb"), "a b")

    def test_texto_no_limite_nao_e_cortado(self):
        self.assertEqual(linha_segura("x" * 10, 10), "x" * 10)

    def test_corta_um_acima_do_limite_e_termina_com_reticencias(self):
        self.assertEqual(linha_segura("x" * 11, 10), "x" * 10 + "...")

    def test_corte_nao_quebra_emoji(self):
        resultado = linha_segura(EMOJI * 5, 3)
        self.assertEqual(resultado, EMOJI * 3 + "...")
        resultado.encode("utf-8")

    def test_texto_vazio(self):
        self.assertEqual(linha_segura(""), "")

    def test_limite_padrao_e_200(self):
        self.assertEqual(linha_segura("x" * 200), "x" * 200)
        self.assertEqual(linha_segura("x" * 201), "x" * 200 + "...")

    def test_tira_controle_antes_de_contar(self):
        self.assertEqual(linha_segura("\u001b[31m" + "x" * 5 + "\u001b[0m", 5), "x" * 5)

    def test_surrogate_solto_vira_caractere_de_substituicao(self):
        resultado = linha_segura("a\ud800b")
        self.assertEqual(resultado, "a�b")
        resultado.encode("utf-8")


if __name__ == "__main__":
    unittest.main()
