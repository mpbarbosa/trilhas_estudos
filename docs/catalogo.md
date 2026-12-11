# Catálogo — autoria, identidade e versionamento

O **catálogo** é a parte compartilhada e versionada do domínio: competências, etapas,
recursos e trilhas ([CONTEXT.md §3.5](CONTEXT.md)). Este documento fecha como ele é
escrito, identificado, validado e evoluído — e, principalmente, o que acontece com o
**percurso** do estudante quando o catálogo muda.

Decisões em [ADR-0004](adr/0004-catalogo-em-yaml-compilado-para-snapshot.md) e
[ADR-0005](adr/0005-identidade-imutavel-e-depreciacao.md).

---

## 1. Forma: YAML no repositório, compilado para snapshot

```
autoria (YAML, humano, em git)  →  validação  →  catalogo.lock.json (consumido)
```

A fonte da verdade são arquivos YAML revisáveis em pull request. O que a aplicação
carrega é um **snapshot compilado e validado** — nunca o YAML cru. Compilar resolve
referências, calcula o grafo e falha cedo em catálogo inválido (§5).

```
catalogo/
  competencias/
    dados.yaml                 # agrupadas por área
    programacao.yaml
  trilhas/
    fundamentos-dados.yaml     # trilha + as etapas que ela introduz
  etapas/
    avulsas.yaml               # etapas que não nascem de uma trilha
  recursos/
    dados.yaml                 # separado: ciclo de vida próprio (§4)
catalogo.lock.json             # gerado, commitado, nunca editado à mão
```

**Por que recursos em arquivo separado:** um link morre, um preço muda, um vídeo sai
do ar — eventos frequentes e sem significado pedagógico. Misturá-los às etapas faria
a etapa parecer alterada quando nada mudou no que ela ensina. É o que mantém a
regra de revisão da §4 honesta.

**Por que etapas moram na trilha que as introduz:** uma etapa é *definida* em exatamente
um arquivo. Outras trilhas a **referenciam** por id (`etapas_referenciadas`), nunca
redefinem. Sem isso o mesmo conteúdo divergiria entre trilhas.

---

## 2. Esquema

### Competência

```yaml
versao_schema: 1
competencias:
  - id: comp:dados/modelagem-relacional
    titulo: Modelagem relacional
    rev: 1
    status: ativo
    descricao: Traduzir requisitos em entidades, relações e chaves.
    verificacao: >
      Normalizar até 3FN um esquema dado em texto, justificando cada decomposição.
```

`verificacao` é **obrigatório**. Uma competência sem critério de verificação torna
toda `Evidencia` sobre ela indefensável, e a `confianca` da evidência vira um número
sem referência. É o campo que liga catálogo a percurso.

### Etapa

```yaml
trilha:
  id: trilha:dados/fundamentos
  titulo: Fundamentos de dados
  rev: 2
  status: ativo
  objetivo_declarado:
    - competencia: comp:dados/sql-consultas
      nivel: intermediario
  etapas:
    - id: etapa:dados/sql-select
      titulo: SELECT, WHERE e ORDER BY
      rev: 1
      status: ativo
      esforco_estimado_min: 60
      opcional: false
      requires: []
      teaches:
        - competencia: comp:dados/sql-consultas
          nivel_resultante: iniciante

    - id: etapa:dados/sql-join
      titulo: JOINs e relacionamentos
      rev: 3
      status: ativo
      descricao: >
        Junção interna e externa sobre o esquema já modelado, com a condição escrita
        pelo que o relacionamento é.
      esforco_estimado_min: 90
      opcional: false
      requires:
        - competencia: comp:dados/sql-consultas
          nivel_minimo: iniciante
        - competencia: comp:dados/modelagem-relacional
          nivel_minimo: iniciante
      teaches:
        - competencia: comp:dados/sql-consultas
          nivel_resultante: intermediario

  etapas_referenciadas:
    - etapa:programacao/logica-booleana
```

