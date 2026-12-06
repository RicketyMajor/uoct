import subprocess
import zipfile

import pytest

from empaquetar import INFORME, empaquetar


def git(repo, *args):
    return subprocess.check_output(["git", "-c", "user.name=prueba", "-c", "user.email=prueba@ejemplo.cl", *args],
                                   cwd=repo, text=True).strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "uoct").mkdir(parents=True)
    (r / "README.md").write_text("# UOCT\n", encoding="utf-8")
    (r / "uoct" / "modelo.py").write_text("X = 1\n", encoding="utf-8")
    git(r, "init", "-q")
    git(r, "add", ".")
    git(r, "commit", "-q", "-m", "inicio")
    return r


def test_el_zip_lleva_el_codigo_del_commit_el_informe_y_el_readme(repo, tmp_path):
    pdf = tmp_path / "informe.pdf"
    pdf.write_bytes(b"%PDF-1.4 prueba")
    salida = empaquetar(pdf, repo)
    assert salida.name == f"UOCT-FPS-Grupo1-{git(repo, 'rev-parse', '--short', 'HEAD')}.zip"
    nombres = set(zipfile.ZipFile(salida).namelist())
    assert {"codigo/README.md", "codigo/uoct/modelo.py", INFORME, "README.md"} <= nombres


def test_con_cambios_sin_commit_no_arma_el_zip(repo, tmp_path):
    pdf = tmp_path / "informe.pdf"
    pdf.write_bytes(b"%PDF-1.4 prueba")
    (repo / "uoct" / "modelo.py").write_text("X = 2\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="sin commit"):
        empaquetar(pdf, repo)


def test_sin_el_informe_no_arma_el_zip(repo, tmp_path):
    with pytest.raises(SystemExit, match="No existe el informe"):
        empaquetar(tmp_path / "no-existe.pdf", repo)
    assert not list(repo.glob("*.zip"))


def test_el_readme_de_la_raiz_apunta_las_imagenes_dentro_de_codigo(repo, tmp_path):
    (repo / "README.md").write_text("![app](docs/img/app.png)\n<img src=\"docs/gif/a.gif\">\n", encoding="utf-8")
    git(repo, "commit", "-q", "-am", "readme")
    pdf = tmp_path / "informe.pdf"
    pdf.write_bytes(b"%PDF-1.4 prueba")
    z = zipfile.ZipFile(empaquetar(pdf, repo))
    raiz = z.read("README.md").decode("utf-8")
    assert "](codigo/docs/img/app.png)" in raiz and 'src="codigo/docs/gif/a.gif"' in raiz
    assert "](docs/img/app.png)" in z.read("codigo/README.md").decode("utf-8")
