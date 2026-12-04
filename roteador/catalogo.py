"""Carrega e valida o catálogo de agentes do roteador.
Loads and validates the router's agent catalog.

O catálogo é entrada não confiável: o que ele diz vira argumento de linha de
comando e caminho de arquivo. Por isso cada campo é conferido contra a tabela do
briefing 2d-2 antes de qualquer uso, e qualquer desvio é erro com o agente e o
campo na mensagem (fail fast).
The catalog is untrusted input: what it says becomes a command-line argument and
a file path. So every field is checked against the briefing 2d-2 table before
any use, and any deviation is an error naming the agent and the field.
"""
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path

CAMINHO_DO_CATALOGO = "roteador/catalogo.toml"

CHAVES_DOS_AGENTES = frozenset({
    "orquestrador", "analista-spec", "arquiteto", "qa", "frontend", "backend",
    "dados", "code-reviewer", "seguranca", "docstrings", "documentacao",
    "project-manager", "integrador", "depurador", "pesquisador",
})
EXECUTORES = frozenset({"frontend", "backend", "dados"})
FAIXAS = frozenset({"frontend", "backend", "dados"})

OBRIGATORIAS = (
    "nome", "cli", "modelo", "esforco", "papel", "anexos", "ferramentas",
    "mcp", "web", "skills", "prazo_min",
)
OPCIONAIS = ("adendo", "faixa")

ESFORCOS = {
    "claude": frozenset({"low", "medium", "high", "xhigh", "max"}),
    "codex": frozenset({"minimal", "low", "medium", "high", "xhigh"}),
    "agy": frozenset({""}),
}
FERRAMENTAS = {
    "claude": frozenset({"Bash", "Read", "Edit", "Write", "Glob", "Grep"}),
    "agy": frozenset({"read_file", "edit_file", "write_file", "search_web"}),
    "codex": frozenset(),
}
SERVIDORES_MCP = frozenset({"linear"})

PADRAO_DE_MODELO = re.compile(r"[a-z0-9][a-z0-9.-]*")
PADRAO_DE_SKILL = re.compile(r"[a-z0-9][a-z0-9-]*")
PADRAO_DE_UNIDADE = re.compile(r"[A-Za-z]:")
TAMANHO_MAXIMO_DO_NOME = 60


class CatalogoInvalido(ValueError):
    """O catálogo não obedece à tabela do briefing.
    The catalog does not follow the briefing table."""


@dataclass(frozen=True)
class Agente:
    """Um agente do catálogo, imutável; listas viram tuplas.
    A catalog agent, immutable; lists become tuples."""

    chave: str
    nome: str
    cli: str
    modelo: str
    esforco: str
    papel: str
    adendo: str | None
    anexos: tuple[str, ...]
    ferramentas: tuple[str, ...]
    mcp: tuple[str, ...]
    web: bool
    skills: tuple[str, ...]
    faixa: str | None
    prazo_min: int


def _erro(chave, campo, motivo):
    """Erro com o agente e o campo / Error naming the agent and the field."""
    return CatalogoInvalido(f"agente '{chave}': campo '{campo}': {motivo}")


def _texto(chave, campo, valor):
    if not isinstance(valor, str):
        raise _erro(chave, campo, "deve ser texto")
    return valor


def _lista_de_textos(chave, campo, valor):
    """Lista de textos, devolvida como tupla / List of texts, returned as a tuple."""
    if not isinstance(valor, list) or not all(isinstance(item, str) for item in valor):
        raise _erro(chave, campo, "deve ser uma lista de textos")
    return tuple(valor)


def _tem_controle(texto):
    """Caractere de controle ou separador de linha / Control character or line separator."""
    return any(unicodedata.category(c) in {"Cc", "Zl", "Zp"} for c in texto)


def _nome(chave, valor):
    nome = _texto(chave, "nome", valor)
    if not nome or len(nome) > TAMANHO_MAXIMO_DO_NOME or _tem_controle(nome):
        raise _erro(chave, "nome", f"de 1 a {TAMANHO_MAXIMO_DO_NOME} caracteres, sem controle")
    return nome


