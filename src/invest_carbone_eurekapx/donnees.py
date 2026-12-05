"""Preparation des donnees : limite de la zone, carte de la foret, carbone mesure par classe.

Sources gratuites et sans compte :
- limite : OpenStreetMap (Nominatim) ou fichier fourni par l'utilisateur
- foret et coupes : Hansen Global Forest Change v1.13 (30 m)
- biomasse : ESA CCI Biomass v7.0 (2020, 100 m)
- sol : SoilGrids 2.0 (ISRIC), carbone organique 0 a 30 cm
"""
import difflib
import logging
import math
import re
import unicodedata
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.windows
import requests
from affine import Affine
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds
from scipy.ndimage import uniform_filter
from shapely.geometry import shape

LOGGER = logging.getLogger(__name__)
AGENT = {"User-Agent": "invest-carbone-eurekapx/0.1 (InVEST plugin)"}
HANSEN = ("/vsicurl/https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/"
          "Hansen_GFC-2025-v1.13_{}_{}.tif")
BIOMASSE = ("/vsicurl/https://dap.ceda.ac.uk/neodc/esacci/biomass/data/agb/maps/v7.0/geotiff/2020/"
            "{}_ESACCI-BIOMASS-L4-AGB-MERGED-100m-2020-fv7.0.tif")
SOILGRIDS = "https://maps.isric.org/mapserv?map=/map/ocs.map"
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3", GDAL_HTTP_RETRY_DELAY="2")
# biomasse de secours (Woods Hole / Global Forest Watch, an 2000, 30 m), utilisee si le serveur ESA ne repond pas
WHRC = ("/vsicurl/https://gfw2-data.s3.amazonaws.com/climate/WHRC_biomass/WHRC_V4/Processed/"
        "{}_t_aboveground_biomass_ha_2000.tif")
SOURCES_BIOMASSE = {"esa": "biomasse ESA CCI 2020 (100 m)", "whrc": "biomasse Woods Hole / Global Forest Watch 2000 (30 m)"}
RES = 30
NOMS = {1: "Foret dense", 2: "Foret claire ou mosaique", 3: "Savane champs villages", 4: "Eau",
        5: "Foret dense coupee depuis 2000", 6: "Foret claire coupee depuis 2000"}


# ---------------------------------------------------------------- limite de la zone
PROTEGES = {"national_park", "protected_area", "nature_reserve"}
MOTS_PARC = {"parc", "park", "reserve", "aire", "protegee", "national", "nationale", "naturelle", "domaine", "chasse"}
MOTS_ADMIN = {"province", "territoire", "ville", "district", "region", "commune", "secteur", "chefferie", "pays",
              "departement", "county", "state"}
GENERIQUES = MOTS_PARC | MOTS_ADMIN | {"des", "les", "the", "and", "aux"}


def _simplifier(texte):
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return [m for m in re.split(r"[^a-z0-9]+", t) if len(m) > 2]


def _distinctifs(texte):
    mots = _simplifier(texte)
    return [m for m in mots if m not in GENERIQUES] or mots


def _ressemblance(requete, candidat):
    """Part des mots distinctifs tapes retrouves dans le nom candidat, en tolerant les fautes de frappe."""
    q, c = _distinctifs(requete), _simplifier(candidat)
    if not q or not c:
        return 0.0
    return sum(max(difflib.SequenceMatcher(None, m, n).ratio() for n in c) for m in q) / len(q)


