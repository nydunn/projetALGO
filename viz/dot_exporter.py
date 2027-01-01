"""Conversion des résultats d'algorithmes en descriptions Graphviz DOT."""

from __future__ import annotations

import textwrap
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from .dot_primitives import (
    ANNOTATION_COLOR,
    CLUSTER_LENGTH,
    DASHED,
    LABELED_LENGTH,
    NEUTRAL_EDGE,
    PATH_COLOR,
    PATH_WIDTH,
    PHASE_COLORS,
    PLAIN_LENGTH,
    SOLID,
    SOURCE_COLOR,
    TARGET_COLOR,
    TREE_EDGE,
    Hop,
    LegendItem,
    cluster_styles,
    document,
    edge_lines,
    endpoint_attrs,
    node_line,
    path_hops,
    warn_unknown_steps,
)

_LEGEND_WIDTH = 72  # largeur maximale (caractères) d'une ligne de légende


# --- Graphe réseau ----------------------------------------------------------


def export_graph_dot(graph: Any, title: str | None = None) -> str:
    """Exporte un graphe simple sans information d'étiquetage."""
    body = [node_line(node, {"label": node}) for node in graph.nodes]
    for u, v in graph.edges:
        body += edge_lines(u, v, {"color": "gray35", "len": PLAIN_LENGTH})
    return document("GrapheReseau", body, title)


# --- Étiquetage arbre -------------------------------------------------------


def export_tree_labeling_dot(
    result: Any,
    path: Iterable[int] | None = None,
) -> str:
    """Affiche l'étiquetage arbre et, si fourni, un chemin orienté.

    Chaque extrémité d'arête porte l'intervalle `[début, fin)` du canal qui en
    sort. Le label du canal est le début de l'intervalle : il n'est écrit à part
    que si l'intervalle manque ou commence par une autre valeur.
    """
    legend = [
        LegendItem(f"arête de l'arbre (racine {result.tree.root})", TREE_EDGE, SOLID),
        LegendItem("arête hors arbre", NEUTRAL_EDGE, DASHED),
        LegendItem("label du sommet", sample="L:x"),
        LegendItem("canal a, intervalle sortant", ANNOTATION_COLOR, "[a, b)"),
    ]
    return _labeled_tree_document(
        name="TreeLabeling",
        title="Étiquetage arbre",
        result=result,
        path=path,
        node_text=lambda node: f"L:{result.node_labels.get(node, '?')}",
        channel_text=lambda u, v: _interval_text(result, u, v),
        label_color=ANNOTATION_COLOR,
        legend=legend,
    )


def _interval_text(result: Any, u: int, v: int) -> str | None:
    """Texte du canal sortant de u vers v, ou None s'il n'est pas étiqueté."""
    channel = result.channel_labels.get(u, {}).get(v)
    interval = result.intervals.get(u, {}).get(v)
    if interval is None:
        return None if channel is None else str(channel)
    text = f"[{interval[0]}, {interval[1]})"
    return text if channel in (None, interval[0]) else f"{channel} : {text}"


# --- Routage préfixe --------------------------------------------------------


def export_prefix_dot(
    result: Any,
    path: Iterable[int] | None = None,
) -> str:
    """Affiche les mots du routage préfixe et les labels portés par les arêtes."""

    def channel_text(u: int, v: int) -> str | None:
        word = result.channel_labels.get(u, {}).get(v)
        return None if word is None else result.format_word(word)

    def node_text(node: int) -> str:
        word = result.node_labels.get(node)
        return "?" if word is None else result.format_word(word)

    legend = [
        LegendItem(f"arête de l'arbre (racine {result.tree.root})", TREE_EDGE, SOLID),
        LegendItem("arête hors arbre (raccourci)", NEUTRAL_EDGE, DASHED),
        LegendItem("label du canal sortant", "red", "mot"),
        LegendItem("mot vide", sample=result.format_word(())),
    ]
    return _labeled_tree_document(
        name="PrefixRouting",
        title="Étiquetage / routage préfixe",
        result=result,
        path=path,
        node_text=node_text,
        channel_text=channel_text,
        label_color="red",
        legend=legend,
    )


