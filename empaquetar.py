"""Arma el zip de la entrega con el código EXACTO de un commit (git archive), el informe y el README.
   python empaquetar.py "ruta/al/Informe Final.pdf"
El zip queda en la raíz del repo y lleva el commit en su nombre: el mismo que la app muestra al pie."""
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
INFORME = "Informe Final de Proyecto Semestral - Grupo 1.pdf"


def empaquetar(pdf, repo=RAIZ):
    repo = Path(repo)
    if not Path(pdf).is_file():
        sys.exit(f"No existe el informe: {pdf}")

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    if git("status", "--porcelain"):
        sys.exit("Hay cambios sin commit: el zip no correspondería a ningún commit.")
    salida = repo / f"UOCT-FPS-Grupo1-{git('rev-parse', '--short', 'HEAD')}.zip"
    git("archive", "--format=zip", "--prefix=codigo/", "-o", str(salida), "HEAD")
    with zipfile.ZipFile(salida, "a") as z:
        z.write(pdf, INFORME)
        # El código va bajo codigo/: el README de la raíz apunta sus imágenes ahí.
        readme = (repo / "README.md").read_text(encoding="utf-8")
        z.writestr("README.md", readme.replace("](docs/", "](codigo/docs/").replace('src="docs/', 'src="codigo/docs/'))
    return salida


if __name__ == "__main__":
    print(empaquetar(sys.argv[1]))
