"""Escrita segura do roteador em pasta de agente (invariantes I3, I5 e I7).
Safe writing by the router into an agent folder (invariants I3, I5 and I7).

O agente controla as pastas de uma worktree. Se ele trocar `.orquestra/roteador`
por um link simbólico para `~/.config`, uma gravação ingênua do roteador, que roda
fora da caixa, escreveria lá. Aqui, toda gravação numa worktree desce a pasta por
componente sem seguir link e troca o arquivo por um temporário atômico.
The agent controls a worktree's folders. If it swaps `.orquestra/roteador` for a
symlink to `~/.config`, a naive router write, which runs outside the jail, would
land there. Here, every write into a worktree descends the folders component by
component without following links and swaps the file for an atomic temporary.
"""
import contextlib
import os
import re
import uuid
from pathlib import Path

from roteador.leitura import e_link
from roteador.limpeza import linha_segura

PADRAO_DO_RELATIVO = re.compile(r"\.orquestra/[A-Za-z0-9._/-]+")
MODO_DA_PASTA = 0o700
MODO_DO_ARQUIVO = 0o600
SEGMENTOS_PROIBIDOS = frozenset({"", ".", ".."})


class EscritaRecusada(Exception):
    """A gravação foi recusada; a mensagem leva o caminho já limpo (I8).
    The write was refused; the message carries the already cleaned path (I8)."""


def _recusa(relativo, motivo):
    return EscritaRecusada(f"gravação recusada em {linha_segura(str(relativo), 120)}: {motivo}")


def _partes(relativo):
    """Os componentes do relativo, depois de conferir a forma.
    The relative path's components, after checking its shape."""
    if not isinstance(relativo, str) or not PADRAO_DO_RELATIVO.fullmatch(relativo):
        raise _recusa(relativo, "o caminho deve ficar em .orquestra/ e usar só letras, números, . _ - /")
    partes = relativo.split("/")
    if any(parte in SEGMENTOS_PROIBIDOS for parte in partes):
        raise _recusa(relativo, "segmento vazio, . ou .. não vale")
    if not relativo.endswith(".md"):
        raise _recusa(relativo, "o arquivo deve terminar em .md")
    return partes


def _usa_dir_fd():
    """True onde a descida por `dir_fd` com `O_NOFOLLOW` existe (o Linux).
    True where descending by `dir_fd` with `O_NOFOLLOW` exists (Linux)."""
    suportadas = os.supports_dir_fd
    return (
        os.open in suportadas and os.mkdir in suportadas and os.rename in suportadas
        and os.unlink in suportadas and hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
    )


def _descer(pai, nome):
    """Abre a pasta `nome` dentro de `pai` sem seguir link; cria se faltar.
    Opens folder `nome` inside `pai` without following links; creates it if missing."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        return os.open(nome, flags, dir_fd=pai)
    except FileNotFoundError:
        os.mkdir(nome, MODO_DA_PASTA, dir_fd=pai)
        return os.open(nome, flags, dir_fd=pai)


def _gravar_no_descritor(pasta, nome, dados):
    """Temporário único na pasta aberta, fsync e troca atômica pelo nome final.
    Unique temporary in the open folder, fsync and atomic swap for the final name."""
    temporario = f".{nome}.{uuid.uuid4().hex}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    descritor = os.open(temporario, flags, MODO_DO_ARQUIVO, dir_fd=pasta)
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(dados)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, nome, src_dir_fd=pasta, dst_dir_fd=pasta)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporario, dir_fd=pasta)
        raise


def _gravar_por_dir_fd(worktree, partes, dados):
    with contextlib.ExitStack() as pilha:
        atual = os.open(worktree, os.O_RDONLY | os.O_DIRECTORY)
        pilha.callback(os.close, atual)
        for nome in partes[:-1]:
            atual = _descer(atual, nome)
            pilha.callback(os.close, atual)
        _gravar_no_descritor(atual, partes[-1], dados)


def _conferir_componente(caminho, relativo):
    """Cria a pasta que falta; recusa link, junção ou o que não é pasta.
    Creates a missing folder; refuses a link, junction or anything not a folder."""
    try:
        info = os.lstat(caminho)
    except FileNotFoundError:
        os.mkdir(caminho, MODO_DA_PASTA)
        return
    if e_link(caminho, info):
        raise _recusa(relativo, "um componente do caminho é link simbólico")
    if not os.path.isdir(caminho):
        raise _recusa(relativo, "um componente do caminho não é pasta")


def _gravar_por_lstat(worktree, partes, dados, relativo):
    """Versão do Windows: confere cada componente antes de gravar. Há uma janela
    entre conferir e gravar que o `dir_fd` não tem; o roteador roda no WSL (Linux),
    onde esta versão não é usada.
    Windows version: checks each component before writing. There is a window between
    checking and writing that `dir_fd` does not have; the router runs on WSL (Linux),
    where this version is not used."""
    pasta = Path(worktree)
    for nome in partes[:-1]:
        pasta = pasta / nome
        _conferir_componente(pasta, relativo)
    final = pasta / partes[-1]
    temporario = pasta / f".{partes[-1]}.{uuid.uuid4().hex}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descritor = os.open(temporario, flags, MODO_DO_ARQUIVO)
    try:
        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(dados)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, final)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporario)
        raise


def gravar(worktree: Path, relativo: str, conteudo: str) -> None:
    """Grava `conteudo` em `worktree/relativo` sem seguir link nenhum.
    Writes `conteudo` to `worktree/relativo` without following any link."""
    partes = _partes(relativo)
    dados = conteudo.encode("utf-8")
    try:
        if _usa_dir_fd():
            _gravar_por_dir_fd(worktree, partes, dados)
        else:
            _gravar_por_lstat(worktree, partes, dados, relativo)
    except EscritaRecusada:
        raise
    except OSError as erro:
        raise _recusa(relativo, erro.strerror or erro.__class__.__name__) from erro