`descricao` é opcional e é prosa de autoria, como na competência: diz o que se estuda
na etapa e qual é o corte, para quem lê a tela da etapa antes de abrir um recurso. Não
substitui `teaches` — o que a etapa desenvolve é o que está declarado em competência, e
nenhuma validação lê a descrição.

### Recurso

```yaml
versao_schema: 1
recursos:
  - id: rec:dados/sql-join-exercicios
    etapa: etapa:dados/sql-join
    titulo: 20 exercícios de JOIN com correção
    rev: 1
    status: ativo
    formato: exercicio          # video | texto | exercicio | projeto
    idioma: pt-BR
    custo: 0
    duracao_min: 45
    url: https://exemplo.invalid/sql-join
    disponivel: true
    verificado_em: 2026-10-08
```

`verificado_em` existe porque link morto é a falha mais comum de um catálogo de
estudos, e o motor filtra por `disponivel` (§2.2 do motor). Um recurso não verificado
há mais de 180 dias é reportado pela validação como aviso, não erro.

`obra` é campo **opcional** do recurso e agrupa as fatias de um mesmo exemplar
([ADR-0009](adr/0009-obra-como-campo-de-agrupamento-no-recurso.md)): um livro que
atende sete etapas é sete recursos, porque um recurso pertence a uma etapa só, e as
sete fatias declaram a mesma `obra`. **Uma fatia só é um número legítimo de fatias**
([ADR-0020](adr/0020-obra-declarada-tambem-em-exemplar-nao-fatiado.md)): o livro que
entra inteiro numa etapa também declara `obra`, porque é ela que torna o exemplar
endereçável — sem slug não há `/obra/<slug>` nem como uma trilha listar os próprios
livros.

```yaml
  - id: rec:dados/date-vol1-sql
    custo: 90
    obra: date-vol1             # a mesma em todas as oito fatias do exemplar
```

O valor é slug em minúsculas, dígitos e hífen, **sem** prefixo `<tipo>:` — `obra` não
é id de catálogo: não nomeia entidade, não tem `rev`, `status` nem depreciação, e
renomeá-la é um rename mecânico entre as fatias, sem a cerimônia de §6.

`custo` continua por recurso e continua querendo dizer "o que custa ter acesso a este
recurso" — `obra` não o move nem o reinterpreta. O que ela fixa é como somar:
**qualquer agregação monetária conta cada obra uma vez**, pelo `custo` de uma de suas
fatias; recurso sem `obra` é obra de si mesmo. O campo deixou de ser inerte em
2026-10-22, quando a tela da obra ([interface.md §5.13](interface.md)) se tornou o
primeiro consumidor da regra: ela mostra o preço do exemplar uma vez e soma a duração
das fatias. No **motor** continua não havendo agregação monetária alguma — o filtro de
`custo_maximo` é por recurso, nunca por caminho
([motor §2.2](motor-de-sugestao.md)).

Obra com **todas** as fatias depreciadas fica fora das agregações: segue endereçável
(§6) e a linha dela continua mostrando o preço que tinha, esmaecida e marcada como
depreciada, mas ela saiu de circulação e não é algo que ainda falte adquirir. Por isso
um total pode ser menor que a soma das linhas visíveis — a diferença são as linhas
esmaecidas. Primeiro caso: `ettucode-llm-transformer-rag`, em 2026-12-11.

`parte_de` é campo **opcional** do recurso e marca um capítulo de outro recurso da
mesma etapa ([ADR-0021](adr/0021-capitulo-como-parte-de-recurso.md)). Os recursos de
uma etapa são alternativas — cada um a atende sozinho —, e um capítulo não é. A parte
fica fora de `recursos_da_etapa`: o motor não a sugere, a validação 5 não a conta e
`iniciar --recurso` a recusa. Ela existe para `trilhas-percurso percorrer` registrar a
leitura parcial de um livro que é, inteiro, o material de uma etapa só.

