"""Lê e valida a entrega de um agente (briefing 2d-3, seções 1.3 e 1.4).
Reads and validates an agent's delivery (briefing 2d-3, sections 1.3 and 1.4).

A entrega é o único canal de um agente para o roteador, e o roteador roda fora da
caixa: tudo o que vem dela é dado hostil (I5). `ler_entrega` não decide nada além
de "vale ou não vale"; devolve a entrega validada ou todos os erros que achou,
cada um com o campo, o problema e o que fazer. O valor que veio do agente passa
por `linha_segura` antes de entrar numa mensagem (I8); o que veio do roteador
entra como está.
The delivery is an agent's only channel to the router, and the router runs outside
the jail: everything in it is hostile data (I5). `ler_entrega` decides nothing but
"valid or not"; it returns the validated delivery or every error it found, each
with the field, the problem and what to do. A value from the agent goes through
`linha_segura` before entering a message (I8); a router value goes in as it is.
"""
import json
from dataclasses import dataclass
from pathlib import Path

from roteador.leitura import Recusa, ler_json, problema_nos_detalhes, tem_controle
from roteador.limpeza import linha_segura
from roteador.perfis import PADRAO_DE_IDENTIFICADOR, PADRAO_DE_TAREFA

TITULO_DOS_ERROS = "Entrega recusada pelo roteador. Erros encontrados:"
LINHA_FINAL = (
    "Corrija e grave a entrega de novo no mesmo caminho. Esta tentativa nao conta como volta."
)
OBRIGATORIOS = ("issue", "no", "agente", "tarefa", "rodada", "status", "resumo")
OPCIONAIS = ("detalhes", "devolver_para", "pedidos")
STATUS_COM_DETALHES = frozenset({"bloqueado", "reprovado", "precisa_de_voce"})
TAMANHO_MAXIMO_DO_RESUMO = 200
MAXIMO_DE_DEVOLUCOES = 50
MAXIMO_DE_PEDIDOS = 2
CHAVES_DO_PEDIDO = frozenset({"agente", "detalhes"})
CAMPOS_DE_ARQUIVO = ("arquivo", "json")


@dataclass(frozen=True)
class Esperado:
    """O que o roteador abriu e espera receber (estado do roteador, I7).
    What the router opened and expects to receive (router state, I7)."""

    issue: str
    no: str
    agente: str
    tarefa: str | None
    rodada: int
    tarefas_do_plano: frozenset[str]


@dataclass(frozen=True)
class Erro:
    """Um problema da entrega / One delivery problem.

    `campo` é o nome do campo, ou "arquivo" / "json". `mensagem` diz o problema
    e o que fazer, em português. / `campo` is the field name, or "arquivo" / "json".
    `mensagem` states the problem and what to do, in Portuguese."""

    campo: str
    mensagem: str


def caminho_entrega(no, agente, tarefa, rodada):
    """Caminho da entrega, relativo à worktree do agente; o agente nunca escolhe o nome.
    Delivery path, relative to the agent's worktree; the agent never picks the name."""
    if not isinstance(no, str) or not PADRAO_DE_IDENTIFICADOR.fullmatch(no):
        raise ValueError(f"no inválido: {no!r}")
    if not isinstance(agente, str) or not PADRAO_DE_IDENTIFICADOR.fullmatch(agente):
        raise ValueError(f"agente inválido: {agente!r}")
    if tarefa is not None and (not isinstance(tarefa, str) or not PADRAO_DE_TAREFA.fullmatch(tarefa)):
        raise ValueError(f"tarefa inválida: {tarefa!r}")
    if not isinstance(rodada, int) or isinstance(rodada, bool) or rodada < 1:
        raise ValueError(f"rodada inválida: {rodada!r}")
    return f".orquestra/entregas/{no}-{agente}-{tarefa or 'issue'}-r{rodada}.json"


def _mostrar(valor):
    """O valor do agente, limpo e curto, para a mensagem.
    The agent's value, clean and short, for the message."""
    if isinstance(valor, str):
        return '"' + linha_segura(valor, 60) + '"'
    if isinstance(valor, (list, dict)):
        return "lista" if isinstance(valor, list) else "objeto"
    return linha_segura(json.dumps(valor), 60)


