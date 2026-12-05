"""Rapport PDF A4 en francais, compose avec matplotlib (aucun navigateur necessaire)."""
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

from .cartes import ENCRE, ENCRE2, FOND, ORANGE, PERTES, VERT_FONCE, VERTS  # noqa: E402

L, H = 8.27, 11.69  # A4 en pouces
MX = 0.075  # marge gauche / droite (fraction)
VERT_PALE = "#b9d68f"


class Page:
    def __init__(self, pdf, fond=FOND):
        self.pdf = pdf
        self.fig = plt.figure(figsize=(L, H))
        self.fig.patch.set_facecolor(fond)
        self.y = 0.94

    def surtitre(self, s, couleur=ORANGE):
        self.fig.text(MX, self.y, s.upper(), fontsize=9, color=couleur, fontweight="bold")
        self.y -= 0.035

    def titre(self, s, taille=24, couleur=ENCRE, largeur=34):
        for ligne in textwrap.wrap(s, largeur):
            self.fig.text(MX, self.y, ligne, fontsize=taille, color=couleur, fontweight="bold", va="top")
            self.y -= taille * 1.25 / 72 / H
        self.y -= 0.015

    def texte(self, s, taille=10.5, couleur=ENCRE, largeur=98, x=MX, gras=False, puce=False):
        lignes = textwrap.wrap(s, largeur - (3 if puce else 0))
        for i, ligne in enumerate(lignes):
            if puce and i == 0:
                self.fig.text(x, self.y, "•", fontsize=taille, color=couleur, va="top")
            self.fig.text(x + (0.022 if puce else 0), self.y, ligne, fontsize=taille, color=couleur, va="top",
                          fontweight="bold" if gras else "normal")
            self.y -= taille * 1.55 / 72 / H
        self.y -= 0.008

    def sous_titre(self, s):
        self.y -= 0.006
        self.texte(s, taille=13, couleur=VERT_FONCE, gras=True)

    def image(self, chemin, x=MX, largeur=1 - 2 * MX, hauteur_max=None):
        img = mpimg.imread(str(chemin))
        h = largeur * (img.shape[0] / img.shape[1]) * (L / H)
        if hauteur_max and h > hauteur_max:
            largeur *= hauteur_max / h
            h = hauteur_max
            x = x + ((1 - 2 * MX) - largeur) / 2 if x == MX else x
        ax = self.fig.add_axes([x, self.y - h, largeur, h])
        ax.imshow(img)
        ax.set_axis_off()
        self.y -= h + 0.015

    def tuiles(self, items):
        n = len(items)
        ecart = 0.02
        w = (1 - 2 * MX - ecart * (n - 1)) / n
        h = 0.075
        for i, (val, lib) in enumerate(items):
            x = MX + i * (w + ecart)
            self.fig.patches.append(FancyBboxPatch((x, self.y - h), w, h, boxstyle="round,pad=0,rounding_size=0.01",
                                                   transform=self.fig.transFigure, facecolor="white",
                                                   edgecolor="none", zorder=-1))
            self.fig.text(x + 0.02, self.y - 0.012, val, fontsize=20, color=VERT_FONCE, fontweight="bold", va="top")
            for j, ligne in enumerate(textwrap.wrap(lib, 30)):
                self.fig.text(x + 0.02, self.y - 0.045 - j * 0.013, ligne, fontsize=8.5, color=ENCRE2, va="top")
        self.y -= h + 0.025

    def encadre(self, titre, s):
        lignes = textwrap.wrap(s, 92)
        h = 0.03 + len(lignes) * 10.5 * 1.55 / 72 / H + 0.012
        self.fig.patches.append(FancyBboxPatch((MX, self.y - h), 1 - 2 * MX, h,
                                               boxstyle="round,pad=0,rounding_size=0.01",
                                               transform=self.fig.transFigure, facecolor=VERT_FONCE, edgecolor="none",
                                               zorder=-1))
        y = self.y - 0.012
        self.fig.text(MX + 0.025, y, titre, fontsize=11, color=VERT_PALE, fontweight="bold", va="top")
        y -= 0.022
        for ligne in lignes:
            self.fig.text(MX + 0.025, y, ligne, fontsize=10.5, color="white", va="top")
            y -= 10.5 * 1.55 / 72 / H
        self.y -= h + 0.015

    def tableau(self, entetes, lignes, largeurs):
        xs = [MX]
        for w in largeurs[:-1]:
            xs.append(xs[-1] + w)
        for x, e, w in zip(xs, entetes, largeurs):
            droite = e != entetes[0]
            self.fig.text(x + (w if droite else 0), self.y, e, fontsize=9, color=ENCRE2, va="top",
                          ha="right" if droite else "left", fontweight="bold")
        self.y -= 0.022
        for ligne in lignes:
            self.fig.add_artist(plt.Line2D([MX, 1 - MX], [self.y + 0.006, self.y + 0.006], color="#e4dfd2", lw=0.6,
                                           transform=self.fig.transFigure))
            haut = 1
            for x, cell, w in zip(xs, ligne, largeurs):
                droite = cell is not ligne[0]
                if isinstance(cell, tuple):
                    self.fig.text(x, self.y, cell[0], fontsize=10, color=ENCRE, va="top", fontweight="bold")
                    sous = textwrap.wrap(cell[1], 62)
                    for j, s in enumerate(sous):
                        self.fig.text(x, self.y - 0.016 - j * 0.013, s, fontsize=8.5, color=ENCRE2, va="top")
                    haut = max(haut, 1 + len(sous))
                else:
                    self.fig.text(x + (w if droite else 0), self.y, cell, fontsize=10, color=ENCRE, va="top",
                                  ha="right" if droite else "left")
            self.y -= 0.012 + haut * 0.0135
        self.y -= 0.01

    def barre_degrade(self, cmap, x, w):
        ax = self.fig.add_axes([x, self.y - 0.012, w, 0.012])
        import numpy as np
        ax.imshow(np.linspace(0, 1, 256)[None, :], aspect="auto", cmap=cmap)
        ax.set_axis_off()
        self.y -= 0.022

    def fin(self, pied=None):
        if pied:
            self.fig.text(MX, 0.03, pied, fontsize=8, color=ENCRE2)
        self.pdf.savefig(self.fig, facecolor=self.fig.get_facecolor())
        plt.close(self.fig)


