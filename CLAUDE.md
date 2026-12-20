# trilhas_estudos — instruções para o Claude Code

Controle e sugestão de trilhas de estudo. **Escreva, comente e nomeie em pt-BR**,
inclusive identificadores de código — é a convenção do repositório (`carregar`,
`validar`, `compilar`, `Problema`, `Severidade`).

## Leia antes de mexer

| Arquivo | Quando |
|---|---|
| [docs/CONTEXT.md](docs/CONTEXT.md) | sempre: glossário, entidades, invariantes |
| [docs/catalogo.md](docs/catalogo.md) | ao tocar em `catalogo/` ou em `src/trilhas/catalogo/` |
| [docs/motor-de-sugestao.md](docs/motor-de-sugestao.md) | ao mexer no motor: contrato, fatores e casos de borda |
| [docs/README.md](docs/README.md) | índice de ADRs e ordem de construção |

O glossário de CONTEXT.md §1 é a **linguagem única**: use `Competência`, `Etapa`,
`Recurso`, `Trilha`, `Evidência`, `Progresso`, `Sugestão`. Não introduza "curso",
"módulo", "aula", "lição" ou "tarefa" — foram descartados por ambiguidade.

**Este arquivo guarda regra estável e ponteiro.** Fato com casa mantida em outro
lugar é linkado, não repetido aqui: contagem do catálogo se lê do lock, o que
está construído e o que vem a seguir está na ordem de construção do
docs/README.md, procedimento mora na skill. Resumo de outra fonte diverge dela
em segredo — ninguém relê este arquivo procurando contradição com um arquivo
que está noutro lugar. Antes de acrescentar um fato aqui, pergunte onde ele já
é mantido.

## Comandos

```bash
uv run trilhas validar              # valida o catálogo; 0 = válido, 1 = com erro
uv run trilhas compilar             # grava catalogo.lock.json se o conteúdo mudou
uv run trilhas compilar --conferir  # não grava; falha se o snapshot está desatualizado
uv run pytest                       # suíte completa
uv run trilhas-percurso mostrar     # projeção do percurso a partir do log
uv run trilhas-percurso concluir ETAPA     # grava conclusão + evidência do que ela ensina
uv run trilhas-percurso percorrer RECURSO  # material percorrido; NÃO emite evidência (ADR-0012)
uv run trilhas-percurso retratar SEQ       # declara evidência emitida por engano (ADR-0014)
uv run trilhas-percurso exportar    # log em JSONL, para commitar
uv run trilhas-percurso exportar --conferir   # falha se a exportação está atrás do log
uv run ruff check . && uv run ruff format --check .
uv run mypy                         # --strict sobre src/trilhas (configurado em pyproject)
```

Antes de considerar uma mudança pronta: `validar` (ou `compilar`), `pytest`, `ruff`,
`mypy`. Se você registrou fatos de percurso, também `exportar --conferir` — este
**não** está no CI, e não pode estar: o banco é local e fica fora do git (ADR-0008),
então no runner não há log com que comparar. O mesmo gate roda em CI
([.github/workflows/verificar.yml](.github/workflows/verificar.yml)) a cada push em
`main` e a cada pull request, com `--all-extras`; rodar antes de commitar continua
sendo o caminho curto, porque o CI só confirma.

## Estrutura

```
catalogo/            autoria em YAML — fonte da verdade (competencias/ trilhas/ etapas/ recursos/)
catalogo.lock.json   GERADO por `trilhas compilar`. Nunca editar à mão.
percurso/            estado por estudante. Formato provisório, nenhuma ADR o decidiu.
src/trilhas/catalogo/  carregar → validar → compilar; cli.py é a interface de CI
src/trilhas/motor/     sugerir: candidatos → filtros → fatores → top-N (lógica pura)
tests/fixtures/catalogo_exemplo/  catálogo-fixture dos cenários do motor
docs/                CONTEXT, especificações e ADRs
```

## Regras duras

1. **`catalogo.lock.json` é gerado.** Mudança de conteúdo se faz no YAML e se
   propaga com `trilhas compilar`. Commite o lock junto com o YAML que o gerou.
2. **Id de catálogo é imutável e nunca reaproveitado** — formato `<tipo>:<area>/<slug>`,
   minúsculas, dígitos e hífen. Corrigir um slug = criar outra entidade e depreciar a
   anterior com `substituido_por`. Nada é removido do catálogo (docs/catalogo.md §3 e §6).
3. **`rev` sobe só em mudança substantiva**, pela tabela de docs/catalogo.md §4.
   `titulo`, `descricao`, `url` equivalente e `verificado_em` são cosméticos.
4. **Núcleo puro, efeito na borda**: o domínio não faz I/O, rede nem leitura de
   ambiente — `modelo`, `validar`, `compilar`, `grafo`, `snapshot`, `motor/`,
   `percurso/{eventos,projecao,registrar}` e `web/apresentar/`. `validar` é função
   pura. Modelo em `dataclasses` congeladas (ADR-0006).
   **`cli.py` não é a única borda**: `catalogo/carregar.py` lê os YAML de autoria
   (só em `carregar(raiz)` — `do_snapshot(dados)` é puro), `percurso/repositorio.py`
   abre o SQLite (ADR-0008), e a camada `web/` lê lock, percurso e ambiente (ADR-0007).
   A fronteira real se confere, não se recita:
   `grep -rln 'read_text\|write_text\|read_bytes\|write_bytes\|shutil\.rmtree\|sqlite3\.connect\|yaml\.safe_load\|Path\.cwd\|os\.kill\|uvicorn\.run' src/trilhas/ --include='*.py'`
