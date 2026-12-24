# Débitos Técnicos — Histórico

## Segurança

### [Cargo] `pin-project-lite` 0.2.19 entrou antes dos 7 dias da política (exceção do PO)

- [x] **Severidade**: Média · `2026-12-03`
- **Arquivos**: nos projetos, `Cargo.lock` (nebul-ai `packages/desktop/src-tauri`, ylem; o
  hyleumworks-studio quando migrar)
- **Descrição**: a `v7.4.0` faz o `cargo audit` reprovar crate retirado do registro
  (`--deny yanked`). O autor do `pin-project-lite` retirou todas as versões até a 0.2.18, e a única
  válida é a 0.2.19, de `2026-12-02`. Ele não é dependência direta de nenhum projeto (vem do tokio,
  hyper, reqwest, tracing, futures), então não há troca. O PO decidiu (`2026-12-03`) subir hoje,
  com todos os projetos alinhados na `v7.4.0`, em vez de esperar o `2026-12-09`. Custo: a versão tem
  um dia, e a regra dos 7 dias existe para não pegar versão nova com defeito ou comprometida.
- **Sugestão**: em `2026-12-09` (a 0.2.19 completa 7 dias), conferir se ela continua válida e sem
  aviso no RustSec, e mover esta entrada para o histórico. Se sair uma 0.2.20 por defeito, subir
  pela política normal.
- **Resolvido**: `2026-12-10` — conferido: a 0.2.19 (de `2026-12-02`) passou dos 7 dias, não foi retirada no crates.io e não tem aviso no RustSec; nebul-ai, ylem e hyleumworks-studio a usam, com o `cargo audit` verde na subida para a v10.0.0.

### [Renovate] Alertas do Dependabot e Renovate: repensar quem avisa e quem corrige

- [x] **Severidade**: Baixa · `2026-11-16`
- **Arquivos**: `renovate/default.json5` (`vulnerabilityAlerts`, `osvVulnerabilityAlerts`),
  configuração de segurança dos repos no GitHub
- **Descrição**: hoje são duas peças.
  - **Alertas do Dependabot**, ligados nos repos: detectam a falha (inclusive em dependência
    indireta) e o GitHub avisa no `git push`.
  - **Renovate**: abre os PRs. As atualizações do Dependabot estão desligadas: sem
    `dependabot.yml`, e `automated-security-fixes` desligado.

  O Renovate lê os alertas do GitHub pelo `vulnerabilityAlerts`, mas não abriu PR para o `minimatch`
  (débito do `minimatch` no `TECH_DEBT.md`): a correção é major numa dependência indireta, fora da faixa dos pacotes que a
  pedem. O OSV do Renovate confere só dependência direta. A falha ficou visível só pelo aviso do
  GitHub, e o PO quer repensar a divisão entre os dois (`2026-11-16`).

- **Sugestão**: levantar com o PO:
  - se os alertas do Dependabot ficam como a fonte de detecção;
  - como uma falha indireta sem PR do Renovate vira trabalho: por exemplo, a auditoria semanal
    (`pnpm audit`) também no standards, ou uma regra do Renovate para `overrides`;
  - se alguma peça sobra.
- **Resolvido**: `2026-11-18` — decisão do PO: uma ferramenta só. Os alertas do Dependabot foram
  desligados nos 8 repos (e o CodeQL também). A dependência direta fica com o OSV do Renovate,
  com merge automático da correção com a CI verde. A indireta do JavaScript fica com o
  `security-fix` do `welt-studio/renovate`, que roda o `pnpm audit --fix` todo dia, abre o PR e faz
  o merge com a CI verde, e também tira os overrides que sobraram.

## Produção / Infra

### [CI] Condição da versão do workflow repetida em cada passo do `standards.yml`

