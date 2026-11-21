import { Routes } from '@angular/router';

import { exigirAdmin, exigirEnvio, exigirLogin } from './core/auth.guard';

export const routes: Routes = [
  {
    path: '',
    title: 'Painel · FatecOrg',
    loadComponent: () => import('./features/painel/painel').then((m) => m.Painel),
  },
  {
    path: 'busca',
    title: 'Buscar PPCs · FatecOrg',
    loadComponent: () => import('./features/busca/busca').then((m) => m.Busca),
  },
  {
    path: 'unidades',
    title: 'Unidades e coletas · FatecOrg',
    loadComponent: () => import('./features/unidades/unidades').then((m) => m.Unidades),
  },
  {
    path: 'unidades/:unidade/cursos/:curso/comparar',
    title: 'Comparar versões · FatecOrg',
    loadComponent: () => import('./features/comparar/comparar').then((m) => m.Comparar),
  },
  {
    path: 'unidades/:unidade/cursos/:curso',
    title: 'Documento do curso · FatecOrg',
    loadComponent: () => import('./features/curso/curso').then((m) => m.Curso),
  },
  {
    path: 'entrar',
    title: 'Entrar · FatecOrg',
    loadComponent: () => import('./features/entrar/entrar').then((m) => m.Entrar),
  },
  {
    path: 'enviar',
    title: 'Enviar documento · FatecOrg',
    canActivate: [exigirEnvio],
    loadComponent: () => import('./features/enviar/enviar').then((m) => m.Enviar),
  },
  {
    path: 'conta/senha',
    title: 'Trocar senha · FatecOrg',
    canActivate: [exigirLogin],
    loadComponent: () => import('./features/senha/senha').then((m) => m.Senha),
  },
  {
    path: 'admin/usuarios',
    title: 'Usuários · FatecOrg',
    canActivate: [exigirAdmin],
    loadComponent: () => import('./features/usuarios/usuarios').then((m) => m.Usuarios),
  },
  {
    path: 'admin/cadastro',
    title: 'Cadastro · FatecOrg',
    canActivate: [exigirAdmin],
    loadComponent: () => import('./features/cadastro/cadastro').then((m) => m.Cadastro),
  },
  // Endereços antigos: a lista de documentos virou a busca sem termo, e o painel de coletas foi
  // para Unidades e coletas
  { path: 'documentos', redirectTo: 'busca' },
  { path: 'admin/coletas', redirectTo: 'unidades' },
  { path: '**', redirectTo: '' },
];
