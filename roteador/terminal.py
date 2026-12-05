"""O terminal do roteador: a única peça real do 2d-4 que conversa com o usuário.
The router terminal: the only real 2d-4 piece that talks to the user.

Todo texto passa por `linha_segura` (I8), venha de agente ou não: o que o roteador mostra
não pode mexer no terminal. As opções saem numeradas.
All text goes through `linha_segura` (I8), from an agent or not: what the router shows
must not drive the terminal. Options come out numbered.
"""
from roteador.limpeza import linha_segura

LIMITE_DA_LINHA = 300


class Terminal:
    """`entrada` e `saida` são injetáveis para os testes / `entrada` and `saida` are injectable for tests."""

    def __init__(self, entrada=input, saida=print):
        self._entrada = entrada
        self._saida = saida

    def mostrar(self, linha):
        self._saida(linha_segura(linha, LIMITE_DA_LINHA))

    def perguntar(self, titulo, linhas, opcoes):
        """Devolve a chave da opção escolhida; repete até o número valer.
        Returns the chosen option's key; repeats until the number is valid."""
        chaves = list(opcoes)
        self.mostrar(f"== {titulo} ==")
        for linha in linhas:
            self.mostrar(linha)
        for numero, chave in enumerate(chaves, start=1):
            self.mostrar(f"  {numero}) {opcoes[chave]}")
        while True:
            resposta = self._entrada("Opção: ").strip()
            if resposta.isdecimal() and 1 <= int(resposta) <= len(chaves):
                return chaves[int(resposta) - 1]
            self.mostrar(f"Opção inválida; digite um número de 1 a {len(chaves)}.")

    def pedir_texto(self, titulo):
        self.mostrar(titulo)
        return self._entrada("> ")
