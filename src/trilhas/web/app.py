"""Montagem do aplicativo (ADR-0007).

Toda a configuração mora aqui: caminho do snapshot, templates, estáticos e rotas. As
rotas estão em `rotas.py` e recebem o `Contexto` por `request.app.state`, de modo que
nada precise de variável global — é o que torna o app testável com um catálogo-fixture.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from starlette.types import Scope

from . import rotas
from .dados import NOME_DO_LOCK, Fonte
from .encerrar import encerrar_processo

AQUI = Path(__file__).parent


class EstaticosRevalidados(StaticFiles):
    """Estáticos que o navegador é obrigado a conferir antes de reusar.

    Sem `Cache-Control` o navegador cacheia por heurística, e quem mexe no CSS
    recarrega a página, vê a folha antiga e conclui que a mudança não funcionou —
    perde-se mais tempo nisso do que o cache economiza em servidor local. `no-cache`
    não proíbe guardar: obriga a perguntar, e a pergunta volta 304 enquanto o arquivo
    não muda.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        resposta = await super().get_response(path, scope)
        resposta.headers.setdefault("cache-control", "no-cache")
        return resposta


@dataclass(slots=True)
class Contexto:
    """O que as rotas precisam, injetado em vez de importado."""

    fonte: Fonte
    templates: Jinja2Templates
    hoje: Callable[[], date] = field(default=date.today)
    desligar: Callable[[], None] = field(default=encerrar_processo)
    publico: bool = False


def validar_raiz(raiz: str) -> str:
    """O caminho-base do site publicado: vazio, ou `/algo` sem barra no fim (ADR-0023).

    A forma é exigida em vez de normalizada. `raiz` entra colada na frente de caminhos
    que já começam por `/`, então `/x/` produziria `//etapa/…`, que o navegador lê como
    outro **host**, e `x` sem barra produziria `x/etapa/…`, relativo à página. Nenhum
    dos dois quebra a renderização; os dois quebram o link em silêncio.
    """
    if raiz and (not raiz.startswith("/") or raiz.endswith("/") or "//" in raiz):
        raise ValueError(f"caminho-base inválido: {raiz!r} — use '' ou '/algo', sem '/' final")
    return raiz


def _com_raiz(raiz: str) -> Callable[[str], str]:
    """Filtro `|url`: prefixa caminho interno, e deixa intacto o resto.

    Os `href` que `apresentar/` monta são caminhos do app (`/etapa/…`), e a camada pura
    não sabe onde o site vai morar — quem sabe é a borda. Link externo de recurso,
    âncora (`#…`) e protocolo-relativo (`//…`) passam como vieram.
    """

    def url(caminho: str) -> str:
        if caminho.startswith("/") and not caminho.startswith("//"):
            return raiz + caminho
        return caminho

    return url


def criar_app(
    *,
    lock: Path | None = None,
    hoje: Callable[[], date] | None = None,
    desligar: Callable[[], None] | None = None,
    publico: bool = False,
    raiz: str = "",
) -> Starlette:
    """Monta o app local (padrão) ou o **modo público** de ADR-0023.

    `publico=True` é o app que renderiza o site publicado: só as rotas de leitura do
    catálogo, nenhuma rota que aceite `POST`, e nenhuma leitura de `percurso/`. Não é
    um segundo app: são as mesmas rotas e os mesmos templates, com menos rotas
    registradas. `raiz` é o caminho-base dos links, independente do modo.
    """
    caminho = lock or Path.cwd() / NOME_DO_LOCK
    templates = Jinja2Templates(directory=str(AQUI / "modelos"))
    templates.env.trim_blocks = True
    templates.env.lstrip_blocks = True
    templates.env.globals["raiz"] = validar_raiz(raiz)
    templates.env.globals["publico"] = publico
    templates.env.filters["url"] = _com_raiz(raiz)

    app = Starlette(
        routes=[
            *(rotas.ROTAS_PUBLICAS if publico else rotas.ROTAS),
            Mount(
                "/estatico",
                EstaticosRevalidados(directory=str(AQUI / "estatico")),
                name="estatico",
            ),
        ],
        exception_handlers={404: rotas.nao_encontrado, 500: rotas.falhou},
    )
    app.state.ctx = Contexto(
        fonte=Fonte(caminho),
        templates=templates,
        hoje=hoje or date.today,
        desligar=desligar or encerrar_processo,
        publico=publico,
    )
    return app
