import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./radar/radar.page').then((m) => m.RadarPage), title: 'Radar · jobbot' },
  {
    path: 'busquedas',
    loadComponent: () => import('./busquedas/busquedas.page').then((m) => m.BusquedasPage),
    title: 'Búsquedas · jobbot',
  },
  {
    path: 'cvs',
    loadComponent: () => import('./cvs/cvs.page').then((m) => m.CvsPage),
    title: 'Mis CVs · jobbot',
  },
  {
    path: 'rapido',
    loadComponent: () => import('./rapido/rapido.page').then((m) => m.RapidoPage),
    title: 'Adaptación rápida · jobbot',
  },
  { path: '**', redirectTo: '' },
];