def _ou(itens):
    """'a, b ou c' / 'a, b or c' (Portuguese 'ou')."""
    itens = list(itens)
    if len(itens) < 2:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " ou " + itens[-1]


def _erros_de_chaves(dados):
    """Campo desconhecido e campo obrigatório faltando / Unknown field and missing required field."""
    erros = []
    aceitos = ", ".join(OBRIGATORIOS + OPCIONAIS)
    for nome in dados:
        if nome not in OBRIGATORIOS and nome not in OPCIONAIS:
            limpo = linha_segura(nome, 40) or "(sem nome)"
            erros.append(Erro(limpo, f"campo desconhecido; os campos aceitos sao {aceitos}"))
    for campo in OBRIGATORIOS:
        if campo not in dados:
            erros.append(Erro(campo, "campo obrigatorio ausente; grave-o na entrega"))
    return erros


def _erro_de_texto(dados, campo, esperado):
    """Texto igual ao que o roteador espera / Text equal to what the router expects."""
    if campo not in dados:
        return []
    valor = dados[campo]
    if not isinstance(valor, str):
        return [Erro(campo, f'{_mostrar(valor)} deve ser texto; o roteador espera "{esperado}"')]
    if valor != esperado:
        return [Erro(campo, f'{_mostrar(valor)} nao confere; o roteador espera "{esperado}"')]
    return []


def _erro_de_tarefa(dados, esperada):
    if "tarefa" not in dados:
        return []
    valor = dados["tarefa"]
    if esperada is None:
        if valor is None:
            return []
        return [Erro("tarefa", f"{_mostrar(valor)} nao confere; este no nao leva tarefa, use null")]
    return _erro_de_texto(dados, "tarefa", esperada)


def _erro_de_rodada(dados, esperada):
    if "rodada" not in dados:
        return []
    valor = dados["rodada"]
    if not isinstance(valor, int) or isinstance(valor, bool):
        mensagem = f"{_mostrar(valor)} deve ser um inteiro (true e false nao valem); use {esperada}"
        return [Erro("rodada", mensagem)]
    if valor != esperada:
        return [Erro("rodada", f"{valor} nao confere; o roteador espera {esperada}")]
    return []


def _erros_de_identidade(dados, esperado):
    """issue, no, agente, tarefa e rodada batem com o Esperado / They match the Esperado."""
    return (
        _erro_de_texto(dados, "issue", esperado.issue)
        + _erro_de_texto(dados, "no", esperado.no)
        + _erro_de_texto(dados, "agente", esperado.agente)
        + _erro_de_tarefa(dados, esperado.tarefa)
        + _erro_de_rodada(dados, esperado.rodada)
    )


def _status_do_no(dados, no):
    """(erros, status válido ou None) / (errors, valid status or None)."""
    if "status" not in dados:
        return [], None
    valor = dados["status"]
    if isinstance(valor, str) and valor in no.status:
        return [], valor
    mensagem = f"{_mostrar(valor)} nao e aceito no no {no.nome}; use {_ou(no.status)}"
    return [Erro("status", mensagem)], None


def _erros_de_resumo(dados):
    """Uma linha de 1 a 200 caracteres, sem controle / One line of 1 to 200 characters, no control."""
    if "resumo" not in dados:
        return []
    valor = dados["resumo"]
    if not isinstance(valor, str):
        return [Erro("resumo", f"{_mostrar(valor)} deve ser texto de uma linha")]
    if tem_controle(valor):
        mensagem = (
            "tem caractere de controle ou caractere invisivel (quebra de linha, tabulacao, "
            "escape, marca de direcao); escreva uma linha so, com texto visivel"
        )
        return [Erro("resumo", mensagem)]
    tamanho = len(valor.strip())
    if tamanho == 0:
        return [Erro("resumo", "esta vazio; escreva uma linha dizendo o que foi feito")]
    if tamanho > TAMANHO_MAXIMO_DO_RESUMO:
        maximo = TAMANHO_MAXIMO_DO_RESUMO
        mensagem = f"tem {tamanho} caracteres; o maximo e {maximo}; o texto longo vai no .md"
        return [Erro("resumo", mensagem)]
    return []


