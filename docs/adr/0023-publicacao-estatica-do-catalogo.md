# ADR-0023 — Publicação estática do catálogo na web, sem percurso

- **Data**: 2026-12-19
- **Status**: aceito

## Contexto

Pediu-se publicar na web o conteúdo das trilhas de estudo. A
[ADR-0007](0007-entrega-web-em-python-html-no-servidor.md) deixou essa porta fechada
de propósito, nas próprias consequências: *"A interface roda em `localhost`, para um
estudante, sem autenticação. Expor em rede exigirá decisão nova."* Esta é a decisão
nova.

O repositório já é público, com licença MIT, e o GitHub Pages não está ativado. O app
de hoje não pode ir para a rede como está, por três motivos:

- todo cabeçalho carrega o formulário de `POST /desligar` ([interface.md §5.9](../interface.md));
- `/etapa/{id}` e `/competencia/{id}` gravam fato de percurso por `POST`
  ([interface.md §5.10 a §5.12](../interface.md));
- autenticação está fora de escopo ([CONTEXT §5](../CONTEXT.md)).

Requisitos da publicação, em ordem de peso:

1. **Nenhuma superfície de escrita na rede.** Sem login, toda rota que grava é uma
   rota que qualquer um grava. O log de percurso proíbe `UPDATE` e `DELETE`
   ([ADR-0008](0008-percurso-como-log-de-fatos-datados.md)), então um fato
   falso escrito por um estranho só se corrige com retratação
   ([ADR-0014](0014-retratacao-de-evidencia-por-seq.md)), nunca com apagamento.
2. **Uma renderização só.** O HTML publicado sai dos mesmos templates e do mesmo
   `web/apresentar/` que o app local usa. Uma segunda renderização do domínio
   divergiria em silêncio. É o mesmo argumento que a
   [ADR-0007](0007-entrega-web-em-python-html-no-servidor.md) usou para recusar
   um front-end em outra linguagem.
3. **Página publicada atribuída a uma versão.** Toda página diz de qual
   `catalogo_versao` saiu e em que data foi gerada. Sem isso, uma página publicada não
   tem como ser conferida contra o lock.
4. **Sem custo de operação.** Um estudante, nenhum orçamento, nenhum servidor para
   manter de pé.

O conteúdo cabe nesses requisitos porque é **determinístico**. Todas as telas de
catálogo são função do `catalogo.lock.json` e de uma data. O grafo já é SVG gerado
no servidor ([ADR-0007](0007-entrega-web-em-python-html-no-servidor.md)). As telas
também já sabem se mostrar sem percurso: `trilha.html` e `etapa.html` têm o ramo
*sem percurso*. Na versão 91 do catálogo são 45 trilhas, 330 etapas,
251 competências e 189 obras, menos de mil páginas.

## Decisão

**Publicar o catálogo como site estático, gerado pelo próprio app em modo público a
partir do snapshot, no GitHub Pages, por workflow a cada push em `main`.** O percurso
fica de fora.

- **Escopo publicado:**
  - `/acervo`, que passa a ser a página inicial do site;
  - `/catalogo`, sem o formulário de filtro (§Consequências);
  - `/trilha/{id}`, `/etapa/{id}` e `/competencia/{id}`;
  - `/obras`, `/obra/{slug}` e a exportação `/obra/{slug}/exportar` como arquivo `.md`;
  - uma página `404.html`.
- **Fora do escopo:**
  - `/` (*Agora*);
  - qualquer leitura de `percurso/` e o seletor `?estudante=`;
  - `/catalogo/diagnostico`;
  - todo formulário `POST`, `/desligar` incluído.
- **Modo público é parâmetro do app, não um segundo app.** Um campo do `Contexto`
  (ADR-0007: as rotas recebem o contexto injetado) desliga o diretório de percurso,
  os formulários de escrita e o botão de desligar. Sem o parâmetro, o app local
  continua exatamente como é.
- **A lista de páginas é função pura do snapshot.** Ela enumera as entidades do
  lock e não segue links. O efeito, que é renderizar pelo cliente de teste do
  Starlette e gravar os arquivos, mora num módulo de borda em `web/`, com comando na
  CLI `trilhas-web`.
- **URL publicada = URL local + prefixo.** O caminho de cada página é o mesmo do app
  local, precedido do caminho-base do site (`/trilhas_estudos` num site de projeto do
  Pages, vazio num domínio próprio). Os templates passam a montar todo caminho
  interno a partir desse prefixo. Hoje eles escrevem `href="/…"` absoluto, que quebra
  sob um prefixo. Se o artefato do Pages não preservar o `:` dos ids, só o caminho
  é codificado. O id não muda ([ADR-0005](0005-identidade-imutavel-e-depreciacao.md)).
- **A data é a da geração.** As telas recebem `hoje`, e é com ele que o aviso de
  `verificado_em` vencido (`CAT-100`) se calcula. No site, `hoje` é o dia em que o
  workflow rodou. O rodapé imprime esse dia ao lado da `catalogo_versao`.
