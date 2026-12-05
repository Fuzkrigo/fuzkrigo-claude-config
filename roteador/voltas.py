"""Voltas: devolver tarefas ao executor e vigiar o limite (R3, R6, R7).
Give-backs: returning tasks to the executor and watching the limit (R3, R6, R7).

Uma volta tem dois caminhos. A reprovação do QA, do Code Reviewer ou da Segurança leva a
faixa de volta ao snapshot combinado e recomeça pelo executor. O problema de faixa (arquivo
fora da lista) é corrigido no mesmo lugar, por mensagem. Nos dois, a tarefa ganha uma volta, e
a quarta chama o usuário.
A give-back has two paths. A reprovação by the QA, Code Reviewer or Security sends the lane
back to the combined snapshot and restarts at the executor. A lane problem (a file outside the
list) is fixed in place, by message. In both, the task gains a give-back, and the fourth calls
the user.
"""
from pathlib import Path

from roteador import escrita, mensagens

TITULO_DAS_VOLTAS = "Voltas esgotadas"


class Voltas:
    def __init__(self, amb, janelas):
        self.amb = amb
        self.janelas = janelas

    def _autorizar(self, tarefas):
        """Confere o limite de cada tarefa; pergunta quando a volta seria a de fora do limite.
        Checks each task's limit; asks when the give-back would exceed it."""
        d, amb = self.amb.d, self.amb
        for tarefa in tarefas:
            proxima = d["voltas"].get(tarefa, 0) + 1
            limite = amb.grafo.limites.voltas_por_tarefa + d["limites_extra"].get(tarefa, 0)
            if proxima <= limite:
                continue
            opcoes = {
                "mais_uma_volta": f"Mais uma volta para {tarefa} (o limite dela sobe em 1)",
                "parar": "Parar a issue aqui",
            }
            linhas = [f"A tarefa {tarefa} já voltou {d['voltas'].get(tarefa, 0)} vezes (limite {limite})."]
            resposta = amb.interface.perguntar(TITULO_DAS_VOLTAS, linhas, opcoes)
            amb.evento("pergunta", titulo=TITULO_DAS_VOLTAS, resposta=resposta, tarefa=tarefa)
            if resposta == "parar":
                amb.parar(f"voltas esgotadas em {tarefa}")
                return False
            d["limites_extra"][tarefa] = d["limites_extra"].get(tarefa, 0) + 1
            amb.salvar()
        return True

    def _contar(self, tarefa, origem):
        d = self.amb.d
        d["voltas"][tarefa] = d["voltas"].get(tarefa, 0) + 1
        self.amb.evento("volta", tarefa=tarefa, volta=d["voltas"][tarefa], origem=origem)

    def por_reprovacao(self, job, janela, entrega):
        """R6: devolve as tarefas de `devolver_para` e recomeça pelo executor. False se parou.
        R6: gives back the `devolver_para` tasks and restarts at the executor. False if stopped."""
        amb, d = self.amb, self.amb.d
        pedidas = set(entrega["devolver_para"])
        tarefas = [t for t in amb.plano.tarefas if t in pedidas]
        if not self._autorizar(tarefas):
            return False
        # Caminho absoluto: o relatório está em `.orquestra/` de outra worktree, que o git ignora e
        # os snapshots não levam. Se a faixa consegue lê-lo é decisão do 2d-5 (ai-jail) e do 2d-6.
        # Absolute path: the report lives in another worktree's `.orquestra/`, which git ignores
        # and snapshots do not carry. Whether the lane can read it is for 2d-5 (ai-jail) and 2d-6.
        relatorio = str(Path(janela["worktree"]) / entrega["detalhes"])
        por_faixa = {}
        for tarefa in tarefas:
            self._contar(tarefa, job["no"])
            por_faixa.setdefault(amb.plano.faixa_da_tarefa(tarefa), []).append(tarefa)
        for faixa, ids in por_faixa.items():
            d["faixas"][faixa].update(fila=ids, feitas=[], relatorios={t: relatorio for t in ids})
        d["esperando"].remove(job)
        d.update(etapa="executores", fase="inicio", volta_ativa=True)
        amb.salvar()
        return True

    def por_faixa(self, job, janela, problemas):
        """R3: o diff da faixa saiu da lista; a tarefa volta ao executor, no mesmo lugar.
        R3: the lane diff left the list; the task goes back to the executor, in place."""
        amb, d = self.amb, self.amb.d
        tarefa = job["tarefa"]
        if not self._autorizar([tarefa]):
            return False
        self._contar(tarefa, "faixa")
        worktree = Path(janela["worktree"])
        relativo = mensagens.arquivo_de_faixa(amb.rodada_do(job))
        escrita.gravar(worktree, relativo, mensagens.relatorio_de_faixa(problemas))
        d["faixas"][janela["faixa"]]["relatorios"][tarefa] = relativo
        d["esperando"].remove(job)
        self.janelas.preparar_rodada(
            job["janela"], job["agente"], "executor", tarefa, worktree, janela["faixa"], "volta", (relativo,),
        )
        return True