- [x] **Severidade**: Baixa · `2026-12-08`
- **Arquivos**: `.github/workflows/standards.yml`
- **Descrição**: o checkout do standards e o passo "Hooks obrigatórios do padrão" repetem
  `steps.workflow-version.outcome == 'success'`. Um passo novo que dependa da pasta `.standards`
  pode esquecer a condição, e nada reprova: com a versão vazia, ele rodaria sobre o checkout errado.
  Achado no `/simplify` dos achados do review.
- **Sugestão**: um teste no molde do `test_workflow_runs_files_of_this_repo` que reprove passo
  que use `.standards/` sem a condição; ou juntar checagem, checkout e execução num passo só.
- **Resolvido**: `2026-12-10` — v10.1.0: o `test_every_step_on_the_downloaded_standards_waits_for_the_version_check` reprova o passo do `standards.yml` que baixa ou usa o standards sem a conferência da versão.

## Arquitetura / Design

### [pnpm] Comentário no topo do `pnpm-workspace.yaml` some na atualização do catálogo, sem trava

- [x] **Severidade**: Baixa · `2026-12-24`
- **Arquivos**: `hooks/check_pnpm.py`
- **Descrição**: ao atualizar o `catalog`, o Renovate (44.165.0) regrava o arquivo sem os comentários
  de antes da primeira chave. O shapeshifter-studio perdeu 16 linhas no PR 122, e a CI ficou verde. Os
  comentários do flowbit e do shapeshifter-studio passaram para baixo da primeira chave, mas nada
  impede outro projeto de escrever no topo.
- **Sugestão**: o `pnpm-base` reprova comentário antes da primeira chave no `pnpm-workspace.yaml` com
  catálogo, com teste. Reprova arquivo que hoje passa: entra na próxima versão major.
- **Resolvido**: `2026-12-24` — o `pnpm-base` reprova o comentário antes da primeira chave no
  `pnpm-workspace.yaml` com catálogo.

### [Renovate] Regras de regex que existem só por causa do comichub e do nebulai

- [x] **Severidade**: Baixa · `2026-10-28`
- **Arquivos**: `renovate/default.json5`
- **Descrição**: dois `customManagers` do preset, que vale para todos os projetos, carregam padrão
  que só um projeto usa. No de uv, o `managerFilePatterns` `"/(^|/)scripts/[^/]+\\.m?js$/"` e o
  `matchStrings` `UV_VERSION\s*=\s*"…"` existem só pela constante do instalador do nebulai, que
  repete a versão do uv em vez de ler o `[tool.uv] required-version`. No de pnpm, o `matchStrings`
  `ARG PNPM_VERSION=…` existe só pelo Dockerfile do comichub, que declara a versão num `ARG` em
  vez do `FROM ghcr.io/pnpm/pnpm:<versão>` direto dos outros. Enquanto isso, o preset varre
  `scripts/*.mjs` de todo projeto e aceita `ARG PNPM_VERSION` como forma válida. No
  `eslint/index.mjs` e no `eslint/i18n.mjs` não há regra exclusiva de projeto: as listas de
  atributos e chamadas do i18n são genéricas (o comentário do pg-studio no `commonIgnores` só conta
  o caso que motivou o `**/`).
- **Sugestão**: corrigir nos projetos (débitos já registrados no TECH_DEBT de cada um): o
  instalador do nebulai lê o `required-version`, e o Dockerfile do comichub usa o `FROM` direto.
  Feito isso, sai do preset o terceiro padrão de arquivo e o terceiro `matchStrings` do uv, e o
  segundo `matchStrings` do pnpm.
- **Resolvido**: `2026-11-08` — o comichub passou a usar o `FROM ghcr.io/pnpm/pnpm:<versão>`
  direto, e o nebulai não tem mais o `UV_VERSION` no instalador. Saíram do preset o padrão
  `scripts/*.mjs` e os `matchStrings` do `UV_VERSION` e do `ARG PNPM_VERSION`.

### [uv] Versão do uv declarada duas vezes nos projetos (imagem Docker e `required-version`)

- [x] **Severidade**: Baixa · `2026-11-07`
- **Arquivos**: nos projetos, o Dockerfile (`ghcr.io/astral-sh/uv:<versão>`) e o `pyproject.toml`
  (`[tool.uv] required-version`)
