from fastapi import APIRouter

from fatecorg_api.deps import SessaoDep
from fatecorg_api.schemas import Situacao, SituacaoCurso, SituacaoUnidade
from fatecorg_core.domain import Coleta, SituacaoExecucao, StatusColeta, Unidade
from fatecorg_core.repositories import SEM_CURSO, CatalogoRepo, ColetaRepo, ExecucaoRepo

router = APIRouter(tags=["catálogo"])

# Documento não encontrado ou bloqueado pede atenção; site que não respondeu é falha
ATENCAO = {StatusColeta.SEM_PPC, StatusColeta.ERRO_DRIVE, StatusColeta.NAO_PDF}
GRAVIDADE: dict[Situacao, int] = {"sem_coleta": 0, "ok": 1, "atencao": 2, "falha": 3}


@router.get("/unidades")
def listar_unidades(s: SessaoDep) -> list[Unidade]:
    """Unidades e cursos cadastrados (espelho do seed do crawler)."""
    return CatalogoRepo(s).listar()


def _situacao(coletas: list[Coleta]) -> Situacao:
    status = {c.status for c in coletas}
    if StatusColeta.ERRO_HTTP in status:
        return "falha"
    return "atencao" if status & ATENCAO else "ok"


@router.get("/unidades/situacao")
def situacao_das_unidades(s: SessaoDep) -> list[SituacaoUnidade]:
    """Situação da última coleta de cada unidade e curso, para o painel público.

    Só a situação (ok, atenção, falha) e a data. Os erros detalhados ficam em `/coletas`, que
    exige login de administrador.
    """
    por_unidade: dict[str, dict[str, list[Coleta]]] = {}
    for c in ColetaRepo(s).ultima_rodada_por_curso():
        por_unidade.setdefault(c.unidade_slug, {}).setdefault(c.curso_slug, []).append(c)
    ativas = ExecucaoRepo(s).ativas()
    resposta = []
    for u in CatalogoRepo(s).listar():
        daqui = {e.situacao for e in ativas if e.unidade_slug in (None, u.slug)}
        coleta_atual = (
            "em_andamento"
            if SituacaoExecucao.EM_ANDAMENTO in daqui
            else "pendente"
            if daqui
            else None
        )
        grupos = por_unidade.get(u.slug, {})
        cursos = []
        for c in u.cursos:
            coletas = grupos.get(c.slug, [])
            cursos.append(
                SituacaoCurso(
                    curso=c.slug,
                    ultima_coleta=max((x.iniciada_em for x in coletas), default=None),
                    situacao=_situacao(coletas) if coletas else "sem_coleta",
                )
            )
        # A falha na página inicial só volta enquanto for mais nova que as coletas dos cursos
        home = grupos.get(SEM_CURSO, [])
        situacoes = [c.situacao for c in cursos] + (["falha"] if home else [])
        datas = [c.ultima_coleta for c in cursos if c.ultima_coleta] + [x.iniciada_em for x in home]
        resposta.append(
            SituacaoUnidade(
                unidade=u.slug,
                ultima_coleta=max(datas, default=None),
                situacao=max(situacoes, key=GRAVIDADE.__getitem__, default="sem_coleta"),
                cursos=cursos,
                coleta_atual=coleta_atual,
            )
        )
    return resposta
