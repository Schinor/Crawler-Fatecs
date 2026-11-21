"""Contas de acesso, pela tela do admin do polo (W5). A senha inicial é temporária: a API a gera,
mostra uma vez e a pessoa precisa trocá-la no primeiro acesso."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from pydantic import BaseModel, Field

from fatecorg_api.auth import gerar_hash, senha_temporaria
from fatecorg_api.deps import AdminDep, SessaoDep, exigir_admin
from fatecorg_core.domain import Perfil, Usuario
from fatecorg_core.repositories import (
    EmailJaCadastrado,
    UltimoAdmin,
    UnidadeObrigatoria,
    UsuarioRepo,
)

router = APIRouter(prefix="/usuarios", tags=["usuários"], dependencies=[Depends(exigir_admin)])
SLUG = r"^[a-z0-9][a-z0-9-]{0,99}$"
Id = Annotated[int, Path(ge=1)]


class NovaConta(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    nome: str = Field(min_length=2, max_length=200)
    perfil: Perfil
    unidade: str | None = Field(default=None, pattern=SLUG)


class MudancaConta(BaseModel):
    """Só os campos enviados mudam. `unidade: null` tira a unidade (não vale para coordenador)."""

    nome: str | None = Field(default=None, min_length=2, max_length=200)
    perfil: Perfil | None = None
    unidade: str | None = Field(default=None, pattern=SLUG)
    ativo: bool | None = None


class ContaComSenha(BaseModel):
    usuario: Usuario
    senha_temporaria: str


def _sem_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("", responses={401: {}, 403: {}})
def listar_contas(s: SessaoDep) -> list[Usuario]:
    return UsuarioRepo(s).listar()


@router.post(
    "", status_code=status.HTTP_201_CREATED, responses={401: {}, 403: {}, 404: {}, 409: {}, 422: {}}
)
def criar_conta(s: SessaoDep, dados: NovaConta, response: Response) -> ContaComSenha:
    """Cria a conta com uma senha temporária, devolvida só nesta resposta."""
    senha = senha_temporaria()
    try:
        usuario = UsuarioRepo(s).criar(
            dados.email, dados.nome.strip(), gerar_hash(senha), dados.perfil, dados.unidade,
            trocar_senha=True,
        )  # fmt: skip
    except EmailJaCadastrado:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "já existe uma conta com esse e-mail"
        ) from None
    except UnidadeObrigatoria:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "coordenador precisa de uma unidade"
        ) from None
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unidade não cadastrada") from None
    _sem_cache(response)
    return ContaComSenha(usuario=usuario, senha_temporaria=senha)


@router.patch("/{usuario_id}", responses={401: {}, 403: {}, 404: {}, 409: {}, 422: {}})
def mudar_conta(s: SessaoDep, usuario_id: Id, dados: MudancaConta, admin: AdminDep) -> Usuario:
    """Nome, perfil, unidade e ativo. Ninguém tira o próprio acesso de admin, e o sistema nunca
    fica sem um admin do polo ativo."""
    if usuario_id == admin.id and (
        dados.ativo is False or (dados.perfil is not None and dados.perfil is not Perfil.ADMIN_POLO)
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "você não pode tirar o seu próprio acesso de administrador"
        )
    try:
        usuario = UsuarioRepo(s).atualizar(
            usuario_id,
            nome=dados.nome.strip() if dados.nome else None,
            perfil=dados.perfil,
            unidade_slug=dados.unidade,
            mudar_unidade="unidade" in dados.model_fields_set,
            ativo=dados.ativo,
        )
    except UnidadeObrigatoria:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "coordenador precisa de uma unidade"
        ) from None
    except UltimoAdmin:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "o sistema precisa de pelo menos um administrador ativo"
        ) from None
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unidade não cadastrada") from None
    if usuario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "conta não encontrada")
    return usuario


@router.post("/{usuario_id}/senha", responses={401: {}, 403: {}, 404: {}})
def redefinir_senha(s: SessaoDep, usuario_id: Id, response: Response) -> ContaComSenha:
    """Nova senha temporária: desbloqueia a conta e encerra as sessões abertas dela."""
    senha = senha_temporaria()
    usuario = UsuarioRepo(s).definir_senha_temporaria(usuario_id, gerar_hash(senha))
    if usuario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "conta não encontrada")
    _sem_cache(response)
    return ContaComSenha(usuario=usuario, senha_temporaria=senha)
