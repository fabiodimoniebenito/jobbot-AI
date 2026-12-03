import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', loadComponent: () => import('./radar/radar.page').then((m) => m.RadarPage), title: 'Radar · jobbot' },
  {
    path: 'busquedas',
    loadComponent: () => import('./busquedas/busquedas.page').then((m) => m.BusquedasPage),
    title: 'Búsquedas · jobbot',
  },
  { path: '**', redirectTo: '' },
];