- **Descrição**: o `COPY --from=` e o `FROM` não leem o `pyproject.toml`, então a versão do uv
  aparece nos dois lugares. O Renovate sobe os dois no mesmo PR (o regex do preset e o
  `group:allNonMajor`), mas nada reprova a divergência que alguém escrever à mão. Esta é a segunda
  metade do item 3 do comichub, que ficou fora do `python-base` e sem decisão.
- **Sugestão**: decisão do PO entre (a) uma checagem no `python-base` ou num hook próprio que
  compare a tag da imagem com o `required-version` e (b) aceitar as duas declarações, já que o
  Renovate as sobe juntas.
- **Resolvido**: `2026-11-08` — opção (a), decisão do PO: o `python-base` (`python-v1.1.0`) reprova a
  tag da imagem do uv que divergir do `required-version`, e o `pnpm-base` (`pnpm-v1.1.0`) faz o
  mesmo com a tag da imagem do pnpm contra o `packageManager`, que antes só o comichub conferia (no
  `frontend.yml`).

### [Pyright] Hook `pyright-django` para os stubs do Django

- [x] **Severidade**: Baixa · `2026-10-27`
- **Descrição**: proposta de pôr no standards um hook opt-in com a configuração de Pyright para
  projeto Django (stubs `django-types`/`djangorestframework-stubs`), depois da comparação
  Pyright × Pyrefly × mypy, em que o padrão ficou no Pyright.
- **Sugestão**: hook `pyright-django` no `.pre-commit-hooks.yaml`, usado só por projeto Django.
- **Resolvido**: `2026-10-30` — Descartado (decisão do PO): o comichub, único projeto Django,
  resolveu os stubs no próprio projeto, e um hook que só um projeto usa vai contra o padrão único.
  Volta a valer se um segundo projeto Django entrar.

## Performance

### [CI] O Rust do `standards.yml` baixa o perfil padrão do rustup

- [x] **Severidade**: Baixa · `2026-12-11`
- **Arquivos**: `.github/workflows/standards.yml` (passo "Rust do projeto"), `rust/rust-toolchain.toml`
- **Descrição**: achado do `/simplify` da v10.2.0. O passo instala o compilador de cada
  `rust-toolchain.toml` do projeto a cada rodada. A cópia não declara `profile`, então o rustup baixa
  o perfil `default`, que inclui o `rust-docs` (~15-20 MB a mais). O custo é de dezenas de segundos
  por rodada, só nos projetos com Rust; o job próprio que cada um tinha antes pagava o mesmo. O cache
  do `target/` entrou na v10.2.1 (`Swatinem/rust-cache`); o do `~/.rustup` não.
- **Sugestão**: `profile = "minimal"` com `components = ["rustfmt", "clippy"]` na cópia
  (`rust/rust-toolchain.toml`, a declaração única), que também muda o que a máquina de cada um
  instala. Medir antes de decidir.
- **Resolvido**: `2026-12-11` — v10.2.1: `profile = "minimal"` na cópia (`rust/rust-toolchain.toml`) e o cache das dependências (`Swatinem/rust-cache`) no `standards.yml`. O `~/.rustup` segue sem cache; o perfil mínimo é o que reduz o download.

### [ESLint] O hook `eslint` dos projetos roda em paralelo, um ESLint tipado por CPU

- [x] **Severidade**: Média · `2026-12-10`
- **Descrição**: o pre-commit divide os arquivos entre os núcleos e roda o hook em paralelo, a menos
  que ele tenha `require_serial: true`. Cada pedaço abre um ESLint com o programa TypeScript
  inteiro, de cerca de 1,5 GB. Na subida da v10.0.0, um `pre-commit run --all-files` no flowbit abriu
  10 desses (15 GB): a memória livre caiu para 923 MB, a carga passou de 55 e o WSL travou (foi
  reiniciado). Com `PRE_COMMIT_NO_CONCURRENCY=1` a mesma rodada não desceu de 6 GB livres. O commit
  comum, com poucos arquivos, não chega a dividir; a rodada inteira na máquina (a de quem confere
  antes do push, ou a de uma sessão do Claude Code) sim. Só o welt-studio declara o
  `require_serial: true` (com o motivo no comentário); flowbit, pg-studio, comichub, nebulai e
  shapeshifter-studio não. Regra só escrita em um projeto: nada trava a falta nos outros.