def _candidats(nom):
    """Candidats OpenStreetMap : recherche exacte (Nominatim) et tolerante aux fautes (Photon)."""
    cands = {}
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", headers=AGENT, timeout=60, params=dict(
            q=nom, format="jsonv2", limit=10, namedetails=1))
        r.raise_for_status()
        for x in r.json():
            if x.get("osm_type") in ("relation", "way"):
                cle = x["osm_type"][0].upper() + str(x["osm_id"])
                noms = x.get("namedetails") or {}
                cands[cle] = dict(nom=noms.get("name:fr") or noms.get("name") or x.get("name", ""),
                                  protege=x.get("type") in PROTEGES, admin=x.get("category") == "boundary")
    except Exception as e:
        LOGGER.warning("Recherche Nominatim impossible : %s", e)
    court = " ".join(_distinctifs(nom))
    recherches = [(nom, [("osm_tag", "boundary:national_park"), ("osm_tag", "boundary:protected_area"),
                         ("osm_tag", "leisure:nature_reserve")]), (nom, [])]
    if court and court != " ".join(_simplifier(nom)):
        recherches.append((court, []))
    for texte, filtres in recherches:
        try:
            r = requests.get("https://photon.komoot.io/api/", headers=AGENT, timeout=60,
                             params=[("q", texte), ("limit", "6")] + filtres)
            r.raise_for_status()
            for f in r.json().get("features", []):
                p = f["properties"]
                if p.get("osm_type") in ("R", "W"):
                    cle = p["osm_type"] + str(p["osm_id"])
                    cands.setdefault(cle, dict(nom=p.get("name", ""), protege=p.get("osm_value") in PROTEGES,
                                               admin=p.get("osm_key") == "boundary"))
        except Exception as e:
            LOGGER.warning("Recherche Photon impossible : %s", e)
    return cands


def chercher_limite(nom):
    """Cherche la limite d'une zone (parc, province, territoire...) dans OpenStreetMap.

    Tolere les fautes de frappe et les lettres oubliees. Renvoie (zone, code_pays, nom_officiel).
    """
    cands = _candidats(nom)
    mots = set(_simplifier(nom))
    bonus_parc = 0.2 if mots & MOTS_PARC else 0.05 if not mots & MOTS_ADMIN else 0.0
    bonus_admin = 0.2 if mots & MOTS_ADMIN else 0.02
    classes = sorted(cands.items(), key=lambda kv: _ressemblance(nom, kv[1]["nom"]) + bonus_parc * kv[1]["protege"]
                     + bonus_admin * kv[1]["admin"], reverse=True)
    for cle, c in classes[:5]:
        if _ressemblance(nom, c["nom"]) < 0.75:
            continue
        r = requests.get("https://nominatim.openstreetmap.org/lookup", headers=AGENT, timeout=120, params=dict(
            osm_ids=cle, format="jsonv2", polygon_geojson=1, addressdetails=1, namedetails=1))
        r.raise_for_status()
        res = r.json()
        if not res or res[0].get("geojson", {}).get("type") not in ("Polygon", "MultiPolygon"):
            continue
        res = res[0]
        noms = res.get("namedetails") or {}
        officiel = noms.get("name:fr") or noms.get("name") or nom
        zone = gpd.GeoDataFrame({"nom": [officiel]}, geometry=[shape(res["geojson"])], crs="EPSG:4326")
        pays = (res.get("address") or {}).get("country_code", "")
        LOGGER.info("Zone trouvee dans OpenStreetMap : %s (%s)", officiel, res.get("display_name"))
        return zone, pays, officiel
    raise ValueError(f"Aucune zone trouvee pour '{nom}'. Verifiez le nom (ex. 'Parc national de Kahuzi-Biega') "
                     f"ou fournissez un fichier de limite.")


def chercher_pays(code):
    """Contour simplifie du pays, pour la carte de situation."""
    if not code:
        return None
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", headers=AGENT, timeout=120, params=dict(
            country=code, featureType="country", format="jsonv2", polygon_geojson=1, polygon_threshold=0.01,
            limit=1))
        r.raise_for_status()
        res = r.json()
        if res:
            return gpd.GeoDataFrame({"nom": [res[0].get("name", code)]}, geometry=[shape(res[0]["geojson"])],
                                    crs="EPSG:4326")
    except Exception as e:  # la carte de situation est un bonus
        LOGGER.warning("Contour du pays non trouve : %s", e)
    return None


# ---------------------------------------------------------------- foret (Hansen)
def _tuiles(x0, y0, x1, y1):
    out = []
    for lat in range(math.ceil(y1 / 10) * 10, math.floor(y0 / 10) * 10, -10):
        for lon in range(math.floor(x0 / 10) * 10, math.ceil(x1 / 10) * 10, 10):
            out.append(f"{abs(lat):02d}{'N' if lat >= 0 else 'S'}_{abs(lon):03d}{'E' if lon >= 0 else 'W'}")
    return out


def _lire_hansen(couche, bornes):
    with rasterio.Env(**GDAL_ENV):
        srcs = []
        for t in _tuiles(*bornes):
            try:
                srcs.append(rasterio.open(HANSEN.format(couche, t)))
            except Exception:
                LOGGER.info("Tuile Hansen absente (ocean) : %s", t)
        arr, tr = merge(srcs, bounds=bornes)
        crs = srcs[0].crs
        for s in srcs:
            s.close()
    LOGGER.info("Hansen lu : %s", couche)
    return arr[0], tr, crs