- **O workflow publica o que o gate aprovou.** Primeiro roda
  `trilhas compilar --conferir`, depois gera o site, depois envia o artefato para o
  Pages. O site gerado não entra no git.

**Descartado hospedar o servidor Starlette** (Fly, Render, uma VM). Isso traria de volta,
de uma vez, tudo que o requisito 1 recusa: rotas de escrita expostas, `/desligar`
acessível a qualquer um e autenticação como pré-condição. A autenticação está fora
de escopo e mudaria a ADR-0007 inteira. Haveria ainda o custo de operação do requisito
4, e tudo isso para servir conteúdo que não muda entre um push e outro.

**Descartado um gerador de site à parte** (Hugo, MkDocs, Jekyll sobre o YAML). Seria a
segunda renderização que o requisito 2 recusa, e leria a autoria em vez do snapshot,
contra a [ADR-0004](0004-catalogo-em-yaml-compilado-para-snapshot.md). O fecho
progressivo, as arestas derivadas e as ondas
([ADR-0019](0019-descricao-de-onda-derivada-da-estrutura.md)) teriam de ser
reimplementados num motor de template que não as conhece.

**Descartado publicar o percurso junto.** Três razões, uma bastaria:
1. **O runner não tem o percurso.** O banco é local e fica fora do git
   ([ADR-0008](0008-percurso-como-log-de-fatos-datados.md)). O que há no repositório é
   a exportação em JSONL, e ela envelhece em silêncio. `exportar --conferir` não roda
   em CI pelo mesmo motivo. Publicar o percurso seria publicar a cópia que ninguém
   garante estar em dia.
2. **A sugestão não congela.** O painel *Agora* depende da data, pelo decaimento de
   evidência ([motor §3.6](../motor-de-sugestao.md)). Gerada no dia do push, a
   página continuaria afirmando a mesma sugestão semanas depois, com fatores que já
   não valem. É o defeito que a explicabilidade existe para impedir
   ([ADR-0003](0003-motor-de-sugestao-por-regras-explicavel.md)).
3. **Alcance não é visibilidade.** O percurso estar num repositório público não
   equivale a estar numa página indexada por busca. Expor o histórico de estudo de
   uma pessoa é decisão dela, a tomar à parte e em ADR própria, não efeito colateral
   de publicar o catálogo.

**Descartado commitar o site gerado** (branch `gh-pages` ou pasta `docs/`). O artefato
versionado do catálogo já existe, e é o lock. Cerca de mil arquivos derivados no git
transformariam cada mudança de catálogo num diff ilegível. O artefato do Actions entrega
o mesmo resultado sem nada no histórico.

**Descartado gerar o site seguindo links** a partir da página inicial, como fazem os
congeladores de app. Uma página que nenhuma outra liga simplesmente não seria
gerada, e ninguém perceberia. Uma entidade depreciada sem link de volta é exatamente
esse caso. Enumerar pelo snapshot faz da lista de páginas algo que se testa.

## Consequências

- O catálogo fica legível por qualquer pessoa, sem instalar nada. Toda URL publicada é
  estável porque o id é imutável e nada se remove do catálogo
  ([ADR-0005](0005-identidade-imutavel-e-depreciacao.md)). Uma entidade depreciada
  continua com página, apontando para a que a substituiu.
- **Os filtros de `/catalogo` não funcionam no site.** `?q=`, `?tipo=`, `?area=` e
  `?status=` dependem de servidor, e a página sai sem o formulário. A busca no cliente
  que a [interface.md §1](../interface.md) já previa é a saída, e entra como
  aprimoramento progressivo: sem JavaScript, a lista inteira continua lá.
- **O site fica até um workflow atrás de `main`**, e o aviso de recurso vencido só
  avança quando o site é gerado de novo. As duas coisas são aceitas e ficam à vista no
  rodapé, que diz a versão e o dia da geração.
- O mesmo app passa a ter dois modos, e o modo público precisa de guarda própria. Duas
  verificações a sustentam: nenhuma página gerada contém `method="post"` nem
  `/desligar`, e todo `href` interno aponta para um arquivo gerado. Cada uma vale
  o que vale o teste que fica vermelho quando a guarda é apagada.
- O deploy não roda em pull request. Um PR verde não prova que o deploy funciona, e a
  confirmação de que a publicação chegou ao ar é consultar o site depois do push, não o
  código de saída do workflow.
- Ativar o Pages, com origem "GitHub Actions", é configuração do repositório, feita
  uma vez pelo dono. Nenhum script deste repositório a faz.
- `/catalogo/diagnostico` fica só no app local. No site ele seria sempre verde, porque
  o workflow só publica depois de `compilar --conferir` passar. E ele é a única tela
  que lê a autoria em YAML (`web/dados.py`), justamente o que o site não deve ler.
- O app local continua rodando em `localhost`, para um estudante, com escrita de
  percurso. O que esta ADR expõe é uma renderização dele, não ele.
