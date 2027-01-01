"""Exécution de Graphviz pour convertir un fichier DOT en image."""

from pathlib import Path
import shutil
import subprocess


def render_dot_to_file(
    dot_source: str,
    dot_path: str | Path,
    output_path: str | Path,
    engine: str = "neato",
) -> Path:
    """Écrit le code DOT puis demande à Graphviz de produire une image.

    Args:
        dot_source: Description du graphe au format DOT.
        dot_path: Chemin du fichier .dot à créer.
        output_path: Chemin de l'image produite (par exemple .png).
        engine: Moteur Graphviz : dot, neato ou fdp.

    Returns:
        Le chemin de l'image générée.

    Raises:
        ValueError: si le code DOT est vide ou si le moteur est inconnu.
        FileNotFoundError: si l'exécutable Graphviz n'est pas installé.
        RuntimeError: si Graphviz échoue à produire l'image.
    """
    if not isinstance(dot_source, str) or not dot_source.strip():
        raise ValueError("La source DOT doit être une chaîne non vide.")

    engine = engine.strip().lower()
    if engine not in {"dot", "neato", "fdp"}:
        raise ValueError(f"Moteur Graphviz non pris en charge : {engine!r}.")

    dot_file = Path(dot_path)
    image_file = Path(output_path)
    dot_file.parent.mkdir(parents=True, exist_ok=True)
    image_file.parent.mkdir(parents=True, exist_ok=True)

    # Le fichier DOT est conservé : il est utile pour déboguer et modifier le rendu.
    dot_file.write_text(dot_source, encoding="utf-8")

    executable = shutil.which(engine)
    if executable is None:
        raise FileNotFoundError(
            f"Graphviz n'est pas installé ou '{engine}' est absent du PATH."
        )

    commande = [executable, "-Tpng", str(dot_file), "-o", str(image_file)]
    try:
        resultat = subprocess.run(
            commande,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except OSError as exc:
        raise RuntimeError(f"Impossible de lancer Graphviz : {exc}") from exc

    if resultat.returncode != 0:
        details = resultat.stderr.strip() or "Aucun détail fourni par Graphviz."
        raise RuntimeError(f"Échec du rendu Graphviz ({engine}) : {details}")

    if not image_file.is_file() or image_file.stat().st_size == 0:
        raise RuntimeError(f"Graphviz n'a pas généré d'image valide : {image_file}")

    return image_file