def preparer_foret(zone, don, debut, fin):
    """Cartes d'occupation du sol <debut> et <fin>, annee de perte, pertes annuelles de debut+1 a fin."""
    x0, y0, x1, y1 = zone.total_bounds
    bornes = (x0 - 0.01, y0 - 0.01, x1 + 0.01, y1 + 0.01)
    cy, cx = (y0 + y1) / 2, (x0 + x1) / 2
    utm = f"EPSG:{327 if cy < 0 else 326}{int((cx + 180) / 6) + 1:02d}"

    tc, tr, crs = _lire_hansen("treecover2000", bornes)
    perte, _, _ = _lire_hansen("lossyear", bornes)
    masque, _, _ = _lire_hansen("datamask", bornes)
    dedans = ~geometry_mask(zone.geometry, out_shape=tc.shape, transform=tr)

    c0 = np.full(tc.shape, 3, np.uint8)
    c0[tc >= 30] = 2
    c0[tc >= 60] = 1
    c0[masque == 2] = 4
    c0[~dedans | (masque == 0)] = 0
    perte_ok = (perte > 0) & (perte <= fin - 2000)
    deja = (perte > 0) & (perte <= debut - 2000)
    c1 = c0.copy()
    c1[perte_ok & (c0 == 1)] = 5
    c1[perte_ok & (c0 == 2)] = 6
    cd = c0.copy()
    cd[deja & (c0 == 1)] = 5
    cd[deja & (c0 == 2)] = 6

    lat = tr.f + (np.arange(tc.shape[0]) + 0.5) * tr.e
    aire = (abs(tr.a) * 111320) * (abs(tr.e) * 111320) * np.cos(np.radians(lat)) / 1e4
    poids = np.broadcast_to(aire[:, None], tc.shape)[dedans]
    ha = np.bincount(perte[dedans], weights=poids, minlength=26)[debut - 1999:fin - 1999]
    pd.DataFrame({"annee": range(debut + 1, fin + 1), "hectares_perdus": ha}).to_csv(
        don / "pertes_annuelles.csv", index=False)

    def ecrire(arr, nom):
        dst_tr, w, h = calculate_default_transform(crs, utm, arr.shape[1], arr.shape[0],
                                                   *rasterio.transform.array_bounds(*arr.shape, tr), resolution=RES)
        out = np.zeros((h, w), np.uint8)
        reproject(arr, out, src_transform=tr, src_crs=crs, dst_transform=dst_tr, dst_crs=utm,
                  resampling=Resampling.nearest, src_nodata=0, dst_nodata=0)
        with rasterio.open(don / nom, "w", driver="GTiff", height=h, width=w, count=1, dtype="uint8", crs=utm,
                           transform=dst_tr, nodata=0, compress="deflate", tiled=True) as f:
            f.write(out, 1)
        return out

    ecrire(cd, f"occupation_sol_{debut}.tif")
    classes = ecrire(c1, f"occupation_sol_{fin}.tif")
    annee = ecrire(np.where(dedans & perte_ok, perte, 0).astype(np.uint8), "annee_perte.tif")
    return classes, annee


# ---------------------------------------------------------------- biomasse et sol
def _nom_tuile_biomasse(lat_haut, lon_gauche):
    return f"{'N' if lat_haut >= 0 else 'S'}{abs(lat_haut):02d}{'E' if lon_gauche >= 0 else 'W'}{abs(lon_gauche):03d}"


