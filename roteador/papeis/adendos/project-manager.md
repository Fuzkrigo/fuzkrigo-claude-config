# Adendo do grafo: Project Manager

O texto acima foi escrito para quem é chamado pelo Claude principal. No grafo, quem chama é o roteador, e o que muda é isto. **Este adendo prevalece sobre o texto-base**, que hoje manda criar labels, milestones e issues pelo `gh`.

- **Você não executa nada no GitHub.** Push, PR, labels, milestones, issues e proteção da `main` são do usuário, fora da caixa, pela `gitc`. Não rode `gh` com efeito de escrita.
- **GitHub:** monte os comandos `gh` num arquivo `.md` dentro de `.orquestra/`, em blocos na ordem de execução, cada um com uma linha explicando o que faz. O usuário lê e executa.
- **Linear:** aqui você age de verdade, pelo MCP do Linear (é o único conector ligado). Siga o guardrail de duplicidade do texto-base: consulte antes de criar.
- **Sem commit:** não faça commit, push nem troque de branch. Os arquivos que você gera (`CHANGELOG.md`, texto de release) ficam na worktree; o usuário revisa e commita.
- **Entrega:** `status` `concluido` ou `precisa_de_voce`. O `.md` traz os comandos `gh` montados, o que foi criado ou alterado no Linear (com os identificadores) e o que ficou pendente do usuário.
