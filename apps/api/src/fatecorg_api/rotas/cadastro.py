"""Cadastro de unidades e cursos pela tela (admin do polo). Desde 22/11/2026 o banco é a fonte do
catálogo: o crawler lê daqui o que visitar, e o seed YAML só faz a carga inicial."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from pydantic import AnyHttpUrl, BaseModel, Field, UrlConstraints

from fatecorg_api.deps import SessaoDep, exigir_admin
from fatecorg_api.schemas import Id
from fatecorg_core.domain import CursoSeed, Plataforma, SugestaoCurso, Unidade
from fatecorg_core.repositories import (
    CatalogoRepo,
    CursoJaExiste,
    PaginaForaDoSite,
    SugestaoRepo,
    UnidadeDesconhecida,
    UnidadeJaExiste,
)

router = APIRouter(prefix="/cadastro", tags=["cadastro"], dependencies=[Depends(exigir_admin)])
SLUG = r"^[a-z0-9][a-z0-9-]{0,63}$"
Slug = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")]
# Só http e https, até 500 caracteres (o tamanho da coluna)
Endereco = Annotated[AnyHttpUrl, UrlConstraints(max_length=500, allowed_schemes=["http", "https"])]


class NovaUnidade(BaseModel):
    slug: str = Field(pattern=SLUG, description="Identificador curto, ex.: garca")
    nome: str = Field(min_length=2, max_length=200)
    cidade: str = Field(min_length=2, max_length=100)
    site_url: Endereco
    plataforma: Plataforma = Plataforma.GENERICO


class MudancaUnidade(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=200)
    cidade: str | None = Field(default=None, min_length=2, max_length=100)
    site_url: Endereco | None = None
    plataforma: Plataforma | None = None
    ativa: bool | None = None


class NovoCurso(BaseModel):
    nome: str = Field(min_length=2, max_length=200)
    url: Endereco = Field(description="Página do curso no site da unidade")


class MudancaCurso(BaseModel):
    nome: str | None = Field(default=None, min_length=2, max_length=200)
    url: Endereco | None = None
    ativo: bool | None = None


def _erro(e: Exception) -> HTTPException:
    if isinstance(e, PaginaForaDoSite):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e))
    if isinstance(e, CursoJaExiste):
        return HTTPException(status.HTTP_409_CONFLICT, f"essa página já é do curso {e}")
    if isinstance(e, UnidadeJaExiste):
        return HTTPException(
            status.HTTP_409_CONFLICT, "já existe uma unidade com esse identificador"
        )
    return HTTPException(status.HTTP_404_NOT_FOUND, "unidade ou curso não cadastrado")


@router.get("", responses={401: {}, 403: {}})
def listar_cadastro(s: SessaoDep) -> list[Unidade]:
    """Todas as unidades e cursos, inclusive os inativos (fora da coleta)."""
    return CatalogoRepo(s).listar(somente_ativos=False)


@router.post(
    "/unidades", status_code=status.HTTP_201_CREATED, responses={401: {}, 403: {}, 409: {}}
)
def criar_unidade(s: SessaoDep, dados: NovaUnidade) -> Unidade:
    """Unidade nova, sem cursos: na primeira coleta o crawler procura os cursos no site e os
    sugere (ou cadastre-os aqui)."""
    unidade = Unidade(
        slug=dados.slug, nome=dados.nome.strip(), cidade=dados.cidade.strip(),
        site_url=str(dados.site_url), plataforma=dados.plataforma,  # type: ignore[arg-type]
    )  # fmt: skip
    try:
        return CatalogoRepo(s).criar_unidade(unidade)
    except UnidadeJaExiste as e:
        raise _erro(e) from None


@router.patch("/unidades/{unidade}", responses={401: {}, 403: {}, 404: {}})
def mudar_unidade(s: SessaoDep, unidade: Slug, dados: MudancaUnidade) -> Unidade:
    r = CatalogoRepo(s).atualizar_unidade(
        unidade,
        nome=dados.nome.strip() if dados.nome else None,
        cidade=dados.cidade.strip() if dados.cidade else None,
        site_url=str(dados.site_url) if dados.site_url else None,
        plataforma=dados.plataforma,
        ativa=dados.ativa,
    )
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unidade não cadastrada")
    return r


@router.post(
    "/unidades/{unidade}/cursos",
    status_code=status.HTTP_201_CREATED,
    responses={401: {}, 403: {}, 404: {}, 409: {}, 422: {}},
)
def criar_curso(s: SessaoDep, unidade: Slug, dados: NovoCurso) -> CursoSeed:
    """A página precisa estar no domínio do site da unidade: o cadastro não aponta o crawler para
    outros sites. Se o curso estava nas sugestões, sai de lá."""
    try:
        return CatalogoRepo(s).criar_curso(unidade, dados.nome.strip(), str(dados.url))
    except (UnidadeDesconhecida, PaginaForaDoSite, CursoJaExiste) as e:
        raise _erro(e) from None


@router.patch(
    "/unidades/{unidade}/cursos/{curso}", responses={401: {}, 403: {}, 404: {}, 409: {}, 422: {}}
)
def mudar_curso(s: SessaoDep, unidade: Slug, curso: Slug, dados: MudancaCurso) -> CursoSeed:
    """Nome, página e ativo. Inativo: o crawler deixa de visitar; o histórico continua."""
    try:
        r = CatalogoRepo(s).atualizar_curso(
            unidade, curso,
            nome=dados.nome.strip() if dados.nome else None,
            url=str(dados.url) if dados.url else None,
            ativo=dados.ativo,
        )  # fmt: skip
    except (PaginaForaDoSite, CursoJaExiste) as e:
        raise _erro(e) from None
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "curso não cadastrado")
    return r


@router.get("/sugestoes", responses={401: {}, 403: {}})
def listar_sugestoes(s: SessaoDep) -> list[SugestaoCurso]:
    """Cursos que o menu do site lista e que não estão cadastrados (achados na coleta)."""
    return SugestaoRepo(s).listar()


@router.post(
    "/sugestoes/{sugestao_id}/ignorar",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {}, 403: {}, 404: {}},
)
def ignorar_sugestao(s: SessaoDep, sugestao_id: Id) -> None:
    if not SugestaoRepo(s).ignorar(sugestao_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "sugestão não encontrada")