```yaml
  - id: rec:ia/prompt-engineering-for-llms-cap-02
    obra: berryman-ziegler-prompt-engineering   # o mesmo slug do todo
    parte_de: rec:ia/prompt-engineering-for-llms
```

**A parte declara a `obra` do todo, com o mesmo slug.** É um exemplar só: dois slugs
dariam dois endereços `/obra/` e, pela regra de soma do
[ADR-0009](adr/0009-obra-como-campo-de-agrupamento-no-recurso.md), dois preços para o
livro que se compra uma vez. Em troca, o rollup de `mostrar` conta o todo entre as
fatias: onze capítulos de um livro dão **12 fatias**, e "2/12" quer dizer dois
capítulos percorridos — não 2 de 12 capítulos.

### Trilha

```yaml
versao_schema: 1
trilha:
  id: trilha:so/sistema-linux-do-zero
  titulo: Construir um sistema Linux do zero — do toolchain cruzado ao primeiro login
  rev: 1
  status: ativo
  objetivo_declarado:
    - competencia: comp:so/instalacao-a-partir-do-fonte
      nivel: intermediario
  relacionadas:
    - trilha: trilha:so/projeto-e-implementacao
      nota: >
        O MINIX se estuda por dentro, lendo e modificando o núcleo; a construção de
        um sistema do zero trata o núcleo como um pacote entre oitenta. As duas se
        completam e nenhuma pressupõe a outra.
  etapas: [...]                     # definidas aqui, dentro da trilha que as introduz
  etapas_referenciadas:             # definidas noutro arquivo, nunca redefinidas
    - etapa:so/linha-de-comando
```

**Uma trilha tem dois tipos de ligação com outra, e eles não se substituem.**

`etapas_referenciadas` é dependência: a trilha precisa daquela etapa, e o fecho
progressivo a conta no caminho. É o que liga as cinco trilhas que referenciam
`etapa:so/linha-de-comando`, e o que a tela mostra como *emprestada*, *destrava* e
*destravada por*, sempre com a competência nomeada.

`relacionadas` é **vizinhança — a ligação entre trilhas que não se pressupõem**
([ADR-0022](adr/0022-vizinhanca-entre-trilhas.md)). Não entra no grafo, não destrava
nada e não muda o que o motor sugere: existe porque "estas duas se completam, e
nenhuma exige a outra" é um fato sobre o catálogo que não tinha onde ser escrito
senão em comentário de YAML, invisível a quem lê a página.

- `nota` é **obrigatória**. A vizinhança sem ela não diz nada que a lista de trilhas
  já não diga, e a informação acionável é qual é o corte de cada uma.
- **Declare num lado só.** A relação é simétrica e a tela deriva o outro sentido;
  declarar nos dois cria duas versões de um fato só, que divergem na primeira
  correção (§5.14).
- **Escreva a nota sem "aqui" e sem "lá".** Ela é declarada de um lado e aparece
  nos dois, e a tela não a reescreve: na página de quem não declarou, um "aqui"
  passa a apontar para a trilha errada — o leitor vê o título de uma e a descrição
  da outra. Nomeie cada trilha pelo que ela faz ("o MINIX se estuda por dentro…";
  "construir um sistema do zero passa por…"), de modo que a mesma frase sirva nas
  duas páginas. Isto é convenção de prosa e nenhuma validação a cobre: só se vê na
  tela, e foi ali que se viu.
- **Não declare onde há aresta real.** Se uma ensina o que a outra exige, a ligação
  já aparece como `destrava`, com a competência nomeada — e `relacionadas` a
  encobriria com prosa mais fraca. A validação 14 recusa.

---

---

## 3. Identidade

Formato: `<tipo>:<area>/<slug>`, uniforme nos quatro tipos — `comp:`, `etapa:`,
`trilha:`, `rec:`.

- **O id é imutável.** Renomear o `titulo` não muda o id. Corrigir um slug é criar
  outra entidade e depreciar a anterior (§6).
