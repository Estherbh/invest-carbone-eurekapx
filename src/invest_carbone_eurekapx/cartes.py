"""Cartes et graphiques (francais) a partir des resultats InVEST Carbon."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import rasterio  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from rasterio.enums import Resampling  # noqa: E402

POLICE = "Segoe UI" if any(f.name == "Segoe UI" for f in font_manager.fontManager.ttflist) else "DejaVu Sans"
plt.rcParams.update({
    "font.family": POLICE, "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#b9b4a8", "axes.labelcolor": "#4a4a44", "xtick.color": "#6b6b63", "ytick.color": "#6b6b63",
    "figure.facecolor": "#fbf9f4", "axes.facecolor": "#fbf9f4", "savefig.facecolor": "#fbf9f4",
})
ENCRE, ENCRE2, FOND, VIDE = "#1f2a24", "#6b6b63", "#fbf9f4", "#e9e5da"
VERT_FONCE, ORANGE = "#0f4a2a", "#e0632e"
VERTS = LinearSegmentedColormap.from_list("stock", ["#eef3e2", "#b9d68f", "#6fae4f", "#2f7d3b", "#0f4a2a", "#06291a"])
PERTES = LinearSegmentedColormap.from_list("pertes", ["#fbe3c8", "#f4a259", "#e0632e", "#b3261e", "#5e0b0b"])
SOURCE_BIO = "biomasse ESA CCI 2020"  # remplace par modele.py selon la source utilisee


def _sources():
    return (f"Sources : InVEST Carbon ; Hansen Global Forest Change v1.13 ; {SOURCE_BIO} ; sols SoilGrids 2.0 ; "
            "limite © les contributeurs d'OpenStreetMap.")


def _pied(ax, auteur, date):
    ax.text(0, -0.04, _sources(), transform=ax.transAxes, fontsize=7.5, color=ENCRE2)
    ax.text(0, -0.075, f"Réalisation : {auteur}, {date}", transform=ax.transAxes, fontsize=8.5, color=ENCRE,
            fontweight="bold")


def _habiller(ax, limite, titre, sous_titre, auteur, date):
    limite.boundary.plot(ax=ax, color=ENCRE, linewidth=0.8)
    ax.set_axis_off()
    ax.set_title(titre, loc="left", fontsize=16, fontweight="bold", color=ENCRE, pad=26)
    ax.text(0, 1.015, sous_titre, transform=ax.transAxes, fontsize=10.5, color=ENCRE2)
    ax.annotate("N", xy=(0.04, 0.97), xytext=(0.04, 0.86), xycoords="axes fraction", ha="center",
                fontsize=11, fontweight="bold", color=ENCRE, arrowprops=dict(arrowstyle="-|>", color=ENCRE, lw=1.4))
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    largeur = x1 - x0
    choix = [k for k in (1, 2, 5, 10, 20, 50, 100, 200, 500) if k * 1000 <= largeur * 0.25] or [1]
    km = choix[-1]
    bx, by = x0 + largeur * 0.04, y0 + (y1 - y0) * 0.03
    ax.plot([bx, bx + km * 1000], [by, by], color=ENCRE, lw=3, solid_capstyle="butt")
    ax.text(bx + km * 500, by + (y1 - y0) * 0.015, f"{km} km", ha="center", fontsize=9, color=ENCRE)
    _pied(ax, auteur, date)


def _barre(fig, im, ax, libelle):
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=9, colors=ENCRE2)
    cb.set_label(libelle, fontsize=10, color=ENCRE2)


def _enregistrer(fig, chemin):
    fig.savefig(chemin, dpi=170, bbox_inches="tight")
    plt.close(fig)
    return Path(chemin)


def _lire_moyenne(chemin, max_px=1600):
    with rasterio.open(chemin) as f:
        k = max(1, int(np.ceil(max(f.width, f.height) / max_px)))
        arr = f.read(1, out_shape=(f.height // k, f.width // k), resampling=Resampling.average,
                     masked=True).astype("float64")
        return arr, (f.bounds.left, f.bounds.right, f.bounds.bottom, f.bounds.top), f.crs


def _lire_pertes(chemin, max_px=1400):
    """Perte maximale par bloc : les petites coupes restent visibles."""
    with rasterio.open(chemin) as f:
        a = f.read(1).astype("float32")
        nd, b, crs = f.nodata, f.bounds, f.crs
    perte = np.where(np.isnan(a) | (a == nd), 0, -a) if nd is not None else np.where(np.isnan(a), 0, -a)
    perte[perte < 0] = 0
    k = max(1, int(np.ceil(max(perte.shape) / max_px)))
    h, w = perte.shape[0] // k, perte.shape[1] // k
    bloc = perte[:h * k, :w * k].reshape(h, k, w, k).max(axis=(1, 3))
    dx, dy = (b.right - b.left) / a.shape[1], (b.top - b.bottom) / a.shape[0]
    ext = (b.left, b.left + w * k * dx, b.top - h * k * dy, b.top)
    return np.ma.masked_less_equal(bloc, 0.5), ext, crs


def total(chemin):
    """Total en tonnes de carbone (InVEST donne des t C / ha)."""
    s = 0.0
    with rasterio.open(chemin) as f:
        ha = abs(f.transform.a * f.transform.e) / 1e4
        for _, w in f.block_windows(1):
            a = f.read(1, window=w, masked=True)
            if a.count():
                s += float(a.sum())
    return s * ha


def carte_stock(chemin, limite, nom, an, auteur, date, sortie):
    arr, ext, crs = _lire_moyenne(chemin)
    lim = limite.to_crs(crs)
    v = np.ma.masked_less_equal(arr, 0)
    fig, ax = plt.subplots(figsize=(9, 9))
    im = ax.imshow(v, extent=ext, cmap=VERTS, vmin=float(np.percentile(v.compressed(), 1)) * 0.85,
                   vmax=float(np.percentile(v.compressed(), 99)), interpolation="nearest")
    _habiller(ax, lim, f"Carbone stocké, {nom} ({an})",
              "Tonnes de carbone par hectare (arbres, racines, sol, bois mort)", auteur, date)
    _barre(fig, im, ax, "t C / ha")
    return _enregistrer(fig, sortie)


def carte_pertes(chemin, limite, nom, an0, an1, auteur, date, sortie):
    perte, ext, crs = _lire_pertes(chemin)
    lim = limite.to_crs(crs)
    fig, ax = plt.subplots(figsize=(9, 9))
    lim.plot(ax=ax, color=VIDE, linewidth=0, zorder=1)
    vmax = float(np.percentile(perte.compressed(), 95)) if perte.count() else 1.0
    im = ax.imshow(perte, extent=ext, cmap=PERTES, vmin=0, vmax=vmax, interpolation="nearest", zorder=2)
    _habiller(ax, lim, f"Carbone perdu, {nom} ({an0} à {an1})",
              "Zones où la forêt a été coupée ; couleur = tonnes de carbone perdues par hectare", auteur, date)
    _barre(fig, im, ax, "t C / ha perdues")
    return _enregistrer(fig, sortie)


def graphique_annuel(csv, nom, auteur, date, sortie):
    df = pd.read_csv(csv)
    fig, ax = plt.subplots(figsize=(10, 4.6))
    milliers = df.hectares_perdus.max() >= 1000
    div, unite = (1000, "milliers d'hectares") if milliers else (1, "hectares")
    ax.bar(df.annee, df.hectares_perdus / div, color=ORANGE, width=0.72)
    ax.set_ylabel(unite)
    ax.grid(axis="y", color="#e4dfd2", linewidth=0.8)
    ax.set_axisbelow(True)
    if df.hectares_perdus.max() > 0:
        pic = df.loc[df.hectares_perdus.idxmax()]
        ax.annotate(f"{pic.hectares_perdus:,.0f} ha en {int(pic.annee)}".replace(",", " "),
                    xy=(pic.annee, pic.hectares_perdus / div), xytext=(0, 8), textcoords="offset points",
                    ha="center", fontsize=10, color=ENCRE)
    ax.set_title(f"Forêt perdue chaque année, {nom}", loc="left", fontsize=15, fontweight="bold", color=ENCRE, pad=22)
    ax.text(0, 1.03, "Surface de couvert arboré perdue (Hansen Global Forest Change, 30 m)", transform=ax.transAxes,
            fontsize=10, color=ENCRE2)
    ax.set_xticks(df.annee[::1 if len(df) <= 12 else 2])
    ax.text(0, -0.2, f"Réalisation : {auteur}, {date}", transform=ax.transAxes, fontsize=8.5, color=ENCRE,
            fontweight="bold")
    return _enregistrer(fig, sortie)


def carte_situation(zones, pays, titre, auteur, date, sortie):
    """zones : liste de (GeoDataFrame, nom court) ; pays : contour(s) du ou des pays, ou None."""
    import geopandas as gpd
    tout = gpd.GeoDataFrame(geometry=[g.geometry.union_all() for g, _ in zones], crs="EPSG:4326")
    fond = pays if pays is not None else tout
    crs = fond.estimate_utm_crs()
    fig, ax = plt.subplots(figsize=(9, 9))
    f = fond.to_crs(crs)
    if pays is not None:
        f.plot(ax=ax, color="#ece7da", edgecolor=ENCRE, linewidth=1.0)
        sous = ", ".join(dict.fromkeys(pays["nom"].tolist()))
    else:
        sous = ""
    x0, y0, x1, y1 = f.total_bounds
    for g, court in zones:
        z = g.to_crs(crs)
        z.plot(ax=ax, color=ORANGE, edgecolor=ENCRE, linewidth=0.8)
        if len(zones) > 1:
            c = z.geometry.union_all().representative_point()
            dx = 0.12 * (x1 - x0) * (1 if c.x < (x0 + x1) / 2 else -1)
            ax.annotate(court, xy=(c.x, c.y), xytext=(c.x - dx, c.y + 0.06 * (y1 - y0)), fontsize=12,
                        fontweight="bold", color=ENCRE, ha="center",
                        arrowprops=dict(arrowstyle="-", color=ENCRE, lw=0.9))
    _habiller(ax, f, f"Situation : {titre}", sous, auteur, date)
    return _enregistrer(fig, sortie)
