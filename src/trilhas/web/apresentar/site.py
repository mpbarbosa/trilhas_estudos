"""O site publicado como dado: que páginas existem, onde cada uma mora, e que link quebra.

Tudo aqui é função pura (ADR-0023). Quem renderiza e grava é `web/gerar_site.py`, a
borda; daqui sai só a resposta às três perguntas que a borda precisa fazer e que um
teste precisa poder fazer sem disco:

- **quais páginas** — enumeradas do snapshot, não descobertas seguindo links. Uma
  página que nenhuma outra liga, como a de uma entidade depreciada sem link de volta,
  seria pulada por quem segue links, e ninguém perceberia;
- **em que arquivo** cada caminho do app vira, para um servidor estático achá-lo;
- **que link interno** de uma página gerada não aponta para arquivo gerado.
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import unquote

from ...catalogo import obras as dominio
from ..dados import Acervo

# A exportação da obra é a única página que não é HTML. No site, a URL termina em
# `.md` para que o servidor estático a entregue como Markdown pela extensão, sem
# precisar de cabeçalho que um arquivo em disco não tem.
SUFIXO_DA_EXPORTACAO = "/exportar.md"


def paginas(acervo: Acervo) -> tuple[str, ...]:
    """Todo caminho do site publicado, em ordem estável.

    Entra **toda** entidade, depreciada inclusive: nada se remove do catálogo e a URL
    de uma entidade depreciada continua valendo (ADR-0005). Recurso não tem página
    própria — mora como linha na página da etapa.
    """
    cat = acervo.catalogo
    fixas = ("/", "/acervo", "/catalogo", "/obras")
    entidades = (
        *(f"/trilha/{i}" for i in sorted(cat.trilhas)),
        *(f"/etapa/{i}" for i in sorted(cat.etapas)),
        *(f"/competencia/{i}" for i in sorted(cat.competencias)),
    )
    slugs = sorted(obra.slug for obra in dominio.obras(cat))
    obras = tuple(c for s in slugs for c in (f"/obra/{s}", f"/obra/{s}{SUFIXO_DA_EXPORTACAO}"))
    return (*fixas, *entidades, *obras)


def arquivo_de(caminho: str) -> str:
    """O arquivo, relativo à raiz do site, que um servidor estático entrega para `caminho`.

    Diretório com `index.html` é o que GitHub Pages (e `python -m http.server`) serve
    para uma URL sem extensão, de modo que `/etapa/x` continua sendo `/etapa/x` no site.
    Só a exportação, que já termina em `.md`, vira arquivo com o próprio nome.
    """
    if not caminho.startswith("/"):
        raise ValueError(f"caminho do app começa por '/': {caminho!r}")
    if caminho.endswith(".md"):
        return caminho.lstrip("/")
    miolo = caminho.strip("/")
    return f"{miolo}/index.html" if miolo else "index.html"


@dataclass(frozen=True, slots=True)
class LinkQuebrado:
    pagina: str
    link: str


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.valores: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for nome, valor in attrs:
            if nome in ("href", "src", "action") and valor is not None:
                self.valores.append(valor)


def links_internos(html: str) -> list[str]:
    """Todo `href`, `src` e `action` que começa por `/` — o que aponta para dentro do site.

    Protocolo-relativo (`//host/…`) é outro host e fica de fora, como âncora e link
    externo.
    """
    leitor = _Links()
    leitor.feed(html)
    return [v for v in leitor.valores if v.startswith("/") and not v.startswith("//")]


def links_quebrados(
    paginas_html: dict[str, str], arquivos: frozenset[str], *, raiz: str
) -> list[LinkQuebrado]:
    """Links internos que não chegam a um arquivo do site.

    `paginas_html` é arquivo → HTML; `arquivos` é tudo que o site terá em disco,
    estáticos inclusive. Um link fora da `raiz` também é quebrado: no site ele aponta
    para fora do caminho-base, onde o servidor não tem nada nosso.
    """
    quebrados: list[LinkQuebrado] = []
    for pagina, html in sorted(paginas_html.items()):
        for link in links_internos(html):
            if not link.startswith(raiz + "/"):
                quebrados.append(LinkQuebrado(pagina, link))
                continue
            caminho = unquote(link.removeprefix(raiz).split("#")[0].split("?")[0])
            estatico = caminho.startswith("/estatico/")
            alvo = caminho.lstrip("/") if estatico else arquivo_de(caminho)
            if alvo not in arquivos:
                quebrados.append(LinkQuebrado(pagina, link))
    return quebrados
