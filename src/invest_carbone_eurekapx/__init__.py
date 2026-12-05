# GDAL de natcap.invest charge en premier : il rend ses DLL visibles pour rasterio sous Windows
from osgeo import gdal  # noqa: F401

from .modele import MODEL_SPEC
from .modele import execute
from .modele import validate
