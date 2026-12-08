import { Routes } from '@angular/router';

export const routes: Routes = [
  // Ofertas (lista) es la vista principal; el mapa, la secundaria y se carga solo al abrirlo (D53, D54)
  { path: '', pathMatch: 'full', redirectTo: 'ofertas' },
  { path: 'ofertas', loadComponent: () => import('./ofertas/ofertas.page').then((m) => m.OfertasPage), title: 'Ofertas · jobbot' },
  {
    path: 'primeros-pasos',
    loadComponent: () => import('./primeros-pasos/primeros-pasos.page').then((m) => m.PrimerosPasosPage),
    title: 'Primeros pasos · jobbot',
  },
  { path: 'mapa', loadComponent: () => import('./radar/mapa.page').then((m) => m.MapaPage), title: 'Mapa · jobbot' },
  {
    path: 'cvs',
    loadComponent: () => import('./cvs/cvs.page').then((m) => m.CvsPage),
    title: 'Mis CVs · jobbot',
  },
  {
    path: 'herramientas',
    loadComponent: () => import('./herramientas/herramientas.page').then((m) => m.HerramientasPage),
    title: 'Herramientas · jobbot',
  },
  {
    path: 'herramientas/busquedas',
    loadComponent: () => import('./busquedas/busquedas.page').then((m) => m.BusquedasPage),
    title: 'Búsquedas · jobbot',
  },
  {
    path: 'herramientas/empresas',
    loadComponent: () => import('./empresas/empresas.page').then((m) => m.EmpresasPage),
    title: 'Empresas · jobbot',
  },
  {
    path: 'herramientas/rapido',
    loadComponent: () => import('./rapido/rapido.page').then((m) => m.RapidoPage),
    title: 'Adaptación rápida · jobbot',
  },
  {
    path: 'herramientas/gmail',
    loadComponent: () => import('./gmail/gmail.page').then((m) => m.GmailPage),
    title: 'Gmail · jobbot',
  },
  {
    path: 'herramientas/ajustes',
    loadComponent: () => import('./ajustes/ajustes.page').then((m) => m.AjustesPage),
    title: 'Ajustes · jobbot',
  },
  // rutas de antes del rediseño
  { path: 'busquedas', redirectTo: 'herramientas/busquedas' },
  { path: 'rapido', redirectTo: 'herramientas/rapido' },
  { path: '**', redirectTo: 'ofertas' },
];
