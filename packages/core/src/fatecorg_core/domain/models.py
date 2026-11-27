"""Entidades do domínio. Este arquivo é o contrato entre crawler, API e banco."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, HttpUrl


class Plataforma(StrEnum):
    GOOGLE_SITES = "google_sites"
    WORDPRESS = "wordpress"
    GENERICO = "generico"


class TipoDocumento(StrEnum):
    """Tipo do documento curricular coletado. Marília, por exemplo, só publica matriz e ementa."""

    PPC = "ppc"
    MATRIZ = "matriz"
    EMENTARIO = "ementario"


class OrigemVersao(StrEnum):
    CRAWLER = "crawler"
    UPLOAD = "upload"  # upload manual pela API (ex.: PPCs do Drive de Pompeia)


class StatusColeta(StrEnum):
    NOVO_PPC = "novo_ppc"
    SEM_MUDANCA = "sem_mudanca"
    SEM_PPC = "sem_ppc"
    ERRO_HTTP = "erro_http"
    ERRO_DRIVE = "erro_drive"
    NAO_PDF = "nao_pdf"


class CursoSeed(BaseModel):
    """Curso cadastrado (no banco; o seed YAML só faz a carga inicial), com a página onde a
    unidade publica seus documentos. Inativo: fora da coleta, com o histórico preservado."""

    slug: str
    nome: str
    url: HttpUrl
    ativo: bool = True


class SugestaoCurso(BaseModel):
    """Curso que o menu do site da unidade lista e que não está cadastrado (achado na coleta)."""

    id: int
    unidade_slug: str
    nome: str
    url: HttpUrl
    visto_em: datetime


class Unidade(BaseModel):
    slug: str
    nome: str
    cidade: str
    site_url: HttpUrl
    plataforma: Plataforma
    cursos: list[CursoSeed] = []
    ativa: bool = True


class PPCEncontrado(BaseModel):
    """Saída do crawler para cada versão nova de documento baixada (uma linha do JSONL)."""

    unidade_slug: str
    curso_slug: str
    curso_nome: str
    tipo_documento: TipoDocumento = TipoDocumento.PPC
    origem: OrigemVersao = OrigemVersao.CRAWLER
    pagina_url: HttpUrl
    arquivo_url: HttpUrl | None  # None no upload manual
    titulo_link: str
    formato: str = "pdf"
    sha256: str
    caminho_local: str
    caminho_texto: str | None = None
    tamanho_bytes: int
    paginas: int | None = None
    precisa_ocr: bool = False
    so_arquivo_mudou: bool = False  # texto igual ao da versão anterior do mesmo documento
    coletado_em: datetime
    # Calculados na leitura do banco (posição no histórico do documento); fora do JSONL
    numero_versao: int | None = Field(default=None, exclude=True)
    vigente: bool | None = Field(default=None, exclude=True)


class Coleta(BaseModel):
    """Uma linha de log por curso (e por documento, quando há) em cada rodada do crawler."""

    unidade_slug: str
    curso_slug: str
    curso_nome: str
    iniciada_em: datetime
    status: StatusColeta
    detalhe: dict[str, str | int | float | bool | None] = {}


class Perfil(StrEnum):
    CONSULTA = "consulta"
    COORDENADOR = "coordenador"  # envia documentos da própria unidade
    ADMIN_POLO = "admin_polo"  # envia documentos de qualquer unidade


class Usuario(BaseModel):
    """Conta de acesso. O hash da senha não faz parte da entidade: não sai do repositório."""

    id: int
    email: str
    nome: str
    perfil: Perfil
    unidade_slug: str | None = None
    ativo: bool = True
    # Senha temporária (criada ou redefinida pelo admin): precisa ser trocada no primeiro acesso
    trocar_senha: bool = False
    bloqueado: bool = False  # senhas erradas demais: espera 15 min ou o admin redefine
    # Tokens de acesso emitidos antes disto não valem (a senha mudou). Só para a API conferir
    sessoes_desde: datetime | None = Field(default=None, exclude=True)


class OrigemExecucao(StrEnum):
    AGENDADA = "agendada"  # scripts/coleta-semanal.sh
    TERMINAL = "terminal"  # fatecorg-crawler run, rodado à mão
    SITE = "site"  # pedido pelo admin do polo em Unidades e coletas


class SituacaoExecucao(StrEnum):
    PENDENTE = "pendente"  # pedida pelo site, esperando o worker (fatecorg-crawler atender)
    EM_ANDAMENTO = "em_andamento"
    CONCLUIDA = "concluida"
    FALHA = "falha"


class Execucao(BaseModel):
    """Uma rodada do crawler, de uma unidade ou de todas (`unidade_slug` nulo)."""

    id: int
    origem: OrigemExecucao
    unidade_slug: str | None
    pedida_por: str | None  # nome de quem pediu pelo site
    pedida_em: datetime
    iniciada_em: datetime | None
    terminada_em: datetime | None
    situacao: SituacaoExecucao
    cursos_lidos: int
    versoes_novas: int
    falhas: int
    mensagem: str | None


class TipoAviso(StrEnum):
    """Problema que impede a coleta e precisa de ação humana. Aparece como aviso no front-end."""

    DRIVE_BLOQUEADO = "drive_bloqueado"  # o robots.txt do Drive proíbe o download direto


class Aviso(BaseModel):
    """Aviso aberto sobre um documento que o crawler encontrou mas não pôde baixar.

    Um aviso por (unidade, curso, arquivo_url). Some quando a unidade é coletada de novo e o
    problema não aparece mais.
    """

    tipo: TipoAviso
    unidade_slug: str
    curso_slug: str
    curso_nome: str
    tipo_documento: TipoDocumento = TipoDocumento.PPC
    pagina_url: HttpUrl
    arquivo_url: HttpUrl
    titulo_link: str = ""
    mensagem: str
    detectado_em: datetime  # primeira rodada em que apareceu
    visto_em: datetime  # última rodada em que continuava aberto
