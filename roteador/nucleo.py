"""O núcleo do roteador: decide o próximo passo de uma issue a partir das entregas.
The router core: decides a issue's next step from the deliveries.

O roteador é a única peça privilegiada do desenho (I3, I5, I6, I7): o agente informa e ele
decide. Aqui moram a ordem das etapas, as rodadas dos executores, as voltas, a espera pela
entrega e as perguntas ao usuário nos limites. Tudo o que é de fora (janelas, git, plano,
terminal, relógio) entra por interface. Toda decisão é gravada no estado antes do efeito
seguinte.
The router is the design's only privileged piece (I3, I5, I6, I7): the agent reports and it
decides. Here live the step order, the executors' rounds, the give-backs, the wait for the
delivery and the questions to the user at the limits. Everything outside (windows, git, plan,
terminal, clock) comes in through an interface. Every decision is recorded in the state
before the next effect.
"""
from pathlib import Path

from roteador import espera
from roteador.ambiente import Ambiente
from roteador.entrega import texto_dos_erros
from roteador.janelas import Janelas
from roteador.voltas import Voltas

FIM = "fim"
INTERVALO_S = 1.0
TITULO_DO_PRAZO = "Prazo estourado"
TITULO_DAS_INVALIDAS = "Entregas inválidas seguidas"


class NaoImplementado(NotImplementedError):
    """Parte do fluxo que é do 2d-4b; falha claro em vez de seguir errado.
    Part of the flow that belongs to 2d-4b; fails clearly instead of going on wrong."""


def _nao_implementado(o_que):
    return NaoImplementado(f"{o_que} é do 2d-4b e ainda não existe")


