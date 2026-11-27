"""Formato das respostas. Não expõe as chaves internas do storage: o front usa os links."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import Path
from pydantic import BaseModel

from fatecorg_core.domain import OrigemVersao, PPCEncontrado, TipoDocumento

Slug = Annotated[str, Path(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")]
Sha256 = Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")]
# Ids são `integer` no Postgres: acima disso a consulta dava 500 (achado B-1 da rodada 2)
MAIOR_ID = 2_147_483_647
Id = Annotated[int, Path(ge=1, le=MAIOR_ID)]


class Links(BaseModel):
    arquivo: str
    texto: str | None


class Versao(BaseModel):
    unidade: str
    curso: str
    curso_nome: str
    tipo_documento: TipoDocumento
    origem: OrigemVersao
    formato: str
    sha256: str
    tamanho_bytes: int
    paginas: int | None
    precisa_ocr: bool
    so_arquivo_mudou: bool
    titulo: str
    pagina_url: str
    arquivo_url: str | None
    coletado_em: datetime
    # Posição no histórico do documento (mesmo link de origem): "versão 2 de 3"
    numero_versao: int | None
    vigente: bool | None
    links: Links

    @classmethod
    def de(cls, p: PPCEncontrado) -> "Versao":
        base = f"/ppcs/{p.unidade_slug}/{p.curso_slug}/{p.sha256}"
        texto = f"{base}/texto" if p.caminho_texto else None
        return cls(
            unidade=p.unidade_slug, curso=p.curso_slug, curso_nome=p.curso_nome,
            tipo_documento=p.tipo_documento, origem=p.origem, formato=p.formato,
            sha256=p.sha256, tamanho_bytes=p.tamanho_bytes, paginas=p.paginas,
            precisa_ocr=p.precisa_ocr, so_arquivo_mudou=p.so_arquivo_mudou, titulo=p.titulo_link,
            pagina_url=str(p.pagina_url),
            arquivo_url=str(p.arquivo_url) if p.arquivo_url else None,
            coletado_em=p.coletado_em, numero_versao=p.numero_versao, vigente=p.vigente,
            links=Links(arquivo=f"{base}/arquivo", texto=texto),
        )  # fmt: skip


class TrechoBusca(BaseModel):
    """Pedaço do texto achado; `destaque` marca o termo buscado (o front monta o <mark>)."""

    texto: str
    destaque: bool


class ResultadoBusca(BaseModel):
    versao: Versao
    trechos: list[TrechoBusca]
    relevancia: float


class TrechoDiff(BaseModel):
    tipo: Literal["igual", "removido", "adicionado"]
    texto: str


class BlocoDiff(BaseModel):
    """`igual`: parágrafos sem mudança; `alterado`: parágrafos com palavras removidas ou novas."""

    tipo: Literal["igual", "alterado"]
    trechos: list[TrechoDiff]


class Comparacao(BaseModel):
    de: Versao
    para: Versao
    palavras_adicionadas: int
    palavras_removidas: int
    semelhanca: float  # 0 a 1
    blocos: list[BlocoDiff]


Situacao = Literal["ok", "atencao", "falha", "sem_coleta"]


class SituacaoCurso(BaseModel):
    curso: str
    ultima_coleta: datetime | None
    situacao: Situacao


class SituacaoUnidade(BaseModel):
    """Resumo público da última coleta: sem mensagens de erro, URLs ou o registro de execuções."""

    unidade: str
    ultima_coleta: datetime | None
    situacao: Situacao
    # Coleta pedida (esperando o worker) ou rodando agora, desta unidade ou de todas
    coleta_atual: Literal["pendente", "em_andamento"] | None = None
    cursos: list[SituacaoCurso]