def _biomasse_esa(bornes, shape_, tr, crs):
    xmin, ymin, xmax, ymax = bornes
    out = np.zeros(shape_, np.float32)
    n = np.zeros(shape_, np.float32)
    with rasterio.Env(**GDAL_ENV):
        for lat in range(math.ceil(ymax / 10) * 10, math.floor(ymin / 10) * 10, -10):
            for lon in range(math.floor(xmin / 10) * 10, math.ceil(xmax / 10) * 10, 10):
                try:
                    src = rasterio.open(BIOMASSE.format(_nom_tuile_biomasse(lat, lon)))
                except Exception:
                    continue
                with src:
                    fen = src.window(max(xmin, lon), max(ymin, lat - 10), min(xmax, lon + 10), min(ymax, lat))
                    fen = fen.round_offsets().round_lengths()
                    if fen.width <= 0 or fen.height <= 0:
                        continue
                    tmp = np.full(shape_, np.nan, np.float32)
                    reproject(src.read(1, window=fen).astype(np.float32), tmp, src_transform=src.window_transform(fen),
                              src_crs=src.crs, dst_transform=tr, dst_crs=crs, resampling=Resampling.average,
                              dst_nodata=np.nan)
                ok = ~np.isnan(tmp)
                out[ok] += tmp[ok]
                n[ok] += 1
    return np.where(n > 0, out / np.maximum(n, 1), np.nan).astype(np.float32)


def _biomasse_whrc(bornes, shape_, tr, crs):
    out = np.zeros(shape_, np.float32)
    n = np.zeros(shape_, np.float32)
    xmin, ymin, xmax, ymax = bornes
    with rasterio.Env(**GDAL_ENV):
        for t in _tuiles(*bornes):
            try:
                src = rasterio.open(WHRC.format(t))
            except Exception:
                continue
            with src:
                fen = src.window(xmin, ymin, xmax, ymax).intersection(
                    rasterio.windows.Window(0, 0, src.width, src.height))
                fen = fen.round_offsets().round_lengths()
                if fen.width <= 0 or fen.height <= 0:
                    continue
                a = src.read(1, window=fen).astype(np.float32)
                tmp = np.full(shape_, np.nan, np.float32)
                reproject(a, tmp, src_transform=src.window_transform(fen), src_crs=src.crs, dst_transform=tr,
                          dst_crs=crs, resampling=Resampling.average, dst_nodata=np.nan)
            ok = ~np.isnan(tmp)
            out[ok] += tmp[ok]
            n[ok] += 1
    return np.where(n > 0, out / np.maximum(n, 1), np.nan).astype(np.float32)


def _biomasse(bornes, shape_, tr, crs, cache):
    """Biomasse ESA CCI 2020 ; si le serveur ESA ne repond pas, biomasse WHRC 2000."""
    for cle, fonction in (("esa", _biomasse_esa), ("whrc", _biomasse_whrc)):
        try:
            out = fonction(bornes, shape_, tr, crs)
            if np.isfinite(out).mean() > 0.5 and np.nanmax(out) > 0:
                LOGGER.info("Biomasse lue : %s", SOURCES_BIOMASSE[cle])
                _ecrire_float(out, tr, crs, cache)
                return out, cle
            LOGGER.warning("Biomasse %s vide, essai de la source suivante", cle)
        except Exception as e:
            LOGGER.warning("Serveur de biomasse %s indisponible (%s), essai de la source suivante", cle, e)
    raise RuntimeError("Aucun serveur de biomasse ne repond. Reessayez plus tard.")


def _sol(bornes, shape_, tr, crs, cache):
    xmin, ymin, xmax, ymax = bornes
    out = np.zeros(shape_, np.float32)
    n = np.zeros(shape_, np.float32)
    pas, y, i = 4.0, ymin, 0
    while y < ymax:
        x = xmin
        while x < xmax:
            r = requests.get(SOILGRIDS, timeout=300, params=[
                ("SERVICE", "WCS"), ("VERSION", "2.0.1"), ("REQUEST", "GetCoverage"),
                ("COVERAGEID", "ocs_0-30cm_mean"), ("FORMAT", "image/tiff"),
                ("SUBSET", f"long({x},{min(x + pas, xmax)})"), ("SUBSET", f"lat({y},{min(y + pas, ymax)})"),
                ("SUBSETTINGCRS", "http://www.opengis.net/def/crs/EPSG/0/4326"),
                ("OUTPUTCRS", "http://www.opengis.net/def/crs/EPSG/0/4326")])
            r.raise_for_status()
            p = cache.with_name(f"sol_morceau_{i}.tif")
            p.write_bytes(r.content)
            with rasterio.open(p) as src:
                a = src.read(1).astype(np.float32)
                if src.nodata is not None:
                    a[a == src.nodata] = np.nan
                a[a <= 0] = np.nan
                tmp = np.full(shape_, np.nan, np.float32)
                reproject(a, tmp, src_transform=src.transform, src_crs=src.crs, dst_transform=tr, dst_crs=crs,
                          resampling=Resampling.average, src_nodata=np.nan, dst_nodata=np.nan)
            p.unlink()
            ok = ~np.isnan(tmp)
            out[ok] += tmp[ok]
            n[ok] += 1
            x += pas
            i += 1
        y += pas
    LOGGER.info("Sol SoilGrids lu")
    out = np.where(n > 0, out / np.maximum(n, 1), np.nan).astype(np.float32)
    _ecrire_float(out, tr, crs, cache)
    return out


