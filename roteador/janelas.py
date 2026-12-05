"""Janelas dos agentes: preparar a rodada, abrir e digitar (R1, R2; invariante I6).
Agent windows: preparing the round, opening and typing (R1, R2; invariant I6).

Preparar uma rodada decide e grava no estado (a instrução, a rodada nova, a tarefa
esperada); o efeito (abrir a janela ou digitar a linha) vem depois, em `enviar_pendentes`.
Preparing a round decides and records in the state (the instruction, the new round, the
expected delivery); the effect (opening the window or typing the line) comes afterwards,
in `enviar_pendentes`.
"""
from pathlib import Path

from roteador import escrita, lancador, mensagens

ESPERA_DE_PRONTO_S = 30.0


class Janelas:
    def __init__(self, amb):
        self.amb = amb

    def preparar_rodada(self, chave, agente, no, tarefa, worktree, faixa, motivo, relatorios=()):
        """Grava a instrução e a rodada nova; a janela abre ou recebe a linha em `enviar_pendentes`.
        Writes the instruction and the new round; the window opens or gets the line in `enviar_pendentes`."""
        amb, d = self.amb, self.amb.d
        chave_da_rodada = f"{agente}|{tarefa or ''}"
        rodada = mensagens.Rodada(amb.issue, no, agente, tarefa, d["rodadas"].get(chave_da_rodada, 0) + 1)
        texto = mensagens.instrucao(rodada, motivo, mensagens.entradas_do_no(no), relatorios)
        escrita.gravar(worktree, mensagens.arquivo_de_instrucao(rodada), texto)
        d["rodadas"][chave_da_rodada] = rodada.rodada
        janela = d["janelas"].get(chave)
        linha = None
        if janela and janela["worktree"] == str(worktree) and janela["ident"] is not None:
            janela.update(no=no, tarefa=tarefa)
            linha = mensagens.linha_de_continuacao(rodada)
        else:
            if janela and janela["ident"] is not None:
                # O git trocou a worktree da faixa: a janela antiga fica aberta e sem dono.
                # Registrar, para o usuário ver; fechar é do 2d-4b (R15).
                # Git changed the lane worktree: the old window stays open and ownerless.
                # Record it for the user to see; closing it is 2d-4b (R15).
                amb.evento("janela_abandonada", janela=chave, ident=janela["ident"])
            d["janelas"][chave] = {
                "agente": agente, "no": no, "tarefa": tarefa, "faixa": faixa, "worktree": str(worktree),
                "ident": None, "sessao": None, "momento": amb.relogio.agora(),
            }
        d["esperando"].append({
            "janela": chave, "no": no, "agente": agente, "tarefa": tarefa, "rodada": rodada.rodada,
            "linha": linha, "invalida": None,
        })
        amb.salvar()

    def enviar_pendentes(self):
        """Abre as janelas que faltam e digita as linhas pendentes; True se fez algo.
        Opens the missing windows and types the pending lines; True if it did anything."""
        feito = False
        for job in list(self.amb.d["esperando"]):
            janela = self.amb.d["janelas"][job["janela"]]
            if janela["ident"] is None:
                self._abrir(job, janela)
                feito = True
            elif job["linha"] is not None and self._digitar(job, janela):
                feito = True
        return feito

    def _abrir(self, job, janela):
        amb = self.amb
        rodada = amb.rodada_do(job)
        agente = amb.catalogo[job["agente"]]
        linha, sessao = lancador.abertura(
            agente, rodada, mensagens.prompt_inicial(rodada), amb.home,
            amb.estado.pasta / "textos", amb.raiz_textos,
        )
        sufixo = f"-{job['tarefa']}" if job["tarefa"] else ""
        titulo = f"{amb.issue}-{job['no']}-{job['agente']}{sufixo}"
        ident = amb.adaptador.abrir(titulo, Path(janela["worktree"]), linha)
        janela.update(ident=ident, sessao=sessao, momento=amb.relogio.agora())
        amb.evento("abriu", janela=job["janela"], no=job["no"], agente=job["agente"],
                   tarefa=job["tarefa"], rodada=job["rodada"])
        amb.salvar()

    def _digitar(self, job, janela):
        amb = self.amb
        if not amb.adaptador.pronto(janela["ident"], ESPERA_DE_PRONTO_S):
            return False
        amb.adaptador.digitar(janela["ident"], job["linha"])
        job["linha"] = None
        janela["momento"] = amb.relogio.agora()
        amb.evento("digitou", janela=job["janela"], no=job["no"], agente=job["agente"],
                   tarefa=job["tarefa"], rodada=job["rodada"])
        amb.salvar()
        return True

    def pedir_continuacao_por_erros(self, job, k, texto_dos_erros, assinatura):
        """Grava o arquivo de erros e deixa a linha que aponta para ele pendente.
        Writes the errors file and leaves the line pointing to it pending."""
        rodada = self.amb.rodada_do(job)
        janela = self.amb.d["janelas"][job["janela"]]
        escrita.gravar(Path(janela["worktree"]), mensagens.arquivo_de_erros(rodada, k), texto_dos_erros)
        job["linha"] = mensagens.linha_de_erros(rodada, k)
        job["invalida"] = assinatura
