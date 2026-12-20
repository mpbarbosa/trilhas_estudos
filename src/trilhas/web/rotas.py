"""Uma função por rota. Nenhuma regra de domínio aqui.

A rota resolve parâmetro, chama uma projeção de `apresentar/` e devolve template. Se
aparecer comparação de nível ou varredura de `requires` neste arquivo, está no lugar
errado (docs/interface.md §3.3).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qsl, quote

from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response
from starlette.routing import Route

from ..motor import Opcoes, sugerir
from ..motor.modelo import Percurso, Resultado
from .apresentar import acervo as apresentar_acervo
from .apresentar import detalhe, diagnostico
from .apresentar import obra as apresentar_obra
from .apresentar import sugestao as apresentar_sugestao
from .escrever import (
    Acao,
    AcaoDaCompetencia,
    autoavaliar_competencia,
    registrar_na_etapa,
    retratar_na_competencia,
)
from .percurso import (
    evidencias_do_percurso,
    nome_do_estudante,
    percorridos_do_percurso,
    percurso_completo,
    percursos_em,
)

if TYPE_CHECKING:
    from .app import Contexto


def _ctx(request: Request) -> Contexto:
    ctx: Contexto = request.app.state.ctx
    return ctx


def _arquivo_de_percurso(request: Request) -> Path | None:
    """O percurso a mostrar: o de `?estudante=`, ou o primeiro que houver.

    Mesma escolha em todas as telas — se a home mostra o percurso de alguém, a página
    da etapa tem de mostrar o progresso **dessa mesma pessoa**, ou as duas se
    contradizem sem dizer por quê.

    No modo público não há percurso nenhum, nem mesmo o que estiver no disco: o site
    publica o catálogo, e o histórico de estudo de alguém fica de fora (ADR-0023).
    Recusar aqui, e não em cada tela, é o que garante que nenhuma tela o leia.
    """
    if _ctx(request).publico:
        return None
    arquivos = percursos_em(_ctx(request).fonte.percursos)
    escolhido = request.query_params.get("estudante", "").strip()
    return arquivos.get(escolhido) or (next(iter(arquivos.values()), None))


def _responder(
    request: Request, modelo: str, contexto: dict[str, Any], *, status: int = 200
) -> Response:
    ctx = _ctx(request)
    acervo = ctx.fonte.acervo()
    base = {
        "cabecalho": acervo.cabecalho,
        "problemas_do_acervo": acervo.problemas,
        "caminho": request.url.path,
        "estudante_atual": (
            "" if ctx.publico else request.query_params.get("estudante", "").strip()
        ),
        "hoje": ctx.hoje(),
    }
    return ctx.templates.TemplateResponse(request, modelo, {**base, **contexto}, status_code=status)


async def agora(request: Request) -> Response:
    """Painel *Agora*: o que estudar neste instante, com os fatores à vista.

    `?tempo=` e `?quantidade=` entram na URL de propósito — uma sugestão tem de ser
    reproduzível, e estado só em sessão não se compartilha (ADR-0007).
    """
    ctx = _ctx(request)
    acervo = ctx.fonte.acervo()
    arquivos = percursos_em(ctx.fonte.percursos)
    caminho = _arquivo_de_percurso(request)

    percurso: Percurso | None = percurso_completo(caminho) if caminho else None
    tempo = _inteiro(request.query_params.get("tempo"))
    quantidade = _inteiro(request.query_params.get("quantidade")) or 3
    momento = datetime.combine(ctx.hoje(), datetime.min.time())

    if percurso is None:
        resultado = Resultado(sugestoes=())
    else:
        resultado = sugerir(
            acervo.catalogo,
            percurso,
            momento,
            Opcoes(quantidade=quantidade, tempo_disponivel_min=tempo),
            catalogo_versao=acervo.cabecalho.catalogo_versao,
        )

    visao = apresentar_sugestao.painel(
        resultado,
        acervo.catalogo,
        percurso,
        estudante_nome=nome_do_estudante(caminho) if caminho else "",
        estudantes=tuple(arquivos),
        tempo_disponivel_min=tempo,
        quantidade=quantidade,
        momento=momento,
        catalogo_versao=acervo.cabecalho.catalogo_versao,
        hoje=ctx.hoje(),
    )
    return _responder(request, "agora.html", {"v": visao, "titulo": "Agora"})


async def inicio(request: Request) -> Response:
    ctx = _ctx(request)
    visao = apresentar_acervo.inicio(ctx.fonte.acervo(), hoje=ctx.hoje())
    return _responder(request, "inicio.html", {"v": visao, "titulo": "Acervo"})


def _inteiro(bruto: str | None) -> int | None:
    try:
        valor = int(bruto or "")
    except ValueError:
        return None
    return valor if valor > 0 else None


async def lista(request: Request) -> Response:
    """O explorador. No modo público, sempre a lista inteira (ADR-0023).

    Uma página estática não tem servidor para ler `?q=`: o filtro que funcionasse no
    app e não no site publicado faria a mesma URL dizer duas coisas.
    """
    ctx = _ctx(request)
    params: Mapping[str, str] = {} if ctx.publico else request.query_params
    filtro = apresentar_acervo.Filtro(
        q=params.get("q", "").strip(),
        tipo=params.get("tipo", "").strip(),
        area=params.get("area", "").strip(),
        status=params.get("status", "").strip(),
    )
    visao = apresentar_acervo.listar(ctx.fonte.acervo(), filtro)
    return _responder(request, "lista.html", {"v": visao, "titulo": "Catálogo"})


async def trilha(request: Request) -> Response:
    ctx = _ctx(request)
    arquivo = _arquivo_de_percurso(request)
    visao = detalhe.trilha(
        ctx.fonte.acervo(),
        request.path_params["ident"],
        hoje=ctx.hoje(),
        percurso=percurso_completo(arquivo) if arquivo else None,
        percorridos=percorridos_do_percurso(arquivo) if arquivo else (),
    )
    if visao is None:
        return await nao_encontrado(request, None)
    return _responder(request, "trilha.html", {"v": visao, "titulo": visao.trilha.titulo})


async def etapa(request: Request) -> Response:
    if request.method == "POST":
        return await _registrar_na_etapa(request)
    ctx = _ctx(request)
    arquivo = _arquivo_de_percurso(request)
    visao = detalhe.etapa(
        ctx.fonte.acervo(),
        request.path_params["ident"],
        hoje=ctx.hoje(),
        percurso=percurso_completo(arquivo) if arquivo else None,
        percorridos=percorridos_do_percurso(arquivo) if arquivo else (),
    )
    if visao is None:
        return await nao_encontrado(request, None)
    return _responder(request, "etapa.html", {"v": visao, "titulo": visao.etapa.titulo})


async def _registrar_na_etapa(request: Request) -> Response:
    """Grava um fato de percurso e redireciona para a própria etapa (interface.md §5.10).

    A resposta é **303**, não a página: um POST que respondesse HTML deixaria o F5 e o
    botão Voltar reenviando o formulário, e cada reenvio gravaria outro fato num log
    que não tem como desfazê-lo (ADR-0008). Com o redirect, recarregar é um GET.

    Nenhuma decisão de domínio aqui: a rota resolve parâmetro, delega a `escrever` e
    devolve resposta (§3.3).
    """
    if not _da_propria_pagina(request):
        return _recusado(
            request,
            "Registrar progresso só pela própria interface.",
            request.headers.get("origin") or "requisição sem cabeçalho Origin",
            status=403,
        )

    arquivo = _arquivo_de_percurso(request)
    percurso = percurso_completo(arquivo) if arquivo else None
    if arquivo is None or percurso is None:
        return _recusado(
            request,
            "Nenhum percurso para receber o fato — um fato precisa de estudante.",
            f"crie {_ctx(request).fonte.percursos.name}/<estudante>.yaml",
            status=409,
        )

    campos = await _campos(request)
    try:
        acao = Acao(campos.get("acao", ""))
    except ValueError:
        return _recusado(request, "Ação desconhecida.", campos.get("acao", ""))

    erro = registrar_na_etapa(
        arquivo.parent,
        percurso.estudante_id,
        _ctx(request).fonte.acervo().catalogo,
        acao,
        request.path_params["ident"],
        recurso=_texto(campos.get("recurso")),
        motivo=_texto(campos.get("motivo")),
    )
    if erro is not None:
        return _recusado(request, "Nada foi gravado.", erro)
    return RedirectResponse(_de_volta(request), status_code=303)


async def _campos(request: Request) -> dict[str, str]:
    """Lê o corpo de um formulário HTML, sem `request.form()`.

    `request.form()` do Starlette exige `python-multipart` instalado **mesmo para
    corpo `urlencoded`**, e nenhum formulário daqui envia arquivo: a dependência
    pagaria por uma capacidade que a interface não tem. Corpo de outro tipo vira
    dicionário vazio, e a ação sai como desconhecida.
    """
    tipo = request.headers.get("content-type", "").split(";")[0].strip()
    if tipo != "application/x-www-form-urlencoded":
        return {}
    bruto = (await request.body()).decode("utf-8", errors="replace")
    return dict(parse_qsl(bruto, keep_blank_values=True))


def _texto(bruto: str | None) -> str | None:
    """Campo de formulário vazio é ausência, não string vazia."""
    return bruto.strip() or None if bruto else None


def _de_volta(request: Request) -> str:
    """A própria etapa, preservando `?estudante=`: o POST não troca de pessoa."""
    estudante = request.query_params.get("estudante", "").strip()
    sufixo = f"?estudante={quote(estudante)}" if estudante else ""
    return f"{request.url.path}{sufixo}"


def _recusado(request: Request, mensagem: str, detalhe: str = "", *, status: int = 400) -> Response:
    return _responder(
        request,
        "erro.html",
        {"titulo": "Recusado", "mensagem": mensagem, "detalhe": detalhe},
        status=status,
    )


async def competencia(request: Request) -> Response:
    if request.method == "POST":
        return await _escrever_na_competencia(request)
    ctx = _ctx(request)
    arquivo = _arquivo_de_percurso(request)
    visao = detalhe.competencia(
        ctx.fonte.acervo(),
        request.path_params["ident"],
        percurso=percurso_completo(arquivo) if arquivo else None,
        evidencias=evidencias_do_percurso(arquivo) if arquivo else (),
    )
    if visao is None:
        return await nao_encontrado(request, None)
    return _responder(request, "competencia.html", {"v": visao, "titulo": visao.competencia.titulo})


async def _escrever_na_competencia(request: Request) -> Response:
    """Grava um fato de competência e volta para a própria tela (§5.11 e §5.12).

    Duas escritas na mesma URL, separadas pelo campo `acao` como no POST da etapa
    (§5.10): `autoavaliar` declara que se sabe algo, `retratar` desfaz uma evidência
    emitida por engano. Uma entidade, uma URL — sub-rotas por tipo de fato dariam à
    competência três endereços para a mesma tela.

    Tudo que a §5.10 exige vale para as duas: `Origin` presente e igual, 303 em vez de
    HTML, `?estudante=` preservado, 409 sem percurso, e nenhuma decisão de domínio aqui.
    """
    if not _da_propria_pagina(request):
        return _recusado(
            request,
            "Registrar no percurso só pela própria interface.",
            request.headers.get("origin") or "requisição sem cabeçalho Origin",
            status=403,
        )

    arquivo = _arquivo_de_percurso(request)
    percurso = percurso_completo(arquivo) if arquivo else None
    if arquivo is None or percurso is None:
        return _recusado(
            request,
            "Nenhum percurso para receber o fato — um fato é de alguém.",
            f"crie {_ctx(request).fonte.percursos.name}/<estudante>.yaml",
            status=409,
        )

    campos = await _campos(request)
    try:
        acao = AcaoDaCompetencia(campos.get("acao", ""))
    except ValueError:
        return _recusado(request, "Ação desconhecida.", campos.get("acao", ""))

    if acao is AcaoDaCompetencia.AUTOAVALIAR:
        erro = autoavaliar_competencia(
            arquivo.parent,
            percurso.estudante_id,
            _ctx(request).fonte.acervo().catalogo,
            request.path_params["ident"],
            campos.get("nivel"),
        )
    else:
        erro = retratar_na_competencia(
            arquivo.parent,
            percurso.estudante_id,
            campos.get("seq"),
            motivo=_texto(campos.get("motivo")),
        )
    if erro is not None:
        return _recusado(request, "Nada foi gravado.", erro)
    return RedirectResponse(_de_volta(request), status_code=303)


async def diagnostico_do_catalogo(request: Request) -> Response:
    ctx = _ctx(request)
    acervo = ctx.fonte.acervo()
    visao = diagnostico.diagnostico(
        ctx.fonte.diagnosticar(),
        catalogo_versao=acervo.cabecalho.catalogo_versao,
        gerado_em=acervo.cabecalho.gerado_em,
        hash_completo=acervo.cabecalho.hash,
    )
    return _responder(request, "diagnostico.html", {"v": visao, "titulo": "Diagnóstico"})


def _da_propria_pagina(request: Request) -> bool:
    """Exige `Origin` **presente e igual** ao host. Para POST cujo efeito não se desfaz.

    `_mesma_origem` dispensa quem não manda `Origin` — cliente sem navegador —, e para
    `desligar` isso passa: derrubar um servidor local se conserta subindo outro. Gravar
    no log de percurso não se conserta, porque ADR-0008 proíbe `UPDATE` e `DELETE` por
    *trigger*. Aqui a ausência do cabeçalho é recusa, não dispensa: sem isso, qualquer
    processo da máquina faz `curl -X POST` e deixa um fato que ninguém apaga — medido,
    gravava `EtapaConcluida` e `EvidenciaRegistrada` e respondia 303.

    O preço é conhecido e aceito: navegador que não mande `Origin` em POST de mesma
    origem recebe 403 com a explicação, e `trilhas-percurso` continua sendo o caminho
    de quem não está num navegador.
    """
    origem = request.headers.get("origin")
    if not origem:
        return False
    hospedeiro = request.headers.get("host", "")
    return origem in (f"http://{hospedeiro}", f"https://{hospedeiro}")


def _mesma_origem(request: Request) -> bool:
    """Recusa POST de outra origem, e deixa passar quem não declara nenhuma.

    Qualquer página aberta no navegador pode fazer POST para `localhost`, e desligar o
    servidor é efeito colateral — não basta não ser GET. O navegador manda `Origin` em
    POST; cliente sem navegador (teste, curl) não manda, e aí não há o que comparar.
    Para o que **grava**, essa dispensa é larga demais: veja `_da_propria_pagina`.
    """
    return request.headers.get("origin") is None or _da_propria_pagina(request)


async def desligar(request: Request) -> Response:
    """Encerra o servidor a pedido da tela (docs/interface.md §5.9).

    O encerramento vai numa tarefa de fundo: a resposta chega inteira ao navegador e só
    então o processo recebe o sinal. Quem desliga é `ctx.desligar` — o teste injeta
    outro, e por isso esta rota pode ser exercitada sem matar o pytest.
    """
    if not _mesma_origem(request):
        return _recusado(
            request,
            "Desligar só pela própria interface.",
            request.headers.get("origin", ""),
            status=403,
        )
    resposta = _responder(request, "desligado.html", {"titulo": "Desligado"})
    resposta.background = BackgroundTask(_ctx(request).desligar)
    return resposta


async def obras(request: Request) -> Response:
    """Índice dos exemplares fatiados (docs/interface.md §5.13).

    Fica fora de `/catalogo` de propósito: lá se listam **entidades**, e obra não é uma
    — não tem id, `rev` nem `status` (catalogo.md §2). Misturá-la ao explorador faria
    o filtro por tipo prometer o que o modelo não tem.
    """
    ctx = _ctx(request)
    return _responder(
        request, "obras.html", {"v": apresentar_obra.indice(ctx.fonte.acervo()), "titulo": "Obras"}
    )


async def obra(request: Request) -> Response:
    """A tela do exemplar: as fatias, as etapas que elas atendem e o custo uma vez."""
    ctx = _ctx(request)
    visao = apresentar_obra.pagina(ctx.fonte.acervo(), request.path_params["slug"])
    if visao is None:
        return await nao_encontrado(request, None)
    return _responder(request, "obra.html", {"v": visao, "titulo": visao.nome})


async def obra_exportada(request: Request) -> Response:
    """O Markdown da obra, como arquivo para baixar (docs/interface.md §5.13).

    GET, e não POST: exportar não grava nada, e a URL do export tem de ser
    compartilhável e recarregável como qualquer outra leitura. `attachment` com nome de
    arquivo porque o destino é um arquivo em disco, não uma aba de texto.
    """
    ctx = _ctx(request)
    visao = apresentar_obra.pagina(ctx.fonte.acervo(), request.path_params["slug"])
    if visao is None:
        return await nao_encontrado(request, None)
    return Response(
        apresentar_obra.markdown(visao),
        media_type="text/markdown; charset=utf-8",
        headers={"content-disposition": f'attachment; filename="{visao.nome_do_arquivo}"'},
    )


async def nao_encontrado(request: Request, exc: Exception | None = None) -> Response:
    return _responder(
        request,
        "erro.html",
        {
            "titulo": "Não encontrado",
            "mensagem": "Nenhuma entidade de catálogo com este id.",
            "detalhe": request.url.path,
        },
        status=404,
    )


async def falhou(request: Request, exc: Exception) -> Response:
    return _responder(
        request,
        "erro.html",
        {
            "titulo": "Erro",
            "mensagem": "A interface falhou ao montar esta tela.",
            "detalhe": str(exc),
        },
        status=500,
    )


ROTAS = [
    Route("/", agora),
    Route("/acervo", inicio),
    Route("/catalogo", lista),
    Route("/catalogo/diagnostico", diagnostico_do_catalogo),
    Route("/trilha/{ident:path}", trilha),
    Route("/etapa/{ident:path}", etapa, methods=["GET", "POST"]),
    Route("/competencia/{ident:path}", competencia, methods=["GET", "POST"]),
    Route("/obras", obras),
    Route("/obra/{slug}/exportar", obra_exportada),
    Route("/obra/{slug}", obra),
    Route("/desligar", desligar, methods=["POST"]),
]

# O site publicado (ADR-0023): só leitura do catálogo. Nenhuma destas aceita `POST` —
# `Route` sem `methods` responde GET e HEAD —, e as que escrevem nem estão registradas,
# de modo que uma escrita no modo público é 405 ou 404 antes de chegar a um handler.
# Fora: `/` como *Agora* (pede percurso), o diagnóstico (lê a autoria em YAML) e
# `/desligar`. A raiz do site é o acervo.
ROTAS_PUBLICAS = [
    Route("/", inicio),
    Route("/acervo", inicio),
    Route("/catalogo", lista),
    Route("/trilha/{ident:path}", trilha),
    Route("/etapa/{ident:path}", etapa),
    Route("/competencia/{ident:path}", competencia),
    Route("/obras", obras),
    # `.md` no site: o servidor estático entrega Markdown pela extensão do arquivo,
    # já que um arquivo em disco não carrega o `Content-Type` desta rota.
    Route("/obra/{slug}/exportar.md", obra_exportada),
    Route("/obra/{slug}", obra),
]
