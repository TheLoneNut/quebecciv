import csv

from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled every 3rd point (~5.5 km, about 11 samples per 10 km hex). The window
# covers the whole map rectangle (Quebec plus the margin into Ontario, Labrador, the Maritimes, the US and the sea).
STRIDE = 3
LAT, LON = (42, 66), (-88, -50)
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="Modèle mondial de relief ETOPO1",
        publisher="NOAA, Centres nationaux d'information environnementale (via ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Domaine public (œuvre du gouvernement des États-Unis)",
        description="Altitude des terres et profondeur des océans, échantillonnées tous les 5,5 km environ. Le relief de chaque "
        "hexagone (plat, collines, montagnes, sommets) vient de la moyenne et de la rugosité (écart type) des échantillons "
        "de terre qu'il contient.",
        used_for=["Relief (collines, montagnes)", "Ombrage du relief", "Profondeur de l'océan"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        return {
            "vintage": "ETOPO1, 1 arc-minute, sampled every ~5.5 km",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