def creer_pdf(chemin, c, zones):
    """c : informations communes ; zones : une entree par zone (prepare par modele.py)."""
    plusieurs = len(zones) > 1
    pied = f"{c['titre']} · Réalisation : {c['auteur']}, {c['date']}"
    with PdfPages(chemin) as pdf:
        # 1. page de garde
        p = Page(pdf, fond=VERT_FONCE)
        p.y = 0.90
        p.surtitre("Rapport carbone", couleur="#f4a259")
        p.titre(c["titre"], taille=30 if len(c["titre"]) < 60 else 22, couleur="white",
                largeur=26 if len(c["titre"]) < 60 else 40)
        p.texte(c["sous_titre"], taille=13, couleur=VERT_PALE, largeur=70)
        p.y -= 0.02
        p.fig.patches.append(FancyBboxPatch((MX, 0.1), 1 - 2 * MX, p.y - 0.1, transform=p.fig.transFigure,
                                            boxstyle="round,pad=0,rounding_size=0.012", facecolor=FOND,
                                            edgecolor="none", zorder=-1))
        p.y -= 0.02
        p.image(c["situation"], x=MX + 0.03, largeur=1 - 2 * MX - 0.06, hauteur_max=p.y - 0.13)
        p.fig.text(MX, 0.05, "Calcul : InVEST Carbon", fontsize=10, color=VERT_PALE)
        p.fig.text(1 - MX, 0.05, f"{c['auteur']}, {c['date']}", fontsize=10, color=VERT_PALE, ha="right")
        p.fin()

        # 2. l'essentiel
        p = Page(pdf)
        p.surtitre("L'essentiel")
        p.titre("Les chiffres clés")
        p.tuiles([(c["f_s0"], f"millions de tonnes de carbone en {c['an0']}" + (" (toutes zones)" if plusieurs else "")),
                  (c["f_perte"], f"millions de tonnes perdues de {c['an0']} à {c['an1']}"),
                  (c["f_ha"], "hectares de forêt perdus")])
        if plusieurs:
            lignes = [[z["court"], z["f_s0"], z["f_s1"], z["f_perte"], z["f_part"], z["f_co2"]] for z in zones]
            p.tableau(["Zone", f"Carbone {c['an0']}", f"Carbone {c['an1']}", "Perdu", "Part perdue",
                       "CO₂ rejeté"], lignes, [0.17, 0.16, 0.16, 0.12, 0.12, 0.12])
            p.texte("Chiffres en millions de tonnes, sauf la part perdue. Une tonne de carbone perdue rejette 3,67 tonnes de CO₂.", taille=9,
                    couleur=ENCRE2)
            for z in zones:
                p.texte(f"{z['court']} : {z['retenir']}", puce=True)
        else:
            for s in zones[0]["essentiel"]:
                p.texte(s)
        p.sous_titre("Comment lire les cartes")
        p.texte("Carte verte : le carbone gardé.", gras=True)
        p.barre_degrade(VERTS, MX, 0.4)
        p.texte("Plus le vert est foncé, plus il y a de carbone par hectare. La barre de couleur à droite de la "
                "carte donne les valeurs en tonnes de carbone par hectare (t C / ha). Les zones blanches sont de "
                "l'eau ou sont hors de la zone.")
        p.texte("Carte orange : le carbone perdu.", gras=True)
        p.barre_degrade(PERTES, MX, 0.4)
        p.texte(f"Chaque point coloré est un endroit où la forêt a été coupée entre {c['an0']} et {c['an1']}. Plus "
                "il est rouge foncé, plus la perte de carbone est forte. Le gris clair est la zone restée en place.")
        p.texte("Chaque carte porte aussi une flèche du nord, une échelle en kilomètres, ses sources et son auteur.",
                taille=9.5, couleur=ENCRE2)
        p.fin(pied)

        # 3. deux pages par zone
        for z in zones:
            p = Page(pdf)
            p.surtitre(z["nom"])
            p.titre(z["nom"] if plusieurs else "Le carbone gardé")
            if plusieurs:
                p.tuiles([(z["f_s0"], f"millions de tonnes de carbone en {c['an0']}"),
                          (z["f_perte"], f"millions de tonnes perdues de {c['an0']} à {c['an1']}"),
                          (z["f_ha"], "hectares de forêt perdus")])
            p.image(z["carte_stock"], hauteur_max=0.47 if plusieurs else 0.55)
            p.sous_titre("Ce que montre la carte")
            for s in z["stock"]:
                p.texte(s)
            p.fin(pied)

            p = Page(pdf)
            p.surtitre(z["nom"])
            p.titre("Où et quand la forêt a été coupée")
            p.image(z["carte_pertes"], hauteur_max=0.38)
            p.image(z["graphique"], hauteur_max=0.17)
            for s in z["pertes"]:
                p.texte(s)
            p.encadre("À retenir", z["retenir"])
            p.fin(pied)

        # 4. classes
        p = Page(pdf)
        p.surtitre("Méthode")
        p.titre("Comment le terrain a été classé")
        p.texte(f"Chaque carré de 30 mètres a été rangé dans une des six classes ci-dessous. La règle est simple : "
                f"on regarde quelle part du sol les arbres couvraient en 2000 (satellite Landsat, données "
                f"Hansen), puis si la forêt a été coupée ensuite.")
        p.texte("Le carbone par hectare de chaque classe (arbres, racines, bois mort et sol réunis) a été mesuré "
                "dans chaque zone, à partir des cartes satellites de la biomasse et du sol.")
        p.y -= 0.01
        if plusieurs:
            n = len(zones)
            larg = 0.85 - 0.11 * n
            lignes = [[(nom, regle)] + [z["carbone"].get(code, "") for z in zones]
                      for code, nom, regle in c["classes"]
                      if any(code in z["carbone"] for z in zones)]
            p.tableau(["Classe et règle"] + [z["court"] for z in zones], lignes, [larg] + [0.11] * n)
            p.texte("Valeurs en tonnes de carbone par hectare (t C / ha). Case vide : classe absente de la zone.",
                    taille=9, couleur=ENCRE2)
        else:
            z = zones[0]
            lignes = [[(nom, regle), z["carbone"][code], z["surface"][code]]
                      for code, nom, regle in c["classes"] if code in z["carbone"]]
            p.tableau(["Classe et règle", "Carbone (t C / ha)", f"Surface {c['an1']} (ha)"], lignes,
                      [0.55, 0.15, 0.15])
        p.sous_titre("Ce qu'il faut savoir sur ces classes")
        for s in ("Les savanes, les champs et les villages sont réunis dans une seule classe : les données gratuites "
                  "ne permettent pas de les séparer de façon fiable.",
                  "Une forêt coupée garde une partie de son carbone : celui du sol, des souches et des arbres restés "
                  "debout. C'est pourquoi la classe « forêt coupée » n'est pas à zéro.",
                  "Le sol d'une forêt coupée garde le carbone du sol de la forêt d'origine. Ce choix prudent évite "
                  "de surestimer les pertes.",
                  "La forêt qui repousse est comptée comme coupée."):
            p.texte(s, puce=True)
        p.fin(pied)

        # 5. methode et limites
        p = Page(pdf)
        p.surtitre("Méthode")
        p.titre("Comment ces chiffres ont été calculés")
        etapes = [
            ("1. La carte de la forêt", "Des images satellites (Hansen, Université du Maryland, 30 mètres) montrent "
             "pour chaque carré de 30 mètres s'il y avait de la forêt en 2000 et l'année où elle a été coupée."),
            ("2. Le carbone de chaque type de terrain", f"Le carbone des arbres vient {c['bio_texte']}. Le carbone "
             "des racines et du bois mort est calculé avec les règles du GIEC. Le carbone du sol vient de SoilGrids, "
             "une carte mondiale des sols."),
            ("3. Le calcul avec InVEST", "InVEST Carbon, un logiciel gratuit de l'Université de Stanford, multiplie "
             "la surface de chaque type de terrain par son carbone, au début puis à la fin de la période. La "
             "différence donne le carbone perdu."),
        ]
        for t, s in etapes:
            p.sous_titre(t)
            p.texte(s)
        p.sous_titre("Les limites à connaître")
        for s in (f"La biomasse est celle de {c['bio_an']}, utilisée pour toute la période.",
                  "Le sol n'est compté que sur les 30 premiers centimètres.",
                  "Les coupes plus petites qu'un carré de 30 mètres ne sont pas vues.",
                  "Une perte vue par satellite n'est pas toujours une coupe humaine : chablis, feux ou rivières qui "
                  "changent de lit sont aussi comptés.",
                  "Les limites des zones viennent d'OpenStreetMap et peuvent différer un peu des limites officielles.",
                  "Pour vendre des crédits carbone, des mesures de terrain restent nécessaires."):
            p.texte(s, puce=True)
        p.sous_titre("Sources")
        p.texte(f"Hansen et al., Global Forest Change v1.13. {c['bio_source']} "
                "ISRIC SoilGrids 2.0. Natural Capital Project, InVEST Carbon Storage and Sequestration. "
                "Limites : © les contributeurs d'OpenStreetMap.", taille=9.5, couleur=ENCRE2)
        p.fin(pied)
    return chemin
