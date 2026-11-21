"""Contrato dos adaptadores: dada uma unidade, quais páginas de curso visitar."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from fatecorg_core.domain import Plataforma, Unidade
from fatecorg_crawler.fetch import Fetcher

# Nomes que indicam página de curso de graduação tecnológica
PADRAO_CURSO = re.compile(
    r"\bcst\b|curso|gradua|tecnologia em|sistemas|gestao|analise|desenvolvimento|alimentos"
    r"|agronegocio|big ?data|mecanizacao|logistica|comercio|eventos|automacao|mecatronica",
)


@dataclass(frozen=True)
class PaginaCurso:
    curso_slug: str
    curso_nome: str
    url: str


class Adaptador(Protocol):
    plataforma: Plataforma

    def paginas_de_curso(self, unidade: Unidade, fetcher: Fetcher) -> list[PaginaCurso]: ...


def paginas_do_seed(unidade: Unidade) -> list[PaginaCurso]:
    return [PaginaCurso(c.slug, c.nome, str(c.url)) for c in unidade.cursos]


def slugificar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sem_acento.lower()).strip("-")


def parece_curso(texto: str) -> bool:
    return bool(PADRAO_CURSO.search(slugificar(texto).replace("-", " ")))


def _normal(url: str) -> str:
    partes = urlsplit(url)
    return f"{partes.netloc.lower()}{partes.path.rstrip('/')}"


def cursos_nao_cadastrados(html: str, base_url: str, unidade: Unidade) -> dict[str, str]:
    """Cursos que o menu do site lista ao lado dos cursos do seed, mas que o seed não tem.

    Olha só as listas (<ul>/<ol>) em que pelo menos metade dos links são cursos do seed: é o menu
    "Cursos". O mapa do site e o menu de laboratórios também citam cursos, mas são a minoria dos
    links deles, e um laboratório "de Alimentos" não vira alarme falso. Devolve {url: nome}.
    """
    do_seed = {_normal(str(c.url)) for c in unidade.cursos}
    achados: dict[str, str] = {}
    listas = []
    sopa = BeautifulSoup(html, "lxml")
    for a in sopa.find_all("a", href=True):
        if _normal(urljoin(base_url, str(a["href"]))) in do_seed:
            lista = a.find_parent(["ul", "ol"])
            if lista is not None and lista not in listas:
                listas.append(lista)
    for lista in listas:
        links = lista.find_all("a", href=True)
        doseed = sum(_normal(urljoin(base_url, str(a["href"]))) in do_seed for a in links)
        if doseed * 2 < len(links):
            continue
        for a in links:
            url = urljoin(base_url, str(a["href"])).split("#")[0]
            texto = a.get_text(" ", strip=True)
            if _normal(url) not in do_seed and texto and parece_curso(texto):
                achados.setdefault(url, texto)
    return achados
