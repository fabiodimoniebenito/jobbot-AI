import { afterEach, describe, expect, it, vi } from 'vitest';
import { cambiarTema, tema } from './tema';

describe('tema', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    document.head.querySelector('meta[name="theme-color"]')?.remove();
  });

  it('cambia el documento, la barra y la señal, y lo guarda', () => {
    const meta = document.createElement('meta');
    meta.name = 'theme-color';
    document.head.append(meta);

    cambiarTema('oscuro');

    expect(document.documentElement.dataset['tema']).toBe('oscuro');
    expect(meta.getAttribute('content')).toBe('#0f1114');
    expect(tema()).toBe('oscuro');
    expect(localStorage.getItem('jobbot.tema')).toBe('oscuro');
  });

  it('cambia aunque el navegador no deje guardar', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('bloqueado', 'SecurityError');
    });

    cambiarTema('claro');

    expect(document.documentElement.dataset['tema']).toBe('claro');
    expect(tema()).toBe('claro');
  });
});
