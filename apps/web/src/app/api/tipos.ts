// Apelidos dos tipos gerados do OpenAPI (esquema.ts). Não edite esquema.ts à mão:
// rode `npm run api:tipos` depois de `uv run python scripts/exportar-openapi.py`.
import type { components } from './esquema';

type Esquemas = components['schemas'];

export type Unidade = Esquemas['Unidade'];
export type CursoSeed = Esquemas['CursoSeed'];
export type Versao = Esquemas['Versao'];
export type Aviso = Esquemas['Aviso'];
export type TipoDocumento = Esquemas['TipoDocumento'];
export type OrigemVersao = Esquemas['OrigemVersao'];

export const TIPOS_DOCUMENTO: readonly TipoDocumento[] = ['ppc', 'matriz', 'ementario'];
export type ResultadoBusca = Esquemas['ResultadoBusca'];
export type TrechoBusca = Esquemas['TrechoBusca'];
export type Comparacao = Esquemas['Comparacao'];
export type BlocoDiff = Esquemas['BlocoDiff'];
export type TrechoDiff = Esquemas['TrechoDiff'];
export type Usuario = Esquemas['Usuario'];
export type Perfil = Esquemas['Perfil'];
export type SessaoAberta = Esquemas['SessaoAberta'];
export type Coleta = Esquemas['Coleta'];
export type StatusColeta = Esquemas['StatusColeta'];
export type SituacaoUnidade = Esquemas['SituacaoUnidade'];
export type SituacaoCurso = Esquemas['SituacaoCurso'];
export type Situacao = SituacaoUnidade['situacao'];
export type Plataforma = Esquemas['Plataforma'];
export type Execucao = Esquemas['Execucao'];
export type ContaComSenha = Esquemas['ContaComSenha'];
export type SugestaoCurso = Esquemas['SugestaoCurso'];
