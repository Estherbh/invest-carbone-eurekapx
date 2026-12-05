# Carbone Eureka.Px: an InVEST plugin

This plugin adds a model to InVEST that runs a full carbon analysis from just the name of an area
(national park, province, district). It produces maps with legends and a PDF report. The report and
the maps are in French.

## What it is for

A forest stores carbon in its trees, roots, dead wood and soil. When it is cut, part of that carbon
goes into the air as CO₂, the gas that warms the climate.

The plugin answers three questions about an area:

1. **How much carbon does the area store?** In millions of tonnes, at the start and at the end of the period.
2. **How much has it lost, and where?** The carbon lost through forest clearing, with a map of the
   affected places and the CO₂ released.
3. **When was the forest cleared?** Hectares lost year by year, the worst year, and whether losses are
   speeding up or slowing down.

The report helps to present a protected area, support a conservation or reforestation project,
prepare a study, a thesis or an advocacy document, or compare several areas.

## Data used

| What we look for | Data | Years |
|---|---|---|
| The area boundary | OpenStreetMap | current |
| Where the forest is, where and when it was cleared | Hansen Global Forest Change (University of Maryland), 30 m pixels | 2000 to 2025 |
| Carbon in trees | Satellite biomass map (ESA, or WHRC if the ESA server does not respond) | 2020 or 2000 |
| Carbon in soil | SoilGrids (ISRIC), top 30 centimetres | global map |
| The calculation | InVEST Carbon (Stanford University) | |

The possible years come from the Hansen map: it starts in 2000 and ends in 2025. A new year is
published once a year, a few months after the year ends.

## What the plugin does

1. It finds the area boundary in OpenStreetMap (or uses your own boundary file).
2. It downloads the map of forest and year-by-year clearing (Hansen Global Forest Change, 30 m).
3. It measures the carbon of each land type in the area (satellite biomass and SoilGrids soils).
4. It runs the InVEST Carbon model: carbon at the start, at the end, and carbon lost.
5. It makes the maps (carbon stored, carbon lost, location), the chart of losses per year and the PDF report.

All data is free and needs no account.

## Install the plugin

1. Install InVEST Workbench 3.21 or newer.
2. In InVEST, click **Add a Plugin**, then **Manual Install**.
3. Choose **git URL** and paste this link:

   ```
   https://github.com/Estherbh/invest-carbone-eurekapx.git
   ```

4. Tick the acceptance box, then click **Install**. Installation takes a few minutes.
5. The model **Carbone Eureka.Px (rapport automatique)** appears in the list of models.

## Use the plugin

Fill in these fields, then click **Run**:

* **Workspace Directory**: the folder where the results will be saved.
* **Nom de la zone** (area name): for example "Parc national de Kahuzi-Biega", "Nord-Kivu" or
  "Territoire de Beni". Typos are tolerated: "Kahuzi Biga" or "Salonnga" are found. The official name
  found is written in the Log and used as the map title.
  To compare several areas in one report, separate them with commas:
  "Upemba, Salonga, Virunga" (5 areas at most).
* **Année de début** (start year): 2000 to 2024. Use 2000 for the longest period.
* **Année de fin** (end year): 2001 to 2025, after the start year. Example: start 2023 and end 2025
  for the losses of 2024 and 2025. Write one year per box ("2022", not "2022 to 2024").
* **Auteur des cartes** (map author): your name or your organization's name.

At the end, the plugin creates a folder **Carbone (area name)** in your Downloads, with the PDF report
and the maps, then opens the folder and the report. Technical files stay in the results folder chosen
in Workspace Directory.

## Sources

* Hansen et al., Global Forest Change v1.13 (University of Maryland)
* ESA Climate Change Initiative, Biomass v7.0 (2020). If its server does not respond: WHRC biomass 2000 (Global Forest Watch)
* ISRIC SoilGrids 2.0
* Natural Capital Project, InVEST Carbon Storage and Sequestration
* Boundaries: © OpenStreetMap contributors

## Limits

The results are orders of magnitude, useful for a report, a study or a project. To sell carbon
credits, field measurements are still needed.

## License

This project is licensed under **PolyForm Noncommercial 1.0.0** (see LICENSE.md).

* You may use, copy and modify it free of charge for noncommercial purposes: NGOs, associations,
  research, teaching, studies, personal use.
* You may not sell it, or use it for a paid service, without written permission from Eureka.Px.
* Keep the author credit: Esther Bahati, Eureka.Px.

For commercial use, get in touch via https://www.eurekapx.com.

Made by Eureka.Px.
