"""Briques DOT communes aux exporteurs : échappement, styles, en-tête, arêtes.

Ce module ne connaît aucun algorithme du projet : il ne manipule que des
sommets, des arêtes et des attributs Graphviz.
"""

from __future__ import annotations

import colorsys
import html
import warnings
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

# --- Conventions graphiques (reprises de fichierDotDecore/) -----------------

SOURCE_COLOR = "#FFD700"  # or : sommet source
TARGET_COLOR = "#FF69B4"  # rose : sommet destination
PATH_COLOR = "blue"  # chemin simple (étiquetage arbre, préfixe)
PHASE_COLORS = ("forestgreen", "red", "blue")  # phases 1, 2 et 3

NEUTRAL_EDGE = "gray65"  # arête hors chemin
TREE_EDGE = "black"  # arête de l'arbre couvrant
ANNOTATION_COLOR = "gray25"  # intervalles et distances

PATH_WIDTH = 3.0
# Longueurs idéales (pouces, moteurs neato et fdp).
PLAIN_LENGTH = 1.1
CLUSTER_LENGTH = 1.3  # entre clusters, et routage hiérarchique
LABELED_LENGTH = 1.7  # laisse la place aux deux labels d'extrémité

# (fond pastel, contour soutenu) : les fonds sont ceux des fichiers du professeur.
_CLUSTER_PALETTE = (
    ("#E6F3FF", "#2F7FC1"),
    ("#E6FFE6", "#3A9A3A"),
    ("#FFFFE6", "#A89A00"),
    ("#FFE6E6", "#CC5A5A"),
    ("#F3E6FF", "#8A55C2"),
    ("#FFF0E0", "#D0812B"),
    ("#E6FFFF", "#1E9C9C"),
    ("#FCE4EC", "#C2457A"),
)


@dataclass(frozen=True)
class ClusterStyle:
    """Couleurs d'un cluster."""

    fill: str
    border: str


@dataclass(frozen=True)
class LegendItem:
    """Ligne de légende : un échantillon coloré suivi d'un texte."""

    text: str
    color: str = "black"
    sample: str = "●"


@dataclass(frozen=True)
class Hop:
    """Saut orienté d'un chemin, avec sa couleur."""

    tail: int
    head: int
    color: str


SOLID = "——"
DASHED = "- - -"


# --- Échappement ------------------------------------------------------------


def _clean(value: Any) -> str:
    """Normalise les fins de ligne et retire les caractères de contrôle."""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    return "".join(c for c in text if c == "\n" or (c >= " " and c != "\x7f"))


def quote(value: Any) -> str:
    """Retourne `value` sous forme de chaîne DOT entre guillemets.

    Le texte est affiché tel quel : antislashs, guillemets et `&` sont protégés
    (Graphviz interprète sinon `\\N` ou `&amp;`). Un saut de ligne s'écrit donc
    avec un vrai caractère ``"\\n"`` et jamais avec la séquence ``"\\\\n"``.
    """
    text = _clean(value)
    text = text.replace("\\", "\\\\").replace('"', '\\"').replace("&", "&amp;")
    return '"' + text.replace("\n", "\\n") + '"'


def _html(value: Any) -> str:
    """Protège un texte destiné à un label HTML de Graphviz."""
    return html.escape(_clean(value), quote=True).replace("\n", "<br/>")


def format_attrs(attrs: dict[str, Any]) -> str:
    """Formate un dictionnaire en liste d'attributs DOT (les None sont omis)."""
    return ", ".join(f"{k}={quote(v)}" for k, v in attrs.items() if v is not None)


def node_line(node: int, attrs: dict[str, Any]) -> str:
    """Déclare un sommet."""
    return f"  {node} [{format_attrs(attrs)}];"


def edge_line(u: int, v: int, attrs: dict[str, Any]) -> str:
    """Déclare une arête non orientée."""
    return f"  {u} -- {v} [{format_attrs(attrs)}];"


# --- En-tête et légende -----------------------------------------------------


def _header_label(title: str | None, legend: Sequence[LegendItem]) -> str | None:
    """Compose le titre et la légende en un unique label HTML."""
    rows = []
    if title:
        rows.append(
            '<tr><td colspan="2"><font point-size="15"><b>'
            f"{_html(title)}</b></font></td></tr>"
        )
    for item in legend:
        rows.append(
            f'<tr><td align="right"><font color="{item.color}"><b>'
            f"{_html(item.sample)}</b></font></td>"
            f'<td align="left">{_html(item.text)}</td></tr>'
        )
    if not rows:
        return None
    table = '<table border="0" cellborder="0" cellspacing="2" cellpadding="1">'
    return f"<{table}{''.join(rows)}</table>>"


