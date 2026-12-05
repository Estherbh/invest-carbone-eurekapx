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
    about=gettext("Donnez le nom d'une ou plusieurs zones (parc, province, territoire). Le modèle télécharge les "
                  "données satellites gratuites, lance InVEST Carbon et produit les cartes et un rapport PDF en "
                  "français."),
    input_field_order=[
        ["workspace_dir", "results_suffix"],
        ["nom_zone", "limite_zone"],
        ["annee_debut", "annee_fin", "auteur"]],
    inputs=[
        spec.WORKSPACE,
        spec.SUFFIX,
        spec.N_WORKERS,
        spec.StringInput(
            id="nom_zone",
            name=gettext("Nom de la zone (ou plusieurs, séparées par des virgules)"),
            about=gettext("Exemple : Parc national de Kahuzi-Biega. Pour comparer plusieurs zones dans un seul "
                          "rapport, séparez-les par des virgules : Upemba, Salonga, Virunga (5 zones au plus). "
                          "Les fautes de frappe sont tolérées.")),
        spec.VectorInput(
            id="limite_zone",
            name=gettext("Fichier de limite (facultatif)"),
            about=gettext("Laissez vide : la limite est trouvée toute seule. Remplissez seulement si vous avez "
                          "votre propre limite (shapefile ou geojson), pour une seule zone."),
            required=False,
            geometry_types={"POLYGON", "MULTIPOLYGON"},
            fields=[]),
        spec.IntegerInput(
            id="annee_debut",
            name=gettext("Année de début (2000 à 2023)"),
            about=gettext("Le début de la période étudiée. Mettez 2000 pour la période la plus longue. Exemple : "
                          "début 2022 et fin 2024 pour les pertes de 2023 et 2024."),
            expression="(value >= 2000) & (value <= 2023)"),
        spec.IntegerInput(
            id="annee_fin",
            name=gettext("Année de fin (2001 à 2024)"),
            about=gettext("La fin de la période étudiée, après l'année de début. Mettez 2024 pour aller le plus "
                          "loin possible."),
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


NOMS_FR = {1: "Forêt dense", 2: "Forêt claire ou mosaïque", 3: "Savane, champs, villages", 4: "Eau",
           5: "Forêt dense coupée", 6: "Forêt claire coupée"}


def _regles(fin):
    return {1: "Les arbres couvrent au moins 60 % du sol en 2000.",
            2: "Les arbres couvrent de 30 à 60 % du sol en 2000.",
            3: "Les arbres couvrent moins de 30 % du sol.",
            4: "Lacs et rivières vus par le satellite. Aucun carbone compté.",
            5: f"Forêt dense en 2000, coupée entre 2001 et {fin}.",
            6: f"Forêt claire en 2000, coupée entre 2001 et {fin}."}


def nom_court(nom):
    """« Parc national de la Salonga » devient « Salonga »."""
    court = re.sub(r"^(parc national|parc|réserve de faune|réserve naturelle|réserve|aire protégée|domaine de "
                   r"chasse|province|territoire|ville|district|région)\s+(de la |de l'|des |du |de |d'|à |aux )?", "",
                   nom.strip(), flags=re.I)
    court = re.sub(r"^l'", "", court)
    return (court[:1].upper() + court[1:]) if court else nom


def _slug(nom):
    return re.sub(r"[^A-Za-z0-9]+", "_", nom).strip("_").lower() or "zone"


def analyser_zone(nom_saisi, limite_fichier, wz, debut, fin, auteur, date, numero, total):
    """Toute l'analyse d'une zone. Renvoie le dictionnaire de resultats pour le rapport."""
    etiquette = f"Zone {numero} sur {total}" if total > 1 else "Zone"
    don = wz / "donnees"
    don.mkdir(parents=True, exist_ok=True)
    (wz / "cartes").mkdir(exist_ok=True)

    LOGGER.info("%s, étape 1 sur 5 : limite de « %s »", etiquette, nom_saisi)
    code_pays = ""
    if limite_fichier:
        zone = gpd.read_file(limite_fichier).to_crs("EPSG:4326")
        nom = nom_saisi
        zone = gpd.GeoDataFrame({"nom": [nom]}, geometry=[zone.geometry.union_all()], crs="EPSG:4326")
    else:
        zone, code_pays, nom = donnees.chercher_limite(nom_saisi)
    zone.to_file(don / "limite.geojson", driver="GeoJSON")

    LOGGER.info("%s, étape 2 sur 5 : carte de la forêt et des coupes (Hansen)", etiquette)
    classes, annee = donnees.preparer_foret(zone, don, debut, fin)

    LOGGER.info("%s, étape 3 sur 5 : carbone par classe (biomasse et sols)", etiquette)
    tab, source_bio = donnees.calibrer(don, fin, classes, annee)
    cartes.SOURCE_BIO = {"esa": "biomasse ESA CCI 2020", "whrc": "biomasse WHRC / GFW 2000"}[source_bio]
    del classes, annee

    LOGGER.info("%s, étape 4 sur 5 : calcul InVEST Carbon", etiquette)
    inv = wz / "invest_carbon"
    carbon.execute({
        "workspace_dir": str(inv), "results_suffix": "", "n_workers": -1,
        "lulc_bas_path": str(don / f"occupation_sol_{debut}.tif"),
        "lulc_alt_path": str(don / f"occupation_sol_{fin}.tif"),
        "carbon_pools_path": str(don / "reservoirs_carbone.csv"),
        "calc_sequestration": True, "lulc_bas_year": debut, "lulc_alt_year": fin, "do_valuation": False})
    s0 = cartes.total(inv / "c_storage_bas.tif")
    s1 = cartes.total(inv / "c_storage_alt.tif")
    perte = s0 - s1

    LOGGER.info("%s, étape 5 sur 5 : cartes", etiquette)
    court = nom_court(nom)
    carte_stock = cartes.carte_stock(inv / "c_storage_alt.tif", zone, nom, fin, auteur, date,
                                     wz / "cartes" / f"{_slug(court)}_1_carbone_stocke.png")
    carte_pertes = cartes.carte_pertes(inv / "c_change_bas_alt.tif", zone, nom, debut, fin, auteur, date,
                                       wz / "cartes" / f"{_slug(court)}_2_carbone_perdu.png")
    graphique = cartes.graphique_annuel(don / "pertes_annuelles.csv", nom, auteur, date,
                                        wz / "cartes" / f"{_slug(court)}_3_pertes_annuelles.png")

    sf0, sf1 = _surfaces(don / f"occupation_sol_{debut}.tif"), _surfaces(don / f"occupation_sol_{fin}.tif")
    terre = sum(v for k, v in sf0.items() if k != 4)
    df = pd.read_csv(don / "pertes_annuelles.csv")
    ha_perdus = float(df.hectares_perdus.sum())
    t = tab.set_index("lucode")
    t["total"] = t[["C_above", "C_below", "C_soil", "C_dead"]].sum(axis=1)
    part = {k: sf0.get(k, 0) / terre * 100 if terre else 0 for k in (1, 2, 3)}
    foret0 = sf0.get(1, 0) + sf0.get(2, 0)
    coupe = max(sf1.get(5, 0) + sf1.get(6, 0) - sf0.get(5, 0) - sf0.get(6, 0), 0)
    pct = perte / s0 * 100 if s0 else 0

    essentiel = [
        f"En {debut}, la zone étudiée gardait environ {_auto(s0 / 1e6)} millions de tonnes de carbone dans ses arbres, "
        f"ses racines, son bois mort et son sol. En {fin}, il en reste {_auto(s1 / 1e6)} millions.",
        f"La perte est de {_auto(perte / 1e6)} millions de tonnes de carbone, soit {_fmt(pct)} % du stock de départ. "
        f"Partie dans l'air, elle représente {_auto(perte * 44 / 12 / 1e6)} millions de tonnes de CO₂.",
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
        f"En moyenne, chaque hectare de terre gardait {_fmt(s0 / terre if terre else 0, 0)} tonnes de carbone en "
        f"{debut}.",
    ]
    mi = (debut + 1 + fin) // 2
    avant = float(df[df.annee <= mi].hectares_perdus.sum()) / max(mi - debut, 1)
    apres = float(df[df.annee > mi].hectares_perdus.sum()) / max(fin - mi, 1)
    pic = df.loc[df.hectares_perdus.idxmax()] if ha_perdus > 0 else None
    if fin - debut < 4:
        tendance = ""
    elif apres > avant * 1.2:
        tendance = (f"Les pertes s'accélèrent : environ {_fmt(avant, 0)} hectares par an de {debut + 1} à {mi}, puis "
                    f"{_fmt(apres, 0)} hectares par an de {mi + 1} à {fin}.")
    elif apres < avant * 0.8:
        tendance = (f"Les pertes ralentissent : environ {_fmt(avant, 0)} hectares par an de {debut + 1} à {mi}, puis "
                    f"{_fmt(apres, 0)} hectares par an de {mi + 1} à {fin}.")
    else:
        tendance = f"Les pertes sont assez régulières depuis {debut + 1}."
    dense_pct = max(sf1.get(5, 0) - sf0.get(5, 0), 0) / coupe * 100 if coupe else 0
    pertes = [
        f"De {debut + 1} à {fin}, {_fmt(ha_perdus, 0)} hectares de couvert arboré ont été perdus"
        + (f", avec un pic de {_fmt(pic.hectares_perdus, 0)} hectares en {int(pic.annee)}." if pic is not None
           else "."),
        (f"{_fmt(dense_pct, 0)} % de la forêt coupée était de la forêt dense. " if coupe else "")
        + (f"Au total, {_fmt(coupe / foret0 * 100)} % de la forêt de {debut} a été coupée. " if foret0 else "")
        + tendance,
    ]
    retenir = (f"La zone a perdu {_auto(perte / 1e6)} millions de tonnes de carbone de {debut} à {fin}, soit "
               f"{_fmt(pct)} % de son stock. " + tendance)
    presentes = [k for k in range(1, 7) if sf1.get(k, 0) > 0 or sf0.get(k, 0) > 0]
    return dict(
        nom=nom, court=court, zone=zone, code_pays=code_pays, source_bio=source_bio,
        s0=s0, s1=s1, perte=perte, ha=ha_perdus,
        f_s0=_auto(s0 / 1e6), f_s1=_auto(s1 / 1e6), f_perte=_auto(perte / 1e6), f_ha=_fmt(ha_perdus, 0),
        f_part=f"{_fmt(pct)} %", f_co2=_auto(perte * 44 / 12 / 1e6),
        essentiel=essentiel, stock=stock, pertes=pertes, retenir=retenir,
        carbone={k: _fmt(t.loc[k, "total"], 0) for k in presentes},
        surface={k: _fmt(sf1.get(k, 0), 0) for k in presentes},
        carte_stock=carte_stock, carte_pertes=carte_pertes, graphique=graphique)


def _liste(noms):
    return noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]


def execute(args):
    args, file_registry, graph = MODEL_SPEC.setup(args)
    graph.close()
    ws = Path(args["workspace_dir"])
    debut, fin = int(args["annee_debut"]), int(args["annee_fin"])
    if debut >= fin:
        raise ValueError("L'année de début doit être avant l'année de fin.")
    auteur = args["auteur"].strip()
    aujourd_hui = datetime.date.today()
    date = f"{MOIS[aujourd_hui.month - 1]} {aujourd_hui.year}"
    saisis = [n.strip() for n in re.split(r"[;,\n]+", args["nom_zone"]) if n.strip()]
    if not saisis:
        raise ValueError("Donnez au moins un nom de zone.")
    if len(saisis) > 5:
        raise ValueError("5 zones au plus dans un même rapport.")
    limite = args.get("limite_zone") if len(saisis) == 1 else None
    if args.get("limite_zone") and len(saisis) > 1:
        LOGGER.warning("Le fichier de limite est ignoré quand plusieurs zones sont demandées.")

    zones = []
    for i, nom in enumerate(saisis, 1):
        zones.append(analyser_zone(nom, limite, ws / "zones" / f"{i}_{_slug(nom)}", debut, fin, auteur, date, i,
                                   len(saisis)))

    LOGGER.info("Rapport PDF")
    plusieurs = len(zones) > 1
    titre = _liste([z["court"] for z in zones]) if plusieurs else zones[0]["nom"]
    codes = list(dict.fromkeys(z["code_pays"] for z in zones if z["code_pays"]))
    contours = [c for c in (donnees.chercher_pays(code) for code in codes) if c is not None]
    pays = pd.concat(contours, ignore_index=True) if contours else None
    situation = cartes.carte_situation([(z["zone"], z["court"]) for z in zones], pays, titre, auteur, date,
                                       file_registry["carte_situation"])
    sources = {z["source_bio"] for z in zones}
    textes = {"esa": "d'une carte satellite de la biomasse (Agence spatiale européenne, 2020)",
              "whrc": "d'une carte satellite de la biomasse (Woods Hole Research Center et Global Forest Watch, 2000), "
                      "car le serveur de l'Agence spatiale européenne ne répondait pas"}
    refs = {"esa": "ESA Climate Change Initiative, Biomass v7.0 (2020).",
            "whrc": "Woods Hole Research Center, biomasse aérienne 2000 (Global Forest Watch)."}
    s0 = sum(z["s0"] for z in zones)
    perte = sum(z["perte"] for z in zones)
    commun = dict(
        titre=titre, auteur=auteur, date=date, an0=debut, an1=fin, situation=situation,
        sous_titre=(f"Combien de carbone ces {len(zones)} zones gardent, et combien elles ont perdu de {debut} à {fin}."
                    if plusieurs else f"Combien de carbone cette zone garde, et combien elle a perdu de {debut} à {fin}."),
        f_s0=_auto(s0 / 1e6), f_perte=_auto(perte / 1e6), f_ha=_fmt(sum(z["ha"] for z in zones), 0),
        bio_texte=" ; pour certaines zones, ".join(textes[k] for k in sorted(sources)),
        bio_source=" ".join(refs[k] for k in sorted(sources)),
        bio_an=" et ".join(sorted({"esa": "2020", "whrc": "2000"}[k] for k in sources)),
        classes=[(k, NOMS_FR[k], _regles(fin)[k]) for k in range(1, 7)])
    rapport_pdf.creer_pdf(file_registry["rapport"], commun, zones)
    LOGGER.info("Terminé. Rapport : %s", file_registry["rapport"])
    livrer(titre, file_registry["rapport"], [situation] + [x for z in zones for x in
                                                           (z["carte_stock"], z["carte_pertes"], z["graphique"])])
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


def livrer(nom, rapport, images):
    """Copie le rapport et les cartes dans Téléchargements/Carbone <zone>, puis les ouvre."""
    propre = re.sub(r'[<>:"/\\|?*]', " ", nom).strip()
    dest = dossier_telechargements() / f"Carbone {propre}"
    try:
        (dest / "cartes").mkdir(parents=True, exist_ok=True)
        pdf = dest / f"Rapport carbone {propre}.pdf"
        shutil.copy2(rapport, pdf)
        for img in images:
            shutil.copy2(img, dest / "cartes" / Path(img).name)
        LOGGER.info("Rapport et cartes copiés dans : %s", dest)
        if sys.platform == "win32":
            os.startfile(dest)
            os.startfile(pdf)
    except Exception as e:  # la copie est un confort : le rapport reste dans le dossier de travail
        LOGGER.warning("Copie dans Téléchargements impossible : %s", e)


@validation.invest_validator
def validate(args, limit_to=None):
    erreurs = validation.validate(args, MODEL_SPEC)
    try:
        if int(args["annee_debut"]) >= int(args["annee_fin"]):
            erreurs.append((["annee_debut", "annee_fin"], "L'année de début doit être avant l'année de fin."))
    except (KeyError, TypeError, ValueError):
        pass
    return erreurs
