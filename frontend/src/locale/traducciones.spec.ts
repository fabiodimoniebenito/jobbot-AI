import origen from './messages.json';
import ingles from './messages.en.json';

/** D64: `messages.json` lo genera `npm run i18n` con los textos del código; `messages.en.json` se mantiene a mano.
 *  Un texto sin traducir saldría en español en la interfaz inglesa, sin ningún error. */
const marcadores = (texto: string) => (texto.match(/\{\$\w+\}|\{?INTERPOLATION(?:_\d+)?\}?/g) ?? []).sort();

describe('traducción al inglés', () => {
  const es: Record<string, string> = origen.translations;
  const en: Record<string, string> = ingles.translations;

  it('tiene todos los textos y ninguno de sobra', () => {
    expect(Object.keys(es).filter((id) => !(id in en))).toEqual([]);
    expect(Object.keys(en).filter((id) => !(id in es))).toEqual([]);
  });

  it('no deja textos vacíos y conserva los marcadores y los espacios de los extremos', () => {
    const extremos = (t: string) => [t.match(/^\s*/)![0], t.match(/\s*$/)![0]];
    for (const [id, texto] of Object.entries(es)) {
      expect(en[id]?.trim(), id).toBeTruthy();
      expect(marcadores(en[id]), id).toEqual(marcadores(texto));
      expect(extremos(en[id]), id).toEqual(extremos(texto)); // " y " -> " and ": sin ellos se pegan las palabras
    }
  });
});
