# Parking Lot

Coisas que surgem no meio do caminho e não podem se perder: dúvidas, decisões adiadas, tarefas soltas, ideias. Caixa de captura, não kanban — prioriza-se na triagem. Feature nova vai para `ROADMAP.md`; problema em código vai para `TECH_DEBT.md`.

## Decisões pendentes

### [jscpd] Os relatórios do jscpd viram padrão do standards?

- [ ] `2026-12-08`
- **Contexto**: na subida dos projetos para a v9.0.0, o jscpd saiu do npm de todos (decisão do PO): o hook vem do standards pelo `uvx`. Os relatórios de código morto e complexidade (`dead-code`, `complexity`, com o `.jscpd-health.json` do projeto) passaram a rodar `uvx jscpd@<versão>` nos scripts do `package.json`, com a versão escrita em cada projeto; o Renovate a sobe pela regex do `uvx`, que passou a ler o `package.json`.
- **Item**: decidir se os relatórios entram no standards (script, hook manual ou config base), para a versão e o comando terem uma declaração só, igual à do hook `jscpd`. Hoje a versão dos relatórios e a do hook só andam juntas porque o Renovate sobe as duas na mesma rodada.
- **Próximo passo**: comparar os scripts e os `.jscpd-health.json` dos projetos: o que é fato do projeto (pontos de entrada) e o que se repete.

### [Vitest] Trava do padrão contra `vi.mock` na suíte sem isolamento

- [ ] `2026-12-28`
- **Contexto**: a v15.1.0 trouxe o `isolate: false` do `weltVitestConfig`, e o flowbit foi o primeiro a ligar. Sem isolamento, o `vi.mock` em arquivo de teste não pega ou vaza conforme a ordem. O flowbit tem uma trava própria e provisória (`frontend/src/testing/module-mocks.test.ts`).
- **Item**: decidir se a trava vai para o padrão, valendo só para quem liga a opção, para não haver uma cópia por projeto. É regra nova, e o standards está congelado.
- **Próximo passo**: depois do congelamento, ou quando o segundo projeto ligar a opção.

### [Vitest] A área de transferência falsa do `user-event` passa de um arquivo de teste para o outro

- [ ] `2026-12-28`
- **Contexto**: ao ligar o `isolate: false` no comichub, um teste que espera não haver `navigator.clipboard` falhou conforme a ordem. O `userEvent.setup()` instala uma falsa e só a retira quando o Vitest tem `globals`, que o padrão desliga. O comichub a remove no próprio setup.
- **Item**: a limpeza cabe no `setup-shared-environment.mjs`, para nenhum projeto precisar repetir.
- **Próximo passo**: entrar na próxima versão que já tiver de sair, e então tirar a do comichub.
