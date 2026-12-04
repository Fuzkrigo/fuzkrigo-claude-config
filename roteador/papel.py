"""Monta o texto de cada papel: regras comuns, papel, adendo, skills, faixa e anexos.
Assembles each role's text: common rules, role, addendum, skills, lane and attachments.

Toda leitura parte do parâmetro `raiz`. Nunca se lê de ~/.claude: a caixa grava
ali, e um agente poderia reescrever o papel de outro (I3).
Every read starts from the `raiz` parameter. Nothing is ever read from ~/.claude:
the jail writes there, and an agent could rewrite another one's role (I3).
"""
from pathlib import Path

CAMINHO_DAS_REGRAS_COMUNS = "roteador/papeis/_comum.md"
# O Linux recusa um argumento único acima de 128 KiB; o texto vai inteiro num argumento.
# Linux refuses a single argument above 128 KiB; the text goes whole in one argument.
LIMITE_DE_BYTES = 100_000
CERCA_DO_CABECALHO = "---\n"


class PapelInvalido(ValueError):
    """Não foi possível montar o texto do papel / The role text cannot be assembled."""


def _ler(raiz, caminho):
    """Lê um arquivo da raiz em UTF-8; falha com o caminho na mensagem.
    Reads a root file as UTF-8; fails with the path in the message."""
    try:
        return (raiz / caminho).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        raise PapelInvalido(f"não foi possível ler {caminho}: {erro}") from erro


def _sem_cabecalho(texto, caminho):
    """Tira o cabeçalho YAML (--- ... ---) do começo, se houver.
    Drops the YAML header (--- ... ---) at the start, if any."""
    if not texto.startswith(CERCA_DO_CABECALHO):
        return texto
    fim = texto.find("\n---\n", len(CERCA_DO_CABECALHO) - 1)
    if fim >= 0:
        return texto[fim + len("\n---\n"):]
    if texto.endswith("\n---"):
        return ""
    raise PapelInvalido(f"{caminho}: cabeçalho YAML sem a cerca de fechamento")


def _partes(agente, raiz):
    """As partes na ordem do briefing, sem os brancos das pontas.
    The parts in the briefing's order, without the edge whitespace."""
    partes = [_ler(raiz, CAMINHO_DAS_REGRAS_COMUNS)]
    partes.append(_sem_cabecalho(_ler(raiz, agente.papel), agente.papel))
    if agente.adendo:
        partes.append(_ler(raiz, agente.adendo))
    if agente.skills:
        partes.append("Skills que você usa: " + ", ".join(agente.skills))
    if agente.faixa:
        partes.append(f"Sua faixa: {agente.faixa}")
    for anexo in agente.anexos:
        partes.append(f"## Anexo: {Path(anexo).name}\n\n{_ler(raiz, anexo)}")
    return [parte.strip() for parte in partes]


def texto_do_papel(agente, raiz):
    """Texto completo do papel, partes separadas por uma linha em branco.
    Full role text, parts separated by one blank line."""
    texto = "\n\n".join(_partes(agente, Path(raiz)))
    tamanho = len(texto.encode("utf-8"))
    if tamanho > LIMITE_DE_BYTES:
        raise PapelInvalido(
            f"agente '{agente.chave}': o texto do papel tem {tamanho} bytes, "
            f"acima do limite de {LIMITE_DE_BYTES}",
        )
    return texto