class Roteador:
    def __init__(self, issue, repo, catalogo, nos, grafo, estado, adaptador, git,
                 planejador, interface, relogio, raiz_textos, home):
        self.amb = Ambiente(issue, repo, catalogo, nos, grafo, estado, adaptador, git,
                            planejador, interface, relogio, raiz_textos, home)
        self.janelas = Janelas(self.amb)
        self.voltas = Voltas(self.amb, self.janelas)

    @property
    def etapa(self):
        return self.amb.d["etapa"]

    @property
    def fase(self):
        return self.amb.d["fase"]

    @property
    def dados(self):
        return self.amb.d

    def liberar(self):
        """Tira o roteador do estado de parada; o próximo `passo` continua do mesmo ponto.
        Takes the router out of the stopped state; the next `passo` continues from the same point."""
        if self.amb.d["parada"] is not None:
            self.amb.d["parada"] = None
            self.amb.evento("retomou")
            self.amb.salvar()

    def rodar(self):
        """Chama `passo` até a issue acabar ou parar; devolve 'concluida' ou 'parada'.
        Calls `passo` until the issue ends or stops; returns 'concluida' or 'parada'."""
        self.amb.estado.travar()
        try:
            self.liberar()
            while self.passo():
                pass
        finally:
            self.amb.estado.destravar()
        return "concluida" if self.etapa == FIM else "parada"

    def passo(self):
        """Uma decisão. False quando a issue acabou ou parou / One decision. False when the issue ended or stopped."""
        d = self.amb.d
        if d["parada"] is not None or d["etapa"] == FIM:
            return False
        if self.janelas.enviar_pendentes():
            return True
        if d["esperando"]:
            self._esperar()
        else:
            self._iniciar_etapa()
        return d["parada"] is None

    # -- espera e entregas / waiting and deliveries --

    def _esperar(self):
        d = self.amb.d
        for job in list(d["esperando"]):
            janela = d["janelas"][job["janela"]]
            resultado = espera.avaliar(self.amb, job, janela)
            if resultado is not None:
                self._tratar(job, janela, resultado)
                return
        self.amb.relogio.dormir(INTERVALO_S)

    def _tratar(self, job, janela, resultado):
        if resultado[0] == "valida":
            self._aceitar(job, janela, resultado[1])
        elif resultado[0] == "invalida":
            self._entrega_invalida(job, janela, resultado[1], resultado[2])
        else:
            self._prazo(job, janela)

    def _prazo(self, job, janela):
        amb = self.amb
        minutos = amb.catalogo[job["agente"]].prazo_min
        opcoes = {"esperar": f"Esperar mais {minutos} minutos", "parar": "Parar a issue aqui"}
        linhas = [f"O agente {job['agente']} ficou {minutos} minutos sem entregar ({job['no']})."]
        resposta = amb.interface.perguntar(TITULO_DO_PRAZO, linhas, opcoes)
        amb.evento("prazo", agente=job["agente"], no=job["no"], resposta=resposta)
        if resposta == "esperar":
            janela["momento"] = amb.relogio.agora()
            amb.salvar()
        else:
            amb.parar(f"prazo estourado para {job['agente']} em {job['no']}")

    def _entrega_invalida(self, job, janela, erros, assinatura):
        amb, d = self.amb, self.amb.d
        limite = amb.grafo.limites.erros_de_entrega_seguidos
        seguidos = d["erros_de_entrega"].get(job["janela"], 0) + 1
        if seguidos >= limite and not self._dar_mais_uma_chance(job, seguidos):
            return
        d["erros_de_entrega"][job["janela"]] = 0 if seguidos >= limite else seguidos
        self.janelas.pedir_continuacao_por_erros(job, seguidos, texto_dos_erros(erros), assinatura)
        amb.evento("entrega_invalida", janela=job["janela"], no=job["no"], tarefa=job["tarefa"],
                   rodada=job["rodada"], erros=len(erros))
        amb.salvar()

    def _dar_mais_uma_chance(self, job, seguidos):
        """Pergunta ao usuário depois de erros demais; False se ele mandou parar.
        Asks the user after too many errors; False if they said to stop."""
        amb = self.amb
        opcoes = {"mais_uma_chance": "Dar mais uma chance ao agente", "parar": "Parar a issue aqui"}
        alvo = f"{job['no']} {job['tarefa']}" if job["tarefa"] else job["no"]
        linhas = [f"{seguidos} entregas inválidas seguidas de {job['agente']} ({alvo})."]
        resposta = amb.interface.perguntar(TITULO_DAS_INVALIDAS, linhas, opcoes)
        amb.evento("pergunta", titulo=TITULO_DAS_INVALIDAS, resposta=resposta)
        if resposta == "parar":
            amb.parar(f"entregas inválidas seguidas de {job['agente']} em {job['no']}")
            return False
        return True

    def _aceitar(self, job, janela, entrega):
        amb, d = self.amb, self.amb.d
        if job["janela"] in d["erros_de_entrega"]:
            d["erros_de_entrega"][job["janela"]] = 0
        amb.evento("entrega", no=job["no"], agente=job["agente"], tarefa=job["tarefa"],
                   rodada=job["rodada"], status=entrega["status"], resumo=entrega["resumo"])
        if entrega["status"] in ("bloqueado", "precisa_de_voce") or entrega["pedidos"]:
            raise _nao_implementado(f"tratar status {entrega['status']} e pedidos")
        if entrega["status"] == "reprovado":
            self.voltas.por_reprovacao(job, janela, entrega)
        elif d["etapa"] == "executores":
            self._executor_entregou(job, janela)
        else:
            d["esperando"].remove(job)
            self._avancar()

    # -- executores / executors --

    def _executor_entregou(self, job, janela):
        amb, d = self.amb, self.amb.d
        faixa, tarefa = janela["faixa"], job["tarefa"]
        dados = d["faixas"][faixa]
        problemas = amb.git.conferir_faixa(faixa, tuple(dados["feitas"] + [tarefa]))
        if problemas:
            amb.evento("problema_de_faixa", faixa=faixa, tarefa=tarefa)
            self.voltas.por_faixa(job, janela, problemas)
            return
        dados["fila"].remove(tarefa)
        dados["feitas"].append(tarefa)
        dados["relatorios"].pop(tarefa, None)
        d["esperando"].remove(job)
        if dados["fila"]:
            self._despachar_proxima(faixa)
        elif not d["esperando"]:
            self._avancar()
        else:
            amb.salvar()

    def _despachar_proxima(self, faixa):
        d = self.amb.d
        dados = d["faixas"][faixa]
        tarefa = dados["fila"][0]
        relatorio = dados["relatorios"].get(tarefa)
        if relatorio:
            motivo, relatorios = "volta", (relatorio,)
        else:
            motivo, relatorios = ("tarefa_seguinte" if dados["feitas"] else "inicial"), ()
        self.janelas.preparar_rodada(
            f"executor-{faixa}", dados["agente"], "executor", tarefa, Path(dados["worktree"]),
            faixa, motivo, relatorios,
        )

    # -- etapas / steps --

    def _avancar(self):
        d, grafo = self.amb.d, self.amb.grafo
        if d["etapa"] == "juncao" and d["volta_ativa"]:
            proxima = grafo.recomeco
            d["volta_ativa"] = False
        else:
            proxima = grafo.seguinte(d["etapa"]) or FIM
        d["etapa"], d["fase"] = proxima, "inicio"
        self.amb.salvar()

    def _iniciar_etapa(self):
        amb, d = self.amb, self.amb.d
        if d["fase"] != "inicio":
            raise RuntimeError(f"estado incoerente: etapa {d['etapa']} em andamento sem nada esperando")
        nome = d["etapa"]
        etapa = amb.grafo.etapas[nome]
        repetida = nome in d["snapshots"]
        d["fase"] = "andamento"
        amb.evento("etapa", etapa=nome)
        amb.salvar()
        d["snapshots"][nome] = amb.git.snapshot(nome)
        amb.salvar()
        if nome == "validar-faixas":
            self._validar_faixas()
        elif nome == "executores":
            self._iniciar_executores()
        elif nome == "juncao":
            self._juntar()
        elif etapa.tipo == "agente" and not etapa.condicao:
            self._iniciar_agente(etapa, repetida)
        else:
            raise _nao_implementado(f"a etapa {nome}")

    def _iniciar_agente(self, etapa, repetida):
        agente = self.amb.nos[etapa.no].agentes[0]
        self.janelas.preparar_rodada(
            agente, agente, etapa.no, None, self.amb.worktree_da_issue, None,
            "de_novo" if repetida else "inicial",
        )

    def _validar_faixas(self):
        """Lê o plano e segue. Na 4a não há pergunta; a validação com o usuário (R13) é do 2d-4b.
        Reads the plan and goes on. In 4a there is no question; user validation (R13) is 2d-4b."""
        amb = self.amb
        amb.plano = amb.planejador.ler_plano(amb.worktree_da_issue)
        amb.d["plano"] = amb.plano.para_dict()
        amb.evento("plano", tarefas=len(amb.plano.tarefas), faixas=len(amb.plano.faixas))
        self._avancar()

    def _iniciar_executores(self):
        amb, d = self.amb, self.amb.d
        if not d["faixas"]:
            pastas = amb.git.preparar_faixas(amb.plano)
            self._registrar_faixas(pastas)
        elif d["volta_ativa"]:
            for faixa, dados in d["faixas"].items():
                if dados["fila"]:
                    pasta = amb.git.preparar_volta(faixa)
                    amb.estado.conferir_worktree(pasta)
                    dados["worktree"] = str(pasta)
        amb.salvar()
        for faixa, dados in d["faixas"].items():
            if dados["fila"]:
                self._despachar_proxima(faixa)

    def _registrar_faixas(self, pastas):
        amb = self.amb
        if set(pastas) != set(amb.plano.faixas):
            raise RuntimeError("o git devolveu worktrees para faixas diferentes das do plano")
        for faixa, pasta in pastas.items():
            amb.estado.conferir_worktree(pasta)
            amb.d["faixas"][faixa] = {
                "agente": amb.plano.agente_da_faixa(faixa), "worktree": str(pasta),
                "fila": list(amb.plano.faixas[faixa]), "feitas": [], "relatorios": {},
            }

    def _juntar(self):
        conflitos = self.amb.git.juntar()
        if conflitos:
            raise _nao_implementado("o Integrador na junção com conflito")
        self.amb.evento("juncao", conflitos=0)
        self._avancar()