- **Sugestão**: uma trava mecânica no standards, no padrão do `eslint-version`: o hook do projeto
  que roda o ESLint (o `lint:files` do `package.json`) declara `require_serial: true`, ou o
  `standards-version` reprova com o motivo. Depois, subir os cinco projetos. Serial também não
  perde tempo: cada ESLint em paralelo remonta o mesmo programa TypeScript.
- **Resolvido**: `2026-12-10` — v10.1.0: o `standards-version` reprova o hook local `eslint` sem `require_serial: true`; os projetos o declaram na subida.

## DX (Developer Experience)

### [standards-version] O gancho que o `audit` exige instalado é uma constante, não vem do `stages` dele

- [x] **Severidade**: Baixa · `2026-12-10`
- **Arquivos**: `hooks/check_standards.py` (`PUSH_STAGE`, `install_problems`), `.pre-commit-hooks.yaml`
- **Descrição**: achado no `/simplify` da v10.0.0. O `standards-version` reprova o
  `default_install_hook_types` sem `pre-push`, porque é onde o hook obrigatório `audit` roda. O
  estágio está escrito como constante, e o elo com o `stages` do hook publicado é um teste
  (`test_the_repo_runs_the_published_hook`). O próximo hook obrigatório num gancho diferente
  (`commit-msg`, por exemplo) pediria outra constante, outra função e outro teste.
- **Sugestão**: ler o `stages` de cada id do `REQUIRED_HOOKS` no `.pre-commit-hooks.yaml` (que
  existe no clone do pre-commit e no checkout esparso da CI) e exigir no `default_install_hook_types`
  o gancho de cada um (fora o `manual`). O `stages_problems` do commit cabe na mesma regra. Fazer
  quando entrar o segundo hook obrigatório fora do commit.
- **Resolvido**: `2026-12-10` — v10.1.0: o `install_problems` lê o `stages` de cada hook obrigatório no `.pre-commit-hooks.yaml` publicado (`required_install_types`), e a constante `PUSH_STAGE` saiu.

### [ESLint] O teste do pacote só confere as regras da lista `COVERED_RULES`

- [x] **Severidade**: Média · `2026-12-02`
- **Arquivos**: `eslint/test/architecture.test.mjs`
- **Descrição**: os dois testes do fixture filtram as mensagens pela lista `COVERED_RULES`. Uma regra
  fora dela que fica mais estrita numa versão nova de plugin passa verde aqui e só quebra nos projetos
  depois da tag. Foi o `import-x/order` na `eslint-v6.1.1` (`2026-12-01`): o check de padrão ficou
  vermelho em 3 projetos, e o próprio fixture já tinha um arquivo fora de ordem que o filtro escondia.
- **Sugestão**: tirar a lista e conferir todas as regras em todo o fixture: o `EXPECTED` passa a listar
  toda mensagem de cada arquivo, e o resto do fixture tem de passar limpo no padrão inteiro. Custa uma
  limpeza única do fixture.
- **Resolvido**: `2026-12-02` — A lista saiu: o fixture e os casos de texto conferem todas as regras.
  A limpeza foi o `vitest` nas `devDependencies` do pacote (os testes do fixture o viam como `any` e
  reprovavam nas `no-unsafe-*`), a declaração do `*.css?inline` no `vite-env.d.ts` e o
  `void-value.ts` sem o `return` inútil. Conferido com uma variável sem uso: reprova no
  `no-unused-vars`, que não estava na lista.
