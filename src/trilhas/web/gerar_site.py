"""Gera em disco o site publicado (ADR-0023). Borda de I/O.

Renderiza cada página com o próprio app em modo público e grava o resultado num
diretório que qualquer servidor estático serve. As decisões moram em
`apresentar/site.py`, que é puro: quais páginas, em que arquivo cada uma vira, que
link quebra. Aqui fica só o efeito.

Três garantias, nesta ordem:

1. **Nada é gravado se algo falhou.** O site inteiro é montado em memória, conferido,
   e só então escrito. Página que não respondeu 200 ou link interno sem arquivo
   recusam a geração, e o site anterior fica como estava.
2. **Só se apaga o que este módulo gerou.** O diretório de saída é substituído apenas
   se tiver o manifesto `site.json`; diretório alheio com conteúdo é recusado.
3. **A mesma entrada dá os mesmos bytes.** Lock e `hoje` fixos produzem o mesmo site,
   e o manifesto não carrega relógio nenhum além de `hoje`.

O app é chamado direto pela interface ASGI, sem servidor e sem cliente HTTP: o
`TestClient` do Starlette pede `httpx2`, que é dependência de teste, e a geração roda
com o extra `web` e nada mais.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from starlette.types import ASGIApp, Message

from .app import AQUI, criar_app
from .apresentar import site

MANIFESTO = "site.json"
# Caminho que nenhuma rota atende, para renderizar a página de 404 que o servidor
# estático entrega quando não acha o arquivo.
CAMINHO_INEXISTENTE = "/404"


class GeracaoRecusada(Exception):
    """A geração parou antes de gravar qualquer coisa. A mensagem diz por quê."""


@dataclass(frozen=True, slots=True)
class Relatorio:
    saida: Path
    paginas: int
    arquivos: int
    catalogo_versao: int


@dataclass(frozen=True, slots=True)
class _Resposta:
    status: int
    corpo: bytes


async def _obter(app: ASGIApp, caminho: str) -> _Resposta:
    """Um GET pela interface ASGI. Exceção do handler conta como 500, não derruba tudo."""
    escopo: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": caminho,
        "raw_path": caminho.encode("utf-8"),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"site")],
        "client": ("127.0.0.1", 0),
        "server": ("site", 80),
    }
    pedido_lido = False
    status = 0
    partes: list[bytes] = []

    async def receber() -> Message:
        nonlocal pedido_lido
        if not pedido_lido:
            pedido_lido = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def enviar(mensagem: Message) -> None:
        nonlocal status
        if mensagem["type"] == "http.response.start":
            status = int(mensagem["status"])
        elif mensagem["type"] == "http.response.body":
            partes.append(bytes(mensagem.get("body", b"")))

    try:
        await app(escopo, receber, enviar)
    except Exception:
        # O ServerErrorMiddleware do Starlette responde 500 e relança: a resposta já
        # foi contada; relançar aqui só esconderia as outras páginas que falharam.
        status = status or 500
    return _Resposta(status, b"".join(partes))


def _conferir_saida(saida: Path) -> None:
    if saida.exists() and not saida.is_dir():
        raise GeracaoRecusada(f"{saida} existe e não é diretório")
    if saida.is_dir() and any(saida.iterdir()) and not (saida / MANIFESTO).is_file():
        raise GeracaoRecusada(
            f"{saida} tem conteúdo e não é um site gerado (sem {MANIFESTO}) — não apago"
        )


async def _renderizar(
    app: ASGIApp, caminhos: tuple[str, ...]
) -> tuple[dict[str, bytes], list[str]]:
    conteudo: dict[str, bytes] = {}
    falhas: list[str] = []
    for caminho in caminhos:
        resposta = await _obter(app, caminho)
        if resposta.status != 200:
            falhas.append(f"{caminho} → {resposta.status}")
            continue
        conteudo[site.arquivo_de(caminho)] = resposta.corpo
    nao_achada = await _obter(app, CAMINHO_INEXISTENTE)
    if nao_achada.status != 404:
        falhas.append(f"{CAMINHO_INEXISTENTE} → {nao_achada.status}, esperado 404")
    conteudo["404.html"] = nao_achada.corpo
    return conteudo, falhas


def gerar_site(lock: Path, saida: Path, *, hoje: date, raiz: str = "") -> Relatorio:
    """Gera o site de `lock` em `saida`, sob o caminho-base `raiz`.

    `hoje` é obrigatório de propósito: é a data impressa no rodapé e a que decide o
    aviso de recurso vencido, e uma data implícita tornaria duas gerações do mesmo
    lock diferentes sem que nada no lock tivesse mudado.
    """
    _conferir_saida(saida)
    app = criar_app(lock=lock, hoje=lambda: hoje, publico=True, raiz=raiz)
    acervo = app.state.ctx.fonte.acervo()
    if acervo.problemas:
        detalhes = "; ".join(str(p) for p in acervo.problemas)
        raise GeracaoRecusada(f"snapshot com problema, nada a publicar: {detalhes}")

    caminhos = site.paginas(acervo)
    conteudo, falhas = asyncio.run(_renderizar(app, caminhos))
    if falhas:
        raise GeracaoRecusada("páginas que não responderam: " + ", ".join(falhas))

    for estatico in sorted((AQUI / "estatico").iterdir()):
        if estatico.is_file():
            conteudo[f"estatico/{estatico.name}"] = estatico.read_bytes()

    paginas_html = {
        arquivo: corpo.decode("utf-8")
        for arquivo, corpo in conteudo.items()
        if arquivo.endswith(".html")
    }
    quebrados = site.links_quebrados(paginas_html, frozenset(conteudo), raiz=raiz)
    if quebrados:
        amostra = ", ".join(f"{q.pagina} → {q.link}" for q in quebrados[:10])
        raise GeracaoRecusada(f"{len(quebrados)} link(s) interno(s) sem arquivo: {amostra}")

    cabecalho = acervo.cabecalho
    manifesto = {
        "catalogo_versao": cabecalho.catalogo_versao,
        "hash": cabecalho.hash,
        "gerado_em": hoje.isoformat(),
        "raiz": raiz,
        "paginas": len(caminhos),
    }
    conteudo[MANIFESTO] = (
        json.dumps(manifesto, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")

    if saida.exists():
        shutil.rmtree(saida)
    for arquivo, corpo in sorted(conteudo.items()):
        destino = saida / arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(corpo)

    return Relatorio(
        saida=saida,
        paginas=len(caminhos),
        arquivos=len(conteudo),
        catalogo_versao=cabecalho.catalogo_versao,
    )
