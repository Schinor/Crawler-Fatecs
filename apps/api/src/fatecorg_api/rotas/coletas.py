from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from fatecorg_api.deps import SessaoDep, exigir_admin, usuario_atual
from fatecorg_core.domain import Coleta, Execucao, StatusColeta, Usuario
from fatecorg_core.repositories import ColetaJaPedida, ColetaRepo, ExecucaoRepo

router = APIRouter(tags=["coletas"], dependencies=[Depends(exigir_admin)])
SLUG = r"^[a-z0-9][a-z0-9-]{0,99}$"
SlugQuery = Annotated[str | None, Query(pattern=SLUG)]


class PedidoDeColeta(BaseModel):
    """Sem `unidade`, coleta todas as unidades ativas."""

    unidade: str | None = Field(default=None, pattern=SLUG)


@router.get("/coletas", responses={401: {}, 403: {}})
def listar_coletas(
    s: SessaoDep, unidade: SlugQuery = None, status: StatusColeta | None = None
) -> list[Coleta]:
    """Resultado da rodada mais recente de cada curso: o painel de saúde do crawler."""
    coletas = ColetaRepo(s).ultima_rodada_por_curso(unidade)
    return [c for c in coletas if status is None or c.status is status]


@router.get("/coletas/execucoes", responses={401: {}, 403: {}})
def listar_execucoes(
    s: SessaoDep, limite: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[Execucao]:
    """Registro das rodadas (agendadas, pelo terminal e pedidas pelo site), da mais recente."""
    return ExecucaoRepo(s).listar(limite)


@router.post(
    "/coletas/execucoes",
    status_code=status.HTTP_202_ACCEPTED,
    responses={401: {}, 403: {}, 404: {}, 409: {}},
)
def pedir_coleta(
    s: SessaoDep, pedido: PedidoDeColeta, usuario: Annotated[Usuario, Depends(usuario_atual)]
) -> Execucao:
    """Pede uma coleta agora ("Coletar agora"). Quem coleta é o worker do crawler
    (`fatecorg-crawler atender`): a API só registra o pedido e nunca acessa os sites.

    Recusa (409) se já houver uma coleta esperando ou em andamento que cubra o pedido.
    """
    try:
        return ExecucaoRepo(s).pedir(pedido.unidade, usuario.id, datetime.now(UTC))
    except LookupError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unidade não cadastrada") from None
    except ColetaJaPedida:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "já há uma coleta pedida ou em andamento para isso"
        ) from None