- **O id nunca é reaproveitado**, mesmo depois de depreciado.
- `area` é organizacional, não semântica: uma etapa de `dados/` pode desenvolver
  competência de `programacao/`. O acoplamento real está em `requires`/`teaches`.
- Minúsculas, dígitos e hífen apenas; sem acento, sem `_`, sem maiúscula.

Motivo: progresso, evidência e sugestões históricas apontam para ids. Um id mutável
reescreveria o passado do estudante — e a invariante de reprodutibilidade das
sugestões ([motor §1](motor-de-sugestao.md)) cairia.

---

## 4. Revisão: o que conta como mudança substantiva

Cada entidade tem `rev`, inteiro monotônico. **`rev` sobe só em mudança substantiva.**

| Entidade | Substantivo (sobe `rev`) | Cosmético (não sobe) |
|---|---|---|
| Competência | `verificacao`, `status` | `titulo`, `descricao` |
| Etapa | `requires`, `teaches`, `opcional`, `status`, `esforco_estimado_min` com variação > 20% | `titulo`, `descricao`, ordem no arquivo, ajuste fino de esforço |
| Trilha | incluir/remover etapa **obrigatória**, `objetivo_declarado`, `status` | `titulo`, ordem de apresentação, etapa opcional, `relacionadas` |
| Recurso | `etapa`, `status`, `disponivel`, `custo`, `obra`, `parte_de`, `idioma`, `formato` | `titulo`, `verificado_em`, `url` que aponta ao mesmo material |

Mudança em recurso **nunca** altera a `rev` da etapa: trocar o vídeo não muda o que
a etapa ensina.

`etapa` entrou na coluna substantiva em 2026-10-18, quando
[ADR-0013](adr/0013-hospedagem-do-modelo-como-ramo-da-trilha-de-claude.md) precisou
mover um recurso de etapa e a tabela não dizia nada sobre o campo. É substantivo pelo
que ele decide: a `etapa` é a casa do recurso, re-encaixá-lo muda o que a etapa de
origem oferece ao estudante e pode tirar dela o último recurso, que é erro de
compilação (§5.5). Nem por isso mexe na `rev` de etapa alguma — a regra do parágrafo
acima vale também aqui.

O progresso grava `(etapa_id, rev)` no momento da conclusão. Isso é o que permite
responder "o estudante concluiu *qual versão* desta etapa" sem versionar o catálogo
inteiro a cada correção de vírgula.

### Efeito de cada mudança no percurso já existente

Esta é a tabela que fecha o assunto. O princípio: **fato datado não retroage.**

| Mudança no catálogo | Efeito no percurso |
|---|---|
| `teaches` de uma etapa passa a conceder **mais** | Evidências já emitidas permanecem como estão. Ninguém ganha competência retroativamente — a evidência é um fato datado, não uma consequência recalculável. |
| `teaches` passa a conceder **menos** (ou nível menor) | Igual: evidências emitidas permanecem. A competência continua dominada, com a evidência antiga. |
| `requires` de uma etapa fica **mais exigente** | Etapa `nao_iniciada` pode voltar a travar — comportamento correto. Etapa `em_andamento` ou `concluida` **não** re-trava. |
| `requires` fica **menos** exigente | Etapas destravam normalmente na próxima sugestão. |
| Etapa obrigatória **adicionada** à trilha | Trilha antes concluída volta a `em_andamento`, e a etapa nova entra como `proxima_etapa`. O estudante é notificado do motivo. |
| Etapa obrigatória **removida** da trilha | Conclusão da trilha é recalculada; progresso da etapa removida é preservado e deixa de contar para a trilha. |
| Etapa **depreciada** | Sai de `proxima_etapa` e `exploracao`; continua válida para `retomada` (se em andamento) e `revisao`. |
| Competência **depreciada** | `requires` que a citam são ignorados na satisfação; `objetivo_declarado` que a citam exigem migração explícita (validação falha, §5.8). |
| Recurso indisponível | Etapa pode ser filtrada por falta de recurso ([motor §2.2](motor-de-sugestao.md)); se for a única via, a validação já teria falhado (§5.5). |
| `esforco_estimado_min` alterado | Afeta só sugestões futuras (fator `encaixe_de_esforco`). |

