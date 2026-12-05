# Carbone Eureka.Px : plugin InVEST

Ce plugin ajoute à InVEST un modèle qui fait toute une analyse carbone à partir du simple nom d'une zone
(parc national, province, territoire). Il produit des cartes avec légende et un rapport PDF en français.

## À quoi ça sert

Une forêt garde du carbone dans ses arbres, ses racines, son bois mort et son sol. Quand on la coupe, une
partie de ce carbone part dans l'air sous forme de CO₂, le gaz qui réchauffe le climat.

Le plugin répond à trois questions sur une zone :

1. **Combien de carbone la zone garde-t-elle ?** En millions de tonnes, au début et à la fin de la période.
2. **Combien en a-t-elle perdu, et où ?** Le carbone perdu par les coupes de forêt, avec la carte des
   endroits touchés et le CO₂ rejeté.
3. **Quand la forêt a-t-elle été coupée ?** Les hectares perdus année par année, l'année la pire, et si
   les pertes s'accélèrent ou ralentissent.

Le rapport sert à présenter une aire protégée, appuyer un projet de conservation ou de reboisement,
préparer une étude, un mémoire, un plaidoyer, ou comparer plusieurs zones entre elles.

## Les données utilisées

| Ce qu'on cherche | Donnée | Années |
|---|---|---|
| La limite de la zone | OpenStreetMap | actuelle |
| Où est la forêt, où elle a été coupée et quand | Hansen Global Forest Change (Université du Maryland), carrés de 30 m | 2000 à 2025 |
| Le carbone dans les arbres | Carte satellite de la biomasse (ESA, ou WHRC si le serveur de l'ESA ne répond pas) | 2020 ou 2000 |
| Le carbone dans le sol | SoilGrids (ISRIC), 30 premiers centimètres | carte mondiale |
| Le calcul | InVEST Carbon (Université de Stanford) | |

Les années possibles viennent de la carte Hansen : elle commence en 2000 et s'arrête à 2025. Une nouvelle
année est publiée une fois par an, quelques mois après la fin de l'année.

## Ce que fait le plugin

1. Il trouve la limite de la zone dans OpenStreetMap (ou utilise votre propre fichier de limite).
2. Il télécharge la carte de la forêt et des coupes année par année (Hansen Global Forest Change, 30 m).
3. Il mesure le carbone de chaque type de terrain dans la zone (biomasse par satellite et sols SoilGrids).
4. Il lance le modèle InVEST Carbon : carbone au début, à la fin, carbone perdu.
5. Il fait les cartes (carbone gardé, carbone perdu, situation), le graphique des pertes par année et le rapport PDF.

Toutes les données sont gratuites et sans compte.

## Installer le plugin

1. Installez InVEST Workbench 3.21 ou plus récent.
2. Dans InVEST, cliquez sur **Add a Plugin**, puis **Manual Install**.
3. Choisissez **git URL** et collez ce lien :

   ```
   https://github.com/Estherbh/invest-carbone-eurekapx.git
   ```

4. Cochez la case d'acceptation, puis cliquez sur **Install**. L'installation prend quelques minutes.
5. Le modèle **Carbone Eureka.Px (rapport automatique)** apparaît dans la liste des modèles.

## Utiliser le plugin

Remplissez ces champs, puis cliquez sur **Run** :

* **Workspace Directory** : le dossier où seront rangés les résultats.
* **Nom de la zone** : par exemple « Parc national de Kahuzi-Biega », « Nord-Kivu » ou « Territoire de Beni ».
  Les fautes de frappe sont tolérées : « Kahuzi Biga » ou « Salonnga » sont retrouvés. Le nom officiel
  trouvé est écrit dans le journal (Log) et sert de titre aux cartes.
  Pour comparer plusieurs zones dans un seul rapport, séparez-les par des virgules :
  « Upemba, Salonga, Virunga » (5 zones au plus).
* **Année de début** : de 2000 à 2024. Mettez 2000 pour la période la plus longue.
* **Année de fin** : de 2001 à 2025, après l'année de début. Exemple : début 2023 et fin 2025 pour les
  pertes de 2024 et 2025. Écrivez une seule année par case (« 2022 », pas « 2022 à 2024 »).
* **Auteur des cartes** : votre nom ou celui de votre organisation.

À la fin, le plugin crée tout seul un dossier **Carbone (nom de la zone)** dans vos Téléchargements, avec le
rapport PDF et les cartes, puis il ouvre ce dossier et le rapport. Les fichiers techniques restent dans le
dossier de résultats choisi dans Workspace Directory.

## Sources

* Hansen et al., Global Forest Change v1.13 (Université du Maryland)
* ESA Climate Change Initiative, Biomass v7.0 (2020). Si son serveur ne répond pas : biomasse WHRC 2000 (Global Forest Watch)
* ISRIC SoilGrids 2.0
* Natural Capital Project, InVEST Carbon Storage and Sequestration
* Limites : © les contributeurs d'OpenStreetMap

## Limites

Les résultats sont des ordres de grandeur, utiles pour un rapport, une étude ou un projet. Pour vendre des
crédits carbone, des mesures de terrain restent nécessaires.

## Licence

Ce projet est sous licence **PolyForm Noncommercial 1.0.0** (voir le fichier LICENSE.md).

* Vous pouvez l'utiliser, le copier et le modifier gratuitement pour un usage non commercial : ONG,
  associations, recherche, enseignement, études, usage personnel.
* Vous ne pouvez pas le vendre, ni l'utiliser pour un service payant, sans l'accord écrit d'Eureka.Px.
* Gardez la mention de l'autrice : Esther Bahati, Eureka.Px.

Pour un usage commercial, écrivez via https://www.eurekapx.com.

Réalisé par Eureka.Px.
