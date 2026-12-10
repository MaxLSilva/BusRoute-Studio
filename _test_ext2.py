import urllib.request
BASE = "https://tiles.haulmp.com"  # confirmar BASE real
from busroute import gamemap
print("BASE =", gamemap.BASE if hasattr(gamemap, "BASE") else "?")
