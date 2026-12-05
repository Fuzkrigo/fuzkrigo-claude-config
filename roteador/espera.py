"""Espera da entrega: só lê o que está estável, e avisa quando o prazo estoura (R4, R5, R8).
Waiting for the delivery: reads only what is stable, and warns when the deadline passes.

O agente grava o arquivo no próprio ritmo. Se o roteador lesse no meio, contaria um erro que
não existiu. Por isso ele só lê uma entrega cujo tamanho e `st_mtime_ns` ficaram iguais em
duas observações separadas por `estabilidade_s`, e uma versão inválida já lida só vale de novo
se mudar.
The agent writes the file at its own pace. If the router read mid-write it would count an
error that never happened. So it only reads a delivery whose size and `st_mtime_ns` stayed the
same across two observations `estabilidade_s` apart, and an invalid version already read is
only read again if it changes.
"""
import os
from pathlib import Path

from roteador.entrega import Esperado, caminho_entrega, ler_entrega


def _prazo_estourado(amb, job, janela, agora):
    limite_s = amb.catalogo[job["agente"]].prazo_min * 60
    return ("prazo",) if agora - janela["momento"] > limite_s else None


def avaliar(amb, job, janela):
    """None (nada a fazer), ('valida', entrega), ('invalida', erros, assinatura) ou ('prazo',).
    None (nothing to do), ('valida', entrega), ('invalida', erros, signature) or ('prazo',)."""
    worktree = Path(janela["worktree"])
    relativo = caminho_entrega(job["no"], job["agente"], job["tarefa"], job["rodada"])
    chave = (job["janela"], job["no"], job["tarefa"], job["rodada"])
    agora = amb.relogio.agora()
    try:
        info = os.lstat(worktree / relativo)
    except FileNotFoundError:
        amb.vistas.pop(chave, None)
        return _prazo_estourado(amb, job, janela, agora)
    assinatura = [info.st_size, info.st_mtime_ns]
    visto = amb.vistas.get(chave)
    if assinatura == job["invalida"]:
        return _prazo_estourado(amb, job, janela, agora)
    if visto is None or visto[0] != assinatura:
        amb.vistas[chave] = (assinatura, agora)
        return _prazo_estourado(amb, job, janela, agora)
    if agora - visto[1] < amb.grafo.limites.estabilidade_s:
        return _prazo_estourado(amb, job, janela, agora)
    amb.vistas.pop(chave, None)
    esperado = Esperado(amb.issue, job["no"], job["agente"], job["tarefa"], job["rodada"], amb.ids_do_plano)
    entrega, erros = ler_entrega(worktree, esperado, amb.nos)
    return ("invalida", erros, assinatura) if erros else ("valida", entrega)