def _ecrire_float(arr, tr, crs, chemin):
    with rasterio.open(chemin, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                       dtype="float32", crs=crs, transform=tr, nodata=np.nan, compress="deflate") as f:
        f.write(arr, 1)


def calibrer(don, fin, classes, annee):
    """Tableau carbone (t C / ha) mesure dans la zone pour chaque classe."""
    with rasterio.open(don / f"occupation_sol_{fin}.tif") as f:
        tr, crs = f.transform, f.crs
        bornes = transform_bounds(crs, "EPSG:4326", *f.bounds)
    # biomasse a 90 m environ (k = 3) ou moins fin pour les tres grandes zones
    k = max(3, math.ceil(math.sqrt(classes.size / 30e6)))
    cl = classes[::k, ::k]
    tr_k = tr * Affine.scale(k)
    agb, source_bio = _biomasse(bornes, cl.shape, tr_k, crs, don / "biomasse.tif")
    soc = _sol(bornes, cl.shape, tr_k, crs, don / "carbone_sol.tif")

    def moy(a, m):
        return float(np.nanmean(a[m])) if m.any() and np.any(~np.isnan(a[m])) else 0.0

    def pools(b):
        c = b * 0.47
        return [c, c * (0.24 if b > 125 else 0.37), c * 0.05]

    t = {}
    for code in (1, 2, 3):
        m = cl == code
        b, s = moy(agb, m), moy(soc, m)
        a, r, d = pools(b)
        t[code] = dict(C_above=a, C_below=r, C_soil=s, C_dead=d, pixels=int(m.sum()))
    t[4] = dict(C_above=0, C_below=0, C_soil=0, C_dead=0, pixels=int((cl == 4).sum()))
    ref3 = t[3]

    # foret dense coupee : biomasse 2020 des seules zones entierement coupees avant 2019
    coeur = (classes == 5) & (uniform_filter(((annee >= 1) & (annee <= 18)).astype("float32"), size=5) >= 0.95)
    coeur = coeur[::k, ::k][:cl.shape[0], :cl.shape[1]]
    b5 = moy(agb, coeur)
    b1 = t[1]["C_above"] / 0.47 if t[1]["pixels"] else 0
    if coeur.sum() >= 100 and b5 < 0.7 * b1:
        a, r, d = pools(b5)
        origine5 = "biomasse mesuree dans les zones entierement coupees"
    else:
        a, r, d = ref3["C_above"], ref3["C_below"], ref3["C_dead"]
        origine5 = "profil savane, champs, villages"
    sol1 = t[1]["C_soil"] if t[1]["pixels"] else ref3["C_soil"]
    t[5] = dict(C_above=a, C_below=r, C_soil=sol1, C_dead=d, pixels=int((cl == 5).sum()))
    sol2 = t[2]["C_soil"] if t[2]["pixels"] else ref3["C_soil"]
    t[6] = dict(C_above=ref3["C_above"], C_below=ref3["C_below"], C_soil=sol2, C_dead=ref3["C_dead"],
                pixels=int((cl == 6).sum()))
    # une foret coupee ne garde jamais plus que la foret d'origine
    for coupe, orig in ((5, 1), (6, 2)):
        if t[orig]["pixels"]:
            for p in ("C_above", "C_below", "C_soil", "C_dead"):
                t[coupe][p] = min(t[coupe][p], t[orig][p])

    df = pd.DataFrame([dict(lucode=c, LULC_Name=NOMS[c], **{p: round(v[p], 1) for p in
                                                             ("C_above", "C_below", "C_soil", "C_dead")})
                       for c, v in t.items()])
    df.to_csv(don / "reservoirs_carbone.csv", index=False, encoding="utf-8")
    LOGGER.info("Tableau carbone :\n%s", df.to_string(index=False))
    return df, source_bio