def _labeled_tree_document(
    *,
    name: str,
    title: str,
    result: Any,
    path: Iterable[int] | None,
    node_text: Callable[[int], str],
    channel_text: Callable[[int, int], str | None],
    label_color: str,
    legend: list[LegendItem],
) -> str:
    """Rendu commun aux étiquetages portés par un arbre couvrant (arbre, préfixe)."""
    graph = result.graph
    nodes = [] if path is None else list(path)
    hops = path_hops(nodes, PATH_COLOR)
    warn_unknown_steps(graph, nodes, hops)
    source, target = (nodes[0], nodes[-1]) if nodes else (None, None)
    visited = set(nodes)

    body = []
    for node in graph.nodes:
        attrs = {"label": f"{node}\n{node_text(node)}"}
        if node in visited:
            attrs["penwidth"] = PATH_WIDTH
        body.append(node_line(node, attrs | endpoint_attrs(node, source, target)))

    for u, v in graph.edges:
        in_tree = result.tree.is_tree_edge(u, v)
        attrs = {
            "color": TREE_EDGE if in_tree else NEUTRAL_EDGE,
            "style": "solid" if in_tree else "dashed",
            "penwidth": 1.5 if in_tree else 1.0,
            "len": LABELED_LENGTH,
            "taillabel": channel_text(u, v),
            "headlabel": channel_text(v, u),
            "labelfontcolor": label_color,
        }
        body += edge_lines(u, v, attrs, hops)

    if nodes:
        title = f"{title} : {source} → {target}"
        legend = legend + _endpoint_legend()
        legend.append(LegendItem(_describe_path(nodes), PATH_COLOR, SOLID))
    return document(name, body, title, legend)


# --- Clustering -------------------------------------------------------------


def export_clustering_dot(result: Any) -> str:
    """Affiche les clusters, leurs arbres internes et les valeurs alpha et distance."""
    graph = result.graph
    styles = cluster_styles(result.clusterheads)

    body = []
    for node in graph.nodes:
        alpha = result.alpha.get(node, "?")
        text = f"{node}\nα={alpha} d={result.dist_to_ch.get(node, '?')}"
        body.append(node_line(node, _cluster_node_attrs(result, styles, node, text)))
    for u, v in graph.edges:
        body += edge_lines(u, v, _cluster_edge_attrs(result, styles, u, v))

    legend = [
        LegendItem("double cercle : clusterhead", sample="◎"),
        LegendItem("lien parent → enfant dans le cluster", "#2F7FC1", SOLID),
        LegendItem("autre arête interne au cluster", NEUTRAL_EDGE, SOLID),
        LegendItem("arête entre deux clusters", NEUTRAL_EDGE, DASHED),
        LegendItem("valeur alpha, distance au clusterhead", sample="α, d"),
    ]
    count = len(result.clusterheads)
    title = f"Clustering (k={result.k}) : {count} cluster{'s' if count > 1 else ''}"
    return document("Clustering", body, title, legend)


def _cluster_node_attrs(
    clustering: Any, styles: Mapping[int, Any], node: int, text: str
) -> dict[str, Any]:
    """Style d'un sommet : fond et contour de son cluster, double cercle si CH."""
    attrs: dict[str, Any] = {"label": text}
    style = styles.get(clustering.cluster_of.get(node))
    if style is not None:
        attrs |= {"fillcolor": style.fill, "color": style.border, "penwidth": 1.5}
    if node in styles:
        attrs["shape"] = "doublecircle"
    return attrs


def _cluster_edge_attrs(
    clustering: Any, styles: Mapping[int, Any], u: int, v: int
) -> dict[str, Any]:
    """Style d'une arête : arbre du cluster, interne au cluster ou inter-cluster."""
    head = clustering.cluster_of.get(u)
    if head is None or head != clustering.cluster_of.get(v):
        return {"color": NEUTRAL_EDGE, "style": "dashed", "len": CLUSTER_LENGTH}
    parent = clustering.cluster_parent
    if head in styles and (parent.get(u) == v or parent.get(v) == u):
        return {"color": styles[head].border, "penwidth": 2.0, "len": PLAIN_LENGTH}
    return {"color": NEUTRAL_EDGE, "len": PLAIN_LENGTH}


# --- Routage hiérarchique ---------------------------------------------------