---

## 5. Validações da compilação

Erro bloqueia o snapshot. Aviso é reportado e permite compilar.

1. **Ids** únicos, no formato de §3, e nenhum reaproveitado em relação ao snapshot anterior — *erro*.
2. **Toda referência resolve** (`requires`, `teaches`, `etapa` e `parte_de` de recurso, `etapas_referenciadas`, `relacionadas`) — *erro*.
3. **Toda etapa ativa é alcançável** a partir de perfil vazio — *erro*. Verificado por fecho progressivo, **não** por ordenação topológica: uma competência ensinada em mais de um nível gera arestas nos dois sentidos entre etapas corretamente ordenadas, e um ciclo nesse grafo não significa catálogo inordenável. Dependência circular real aparece como etapa que nunca destrava. Exigido por [ADR-0002](adr/0002-trilha-como-grafo-de-etapas.md).
4. **Sem beco sem saída**: toda competência exigida por alguma etapa ativa é desenvolvida por ao menos uma etapa ativa — *erro*.
5. **Toda etapa ativa tem ≥ 1 recurso** ativo e disponível — *erro*. Parte de recurso (`parte_de`) não conta: capítulo não é via de estudo.
6. **Objetivo alcançável**: para cada trilha ativa, existe ordem de estudo partindo de perfil vazio que satisfaz `objetivo_declarado` — *erro*. É esta validação que torna `sem_caminho_no_catalogo` ([motor §4](motor-de-sugestao.md)) um defeito de catálogo detectável em CI, e não uma surpresa para o estudante.
7. **Nível nunca rebaixa**: nenhum `nivel_resultante` é inferior a um `nivel_minimo` que a própria etapa exige da mesma competência — *erro*. Invariante de [CONTEXT.md §4](CONTEXT.md).
8. **Depreciação coerente**: nenhuma etapa ativa depende de competência desenvolvida apenas por etapa depreciada; nenhum `objetivo_declarado` ativo cita competência depreciada — *erro*.
9. **`rev` não decresce** em relação ao snapshot anterior — *erro*.
10. **Recurso verificado** há mais de 180 dias — *aviso*.
11. **Etapa órfã**: ativa, fora de qualquer trilha ativa e não referenciada — *aviso* (alcançável só por `exploracao`).
12. **Obra com custo único**: fatias ativas (ou em rascunho) que declaram a mesma `obra` declaram o mesmo `custo` — *erro*. Fatias de uma obra são um exemplar por definição; dois preços significam ou erro de digitação ou duas obras, e os dois casos se corrigem ([ADR-0009](adr/0009-obra-como-campo-de-agrupamento-no-recurso.md)). Fatia depreciada fica de fora: preço de recurso retirado não é fato do exemplar de hoje.
13. **Parte coerente**: recurso com `parte_de` aponta para recurso da mesma etapa que não é, ele próprio, parte — *erro* ([ADR-0021](adr/0021-capitulo-como-parte-de-recurso.md)).
14. **Vizinhança coerente**: `relacionadas` não aponta para a própria trilha, não está declarada nos dois sentidos, e não existe entre as duas aresta de competência — nenhuma ensina o que a outra exige — *erro* ([ADR-0022](adr/0022-vizinhanca-entre-trilhas.md)). O terceiro caso é o que mantém o campo honesto: vizinhança é o que sobra quando não há pré-requisito, e declarar uma por cima de uma dependência real a esconderia atrás de prosa. A conta usa só as etapas **próprias** de cada trilha — emprestada não é de nenhuma das duas, e contá-la faria toda trilha que referencia `etapa:so/linha-de-comando` parecer professora das outras quatro.

### Snapshot

```json
{
  "catalogo_versao": 7,
  "gerado_em": "2026-10-08T00:00:00Z",
  "hash": "sha256:…",
  "competencias": [], "etapas": [], "trilhas": [], "recursos": []
}
```

