import { Routes } from '@angular/router';

export const routes: Routes = [
  // Ofertas (lista) es la vista principal; el mapa, la secundaria y se carga solo al abrirlo (D53, D54)
  { path: '', pathMatch: 'full', redirectTo: 'ofertas' },
  { path: 'ofertas', loadComponent: () => import('./ofertas/ofertas.page').then((m) => m.OfertasPage), title: $localize`Ofertas` + ' · jobbot' },
  {
    path: 'primeros-pasos',
    loadComponent: () => import('./primeros-pasos/primeros-pasos.page').then((m) => m.PrimerosPasosPage),
    title: $localize`Primeros pasos` + ' · jobbot',
  },
  {
    path: 'guia',
    loadComponent: () => import('./guia/guia.page').then((m) => m.GuiaPage),
    title: $localize`Cómo se usa` + ' · jobbot',
  },
  {
    path: 'enviar',
    loadComponent: () => import('./enviar/enviar.page').then((m) => m.EnviarPage),
    title: $localize`Para enviar` + ' · jobbot',
  },
  { path: 'mapa', loadComponent: () => import('./radar/mapa.page').then((m) => m.MapaPage), title: $localize`Mapa` + ' · jobbot' },
  {
    path: 'semilla',
    loadComponent: () => import('./semilla/semilla.page').then((m) => m.SemillaPage),
    title: $localize`Semilla` + ' · jobbot',
  },
  {
    path: 'cvs',
    loadComponent: () => import('./cvs/cvs.page').then((m) => m.CvsPage),
    title: $localize`Mis CVs` + ' · jobbot',
  },
  {
    path: 'herramientas',
    loadComponent: () => import('./herramientas/herramientas.page').then((m) => m.HerramientasPage),
    title: $localize`Herramientas` + ' · jobbot',
  },
  {
    path: 'herramientas/busquedas',
    loadComponent: () => import('./busquedas/busquedas.page').then((m) => m.BusquedasPage),
    title: $localize`Búsquedas` + ' · jobbot',
  },
  {
    path: 'herramientas/empresas',
    loadComponent: () => import('./empresas/empresas.page').then((m) => m.EmpresasPage),
    title: $localize`Empresas` + ' · jobbot',
  },
  {
    path: 'herramientas/rapido',
    loadComponent: () => import('./rapido/rapido.page').then((m) => m.RapidoPage),
    title: $localize`Adaptación rápida` + ' · jobbot',
  },
  {
    path: 'herramientas/gmail',
    loadComponent: () => import('./gmail/gmail.page').then((m) => m.GmailPage),
    title: $localize`Gmail` + ' · jobbot',
  },
  {
    path: 'herramientas/ajustes',
    loadComponent: () => import('./ajustes/ajustes.page').then((m) => m.AjustesPage),
    title: $localize`Ajustes` + ' · jobbot',
  },
  // rutas de antes del rediseño
  { path: 'busquedas', redirectTo: 'herramientas/busquedas' },
  { path: 'rapido', redirectTo: 'herramientas/rapido' },
  { path: '**', redirectTo: 'ofertas' },
];