def export_hierarchical_route_dot(
    clustering: Any,
    path: Any | None = None,
    *,
    cluster_labelings: Mapping[int, Any] | None = None,
) -> str:
    """Affiche un routage hiérarchique en trois phases colorées et orientées.

    Phase 1 (source vers son clusterhead) : vert.
    Phase 2 (entre les clusterheads) : rouge.
    Phase 3 (clusterhead destination vers destination) : bleu.

    Args:
        clustering: `ClusteringResult` à afficher.
        path: `HierarchicalPath` à surligner ; aucun si None.
        cluster_labelings: Facultatif. Étiquetage arbre interne de chaque
            cluster, `{clusterhead: TreeLabelingResult}`, avec les identifiants
            de sommets d'origine. Ajoute les labels `L:x` et les intervalles.
            Avec un chemin, seuls les clusters source et destination montrent
            leurs intervalles, car eux seuls routent par intervalles.
    """
    graph = clustering.graph
    labelings = cluster_labelings or {}
    styles = cluster_styles(clustering.clusterheads)
    phases = [] if path is None else [path.phase1, path.phase2, path.phase3]
    hops = [
        hop
        for phase, color in zip(phases, PHASE_COLORS)
        for hop in path_hops(phase, color)
    ]
    source, target = (None, None) if path is None else (path.src, path.dst)
    visited = {source, target}.union(*phases)
    if path is not None:
        warn_unknown_steps(graph, visited, hops)

    body = []
    for node in graph.nodes:
        text = f"{node}\n{_level_text(clustering, labelings, node)}"
        attrs = _cluster_node_attrs(clustering, styles, node, text)
        if node in visited:
            attrs["penwidth"] = PATH_WIDTH
        body.append(node_line(node, attrs | endpoint_attrs(node, source, target)))

    detailed = set(labelings) if path is None else {path.ch_src, path.ch_dst}
    for u, v in graph.edges:
        body += _route_edge_lines(clustering, labelings, detailed, hops, u, v)

    title = "Routage hiérarchique"
    if path is not None:
        title += f" : {source} → {target}"
    return document(
        "HierarchicalRouting", body, title, _route_legend(path, bool(labelings))
    )


def _level_text(clustering: Any, labelings: Mapping[int, Any], node: int) -> str:
    """Label interne au cluster (s'il est connu) et distance au clusterhead."""
    distance = f"d={clustering.dist_to_ch.get(node, '?')}"
    labeling = labelings.get(clustering.cluster_of.get(node))
    level = None if labeling is None else labeling.node_labels.get(node)
    return distance if level is None else f"L:{level} {distance}"


def _route_edge_lines(
    clustering: Any,
    labelings: Mapping[int, Any],
    detailed: set[int],
    hops: Sequence[Hop],
    u: int,
    v: int,
) -> list[str]:
    """Arête du routage, annotée si son cluster est étiqueté et détaillé."""
    head = clustering.cluster_of.get(u)
    internal = head is not None and head == clustering.cluster_of.get(v)
    attrs: dict[str, Any] = {
        "color": NEUTRAL_EDGE,
        "style": "solid" if internal else "dashed",
        "len": CLUSTER_LENGTH,
    }
    if internal and head in detailed and head in labelings:
        attrs |= {
            "len": LABELED_LENGTH,
            "taillabel": _interval_text(labelings[head], u, v),
            "headlabel": _interval_text(labelings[head], v, u),
            "labelfontcolor": ANNOTATION_COLOR,
        }
    return edge_lines(u, v, attrs, hops)


def _route_legend(path: Any | None, labeled: bool) -> list[LegendItem]:
    """Légende du routage ; les trois phases ne figurent qu'avec un chemin."""
    legend = []
    if path is not None:
        legend += _endpoint_legend()
        for number, (phase, color) in enumerate(
            zip((path.phase1, path.phase2, path.phase3), PHASE_COLORS), start=1
        ):
            text = f"phase {number} : {_describe_path(phase)}"
            legend.append(LegendItem(text, color, SOLID))
    legend += [
        LegendItem("arête interne à un cluster", NEUTRAL_EDGE, SOLID),
        LegendItem("arête entre deux clusters", NEUTRAL_EDGE, DASHED),
        LegendItem("double cercle : clusterhead", sample="◎"),
        LegendItem("distance au clusterhead", sample="d"),
    ]
    if labeled:
        legend += [
            LegendItem("label dans le cluster", sample="L:x"),
            LegendItem("canal a, intervalle sortant", ANNOTATION_COLOR, "[a, b)"),
        ]
    return legend


# --- Textes de légende ------------------------------------------------------


def _endpoint_legend() -> list[LegendItem]:
    return [
        LegendItem("source", SOURCE_COLOR),
        LegendItem("destination", TARGET_COLOR),
    ]


def _describe_path(nodes: Sequence[int]) -> str:
    """Décrit un chemin, replié sur plusieurs lignes s'il est long."""
    if len(nodes) < 2:
        return f"{nodes[0]} (aucun saut)" if nodes else "aucun saut"
    return textwrap.fill(" → ".join(map(str, nodes)), width=_LEGEND_WIDTH)