def _erros_de_detalhes(dados, status, worktree):
    valor = dados.get("detalhes")
    if valor is None:
        if status in STATUS_COM_DETALHES:
            return [Erro("detalhes", f"obrigatorio quando o status e {status}")]
        return []
    motivo = problema_nos_detalhes(worktree, valor)
    return [Erro("detalhes", f"{_mostrar(valor)}: {motivo}")] if motivo else []


def _erro_de_item_devolvido(item, vistos, plano):
    """Erro de um item de `devolver_para`, ou None / Error of one `devolver_para` item, or None."""
    if not isinstance(item, str) or not PADRAO_DE_TAREFA.fullmatch(item):
        return f"{_mostrar(item)} nao e uma tarefa; use o formato T-001"
    if item in vistos:
        return f"{linha_segura(item, 60)} aparece duas vezes; liste cada tarefa uma vez"
    if item not in plano:
        existentes = ", ".join(sorted(plano)) or "(nenhuma)"
        sufixo = f"as tarefas do plano sao {existentes}" if plano else "o plano nao tem tarefas"
        return f"{linha_segura(item, 60)} nao existe no plano; {sufixo}"
    return None


def _erros_de_devolver(dados, status, plano):
    """So vale em reprovado, e ali e obrigatorio / Only valid on reprovado, where it is required."""
    valor = dados.get("devolver_para", [])
    if not isinstance(valor, list):
        return [Erro("devolver_para", f"{_mostrar(valor)} deve ser uma lista de tarefas T-001")]
    if status is not None and status != "reprovado":
        if valor:
            return [Erro("devolver_para", f"so vale com status reprovado; o status e {status}, deixe vazio")]
        return []
    if status == "reprovado" and not valor:
        return [Erro("devolver_para", "obrigatorio quando o status e reprovado; liste as tarefas a refazer")]
    if len(valor) > MAXIMO_DE_DEVOLUCOES:
        return [Erro("devolver_para", f"tem {len(valor)} itens; o maximo e {MAXIMO_DE_DEVOLUCOES}")]
    erros, vistos = [], set()
    for item in valor:
        motivo = _erro_de_item_devolvido(item, vistos, plano)
        if motivo:
            erros.append(Erro("devolver_para", motivo))
        elif isinstance(item, str):
            vistos.add(item)
    return erros


def _erro_de_chaves_do_pedido(indice, pedido):
    """Chave a mais ou faltando num pedido / Extra or missing key in a request."""
    campo = f"pedidos[{indice}]"
    if not isinstance(pedido, dict):
        return Erro(campo, f"{_mostrar(pedido)} deve ser um objeto com agente e detalhes")
    a_mais = sorted(linha_segura(chave, 40) for chave in set(pedido) - CHAVES_DO_PEDIDO)
    a_menos = sorted(CHAVES_DO_PEDIDO - set(pedido))
    if a_mais or a_menos:
        return Erro(campo, f"deve ter exatamente agente e detalhes; a mais: {a_mais}; faltando: {a_menos}")
    return None


def _erros_do_pedido(indice, pedido, no, vistos, worktree):
    """Todos os erros de um pedido / Every error of one request."""
    erro = _erro_de_chaves_do_pedido(indice, pedido)
    if erro:
        return [erro]
    erros, agente = [], pedido["agente"]
    campo = f"pedidos[{indice}]"
    if not isinstance(agente, str) or agente not in no.pedidos:
        permitidos = _ou(no.pedidos) if no.pedidos else "nenhum; este no nao aceita pedidos"
        mensagem = f"{_mostrar(agente)} nao e permitido no no {no.nome}; permitidos: {permitidos}"
        erros.append(Erro(f"{campo}.agente", mensagem))
    elif agente in vistos:
        erros.append(Erro(f"{campo}.agente", f"{agente} esta repetido; peca cada agente uma vez"))
    else:
        vistos.add(agente)
    motivo = problema_nos_detalhes(worktree, pedido["detalhes"])
    if motivo:
        erros.append(Erro(f"{campo}.detalhes", f"{_mostrar(pedido['detalhes'])}: {motivo}"))
    return erros


