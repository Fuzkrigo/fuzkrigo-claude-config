"""Limpeza de caracteres de controle para texto que vem de fora (I8).
Control-character cleaning for text that comes from outside (I8).

Porta do `stripControl` do motor (`skills/fuzkrigo-spec-driven/scripts/lib/src/util/text.js`,
PR #19), com as mesmas expressões e os mesmos intervalos. Quem muda uma muda a outra.
Port of the engine's `stripControl`, with the same expressions and ranges. Whoever
changes one changes the other.
"""
import re

# Sequências de escape do terminal, nas formas de 7 e de 8 bits: OSC, CSI e as
# curtas. / Terminal escape sequences, 7-bit and 8-bit forms: OSC, CSI and the
# short ones.
SEQUENCIAS_DE_ESCAPE = re.compile(
    r"(?:\u001b\]|\u009d)[^\u0007\u001b\u009c]*(?:\u0007|\u001b\\|\u009c)?"
    r"|(?:\u001b\[|\u009b)[0-?]*[ -/]*[@-~]?"
    r"|\u001b[ -/]*[0-~]"
)
# Controles C0 e C1 e o DEL, menos a tabulação.
# C0 and C1 controls and DEL, except tab.
CARACTERES_DE_CONTROLE = re.compile(r"[\u0000-\u0008\u000a-\u001f\u007f-\u009f]")
# Surrogate solto: não vira UTF-8 e derrubaria a gravação da mensagem.
# Lone surrogate: it does not encode to UTF-8 and would break writing the message.
SURROGATE_SOLTO = re.compile(r"[\ud800-\udfff]")


def limpar(texto: str) -> str:
    """Tira as sequências de escape e depois os controles, menos a tabulação.
    Strips escape sequences and then controls, except tab."""
    return CARACTERES_DE_CONTROLE.sub("", SEQUENCIAS_DE_ESCAPE.sub("", str(texto)))


def linha_segura(texto: str, limite: int = 200) -> str:
    """Uma linha só: limpa, sem tabulação, sem surrogate e com no máximo `limite`
    pontos de código (não bytes); termina com '...' quando corta.
    A single line: cleaned, without tab, without surrogate, capped at `limite`
    code points (not bytes); ends with '...' when it cuts."""
    linha = SURROGATE_SOLTO.sub("�", limpar(texto)).replace("\t", " ")
    if len(linha) > limite:
        return linha[:limite] + "..."
    return linha
