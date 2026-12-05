"""Carbone Eureka.Px : analyse carbone complete d'une zone, du nom de la zone jusqu'au rapport PDF.

1. limite de la zone (OpenStreetMap ou fichier fourni)
2. carte de la foret et des coupes (Hansen, 30 m)
3. carbone mesure par classe (biomasse ESA CCI 2020, sols SoilGrids)
4. calcul InVEST Carbon (stock au debut, a la fin, carbone perdu)
5. cartes avec legende, auteur et sources, puis rapport PDF en francais
"""
import datetime
import logging
import os
import re
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from natcap.invest import carbon, gettext, spec, validation

from . import cartes, donnees, rapport_pdf

LOGGER = logging.getLogger(__name__)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]

MODEL_SPEC = spec.ModelSpec(
    model_id="carbone_eurekapx",
    model_title=gettext("Carbone Eureka.Px (rapport automatique)"),
    module_name=__name__,
    userguide="",
    about=gettext("Donnez le nom d'une zone (parc, province, territoire). Le modèle télécharge les données "
                  "satellites gratuites, lance InVEST Carbon et produit les cartes et un rapport PDF en français."),
    input_field_order=[
        ["workspace_dir", "results_suffix"],
        ["nom_zone", "limite_zone"],
        ["annee_fin", "auteur"]],
    inputs=[
        spec.WORKSPACE,
        spec.SUFFIX,
        spec.N_WORKERS,
        spec.StringInput(
            id="nom_zone",
            name=gettext("Nom de la zone"),
            about=gettext("Exemple : Parc national de Kahuzi-Biega. Le nom sert à trouver la limite dans "
                          "OpenStreetMap et à titrer les cartes.")),
        spec.VectorInput(
            id="limite_zone",
            name=gettext("Fichier de limite (facultatif)"),
            about=gettext("Laissez vide : la limite est trouvée toute seule. Remplissez seulement si vous avez "
                          "votre propre limite (shapefile ou geojson)."),
            required=False,
            geometry_types={"POLYGON", "MULTIPOLYGON"},
            fields=[]),
        spec.IntegerInput(
            id="annee_fin",
            name=gettext("Année de fin (2001 à 2024)"),
            about=gettext("L'analyse va de 2000 à cette année. Mettez 2024 pour la période la plus longue."),
            expression="(value >= 2001) & (value <= 2024)"),
        spec.StringInput(
            id="auteur",
            name=gettext("Auteur des cartes"),
            about=gettext("Votre nom ou celui de votre organisation. Il sera écrit sur chaque carte et dans le "
                          "rapport.")),
    ],
    outputs=[
        spec.FileOutput(id="rapport", path="rapport_carbone.pdf", about=gettext("Rapport PDF en français")),
        spec.FileOutput(id="carte_situation", path="cartes/0_situation.png", about=gettext("Carte de situation")),
        spec.FileOutput(id="carte_stock", path="cartes/1_carbone_stocke.png", about=gettext("Carbone stocké")),
        spec.FileOutput(id="carte_pertes", path="cartes/2_carbone_perdu.png", about=gettext("Carbone perdu")),
        spec.FileOutput(id="graphique", path="cartes/3_pertes_annuelles.png",
                        about=gettext("Forêt perdue chaque année")),
        spec.TASKGRAPH_CACHE,
    ],
)


