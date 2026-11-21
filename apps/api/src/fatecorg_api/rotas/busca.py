from datetime import UTC, date, datetime, time
from typing import Annotated

from fastapi import APIRouter, Query

from fatecorg_api.deps import SessaoDep
from fatecorg_api.schemas import ResultadoBusca, TrechoBusca, Versao
from fatecorg_core.domain import TipoDocumento
from fatecorg_core.repositories import OrdemBusca, VersaoRepo

router = APIRouter(tags=["busca"])
SlugQuery = Annotated[str | None, Query(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")]


@router.get("/busca")
def buscar(
    s: SessaoDep,
    q: Annotated[str, Query(min_length=2, max_length=200)],
    unidade: SlugQuery = None,
    curso: SlugQuery = None,
    tipo: TipoDocumento | None = None,
    desde: Annotated[date | None, Query(description="Coletado a partir deste dia")] = None,
    vigentes: Annotated[bool, Query(description="Só a versão atual de cada documento")] = False,
    ordem: OrdemBusca = "relevancia",
    limite: Annotated[int, Query(ge=1, le=50)] = 20,
    deslocamento: Annotated[int, Query(ge=0, le=1000)] = 0,
) -> list[ResultadoBusca]:
    """Busca no título e no texto extraído dos documentos, em português e sem acento.

    Aceita `"frase exata"`, `-excluir` e `termo1 or termo2`. Documentos sem texto (zip, imagem)
    só são achados pelo título. Para paginar, peça `limite + 1` e veja se veio a mais.
    """
    resultados = VersaoRepo(s).buscar_no_texto(
        q,
        unidade_slug=unidade,
        curso_slug=curso,
        tipo=tipo,
        desde=datetime.combine(desde, time.min, UTC) if desde else None,
        so_vigentes=vigentes,
        ordem=ordem,
        limite=limite,
        deslocamento=deslocamento,
    )
    return [
        ResultadoBusca(
            versao=Versao.de(r.ppc),
            trechos=[TrechoBusca(texto=t.texto, destaque=t.destaque) for t in r.trechos],
            relevancia=round(r.relevancia, 4),
        )
        for r in resultados
    ]
