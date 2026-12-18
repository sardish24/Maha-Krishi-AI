"""Figures generated from the database (python scripts/make_figures.py).

District boundaries: the TopoJSON named by `reference_files.boundaries` in the state profile.
TODO(data): no boundary file is supplied yet; map figures are skipped until it is, and data figures
are skipped until the database holds the matching observations.
Output: docs/figures/*.png (300 dpi).
"""
from __future__ import annotations

import csv
import json
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.collections import PatchCollection  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon  # noqa: E402

from agri import config  # noqa: E402
from agri.storage import db  # noqa: E402
from agri.tools.location_resolver.core import LocationResolver  # noqa: E402

OUT = ROOT / "docs" / "figures"
PALETTE = ["#c9b28a", "#e3c77b", "#9cc3a0", "#8fb8d8", "#b9a3d0", "#e3a39b", "#a9cfc9", "#d0c98f"]
FONTS = ("Noto Sans Devanagari", "Nirmala UI")     # both shape Devanagari (matplotlib >= 3.11)


def devanagari_font() -> str:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in FONTS:
        if name in installed:
            return name
    warnings.warn(f"No Devanagari font installed ({', '.join(FONTS)}); Marathi labels will not render")
    return "DejaVu Sans"


plt.rcParams.update({"font.family": [devanagari_font(), "DejaVu Sans"], "font.size": 11,
                     "axes.spines.top": False, "axes.spines.right": False})