def _fmt(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def _auto(x):
    return _fmt(x, 0 if abs(x) >= 100 else 1 if abs(x) >= 10 else 2)


def _surfaces(chemin):
    with rasterio.open(chemin) as f:
        a = f.read(1)
        ha = abs(f.transform.a * f.transform.e) / 1e4
    c, n = np.unique(a[a > 0], return_counts=True)
    return dict(zip(c.tolist(), (n * ha).tolist()))


def execute(args):
    args, file_registry, graph = MODEL_SPEC.setup(args)
    graph.close()
    ws = Path(args["workspace_dir"])
    don = ws / "donnees"
    don.mkdir(parents=True, exist_ok=True)
    fin = int(args["annee_fin"])
    nom = args["nom_zone"].strip()
    auteur = args["auteur"].strip()
    aujourd_hui = datetime.date.today()
    date = f"{MOIS[aujourd_hui.month - 1]} {aujourd_hui.year}"

    # 1. limite
    LOGGER.info("Étape 1 sur 5 : limite de la zone")
    pays = None
    if args.get("limite_zone"):
        zone = gpd.read_file(args["limite_zone"]).to_crs("EPSG:4326")
        zone = gpd.GeoDataFrame({"nom": [nom]}, geometry=[zone.geometry.union_all()], crs="EPSG:4326")
    else:
        zone, code_pays, nom = donnees.chercher_limite(nom)
        pays = donnees.chercher_pays(code_pays)
    zone.to_file(don / "limite.geojson", driver="GeoJSON")

    # 2. foret
    LOGGER.info("Étape 2 sur 5 : carte de la forêt et des coupes (Hansen)")
    classes, annee = donnees.preparer_foret(zone, don, fin)

    # 3. carbone par classe
    LOGGER.info("Étape 3 sur 5 : carbone par classe (biomasse et sols)")
    tab, source_bio = donnees.calibrer(don, fin, classes, annee)
    cartes.SOURCE_BIO = {"esa": "biomasse ESA CCI 2020", "whrc": "biomasse WHRC / GFW 2000"}[source_bio]
    bio_texte = {"esa": "d'une carte satellite de la biomasse (Agence spatiale européenne, 2020)",
                 "whrc": "d'une carte satellite de la biomasse (Woods Hole Research Center et Global Forest Watch, "
                         "2000), car le serveur de l'Agence spatiale européenne ne répondait pas"}[source_bio]
    bio_source = {"esa": "ESA Climate Change Initiative, Biomass v7.0 (2020).",
                  "whrc": "Woods Hole Research Center, biomasse aérienne 2000 (Global Forest Watch)."}[source_bio]
    bio_an = {"esa": "2020", "whrc": "2000"}[source_bio]
    del classes, annee

    # 4. InVEST Carbon
    LOGGER.info("Étape 4 sur 5 : calcul InVEST Carbon")
    inv = ws / "invest_carbon"
    carbon.execute({
        "workspace_dir": str(inv), "results_suffix": "", "n_workers": -1,
        "lulc_bas_path": str(don / "occupation_sol_2000.tif"),
        "lulc_alt_path": str(don / f"occupation_sol_{fin}.tif"),
        "carbon_pools_path": str(don / "reservoirs_carbone.csv"),
        "calc_sequestration": True, "lulc_bas_year": 2000, "lulc_alt_year": fin, "do_valuation": False})
    s0 = cartes.total(inv / "c_storage_bas.tif")
    s1 = cartes.total(inv / "c_storage_alt.tif")
    perte = s0 - s1

    # 5. cartes et rapport
    LOGGER.info("Étape 5 sur 5 : cartes et rapport PDF")
    f = file_registry
    cartes.carte_situation(zone, pays, nom, auteur, date, f["carte_situation"])
    cartes.carte_stock(inv / "c_storage_alt.tif", zone, nom, fin, auteur, date, f["carte_stock"])
    cartes.carte_pertes(inv / "c_change_bas_alt.tif", zone, nom, 2000, fin, auteur, date, f["carte_pertes"])
    cartes.graphique_annuel(don / "pertes_annuelles.csv", nom, auteur, date, f["graphique"])

    sf0, sf1 = _surfaces(don / "occupation_sol_2000.tif"), _surfaces(don / f"occupation_sol_{fin}.tif")
    terre = sum(v for k, v in sf0.items() if k != 4)
    df = pd.read_csv(don / "pertes_annuelles.csv")
    ha_perdus = float(df.hectares_perdus.sum())
    t = tab.set_index("lucode")
    t["total"] = t[["C_above", "C_below", "C_soil", "C_dead"]].sum(axis=1)
    part = {k: sf0.get(k, 0) / terre * 100 if terre else 0 for k in (1, 2, 3)}
    foret0 = sf0.get(1, 0) + sf0.get(2, 0)
    coupe = sf1.get(5, 0) + sf1.get(6, 0)

    essentiel = [
        f"En 2000, la zone étudiée gardait environ {_auto(s0 / 1e6)} millions de tonnes de carbone dans ses arbres, ses "
        f"racines, son bois mort et son sol. En {fin}, il en reste {_auto(s1 / 1e6)} millions.",
        f"La perte est de {_auto(perte / 1e6)} millions de tonnes de carbone, soit {_fmt(perte / s0 * 100 if s0 else 0)} % "
        f"du stock de départ. Partie dans l'air, elle représente {_auto(perte * 44 / 12 / 1e6)} millions de "
        f"tonnes de CO₂.",
    ]
    type_dom = max((1, 2, 3), key=lambda k: part[k])
    noms_dom = {1: "la forêt dense", 2: "la forêt claire ou en mosaïque", 3: "la savane, les champs et les villages"}
    stock = [
        f"Le terrain est dominé par {noms_dom[type_dom]} ({_fmt(part[type_dom], 0)} % des terres). La forêt dense "
        f"couvre {_fmt(part[1], 0)} % des terres, la forêt claire {_fmt(part[2], 0)} %, la savane, les champs et "
        f"les villages {_fmt(part[3], 0)} %.",
        f"Les zones vert foncé gardent le plus de carbone : jusqu'à {_fmt(t.loc[1, 'total'], 0)} tonnes par hectare "
        f"dans la forêt dense. Les zones vert clair en gardent moins : environ {_fmt(t.loc[3, 'total'], 0)} tonnes "
        f"par hectare dans la savane et les champs.",
        f"En moyenne, chaque hectare de terre gardait {_fmt(s0 / terre if terre else 0, 0)} tonnes de carbone en 2000.",
    ]
    avant = float(df[df.annee <= 2012].hectares_perdus.sum())
    apres = float(df[df.annee > 2012].hectares_perdus.sum())
    pic = df.loc[df.hectares_perdus.idxmax()] if ha_perdus > 0 else None
    if fin <= 2012:
        tendance = ""
    elif apres > avant * 1.2:
        tendance = (f"Les pertes s'accélèrent : {_fmt(avant, 0)} hectares de 2001 à 2012, puis {_fmt(apres, 0)} "
                    f"hectares de 2013 à {fin}.")
    elif apres < avant * 0.8:
        tendance = (f"Les pertes ralentissent : {_fmt(avant, 0)} hectares de 2001 à 2012, puis {_fmt(apres, 0)} "
                    f"hectares de 2013 à {fin}.")
    else:
        tendance = f"Les pertes sont assez régulières depuis 2001."
    dense_pct = sf1.get(5, 0) / coupe * 100 if coupe else 0
    pertes = [
        f"De 2001 à {fin}, {_fmt(ha_perdus, 0)} hectares de couvert arboré ont été perdus"
        + (f", avec un pic de {_fmt(pic.hectares_perdus, 0)} hectares en {int(pic.annee)}." if pic is not None else "."),
        (f"{_fmt(dense_pct, 0)} % de la forêt coupée était de la forêt dense. " if coupe else "")
        + (f"Au total, {_fmt(coupe / foret0 * 100 if foret0 else 0)} % de la forêt de 2000 a été coupée. " if foret0 else "")
        + tendance,
    ]
    retenir = (f"La zone a perdu {_auto(perte / 1e6)} millions de tonnes de carbone de 2000 à {fin}, soit "
               f"{_fmt(perte / s0 * 100 if s0 else 0)} % de son stock. " + tendance)

    regles = {1: "Les arbres couvrent au moins 60 % du sol en 2000.",
              2: "Les arbres couvrent de 30 à 60 % du sol en 2000.",
              3: "Les arbres couvrent moins de 30 % du sol.",
              4: "Lacs et rivières vus par le satellite. Aucun carbone compté.",
              5: f"Forêt dense en 2000, coupée entre 2001 et {fin}.",
              6: f"Forêt claire en 2000, coupée entre 2001 et {fin}."}
    noms_fr = {1: "Forêt dense", 2: "Forêt claire ou mosaïque", 3: "Savane, champs, villages", 4: "Eau",
               5: "Forêt dense coupée", 6: "Forêt claire coupée"}
    lignes = [((noms_fr[k], regles[k]), _fmt(t.loc[k, "total"], 0), _fmt(sf1.get(k, 0), 0))
              for k in range(1, 7) if sf1.get(k, 0) > 0 or sf0.get(k, 0) > 0]

    rapport_pdf.creer_pdf(f["rapport"], dict(
        nom=nom, auteur=auteur, date=date, an0=2000, an1=fin, bio_texte=bio_texte, bio_source=bio_source,
        bio_an=bio_an,
        f_s0=_auto(s0 / 1e6), f_perte=_auto(perte / 1e6), f_ha=_fmt(ha_perdus, 0),
        essentiel=essentiel, stock=stock, pertes=pertes, retenir=retenir, classes=lignes,
        situation=f["carte_situation"], carte_stock=f["carte_stock"], carte_pertes=f["carte_pertes"],
        graphique=f["graphique"]))
    LOGGER.info("Terminé. Rapport : %s", f["rapport"])
    livrer(nom, f)
    return file_registry.registry


def dossier_telechargements():
    """Dossier Téléchargements de l'utilisateur (même s'il a été déplacé, par exemple dans OneDrive)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

            g = GUID(0x374DE290, 0x123F, 0x4565, (ctypes.c_ubyte * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            chemin = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(chemin)) == 0:
                d = Path(chemin.value)
                ctypes.windll.ole32.CoTaskMemFree(chemin)
                return d
        except Exception:
            pass
    return Path.home() / "Downloads"


def livrer(nom, f):
    """Copie le rapport et les cartes dans Téléchargements/Carbone <zone>, puis les ouvre."""
    propre = re.sub(r'[<>:"/\\|?*]', " ", nom).strip()
    dest = dossier_telechargements() / f"Carbone {propre}"
    try:
        (dest / "cartes").mkdir(parents=True, exist_ok=True)
        pdf = dest / f"Rapport carbone {propre}.pdf"
        shutil.copy2(f["rapport"], pdf)
        for cle in ("carte_situation", "carte_stock", "carte_pertes", "graphique"):
            shutil.copy2(f[cle], dest / "cartes" / Path(f[cle]).name)
        LOGGER.info("Rapport et cartes copiés dans : %s", dest)
        if sys.platform == "win32":
            os.startfile(dest)
            os.startfile(pdf)
    except Exception as e:  # la copie est un confort : le rapport reste dans le dossier de travail
        LOGGER.warning("Copie dans Téléchargements impossible : %s", e)


@validation.invest_validator
def validate(args, limit_to=None):
    return validation.validate(args, MODEL_SPEC)
