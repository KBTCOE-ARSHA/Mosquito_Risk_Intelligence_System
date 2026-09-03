# Malaria Atlas Project (MAP) Data Download Instructions

1. Visit the MAP Data Directory: `https://malariaatlas.org/data-directory/`
2. Select the "India" region or the global dataset.
3. Available layers include PfPR (Plasmodium falciparum parasite rate), mortality, and incidence.
4. Download the GeoTIFF raster files.
5. The downloaded files will be in GeoTIFF format.
6. To clip the data to Maharashtra or Nashik, load the GeoTIFF and your boundary vector file in QGIS or Python (`rasterio`), and perform a raster clip/mask operation.