def document(
    name: str,
    body: Iterable[str],
    title: str | None = None,
    legend: Sequence[LegendItem] = (),
) -> str:
    """Assemble un graphe DOT complet (en-tête commun, corps, accolade finale)."""
    graph_attrs = {
        "overlap": "false",
        # Sans ce réglage, overlap=false recomprime le dessin et annule `len`.
        "overlap_shrink": "false",
        "splines": "true",
        "outputorder": "edgesfirst",
        "bgcolor": "white",
        "pad": 0.1,
        "nodesep": 0.5,
        "ranksep": 0.8,
        "fontname": "Helvetica",
        "fontsize": 10,
        # Légende sous le graphe : dans l'interface, le dessin apparaît en premier.
        "labelloc": "b",
    }
    node_attrs = {
        "shape": "circle",
        "style": "filled",
        "fillcolor": "white",
        "color": "#333333",
        "fontname": "Helvetica",
        "fontsize": 10,
        "margin": 0.04,
    }
    edge_attrs = {
        "fontname": "Helvetica",
        "fontsize": 9,
        "labeldistance": 2.2,
        "labelangle": -32,
        "arrowsize": 0.8,
    }
    lines = [
        f"graph {name} {{",
        f"  graph [{format_attrs(graph_attrs)}];",
        f"  node [{format_attrs(node_attrs)}];",
        f"  edge [{format_attrs(edge_attrs)}];",
    ]
    label = _header_label(title, legend)
    if label is not None:
        lines.append(f"  label={label};")
    return "\n".join([*lines, *body, "}"]) + "\n"


# --- Clusters ---------------------------------------------------------------


def cluster_styles(heads: Iterable[int]) -> dict[int, ClusterStyle]:
    """Associe à chaque clusterhead un couple de couleurs stable et distinct.

    Au-delà de la palette de base, les teintes sont réparties par l'angle d'or :
    deux clusters ne partagent donc jamais exactement la même couleur.
    """
    styles = {}
    for index, head in enumerate(heads):
        if index < len(_CLUSTER_PALETTE):
            styles[head] = ClusterStyle(*_CLUSTER_PALETTE[index])
        else:
            hue = (index * 0.618033988749895) % 1.0
            styles[head] = ClusterStyle(
                _hex_color(hue, 0.17, 1.0), _hex_color(hue, 0.70, 0.65)
            )
    return styles


def _hex_color(hue: float, saturation: float, value: float) -> str:
    rgb = colorsys.hsv_to_rgb(hue, saturation, value)
    return "#" + "".join(f"{round(channel * 255):02X}" for channel in rgb)


# --- Chemins ----------------------------------------------------------------


def path_hops(path: Sequence[int], color: str) -> list[Hop]:
    """Découpe un chemin en sauts orientés."""
    return [Hop(u, v, color) for u, v in zip(path, path[1:])]


def warn_unknown_steps(graph: Any, nodes: Iterable[int], hops: Iterable[Hop]) -> None:
    """Signale les éléments d'un chemin absents du graphe, donc non dessinés."""
    known = set(graph.nodes)
    missing = [str(n) for n in dict.fromkeys(nodes) if n not in known]
    missing += [
        f"{{{h.tail}, {h.head}}}" for h in hops if not graph.has_edge(h.tail, h.head)
    ]
    if missing:
        warnings.warn(
            "Éléments du chemin absents du graphe, non dessinés : "
            + ", ".join(missing),
            stacklevel=3,
        )


def endpoint_attrs(node: int, source: int | None, target: int | None) -> dict[str, Any]:
    """Style de remplissage de la source et de la destination."""
    if node == source == target:
        return {"style": "wedged", "fillcolor": f"{SOURCE_COLOR}:{TARGET_COLOR}"}
    if node == source:
        return {"fillcolor": SOURCE_COLOR}
    if node == target:
        return {"fillcolor": TARGET_COLOR}
    return {}


def edge_lines(
    u: int, v: int, attrs: dict[str, Any], hops: Sequence[Hop] = ()
) -> list[str]:
    """Dessine l'arête {u, v} et les sauts du chemin qui l'empruntent.

    L'arête reste toujours écrite `u -- v` : `taillabel` appartient à u et
    `headlabel` à v, quel que soit le sens de parcours, porté par `dir`.
    Une arête empruntée plusieurs fois donne un trait fléché par passage ;
    seul le premier porte les annotations.
    """
    passages = [h for h in hops if {h.tail, h.head} == {u, v}]
    if not passages:
        return [edge_line(u, v, attrs)]
    lines = []
    for index, hop in enumerate(passages):
        styled = dict(attrs) if index == 0 else _without_labels(attrs)
        styled.update(
            color=hop.color,
            penwidth=PATH_WIDTH,
            dir="forward" if hop.tail == u else "back",
        )
        lines.append(edge_line(u, v, styled))
    return lines


def _without_labels(attrs: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in attrs.items() if k not in {"taillabel", "headlabel"}}
