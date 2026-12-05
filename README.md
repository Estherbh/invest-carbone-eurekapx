# Carbone Eureka.Px : plugin InVEST

Ce plugin ajoute à InVEST un modèle qui fait toute une analyse carbone à partir du simple nom d'une zone
(parc national, province, territoire). Il produit des cartes avec légende et un rapport PDF en français.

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
* **Année de début** : de 2000 à 2023. Mettez 2000 pour la période la plus longue.
* **Année de fin** : de 2001 à 2024, après l'année de début. Exemple : début 2022 et fin 2024 pour les
  pertes de 2023 et 2024. Écrivez une seule année par case (« 2022 », pas « 2022 à 2024 »).
* **Auteur des cartes** : votre nom ou celui de votre organisation.

À la fin, le plugin crée tout seul un dossier **Carbone (nom de la zone)** dans vos Téléchargements, avec le
rapport PDF et les cartes, puis il ouvre ce dossier et le rapport. Les fichiers techniques restent dans le
dossier de résultats choisi dans Workspace Directory.

## Sources

* Hansen et al., Global Forest Change v1.12 (Université du Maryland)
* ESA Climate Change Initiative, Biomass v7.0 (2020). Si son serveur ne répond pas : biomasse WHRC 2000 (Global Forest Watch)
* ISRIC SoilGrids 2.0
* Natural Capital Project, InVEST Carbon Storage and Sequestration
* Limites : © les contributeurs d'OpenStreetMap

## Limites

Les résultats sont des ordres de grandeur, utiles pour un rapport, une étude ou un projet. Pour vendre des
crédits carbone, des mesures de terrain restent nécessaires.

Réalisé par Eureka.Px.