def _opcao(chave, campo, valor, permitidos):
    """Texto que precisa estar no conjunto / Text that must be in the set."""
    texto = _texto(chave, campo, valor)
    if texto not in permitidos:
        raise _erro(chave, campo, f"{texto!r} fora de {sorted(permitidos)}")
    return texto


def _caminho(raiz, chave, campo, valor):
    """Caminho relativo, sem '..', de um arquivo que existe dentro da raiz.
    Relative path, without '..', of a file that exists inside the root."""
    texto = _texto(chave, campo, valor)
    if not texto or "\\" in texto or _tem_controle(texto):
        raise _erro(chave, campo, "caminho vazio, com barra invertida ou com controle")
    if texto.startswith("/") or PADRAO_DE_UNIDADE.match(texto):
        raise _erro(chave, campo, "caminho absoluto não vale; use caminho relativo à raiz")
    if any(parte in {"", ".", ".."} for parte in texto.split("/")):
        raise _erro(chave, campo, "caminho com '..', '.' ou barra dupla não vale")
    alvo = (raiz / texto).resolve()
    if not alvo.is_relative_to(raiz.resolve()):
        raise _erro(chave, campo, "o arquivo sai da raiz (link simbólico)")
    if not alvo.is_file():
        raise _erro(chave, campo, f"arquivo inexistente na raiz: {texto}")
    return texto


def _prazo(chave, valor):
    """Inteiro de 1 a 240; bool não vale / Integer from 1 to 240; bool does not count."""
    if not isinstance(valor, int) or isinstance(valor, bool):
        raise _erro(chave, "prazo_min", "deve ser inteiro (bool não vale)")
    if not 1 <= valor <= 240:
        raise _erro(chave, "prazo_min", "deve ficar entre 1 e 240")
    return valor


def _ferramentas(chave, cli, valor):
    ferramentas = _lista_de_textos(chave, "ferramentas", valor)
    if len(set(ferramentas)) != len(ferramentas):
        raise _erro(chave, "ferramentas", "ferramenta repetida")
    for ferramenta in ferramentas:
        if ferramenta not in FERRAMENTAS[cli]:
            raise _erro(
                chave, "ferramentas",
                f"{ferramenta!r} fora da lista do {cli}: {sorted(FERRAMENTAS[cli])}",
            )
    return ferramentas


def _web_e_busca(chave, bruto, ferramentas):
    """'web' só no pesquisador; 'search_web' só com web / 'web' only on the researcher."""
    web = bruto["web"]
    if not isinstance(web, bool):
        raise _erro(chave, "web", "deve ser booleano")
    if web and chave != "pesquisador":
        raise _erro(chave, "web", "só o pesquisador tem web")
    if "search_web" in ferramentas and not web:
        raise _erro(chave, "ferramentas", "search_web exige web = true")
    return web


def _mcp(chave, valor):
    mcp = _lista_de_textos(chave, "mcp", valor)
    if mcp and chave != "project-manager":
        raise _erro(chave, "mcp", "só o project-manager tem mcp")
    for servidor in mcp:
        if servidor not in SERVIDORES_MCP:
            raise _erro(chave, "mcp", f"{servidor!r} fora de {sorted(SERVIDORES_MCP)}")
    return mcp


def _skills(chave, valor):
    skills = _lista_de_textos(chave, "skills", valor)
    for skill in skills:
        if not PADRAO_DE_SKILL.fullmatch(skill):
            raise _erro(chave, "skills", f"nome de skill inválido: {skill!r}")
    return skills


def _faixa(chave, bruto):
    """Faixa obrigatória nos executores e proibida nos outros.
    Lane required on executors and forbidden on the others."""
    if chave not in EXECUTORES:
        if "faixa" in bruto:
            raise _erro(chave, "faixa", "só os executores têm faixa")
        return None
    if "faixa" not in bruto:
        raise _erro(chave, "faixa", "o executor precisa de faixa")
    return _opcao(chave, "faixa", bruto["faixa"], FAIXAS)