`catalogo_versao` é um inteiro monotônico do catálogo **inteiro**, usado para uma
coisa só: toda `Sugestao` persiste a versão que a produziu, de modo que uma sugestão
antiga seja reproduzível. Não é usada em progresso — lá vale `(etapa_id, rev)` (§4).

---

## 6. Ciclo de vida

`status`: `rascunho` → `ativo` → `depreciado`.

- `rascunho` entra no snapshot mas é invisível ao motor (não gera candidatos). Permite
  autorar e validar antes de expor.
- **Nada é removido do catálogo.** Remover um id quebraria progresso, evidência e
  sugestões históricas. Substituição se declara:

```yaml
- id: etapa:dados/sql-join
  status: depreciado
  substituido_por: etapa:dados/sql-join-v2
  depreciado_em: 2026-10-08
```

`substituido_por` é o que permite migrar objetivo e trilha sem perder histórico, e é
exigido pela validação §5.8 quando outra entidade ativa ainda aponta para a depreciada.

---

## 7. Implementação

O validador e o compilador estão em `src/trilhas/catalogo/`:
`carregar` (YAML → modelo, só erros de forma) → `validar` (as 14 validações, função
pura) → `compilar` (snapshot com hash e versão). A CLI `trilhas` é a interface de CI,
e o código de saída é o contrato: `0` válido, `1` com erro.

```bash
trilhas validar                        # não grava nada
trilhas compilar                       # grava catalogo.lock.json se o conteúdo mudou
trilhas compilar --conferir            # falha se o snapshot estiver desatualizado
```

## 8. Pendente

- **Catálogo-fixture canônico**: escrito em `tests/fixtures/catalogo_exemplo/` —
  2 trilhas, 6 competências, caminhos paralelos e uma etapa avulsa compartilhada.
  Serve de base para os 7 cenários de [motor §5](motor-de-sugestao.md).
- **Internacionalização** de `titulo`/`descricao`: fora de escopo. Recurso já tem
  `idioma`; texto de entidade é pt-BR.
- **Recurso composto** — **implementado**, como
  [ADR-0009](adr/0009-obra-como-campo-de-agrupamento-no-recurso.md) o decidiu. Um livro
  que atende várias etapas continua virando várias entradas de `recurso`, porque um
  recurso pertence a exatamente uma etapa (§2); o que o fecha é o campo opcional `obra`
  (§2), que agrupa as fatias de um exemplar, mais a validação §5.12 de que fatias da
  mesma obra declaram o mesmo `custo`. `custo` ficou onde estava, por recurso, e
  qualquer agregação monetária conta cada obra uma vez. **Correção de 2026-10-17:**
  esta pendência trazia aqui a contagem de obras, fatias e recursos sem `obra`, e
  todos os números já estavam errados — contagem de catálogo envelhece a cada trilha
  nova e se lê do lock, não daqui (regra do CLAUDE.md). Para a de hoje:
  `python3 -c 'import json,collections; d=json.load(open("catalogo.lock.json")); o=collections.Counter(x["obra"] for x in d["recursos"] if x.get("obra")); print(len(o),"obras em",sum(o.values()),"fatias;",len(d["recursos"])-sum(o.values()),"recursos sem obra")'`.
  Correção de
  rumo: a versão anterior desta pendência dizia que a repetição superestima o custo de
  um caminho para o filtro de `custo_maximo`
  ([motor §2.2](motor-de-sugestao.md)). Não superestima — o filtro é por recurso, nunca
  por caminho, e nenhuma soma de `custo` existe no código, o que agora é teste
  (`test_filtro_de_custo_e_por_recurso_nao_por_caminho`). A distorção só aparece numa
  soma de caminho, que ainda não tem consumidor.
- **Autoria por não-programadores**: YAML em PR exige git. Aceito por ora; se virar
  obstáculo, a saída é uma interface que gera o YAML, não uma segunda fonte da verdade.