5. **Sugestão é explicável por construção** — nenhuma sugestão sem os fatores que a
   produziram, e a explicação nunca cita fator ausente de `fatores` (ADR-0003,
   motor §2.5).
6. **Fato datado não retroage**: mudar o catálogo não recalcula evidência nem
   progresso já gravados (docs/catalogo.md §4). No percurso isso é estrutural: o
   catálogo é consultado na **escrita** (`registrar.concluir_etapa` grava a evidência
   do `teaches` daquele momento, com a `rev`), e a projeção nunca o reconsulta.
   Corrigir um fato é **escrever outro evento**; o log proíbe `UPDATE` e `DELETE` por
   trigger (ADR-0008).
7. **Decisão estrutural vira ADR** em `docs/adr/`, no formato dos existentes
   (Contexto / Decisão / Consequências), e entra na tabela de docs/README.md.
   Não altere uma ADR aceita para mudar de rumo: escreva a seguinte, ou uma
   "Nota de correção" como em ADR-0006.

## Catálogo atual

Não confie em contagem escrita aqui — ela envelhece a cada trilha nova. Consulte:

```bash
python3 -c 'import json;d=json.load(open("catalogo.lock.json"));print(d["catalogo_versao"],{k:len(d[k]) for k in ("trilhas","competencias","etapas","recursos")});[print(t["id"],t["titulo"]) for t in d["trilhas"]]'
```

O estado do projeto — o que está construído e o que vem a seguir — se mantém na
seção *Ordem de construção implicada* de [docs/README.md](docs/README.md).

## Autoria de trilha

Procedimento em [.claude/skills/autorar-catalogo/SKILL.md](.claude/skills/autorar-catalogo/SKILL.md).
Em resumo: etapas moram no arquivo da trilha que as introduz; recursos ficam em
`catalogo/recursos/<area>.yaml` por terem ciclo de vida próprio; outras trilhas
referenciam etapas por id em `etapas_referenciadas`, nunca redefinem.

Dois scripts respondem, antes de escrever, o que custava quatro leituras de
arquivo inteiro — ambos só leem:

```bash
scripts/onde-cabe.sh <termo>           # a obra já está no catálogo? 1 = nada casou
scripts/onde-cabe.sh --area <area>     # trilhas, etapas e obras que a área já tem
scripts/ficha-livro.sh <url|isbn10>    # ficha da loja em campos, não a página
```

`ficha-livro.sh` não normaliza e não adivinha: campo ausente sai como
`NÃO ENCONTRADO`, e preço sai com o contexto ao lado, porque "R$ 146,99" sozinho
esconde que era à vista no Pix. Saída 3 = a loja não cedeu ao `curl`; aí vale o
navegador. E `onde-cabe.sh` substitui a **descoberta**, não a autoria: a convenção
deste repositório mora na prosa dos comentários, então leia o arquivo antes de
escrever nele.

## Git

Outras sessões commitam neste repositório em paralelo. Confira `git status` e
`git log` antes de escrever, e commite só o que você mudou: pode haver trabalho
não commitado de outra sessão na árvore.

Antes de escrever numa área, leia e declare a sua em
[COORDINATION.md](COORDINATION.md) — ele guarda a reivindicação de área de cada
sessão, que é o que o git não registra. Branch, PR e estado do trabalho se leem
do git e dos documentos que os mantêm, nunca dele.

Commits em pt-BR, no imperativo ou no padrão `catalogo: trilha "<título>"` usado
no histórico.

**O checkout é compartilhado, e isso inverte boa parte da intuição sobre git.**
O procedimento está em
[.claude/skills/encerrar-branch/SKILL.md](.claude/skills/encerrar-branch/SKILL.md),
que a própria `description` carrega na hora certa. Antes de apagar ou trocar de
branch, rode o diagnóstico — ele só lê:

```bash
scripts/conferir-branch.sh [branch]   # 0 = pode apagar o local; 1 = não pode
scripts/sobras.sh                     # varre TODAS as camadas e classifica; não apaga
```

Para abrir o trabalho no worktree que a regra 7 do COORDINATION.md exige:

```bash
scripts/entregar-em-worktree.sh <slug> <caminho>...   # cria, leva o diff, roda o gate
```

Ele exige os caminhos **do seu** trabalho de propósito: a árvore é compartilhada e
nenhum script sabe o que é seu. Não commita e não publica — isso continua seu.

Duas regras ficam aqui por serem curtas e caras quando ignoradas: **guarda de
branch compara o valor** (`[ "$(git branch --show-current)" = main ] && git add …`,
porque `git branch --show-current &&` sai com 0 sempre), e **um branch mora em
três lugares** — local, servidor e ref de rastreio —, sendo `git ls-remote`, não
`git branch -r`, quem decide se o remoto existe.