def _conferir_chaves(chave, bruto):
    """Nem chave a mais, nem a menos / Neither extra nor missing keys."""
    if not isinstance(bruto, dict):
        raise _erro(chave, "(bloco)", "deve ser uma tabela")
    for campo in bruto:
        if campo not in OBRIGATORIAS and campo not in OPCIONAIS:
            raise _erro(chave, campo, "chave desconhecida")
    for campo in OBRIGATORIAS:
        if campo not in bruto:
            raise _erro(chave, campo, "chave faltando")


def _validar_agente(chave, bruto, raiz):
    """Valida um bloco e devolve o Agente / Validates a block and returns the Agent."""
    _conferir_chaves(chave, bruto)
    cli = _opcao(chave, "cli", bruto["cli"], ESFORCOS)
    modelo = _texto(chave, "modelo", bruto["modelo"])
    if not PADRAO_DE_MODELO.fullmatch(modelo):
        raise _erro(chave, "modelo", f"{modelo!r} não casa {PADRAO_DE_MODELO.pattern}")
    ferramentas = _ferramentas(chave, cli, bruto["ferramentas"])
    adendo = bruto.get("adendo")
    return Agente(
        chave=chave,
        nome=_nome(chave, bruto["nome"]),
        cli=cli,
        modelo=modelo,
        esforco=_opcao(chave, "esforco", bruto["esforco"], ESFORCOS[cli]),
        papel=_caminho(raiz, chave, "papel", bruto["papel"]),
        adendo=None if adendo is None else _caminho(raiz, chave, "adendo", adendo),
        anexos=tuple(
            _caminho(raiz, chave, "anexos", anexo)
            for anexo in _lista_de_textos(chave, "anexos", bruto["anexos"])
        ),
        ferramentas=ferramentas,
        mcp=_mcp(chave, bruto["mcp"]),
        web=_web_e_busca(chave, bruto, ferramentas),
        skills=_skills(chave, bruto["skills"]),
        faixa=_faixa(chave, bruto),
        prazo_min=_prazo(chave, bruto["prazo_min"]),
    )


def _ler_toml(raiz):
    """Lê o TOML do catálogo; arquivo ausente ou quebrado é erro explícito.
    Reads the catalog TOML; a missing or broken file is an explicit error."""
    caminho = raiz / CAMINHO_DO_CATALOGO
    try:
        with caminho.open("rb") as arquivo:
            return tomllib.load(arquivo)
    except OSError as erro:
        raise CatalogoInvalido(f"catálogo ilegível em {caminho}: {erro}") from erro
    except tomllib.TOMLDecodeError as erro:
        raise CatalogoInvalido(f"catálogo com TOML inválido em {caminho}: {erro}") from erro


def _conferir_conjunto(dados):
    """Só o bloco 'agentes', com exatamente os 15 agentes.
    Only the 'agentes' block, with exactly the 15 agents."""
    desconhecidos = sorted(set(dados) - {"agentes"})
    if desconhecidos:
        raise CatalogoInvalido(f"bloco desconhecido no catálogo: {desconhecidos}")
    agentes = dados.get("agentes")
    if not isinstance(agentes, dict):
        raise CatalogoInvalido("o catálogo precisa do bloco [agentes.<chave>]")
    a_mais = sorted(set(agentes) - CHAVES_DOS_AGENTES)
    a_menos = sorted(CHAVES_DOS_AGENTES - set(agentes))
    if a_mais or a_menos:
        raise CatalogoInvalido(f"agentes a mais: {a_mais}; agentes a menos: {a_menos}")
    return agentes


def carregar(raiz):
    """Carrega e valida o catálogo da raiz; devolve chave -> Agente.
    Loads and validates the root's catalog; returns key -> Agent."""
    raiz = Path(raiz)
    brutos = _conferir_conjunto(_ler_toml(raiz))
    return {chave: _validar_agente(chave, bruto, raiz) for chave, bruto in brutos.items()}
