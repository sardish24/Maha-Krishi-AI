"""Figures for the report, poster and slides, generated from the database (python scripts/make_figures.py).

District boundaries: data/reference/boundaries/gujarat.json (TopoJSON, 33 districts, from
github.com/guneetnarula/indian-district-boundaries, MIT licence; for visualisation). For printed maps replace
it with the Survey of India boundary file (onlinemaps.surveyofindia.gov.in) - same district names.
Output: docs/figures/*.png (300 dpi) and docs/figures/monsoon_2024.gif (animation).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PatchCollection  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon  # noqa: E402

from agri.storage import db  # noqa: E402
from agri.tools.location_resolver.core import LocationResolver  # noqa: E402

OUT = ROOT / "docs" / "figures"
REGION_COLOURS = {"Kutch": "#c9b28a", "Saurashtra": "#e3c77b", "North Gujarat": "#9cc3a0",
                  "Central Gujarat": "#8fb8d8", "South Gujarat": "#b9a3d0"}
plt.rcParams.update({"font.family": "Calibri", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False})


# ------------------------------------------------------------------ TopoJSON -> polygons
def districts(conn) -> dict[str, list]:
    """location_id -> list of polygons (lists of lon/lat) decoded from the TopoJSON."""
    topo = json.loads((ROOT / "data/reference/boundaries/gujarat.json").read_text(encoding="utf-8"))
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
    for geometry in topo["objects"]["gujarat"]["geometries"]:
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


BOUNDARY_NOTE = ("District boundaries: DataMeet/Narula 2019 (visualisation only; "
                 "official boundaries: Survey of India)")


# ------------------------------------------------------------------ figures
def fig_study_area(conn, shapes):
    regions = {r["location_id"]: r["region"] for r in conn.execute("SELECT location_id, region FROM locations WHERE level='district'")}
    counts = {r["location_id"]: r["n"] for r in conn.execute(
        "SELECT location_id, COUNT(*) n FROM observations WHERE location_id LIKE 'D%' GROUP BY 1")}
    fig, ax = plt.subplots(figsize=(8, 6.5))
    patches, colours = [], []
    for location, polygons in shapes.items():
        for polygon in polygons:
            patches.append(Polygon(polygon, closed=True, facecolor=REGION_COLOURS.get(regions.get(location), "#ddd"),
                                   edgecolor="#555555", linewidth=0.5))
    for p in patches:
        ax.add_patch(p)
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    for row in conn.execute("SELECT location_id, name, latitude, longitude FROM locations WHERE level='district' AND latitude IS NOT NULL"):
        ax.plot(row["longitude"], row["latitude"], "o", ms=3, color="#7a1f1f")
        ax.annotate(f"{row['name']}\n{counts.get(row['location_id'], 0):,}", (row["longitude"], row["latitude"]),
                    xytext=(0, 4), textcoords="offset points", fontsize=5.8, ha="center")
    handles = [plt.Line2D([0], [0], marker="s", ls="", color=c, ms=10, label=r) for r, c in REGION_COLOURS.items()]
    ax.legend(handles=handles, loc="lower left", fontsize=8, frameon=False, title="Region")
    ax.set_title("Gujarat: 33 districts by region, with headquarters and number of stored facts", fontsize=11)
    note(ax, BOUNDARY_NOTE + ". Points: district HQs (GJ14). Labels: facts per district in the knowledge base.")
    fig.savefig(OUT / "fig1_study_area.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def monsoon_totals(conn, year):
    return {r["location_id"]: r["mm"] for r in conn.execute(
        """SELECT location_id, SUM(value) mm FROM facts WHERE source_id='GJ13' AND variable='rainfall'
           AND location_level='district' AND period_start >= ? AND period_end <= ? GROUP BY location_id""",
        (f"{year}-06-01", f"{year}-09-30"))}


def fig_monsoon_maps(conn, shapes):
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    for ax, year in zip(axes, (2023, 2024)):
        draw_map(ax, shapes, monsoon_totals(conn, year), cmap="Blues", label="mm", vmin=300, vmax=1700)
        ax.set_title(f"Monsoon rainfall, June-September {year}", fontsize=11)
    note(axes[0], "Source: Open-Meteo ERA5 daily reanalysis (GJ13) at district HQs, summed. " + BOUNDARY_NOTE)
    fig.savefig(OUT / "fig4_monsoon_rainfall_maps.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_rain_vs_groundnut(conn, shapes):
    rows = [dict(r) for r in conn.execute(open(ROOT / "db/sample_queries.yaml", encoding="utf-8").read().split("id: Q07")[1]
                                          .split("sql: |")[1].split("- id: Q08")[0].replace("\n      ", "\n"))]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5), gridspec_kw={"width_ratios": [1, 1.1]})
    xs = [r["monsoon_rain_mm"] for r in rows]
    ys = [r["groundnut_yield_kg_ha"] for r in rows]
    sizes = [r["groundnut_area_ha"] / 800 for r in rows]
    ax1.scatter(xs, ys, s=sizes, alpha=0.6, color="#b5651d", edgecolor="#5a3210")
    for r in rows:
        ax1.annotate(r["district"], (r["monsoon_rain_mm"], r["groundnut_yield_kg_ha"]), fontsize=7, xytext=(4, 3),
                     textcoords="offset points")
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    r_value = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (
        (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5)
    ax1.set_xlabel("Monsoon rainfall June-September 2023 (mm, ERA5)")
    ax1.set_ylabel("Kharif groundnut yield 2023-24 (kg/ha, DAG)")
    ax1.set_title(f"12 main groundnut districts (area ≥ 50,000 ha): Pearson r = {r_value:.2f}, n = {n}", fontsize=10)
    yields = {r["location_id"]: r["value"] for r in conn.execute(
        """SELECT location_id, value FROM facts WHERE source_id='GJ01' AND crop='Groundnut' AND variable='yield'
           AND period_raw='2023-24 Kharif' AND location_level='district' AND value > 0""")}
    draw_map(ax2, shapes, yields, cmap="YlOrBr", label="kg/ha")
    ax2.set_title("Kharif groundnut yield 2023-24 by district", fontsize=11)
    note(ax2, "Sources: DAG workbooks (GJ01), Open-Meteo ERA5 (GJ13). Bubble size = groundnut area. " + BOUNDARY_NOTE)
    fig.savefig(OUT / "fig5_rain_vs_groundnut.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    return {"pearson_r": round(r_value, 3), "n": n}


def fig_drought(conn, shapes):
    """Spatio-temporal finding: 2018 drought vs 2019, rainfall (GJ10) and Kharif groundnut output (GJ01)."""
    rain = {y: {r[0]: r[1] for r in conn.execute(
        "SELECT location_id, value FROM facts WHERE source_id='GJ10' AND variable='rainfall' AND period_raw=? "
        "AND location_level='district'", (y,))} for y in ("2018", "2019")}

    def production(period):
        return {r[0]: r[1] for r in conn.execute(
            "SELECT location_id, value FROM facts WHERE source_id='GJ01' AND location_level='district' AND crop='Groundnut' "
            "AND period_raw=? AND variable='production'", (period,))}
    p18, p19 = production("2018-19 Kharif"), production("2019-20 Kharif")
    micro = {r[0]: r[1] for r in conn.execute(
        """SELECT m.location_id, 100.0 * m.value / n.value FROM facts m JOIN facts n ON m.location_id = n.location_id
           WHERE m.source_id='GJ10' AND n.source_id='GJ10' AND m.variable='micro_irrigation_area' AND m.granularity='range'
           AND n.variable='net_area_sown' AND m.location_level='district'""")}
    names = {r[0]: r[1] for r in conn.execute("SELECT location_id, name FROM locations WHERE level='district'")}
    main = [k for k in p19 if p19[k] >= 50000 and k in p18 and k in rain["2018"]]
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(20, 5.5), gridspec_kw={"width_ratios": [1, 1, 1.05], "wspace": 0.75})
    draw_map(ax1, shapes, rain["2018"], cmap="RdYlBu", label="mm", vmin=100, vmax=2000)
    ax1.set_title("Annual rainfall 2018 (drought year)", fontsize=11)
    ratio = {k: 100 * p18[k] / p19[k] for k in main}
    draw_map(ax2, shapes, ratio, cmap="RdYlGn", label="% of 2019-20 output", vmin=0, vmax=120)
    ax2.set_title("Kharif groundnut output 2018-19\nas % of 2019-20 (districts ≥ 50,000 t)", fontsize=11)
    order = sorted(main, key=lambda k: rain["2018"][k], reverse=True)
    ys = range(len(order))
    ax3.barh([y + 0.2 for y in ys], [p18[k] / 1e5 for k in order], 0.4, color="#d95f02", label="2018-19 (drought)")
    ax3.barh([y - 0.2 for y in ys], [p19[k] / 1e5 for k in order], 0.4, color="#1b9e77", label="2019-20")
    labels = [f"{names[k]}  ({rain['2018'][k]:.0f} -> {rain['2019'][k]:.0f} mm"
              + (f"; MI {micro[k]:.0f}%)" if k in micro else ")") for k in order]
    ax3.set_yticks(list(ys), labels, fontsize=7.5)
    ax3.set_xlabel("Kharif groundnut production (lakh t)")
    ax3.set_title("Main groundnut districts, driest 2018 at the bottom\n(rain 2018 -> 2019; MI = micro-irrigated share of net sown area)", fontsize=9)
    ax3.legend(frameon=False, fontsize=8, loc="lower right")
    fig.text(0.01, 0.01, "Sources: DES district profile 2019, table 7 rainfall and table 8 micro irrigation (GJ10); "
             "DAG area-production-yield workbooks (GJ01). " + BOUNDARY_NOTE, fontsize=7, color="#555555")
    fig.savefig(OUT / "fig5_drought_2018_groundnut.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    sau = [k for k in main if k in rain["2018"] and conn.execute("SELECT region FROM locations WHERE location_id=?", (k,)).fetchone()[0] == "Saurashtra"]
    return {"saurashtra_districts": len(sau),
            "saurashtra_rain_2018_mm": round(sum(rain["2018"][k] for k in sau) / len(sau)),
            "saurashtra_rain_2019_mm": round(sum(rain["2019"][k] for k in sau) / len(sau)),
            "saurashtra_groundnut_2018_19_lakh_t": round(sum(p18[k] for k in sau) / 1e5, 1),
            "saurashtra_groundnut_2019_20_lakh_t": round(sum(p19[k] for k in sau) / 1e5, 1),
            "banaskantha": {"rain_2018": rain["2018"].get("D441"), "rain_2019": rain["2019"].get("D441"),
                            "groundnut_2018_19_t": round(p18.get("D441", 0)), "groundnut_2019_20_t": round(p19.get("D441", 0)),
                            "micro_irrigation_share_pct": round(micro.get("D441", 0), 1)}}


def fig_drought_maps(conn, shapes):
    """Slide version of the drought finding: the two maps only."""
    rain = {r[0]: r[1] for r in conn.execute("SELECT location_id, value FROM facts WHERE source_id='GJ10' "
                                             "AND variable='rainfall' AND period_raw='2018' AND location_level='district'")}

    def production(period):
        return {r[0]: r[1] for r in conn.execute(
            "SELECT location_id, value FROM facts WHERE source_id='GJ01' AND location_level='district' "
            "AND crop='Groundnut' AND period_raw=? AND variable='production'", (period,))}
    p18, p19 = production("2018-19 Kharif"), production("2019-20 Kharif")
    ratio = {k: 100 * p18[k] / p19[k] for k in p19 if p19[k] >= 50000 and k in p18}
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={"wspace": 0.05})
    draw_map(a, shapes, rain, cmap="RdYlBu", label="mm", vmin=100, vmax=2000)
    a.set_title("Annual rainfall 2018 (drought year)", fontsize=12)
    draw_map(b, shapes, ratio, cmap="RdYlGn", label="% of 2019-20", vmin=0, vmax=120)
    b.set_title("Groundnut output 2018-19 as % of 2019-20", fontsize=12)
    fig.text(0.02, 0.02, "Sources: GJ10 table 7 (rainfall), GJ01 (production). Grey: < 50,000 t groundnut. "
             + BOUNDARY_NOTE, fontsize=7, color="#555")
    fig.savefig(OUT / "fig5_drought_maps.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def fig_crop_trends(conn):
    crops = ["Total Wheat", "Total Groundnut", "Total Cotton (Lint)", "Total Bajra", "Total Rice", "Cumin"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for crop in crops:
        rows = conn.execute("""SELECT period_raw, value FROM facts WHERE source_id='GJ01' AND location_level='state'
                               AND crop=? AND variable='area' ORDER BY period_start""", (crop,)).fetchall()
        if rows:
            ax.plot([r["period_raw"].split()[0] for r in rows], [r["value"] / 1e5 for r in rows], marker="o", label=crop.replace("Total ", ""))
    ax.set_ylabel("Area (lakh ha)")
    ax.set_title("Gujarat state crop area by agricultural year (DAG workbooks, GJ01)", fontsize=11)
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
    for y, text in ((4.0, "Document agent\nPDF, OCR, HTML"), (2.65, "Tabular agent\nExcel, CSV"), (1.3, "Web/API agent\nOpen-Meteo, IMD")):
        box(ax, (4.1, y - 0.35), 1.8, 0.75, text, "#cfe3cf")
        arrow(ax, (3.6, 2.65), (4.1, y))
    box(ax, (6.3, 3.6), 1.7, 0.75, "Verified profiles\n(fixed code)", "#e6e6e6")
    box(ax, (6.3, 2.3), 1.7, 0.75, "LLM extractor\nQwen2.5-1.5B + LoRA", "#f3c9b5")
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


def animation_monsoon(conn, shapes):
    """Weekly rainfall over the 2024 monsoon, one frame per week (GIF for the slides)."""
    from matplotlib.animation import FuncAnimation, PillowWriter
    weeks = [r[0] for r in conn.execute("""SELECT DISTINCT strftime('%Y-%W', period_start) FROM facts WHERE source_id='GJ13'
                                          AND period_start BETWEEN '2024-06-01' AND '2024-09-30' ORDER BY 1""")]
    fig, ax = plt.subplots(figsize=(6, 5))

    def frame(i):
        ax.clear()
        week = weeks[i]
        values = {r["location_id"]: r["mm"] for r in conn.execute(
            """SELECT location_id, SUM(value) mm FROM facts WHERE source_id='GJ13' AND variable='rainfall'
               AND location_level='district' AND strftime('%Y-%W', period_start)=? GROUP BY 1""", (week,))}
        draw_map(ax, shapes, values, cmap="Blues", vmin=0, vmax=300)
        start = conn.execute("SELECT MIN(period_start) FROM facts WHERE source_id='GJ13' AND strftime('%Y-%W', period_start)=?",
                             (week,)).fetchone()[0]
        ax.set_title(f"Weekly rainfall from {start} (mm, 0-300+)", fontsize=11)

    anim = FuncAnimation(fig, frame, frames=len(weeks))
    anim.save(OUT / "monsoon_2024.gif", writer=PillowWriter(fps=2), dpi=110)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    conn = db.connect(None, read_only=True)
    shapes = districts(conn)
    missing = [k for k in shapes if k is None]
    print(f"{len(shapes)} district shapes ({len(missing)} unmatched)")
    fig_study_area(conn, shapes)
    fig_architecture()
    fig_er()
    fig_monsoon_maps(conn, shapes)
    stats = {"rain_vs_yield_2023": fig_rain_vs_groundnut(conn, shapes), "drought_2018": fig_drought(conn, shapes)}
    fig_drought_maps(conn, shapes)
    fig_crop_trends(conn)
    if (ROOT / "eval/phase3_metrics.csv").exists() and (ROOT / "eval/adapter_comparison.csv").exists():
        fig_results()
    animation_monsoon(conn, shapes)
    (OUT / "figure_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print("figures:", sorted(p.name for p in OUT.iterdir()), stats)


if __name__ == "__main__":
    main()
