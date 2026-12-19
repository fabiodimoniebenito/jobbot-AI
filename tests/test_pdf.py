from jobbot.domain.cv import CV
from jobbot.infra.pdf import MAX_PERFIL, render_cv


def test_render_cv_genera_pdf(tmp_path):
    out = tmp_path / "cv.pdf"
    render_cv(out, "x" * (MAX_PERFIL + 1), ["Docker"], [], CV)  # perfil demasiado largo -> perfil_base
    assert out.read_bytes().startswith(b"%PDF")


def test_chromium_en_ruta_relativa_con_espacios(monkeypatch, tmp_path):
    import json
    from pathlib import Path

    import playwright

    from jobbot.infra import pdf

    navegadores = json.loads((Path(playwright.__file__).parent / "driver" / "package" / "browsers.json").read_text())
    revision = next(b["revision"] for b in navegadores["browsers"] if b["name"] == "chromium-headless-shell")
    instalacion = tmp_path / "inicio" / " navegadores"  # Windows no admite un espacio al final del nombre
    (instalacion / f"chromium_headless_shell-{revision}").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INIT_CWD", str(instalacion.parent))
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", instalacion.name)
    assert pdf.chromium_disponible()
    monkeypatch.delenv("INIT_CWD")
    assert not pdf.chromium_disponible()
    monkeypatch.chdir(instalacion.parent)
    assert pdf.chromium_disponible()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(instalacion))
    assert pdf.chromium_disponible()