def _erros_de_pedidos(dados, no, worktree):
    valor = dados.get("pedidos", [])
    if not isinstance(valor, list):
        return [Erro("pedidos", f"{_mostrar(valor)} deve ser uma lista de objetos agente e detalhes")]
    if len(valor) > MAXIMO_DE_PEDIDOS:
        return [Erro("pedidos", f"tem {len(valor)} pedidos; o maximo e {MAXIMO_DE_PEDIDOS}")]
    erros, vistos = [], set()
    for indice, pedido in enumerate(valor):
        erros.extend(_erros_do_pedido(indice, pedido, no, vistos, worktree))
    return erros


def _erros_de_campos(dados, esperado, no, worktree):
    """Todos os erros de campo, sem parar no primeiro / Every field error, without stopping at the first."""
    erros_do_status, status = _status_do_no(dados, no)
    return (
        _erros_de_chaves(dados)
        + _erros_de_identidade(dados, esperado)
        + erros_do_status
        + _erros_de_resumo(dados)
        + _erros_de_detalhes(dados, status, worktree)
        + _erros_de_devolver(dados, status, esperado.tarefas_do_plano)
        + _erros_de_pedidos(dados, no, worktree)
    )


def _no_do_esperado(esperado, nos):
    """O nó do Esperado; incoerência é bug do roteador, não erro do agente.
    The Esperado's node; an inconsistency is a router bug, not an agent error."""
    no = nos.get(esperado.no)
    if no is None:
        raise ValueError(f"nó desconhecido no Esperado: {esperado.no!r}")
    if esperado.agente not in no.agentes:
        raise ValueError(f"o nó {no.nome!r} não tem o agente {esperado.agente!r}")
    if (esperado.tarefa is not None) != no.tarefa:
        raise ValueError(f"tarefa {esperado.tarefa!r} incoerente com o nó {no.nome!r} (tarefa={no.tarefa})")
    return no


def _normalizar(dados):
    """A entrega com os opcionais preenchidos e o resumo sem as pontas.
    The delivery with the optionals filled in and the summary trimmed."""
    return {
        **dados,
        "resumo": dados["resumo"].strip(),
        "detalhes": dados.get("detalhes"),
        "devolver_para": list(dados.get("devolver_para", [])),
        "pedidos": list(dados.get("pedidos", [])),
    }


def ler_entrega(worktree, esperado, nos):
    """Lê a entrega do caminho fixo e a valida contra o Esperado e o nó.
    Devolve (entrega, []) ou (None, todos os erros).
    Reads the delivery from the fixed path and validates it against the Esperado
    and the node. Returns (delivery, []) or (None, every error)."""
    no = _no_do_esperado(esperado, nos)
    relativo = caminho_entrega(esperado.no, esperado.agente, esperado.tarefa, esperado.rodada)
    try:
        dados = ler_json(worktree, relativo)
    except Recusa as recusa:
        return None, [Erro(recusa.campo, recusa.mensagem)]
    erros = _erros_de_campos(dados, esperado, no, Path(worktree))
    if erros:
        return None, erros
    return _normalizar(dados), []


def _linha_do_erro(erro):
    """'campo status: ...', ou 'arquivo: ...' e 'json: ...'.
    'campo status: ...', or 'arquivo: ...' and 'json: ...'."""
    prefixo = erro.campo if erro.campo in CAMPOS_DE_ARQUIVO else f"campo {erro.campo}"
    return linha_segura(f"{prefixo}: {erro.mensagem}", 2000)


def texto_dos_erros(erros):
    """Título fixo, um erro por linha e a linha final / Fixed title, one error per line and the final line."""
    return "\n".join([TITULO_DOS_ERROS, *(_linha_do_erro(erro) for erro in erros), LINHA_FINAL])
