// Dados de teste parecidos com os reais (Pompeia e Marília).
import { Aviso, SessaoAberta, Unidade, Usuario, Versao } from '../api/tipos';

export const UNIDADES: Unidade[] = [
  {
    slug: 'pompeia',
    nome: 'Fatec Pompeia',
    cidade: 'Pompeia',
    site_url: 'https://www.fatecpompeia.edu.br',
    plataforma: 'google_sites',
    ativa: true,
    cursos: [
      {
        slug: 'sistemas-inteligentes',
        nome: 'CST em Sistemas Inteligentes',
        url: 'https://www.fatecpompeia.edu.br/si',
        ativo: true,
      },
      {
        slug: 'big-data',
        nome: 'CST em Big Data no Agronegócio',
        url: 'https://www.fatecpompeia.edu.br/bigdata',
        ativo: true,
      },
    ],
  },
  {
    slug: 'marilia',
    nome: 'Fatec Marília',
    cidade: 'Marília',
    site_url: 'https://fatecmarilia.cps.sp.gov.br',
    plataforma: 'wordpress',
    ativa: true,
    cursos: [
      {
        slug: 'alimentos',
        nome: 'CST em Alimentos',
        url: 'https://fatecmarilia.cps.sp.gov.br/alimentos',
        ativo: true,
      },
    ],
  },
];

export function versao(parcial: Partial<Versao> = {}): Versao {
  const sha256 = parcial.sha256 ?? 'a'.repeat(64);
  const unidade = parcial.unidade ?? 'marilia';
  const curso = parcial.curso ?? 'alimentos';
  const base = `/ppcs/${unidade}/${curso}/${sha256}`;
  return {
    unidade,
    curso,
    curso_nome: 'CST em Alimentos',
    tipo_documento: 'matriz',
    origem: 'crawler',
    formato: 'pdf',
    sha256,
    tamanho_bytes: 250_000,
    paginas: 2,
    precisa_ocr: false,
    so_arquivo_mudou: false,
    titulo: 'Matriz curricular 2024',
    pagina_url: 'https://fatecmarilia.cps.sp.gov.br/alimentos',
    arquivo_url: 'https://bkpsitecpsnew.blob.core.windows.net/matriz.pdf',
    coletado_em: '2026-10-12T03:00:00Z',
    numero_versao: 1,
    vigente: true,
    links: { arquivo: `${base}/arquivo`, texto: `${base}/texto` },
    ...parcial,
  };
}

export function aviso(parcial: Partial<Aviso> = {}): Aviso {
  return {
    tipo: 'drive_bloqueado',
    unidade_slug: 'pompeia',
    curso_slug: 'sistemas-inteligentes',
    curso_nome: 'CST em Sistemas Inteligentes',
    tipo_documento: 'ppc',
    pagina_url: 'https://www.fatecpompeia.edu.br/si',
    arquivo_url: 'https://drive.google.com/file/d/abc/preview',
    titulo_link: 'PPC CST Sistemas Inteligentes.pdf',
    mensagem:
      'O documento está no Google Drive e o robots.txt do Drive proíbe o download automático.',
    detectado_em: '2026-10-12T03:00:00Z',
    visto_em: '2026-11-07T20:39:00Z',
    ...parcial,
  };
}

export function sessaoDeTeste(usuario: Partial<Usuario> = {}, token = 'token-1'): SessaoAberta {
  return {
    access_token: token,
    token_type: 'bearer',
    expira_em_segundos: 900,
    usuario: {
      id: 1,
      email: 'pessoa@teste.invalid',
      nome: 'Pessoa de Teste',
      perfil: 'admin_polo',
      unidade_slug: null,
      ativo: true,
      trocar_senha: false,
      bloqueado: false,
      ...usuario,
    },
  };
}