# ------------------------------------------------------------------ TopoJSON -> polygons
def districts(conn) -> dict[str, list]:
    """location_id -> list of polygons (lists of lon/lat) decoded from the TopoJSON."""
    topo = json.loads(config.reference_path("boundaries").read_text(encoding="utf-8"))
    scale, translate = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for arc in topo["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append((x * scale[0] + translate[0], y * scale[1] + translate[1]))
        arcs.append(points)

    def ring(indices):
        points = []
        for i in indices:
            arc = arcs[i] if i >= 0 else list(reversed(arcs[~i]))
            points.extend(arc if not points else arc[1:])
        return points

    resolver, shapes = LocationResolver(conn), {}
    for geometry in next(iter(topo["objects"].values()))["geometries"]:
        location = resolver.resolve(geometry["properties"]["district"])["location_id"]
        polygons = geometry["arcs"] if geometry["type"] == "MultiPolygon" else [geometry["arcs"]]
        shapes[location] = [ring(polygon[0]) for polygon in polygons]
    return shapes


def draw_map(ax, shapes, values: dict, cmap="YlGnBu", label="", vmin=None, vmax=None, edge="#555555"):
    patches, colours = [], []
    for location, polygons in shapes.items():
        for polygon in polygons:
            patches.append(Polygon(polygon, closed=True))
            colours.append(values.get(location, float("nan")))
    collection = PatchCollection(patches, cmap=cmap, edgecolor=edge, linewidth=0.5)
    collection.set_array(colours)
    if vmin is not None:
        collection.set_clim(vmin, vmax)
    collection.cmap.set_bad("#eeeeee")
    ax.add_collection(collection)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    if label:
        bar = plt.colorbar(collection, ax=ax, shrink=0.6, pad=0.01)
        bar.set_label(label)
    return collection


def label_districts(ax, conn, names=None):
    for row in conn.execute("SELECT name, latitude, longitude FROM locations WHERE level='district' AND latitude IS NOT NULL"):
        if names is None or row["name"] in names:
            ax.annotate(row["name"], (row["longitude"], row["latitude"]), fontsize=6.5, ha="center", va="center",
                        color="#222222")


def note(ax, text):
    ax.text(0.0, -0.02, text, transform=ax.transAxes, fontsize=7, color="#555555", va="top")


# ------------------------------------------------------------------ figures
def fig_study_area(conn, shapes):
    regions = {r["location_id"]: r["region"] for r in conn.execute(
        "SELECT location_id, region FROM locations WHERE level='district'")}
    colours = {name: PALETTE[i % len(PALETTE)] for i, name in enumerate(sorted({r for r in regions.values() if r}))}
    counts = {r["location_id"]: r["n"] for r in conn.execute(
        "SELECT location_id, COUNT(*) n FROM observations WHERE location_id LIKE 'D%' GROUP BY 1")}
    fig, ax = plt.subplots(figsize=(8, 6.5))
    for location, polygons in shapes.items():
        for polygon in polygons:
            ax.add_patch(Polygon(polygon, closed=True, facecolor=colours.get(regions.get(location), "#dddddd"),
                                 edgecolor="#555555", linewidth=0.5))
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    for row in conn.execute("SELECT location_id, name, latitude, longitude FROM locations "
                            "WHERE level='district' AND latitude IS NOT NULL"):
        ax.plot(row["longitude"], row["latitude"], "o", ms=3, color="#7a1f1f")
        ax.annotate(f"{row['name']}\n{counts.get(row['location_id'], 0):,}", (row["longitude"], row["latitude"]),
                    xytext=(0, 4), textcoords="offset points", fontsize=5.8, ha="center")
    handles = [plt.Line2D([0], [0], marker="s", ls="", color=c, ms=10, label=r) for r, c in colours.items()]
    if handles:
        ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=False, title="Region")
    state = config.state_profile()["state"]["name"]
    ax.set_title(f"{state}: districts, headquarters and number of stored facts", fontsize=11)
    fig.savefig(OUT / "fig1_study_area.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_crop_trends(conn, limit: int = 6):
    """State area by agricultural year for the crops with the most state rows."""
    crops = [r[0] for r in conn.execute(
        """SELECT crop FROM facts WHERE location_level='state' AND variable='area' AND crop!='missing'
           GROUP BY crop ORDER BY COUNT(*) DESC, crop LIMIT ?""", (limit,))]
    if not crops:
        print("fig6 skipped: no state-level area observations")
        return
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for crop in crops:
        rows = conn.execute("""SELECT period_raw, value FROM facts WHERE location_level='state'
                               AND crop=? AND variable='area' ORDER BY period_start""", (crop,)).fetchall()
        ax.plot([r["period_raw"].split()[0] for r in rows], [r["value"] / 1e5 for r in rows], marker="o", label=crop)
    ax.set_ylabel("Area (lakh ha)")
    ax.set_title(f"{config.state_profile()['state']['name']} state crop area by agricultural year", fontsize=11)
    ax.legend(frameon=False, fontsize=8, ncol=3)
    fig.savefig(OUT / "fig6_crop_area_trends.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_results():
    metrics = list(csv.DictReader((ROOT / "eval/phase3_metrics.csv").open(encoding="utf-8")))
    agents = [m for m in metrics if m["metric_id"] == "M3" and not m["scope"].startswith(("group:", "macro"))]
    adapter = [r for r in csv.DictReader((ROOT / "eval/adapter_comparison.csv").open(encoding="utf-8")) if r["scope"] != "all"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    names = [a["scope"].replace("_agent", "") for a in agents]
    values = [float(a["value"]) for a in agents]
    bars = ax1.bar(names, values, color="#2e6b3a")
    for bar, a in zip(bars, agents):
        ax1.annotate(f"{float(a['value']):.2f}\nn={a['n_cases']}", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                     ha="center", va="bottom", fontsize=8)
    ax1.set_ylim(0, 1.15)
    ax1.set_ylabel("Field-level F1 (held-out)")
    ax1.set_title("Extraction F1 by agent", fontsize=11)
    groups = sorted({r["scope"] for r in adapter})
    width = 0.38
    for i, mode in enumerate(("base", "adapter")):
        vals = [float(next(r for r in adapter if r["scope"] == g and r["mode"] == mode)["f1"] or 0) for g in groups]
        xs = [k + (i - 0.5) * width for k in range(len(groups))]
        ax2.bar(xs, vals, width, label="Qwen2.5-1.5B base" if mode == "base" else "+ LoRA adapter",
                color="#bbbbbb" if mode == "base" else "#b5651d")
        for x, v in zip(xs, vals):
            ax2.annotate(f"{v:.2f}", (x, v), ha="center", va="bottom", fontsize=8)
    counts = {g: next(r for r in adapter if r["scope"] == g)["n_examples"] for g in groups}
    ax2.set_xticks(range(len(groups)), [f"{g.replace('_', ' ')}\nn={counts[g]}" for g in groups], fontsize=8)
    ax2.set_ylim(0, 1.15)
    ax2.set_title("Base vs adapter, same held-out examples", fontsize=11)
    ax2.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "fig7_results.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def box(ax, xy, w, h, text, colour):
    ax.add_patch(FancyBboxPatch(xy, w, h, boxstyle="round,pad=0.02", facecolor=colour, edgecolor="#333333", linewidth=0.8))
    ax.text(xy[0] + w / 2, xy[1] + h / 2, text, ha="center", va="center", fontsize=8)


def arrow(ax, a, b):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", color="#333333", lw=1))


def fig_architecture():
    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 5.2)
    ax.axis("off")
    box(ax, (0.1, 2.2), 1.5, 0.9, "Inputs\nfile / URL / API", "#f2f2f2")
    box(ax, (2.0, 2.2), 1.6, 0.9, "Supervisor\nidentify, fetch,\nroute, hand off", "#f6d9a8")
    for y, text in ((4.0, "Document agent\nPDF, OCR, HTML"), (2.65, "Tabular agent\nExcel, CSV"), (1.3, "Web/API agent\nOpen-Meteo, reports")):
        box(ax, (4.1, y - 0.35), 1.8, 0.75, text, "#cfe3cf")
        arrow(ax, (3.6, 2.65), (4.1, y))
    box(ax, (6.3, 3.6), 1.7, 0.75, "Verified profiles\n(fixed code)", "#e6e6e6")
    box(ax, (6.3, 2.3), 1.7, 0.75, "LLM extractor\nQwen2.5 (Ollama)", "#f3c9b5")
    box(ax, (6.3, 1.0), 1.7, 0.75, "LLM column mapping\nQwen2.5-7B", "#f3c9b5")
    for y in (4.0, 2.65, 1.3):
        arrow(ax, (5.9, y), (6.3, 3.95 if y == 4.0 else 2.65 if y == 2.65 else 1.35))
    box(ax, (8.4, 2.9), 1.2, 0.8, "Spatial agent\nLGD codes", "#cfe3cf")
    box(ax, (8.4, 1.7), 1.2, 0.8, "Validation\ngrounding,\nunits, ranges", "#e6e6e6")
    box(ax, (9.85, 1.7), 1.05, 2.0, "SQLite\nknowledge\nbase\n+ provenance", "#d6e4f0")
    for y in (3.95, 2.65, 1.35):
        arrow(ax, (8.0, y), (8.4, 3.3))
    arrow(ax, (9.0, 2.9), (9.0, 2.5))
    arrow(ax, (9.6, 2.1), (9.85, 2.5))
    box(ax, (8.0, 4.3), 2.9, 0.65, "Query agent (Qwen2.5-7B tool calling):\nread-only SQL, places, provenance", "#f3c9b5")
    arrow(ax, (10.3, 4.3), (10.3, 3.7))
    ax.text(0.1, 0.35, "Every step is traced (steps table, JSONL, automation log) with who decided it: rule or model.  "
                       "Green: agents · orange: model calls · grey: fixed code", fontsize=8, color="#444444")
    fig.savefig(OUT / "fig2_architecture.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_er():
    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.5)
    ax.axis("off")
    tables = {
        "observations": ((3.8, 1.2), "obs_id PK · fact_key UQ\nsource_id FK · document_id FK\nrun_id FK · location_id FK\nvariable FK · crop · variety\nperiod_raw/start/end · season\nvalue_raw · unit_raw · value · unit\nlocator · page · quote · method"),
        "sources": ((0.2, 3.6), "source_id PK · name · url\nagent · status · licence"),
        "documents": ((0.2, 1.8), "document_id PK (SHA-256)\nsource_id FK · uri · local_path"),
        "source_units": ((0.2, 0.2), "document_id FK · locator PK\ntext · method"),
        "locations": ((7.4, 3.6), "location_id PK · lgd_code UQ\nlevel · parent_id FK\nregion · lat · lon"),
        "location_aliases": ((7.4, 2.3), "alias_key PK\nlocation_id FK"),
        "variables": ((7.4, 1.0), "variable PK · dimension\nunit · min · max"),
        "runs": ((3.8, 4.3), "run_id PK · status · counts\nmanual_note"),
        "steps": ((6.0, 4.6), "run_id FK · seq PK\nagent · kind · decided_by"),
    }
    for name, ((x, y), body) in tables.items():
        h = 0.32 + 0.2 * body.count("\n") + 0.2
        ax.add_patch(FancyBboxPatch((x, y), 2.2 if name != "observations" else 2.6, h, boxstyle="round,pad=0.02",
                                    facecolor="#f7f7f7", edgecolor="#333333"))
        ax.text(x + 0.08, y + h - 0.18, name, fontsize=9, fontweight="bold")
        ax.text(x + 0.08, y + h - 0.38, body, fontsize=7, va="top")
    for a, b in (((2.4, 4.0), (3.8, 2.6)), ((2.4, 2.2), (3.8, 2.2)), ((1.3, 1.8), (1.3, 1.05)), ((6.4, 2.4), (7.4, 3.9)),
                 ((6.4, 2.0), (7.4, 1.4)), ((8.5, 3.6), (8.5, 3.05)), ((5.0, 3.9), (5.0, 4.3)), ((6.0, 4.75), (5.9, 4.75))):
        arrow(ax, a, b)
    ax.set_title("Knowledge-base schema (main keys; full DDL in Appendix A)", fontsize=11)
    fig.savefig(OUT / "fig3_er_diagram.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    conn = db.connect(None, read_only=True)
    if config.reference_path("boundaries").is_file():
        shapes = districts(conn)
        print(f"{len(shapes)} district shapes")
        fig_study_area(conn, shapes)
    else:
        print("TODO(data): no district boundary file; map figures skipped")
    fig_architecture()
    fig_er()
    fig_crop_trends(conn)
    if (ROOT / "eval/phase3_metrics.csv").exists() and (ROOT / "eval/adapter_comparison.csv").exists():
        fig_results()
    print("figures:", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
