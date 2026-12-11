"""Dataset base do BusRoute Studio: cidades ETS2, DLCs e autocarros do DLC Coaches."""
from __future__ import annotations

DLC_ORDER = [
    ("base", "Jogo base"),
    ("east", "Going East!"),
    ("scandinavia", "Scandinavia"),
    ("france", "Vive la France !"),
    ("italy", "Itália"),
    ("baltic", "Beyond the Baltic Sea"),
    ("blacksea", "Road to the Black Sea"),
    ("iberia", "Iberia"),
    ("balkans", "West Balkans"),
    ("greece", "Greece"),
    ("nordic", "Nordic Horizons"),
    ("iceland", "Iceland"),
]

DLC_LABEL = dict(DLC_ORDER)

# id|nome|codigo pais|nome pais|dlc|lat|lon|tier(1=pequena, 2=media, 3=metropole)
_CSV = """
wien|Wien|AT|Áustria|base|48.208|16.373|3
graz|Graz|AT|Áustria|base|47.070|15.439|2
salzburg|Salzburg|AT|Áustria|base|47.809|13.055|2
innsbruck|Innsbruck|AT|Áustria|base|47.269|11.404|1
linz|Linz|AT|Áustria|base|48.306|14.286|2
bruxelles|Bruxelles|BE|Bélgica|base|50.850|4.352|3
liege|Liege|BE|Bélgica|base|50.633|5.567|2
antwerpen|Antwerpen|BE|Bélgica|base|51.219|4.402|2
gent|Gent|BE|Bélgica|base|51.054|3.717|1
praha|Praha|CZ|Chéquia|base|50.075|14.437|3
brno|Brno|CZ|Chéquia|base|49.195|16.607|2
berlin|Berlin|DE|Alemanha|base|52.520|13.405|3
hamburg|Hamburg|DE|Alemanha|base|53.551|9.994|3
munchen|Munchen|DE|Alemanha|base|48.135|11.582|3
koln|Koln|DE|Alemanha|base|50.938|6.960|3
frankfurt|Frankfurt am Main|DE|Alemanha|base|50.110|8.682|3
stuttgart|Stuttgart|DE|Alemanha|base|48.775|9.183|2
nurnberg|Nurnberg|DE|Alemanha|base|49.452|11.077|2
leipzig|Leipzig|DE|Alemanha|base|51.339|12.373|2
dresden|Dresden|DE|Alemanha|base|51.050|13.738|2
hannover|Hannover|DE|Alemanha|base|52.375|9.732|2
bremen|Bremen|DE|Alemanha|base|53.079|8.801|2
dortmund|Dortmund|DE|Alemanha|base|51.514|7.468|2
duisburg|Duisburg|DE|Alemanha|base|51.434|6.762|2
erfurt|Erfurt|DE|Alemanha|base|50.978|11.030|1
kiel|Kiel|DE|Alemanha|base|54.322|10.136|1
rostock|Rostock|DE|Alemanha|base|54.092|12.099|1
magdeburg|Magdeburg|DE|Alemanha|base|52.120|11.628|1
mannheim|Mannheim|DE|Alemanha|base|49.487|8.466|2
osnabruck|Osnabruck|DE|Alemanha|base|52.279|8.047|1
wurzburg|Wurzburg|DE|Alemanha|base|49.791|9.953|1
travemunde|Travemunde|DE|Alemanha|base|53.963|10.869|1
kassel|Kassel|DE|Alemanha|base|51.312|9.492|1
luxembourg|Luxembourg|LU|Luxemburgo|base|49.611|6.130|1
amsterdam|Amsterdam|NL|Países Baixos|base|52.370|4.895|3
rotterdam|Rotterdam|NL|Países Baixos|base|51.924|4.478|3
groningen|Groningen|NL|Países Baixos|base|53.219|6.567|2
ijmuiden|IJmuiden|NL|Países Baixos|base|52.462|4.555|1
zurich|Zurich|CH|Suíça|base|47.377|8.541|3
bern|Bern|CH|Suíça|base|46.948|7.447|2
geneve|Geneve|CH|Suíça|base|46.204|6.143|2
basel|Basel|CH|Suíça|base|47.559|7.588|2
london|London|GB|Reino Unido|base|51.507|-0.128|3
manchester|Manchester|GB|Reino Unido|base|53.480|-2.242|3
birmingham|Birmingham|GB|Reino Unido|base|52.486|-1.890|2
glasgow|Glasgow|GB|Reino Unido|base|55.864|-4.252|2
edinburgh|Edinburgh|GB|Reino Unido|base|55.953|-3.188|2
liverpool|Liverpool|GB|Reino Unido|base|53.408|-2.991|2
newcastle|Newcastle upon Tyne|GB|Reino Unido|base|54.978|-1.617|2
sheffield|Sheffield|GB|Reino Unido|base|53.381|-1.470|1
cardiff|Cardiff|GB|Reino Unido|base|51.481|-3.179|2
swansea|Swansea|GB|Reino Unido|base|51.621|-3.943|1
plymouth|Plymouth|GB|Reino Unido|base|50.375|-4.143|1
southampton|Southampton|GB|Reino Unido|base|50.902|-1.404|2
portsmouth|Portsmouth|GB|Reino Unido|base|50.819|-1.088|1
dover|Dover|GB|Reino Unido|base|51.127|1.313|1
cambridge|Cambridge|GB|Reino Unido|base|52.205|0.118|1
carlisle|Carlisle|GB|Reino Unido|base|54.892|-2.933|1
hull|Hull|GB|Reino Unido|base|53.745|-0.336|1
grimsby|Grimsby|GB|Reino Unido|base|53.564|-0.087|1
felixstowe|Felixstowe|GB|Reino Unido|base|51.961|1.351|1
harwich|Harwich|GB|Reino Unido|base|51.944|1.286|1
aberdeen|Aberdeen|GB|Reino Unido|base|57.149|-2.094|1
warszawa|Warszawa|PL|Polónia|east|52.230|21.012|3
krakow|Krakow|PL|Polónia|east|50.065|19.945|2
gdansk|Gdansk|PL|Polónia|east|54.352|18.646|2
lodz|Lodz|PL|Polónia|east|51.759|19.456|2
poznan|Poznan|PL|Polónia|east|52.406|16.925|2
szczecin|Szczecin|PL|Polónia|east|53.428|14.552|2
bialystok|Bialystok|PL|Polónia|east|53.133|23.164|1
olsztyn|Olsztyn|PL|Polónia|east|53.778|20.480|1
lublin|Lublin|PL|Polónia|east|51.246|22.568|1
bratislava|Bratislava|SK|Eslováquia|east|48.146|17.107|2
banska|Banska Bystrica|SK|Eslováquia|east|48.739|19.153|1
budapest|Budapest|HU|Hungria|east|47.498|19.040|3
debrecen|Debrecen|HU|Hungria|east|47.532|21.624|1
szeged|Szeged|HU|Hungria|east|46.253|20.148|1
pecs|Pecs|HU|Hungria|east|46.072|18.233|1
kobenhavn|Kobenhavn|DK|Dinamarca|scandinavia|55.676|12.568|3
esbjerg|Esbjerg|DK|Dinamarca|scandinavia|55.467|8.452|1
odense|Odense|DK|Dinamarca|scandinavia|55.403|10.402|1
stockholm|Stockholm|SE|Suécia|scandinavia|59.329|18.069|3
goteborg|Goteborg|SE|Suécia|scandinavia|57.709|11.974|3
malmo|Malmo|SE|Suécia|scandinavia|55.605|13.004|2
jonkoping|Jonkoping|SE|Suécia|scandinavia|57.782|14.161|1
linkoping|Linkoping|SE|Suécia|scandinavia|58.411|15.622|1
orebro|Orebro|SE|Suécia|scandinavia|59.274|15.207|1
sundsvall|Sundsvall|SE|Suécia|scandinavia|62.391|17.306|1
umea|Umea|SE|Suécia|scandinavia|63.826|20.263|1
lulea|Lulea|SE|Suécia|scandinavia|65.584|22.157|1
helsingborg|Helsingborg|SE|Suécia|scandinavia|56.046|12.694|1
karlskrona|Karlskrona|SE|Suécia|scandinavia|56.161|15.586|1
oslo|Oslo|NO|Noruega|scandinavia|59.914|10.752|3
bergen|Bergen|NO|Noruega|scandinavia|60.391|5.322|2
stavanger|Stavanger|NO|Noruega|scandinavia|58.970|5.733|2
kristiansand|Kristiansand|NO|Noruega|scandinavia|58.146|7.995|1
drammen|Drammen|NO|Noruega|scandinavia|59.744|10.204|1
hamar|Hamar|NO|Noruega|scandinavia|60.794|11.068|1
paris|Paris|FR|França|france|48.857|2.352|3
lyon|Lyon|FR|França|france|45.764|4.836|3
marseille|Marseille|FR|França|france|43.296|5.370|3
toulouse|Toulouse|FR|França|france|43.604|1.444|2
bordeaux|Bordeaux|FR|França|france|44.838|-0.579|2
nantes|Nantes|FR|França|france|47.218|-1.554|2
lille|Lille|FR|França|france|50.629|3.057|2
strasbourg|Strasbourg|FR|França|france|48.573|7.752|2
reims|Reims|FR|França|france|49.258|4.032|1
dijon|Dijon|FR|França|france|47.322|5.041|1
clermont|Clermont-Ferrand|FR|França|france|45.777|3.087|1
lehavre|Le Havre|FR|França|france|49.494|0.108|1
nice|Nice|FR|França|france|43.700|7.268|2
rouen|Rouen|FR|França|france|49.443|1.099|1
metz|Metz|FR|França|france|49.119|6.176|1
brest|Brest|FR|França|france|48.390|-4.486|1
bayonne|Bayonne|FR|França|france|43.492|-1.474|1
perpignan|Perpignan|FR|França|france|42.697|2.895|1
roscoff|Roscoff|FR|França|france|48.726|-3.986|1
montpellier|Montpellier|FR|França|france|43.611|3.877|2
roma|Roma|IT|Itália|italy|41.902|12.496|3
milano|Milano|IT|Itália|italy|45.464|9.190|3
torino|Torino|IT|Itália|italy|45.070|7.686|2
napoli|Napoli|IT|Itália|italy|40.851|14.268|3
bologna|Bologna|IT|Itália|italy|44.494|11.343|2
firenze|Firenze|IT|Itália|italy|43.770|11.256|2
venezia|Venezia|IT|Itália|italy|45.440|12.315|2
verona|Verona|IT|Itália|italy|45.438|10.992|1
genova|Genova|IT|Itália|italy|44.405|8.946|2
bari|Bari|IT|Itália|italy|41.117|16.872|2
taranto|Taranto|IT|Itália|italy|40.464|17.247|1
palermo|Palermo|IT|Itália|italy|38.116|13.361|2
catania|Catania|IT|Itália|italy|37.507|15.083|1
messina|Messina|IT|Itália|italy|38.193|15.554|1
cagliari|Cagliari|IT|Itália|italy|39.223|9.122|1
villasangiovanni|Villa San Giovanni|IT|Itália|italy|38.218|15.638|1
trieste|Trieste|IT|Itália|italy|45.649|13.777|1
pescara|Pescara|IT|Itália|italy|42.461|14.216|1
ancona|Ancona|IT|Itália|italy|43.616|13.519|1
livorno|Livorno|IT|Itália|italy|43.548|10.310|1
vilnius|Vilnius|LT|Lituânia|baltic|54.687|25.280|2
kaunas|Kaunas|LT|Lituânia|baltic|54.898|23.904|1
klaipeda|Klaipeda|LT|Lituânia|baltic|55.703|21.144|1
riga|Riga|LV|Letónia|baltic|56.949|24.105|2
daugavpils|Daugavpils|LV|Letónia|baltic|55.875|26.536|1
ventspils|Ventspils|LV|Letónia|baltic|57.394|21.565|1
liepaja|Liepaja|LV|Letónia|baltic|56.505|21.014|1
tallinn|Tallinn|EE|Estónia|baltic|59.437|24.753|2
tartu|Tartu|EE|Estónia|baltic|58.378|26.715|1
narva|Narva|EE|Estónia|baltic|59.377|28.190|1
parnu|Parnu|EE|Estónia|baltic|58.385|24.497|1
helsinki|Helsinki|FI|Finlândia|baltic|60.169|24.938|3
turku|Turku|FI|Finlândia|baltic|60.451|22.267|2
tampere|Tampere|FI|Finlândia|baltic|61.498|23.761|2
lahti|Lahti|FI|Finlândia|baltic|60.982|25.661|1
kotka|Kotka|FI|Finlândia|baltic|60.467|26.945|1
kouvola|Kouvola|FI|Finlândia|baltic|60.868|26.704|1
pori|Pori|FI|Finlândia|baltic|61.485|21.797|1
kaliningrad|Kaliningrad|RU|Rússia|baltic|54.710|20.452|2
sanktpeterburg|Sankt-Peterburg|RU|Rússia|baltic|59.934|30.335|3
pskov|Pskov|RU|Rússia|baltic|57.819|28.332|1
luga|Luga|RU|Rússia|baltic|58.737|29.846|1
vyborg|Vyborg|RU|Rússia|baltic|60.710|28.752|1
bucuresti|Bucuresti|RO|Roménia|blacksea|44.427|26.102|3
cluj|Cluj-Napoca|RO|Roménia|blacksea|46.771|23.600|2
timisoara|Timisoara|RO|Roménia|blacksea|45.749|21.228|2
iasi|Iasi|RO|Roménia|blacksea|47.159|27.586|1
constanta|Constanta|RO|Roménia|blacksea|44.176|28.649|1
craiova|Craiova|RO|Roménia|blacksea|44.317|23.797|1
sofia|Sofia|BG|Bulgária|blacksea|42.698|23.322|2
plovdiv|Plovdiv|BG|Bulgária|blacksea|42.135|24.745|2
varna|Varna|BG|Bulgária|blacksea|43.214|27.915|1
burgas|Burgas|BG|Bulgária|blacksea|42.504|27.467|1
ruse|Ruse|BG|Bulgária|blacksea|43.845|25.970|1
pernik|Pernik|BG|Bulgária|blacksea|42.605|23.035|1
istanbul|Istanbul|TR|Turquia|blacksea|41.008|28.978|3
edirne|Edirne|TR|Turquia|blacksea|41.677|26.556|1
tekirdag|Tekirdag|TR|Turquia|blacksea|40.978|27.511|1
madrid|Madrid|ES|Espanha|iberia|40.417|-3.704|3
barcelona|Barcelona|ES|Espanha|iberia|41.385|2.173|3
valencia|Valencia|ES|Espanha|iberia|39.470|-0.376|3
sevilla|Sevilla|ES|Espanha|iberia|37.389|-5.984|2
zaragoza|Zaragoza|ES|Espanha|iberia|41.649|-0.881|2
bilbao|Bilbao|ES|Espanha|iberia|43.263|-2.935|2
acoruna|A Coruna|ES|Espanha|iberia|43.362|-8.412|1
pamplona|Pamplona|ES|Espanha|iberia|42.812|-1.645|1
santander|Santander|ES|Espanha|iberia|43.463|-3.810|1
murcia|Murcia|ES|Espanha|iberia|37.992|-1.130|1
almeria|Almeria|ES|Espanha|iberia|36.839|-2.459|1
malaga|Malaga|ES|Espanha|iberia|36.721|-4.421|2
burgos|Burgos|ES|Espanha|iberia|42.343|-3.696|1
vigo|Vigo|ES|Espanha|iberia|42.240|-8.720|1
lisboa|Lisboa|PT|Portugal|iberia|38.722|-9.139|3
porto|Porto|PT|Portugal|iberia|41.158|-8.629|2
faro|Faro|PT|Portugal|iberia|37.019|-7.930|1
sines|Sines|PT|Portugal|iberia|37.955|-8.870|1
guarda|Guarda|PT|Portugal|iberia|40.537|-7.267|1
zagreb|Zagreb|HR|Croácia|balkans|45.815|15.982|2
split|Split|HR|Croácia|balkans|43.508|16.440|2
rijeka|Rijeka|HR|Croácia|balkans|45.327|14.442|1
osijek|Osijek|HR|Croácia|balkans|45.551|18.694|1
zadar|Zadar|HR|Croácia|balkans|44.119|15.232|1
ljubljana|Ljubljana|SI|Eslovénia|balkans|46.056|14.506|2
maribor|Maribor|SI|Eslovénia|balkans|46.555|15.646|1
koper|Koper|SI|Eslovénia|balkans|45.548|13.730|1
sarajevo|Sarajevo|BA|Bósnia|balkans|43.856|18.413|2
banjaluka|Banja Luka|BA|Bósnia|balkans|44.772|17.191|1
mostar|Mostar|BA|Bósnia|balkans|43.343|17.808|1
tuzla|Tuzla|BA|Bósnia|balkans|44.539|18.674|1
beograd|Beograd|RS|Sérvia|balkans|44.787|20.457|3
novisad|Novi Sad|RS|Sérvia|balkans|45.251|19.843|1
nis|Nis|RS|Sérvia|balkans|43.320|21.896|1
podgorica|Podgorica|ME|Montenegro|balkans|42.442|19.263|1
skopje|Skopje|MK|Macedónia|balkans|41.999|21.428|2
pristina|Pristina|XK|Kosovo|balkans|42.663|21.166|1
tirana|Tirana|AL|Albânia|balkans|41.327|19.819|2
durres|Durres|AL|Albânia|balkans|41.323|19.441|1
athena|Athina|GR|Grécia|greece|37.984|23.728|3
thessaloniki|Thessaloniki|GR|Grécia|greece|40.640|22.944|2
patras|Patra|GR|Grécia|greece|38.247|21.735|1
larisa|Larisa|GR|Grécia|greece|39.639|22.419|1
ioannina|Ioannina|GR|Grécia|greece|39.665|20.853|1
kavala|Kavala|GR|Grécia|greece|40.940|24.407|1
katerini|Katerini|GR|Grécia|greece|40.271|22.506|1
trondheim|Trondheim|NO|Noruega|nordic|63.430|10.395|2
narvik|Narvik|NO|Noruega|nordic|68.438|17.427|1
tromso|Tromso|NO|Noruega|nordic|69.649|18.956|1
nordkapp|Nordkapp|NO|Noruega|nordic|71.169|25.785|1
kirkenes|Kirkenes|NO|Noruega|nordic|69.727|30.046|1
bodo|Bodo|NO|Noruega|nordic|67.281|14.405|1
alta|Alta|NO|Noruega|nordic|69.968|23.271|1
rovaniemi|Rovaniemi|FI|Finlândia|nordic|66.503|25.729|1
oulu|Oulu|FI|Finlândia|nordic|65.013|25.465|1
ivalo|Ivalo|FI|Finlândia|nordic|68.657|27.539|1
kuusamo|Kuusamo|FI|Finlândia|nordic|65.965|29.188|1
kemi|Kemi|FI|Finlândia|nordic|65.736|24.563|1
kandalaksha|Kandalaksha|RU|Rússia|nordic|67.162|32.412|1
reykjavik|Reykjavik|IS|Islândia|iceland|64.147|-21.940|2
hofn|Hofn|IS|Islândia|iceland|64.253|-15.208|1
akureyri|Akureyri|IS|Islândia|iceland|65.683|-18.100|1
"""


def _load():
    out = []
    for line in _CSV.strip().splitlines():
        parts = line.split("|")
        if len(parts) != 8:
            continue
        cid, name, cc, country, dlc, lat, lon, tier = parts
        out.append({
            "id": cid.strip(),
            "name": name.strip(),
            "cc": cc.strip(),
            "country": country.strip(),
            "dlc": dlc.strip(),
            "lat": float(lat),
            "lon": float(lon),
            "tier": int(tier),
        })
    return out


CITIES = _load()
CITY_BY_ID = {c["id"]: c for c in CITIES}

COACHES = [
    {
        "id": "scania_touring",
        "name": "Scania Touring",
        "brand": "Scania",
        "seats": 53,
        "luggage": 8.6,
        "consumption": 28.5,
        "comfort": 4.6,
        "price": 245000,
        "power": 410,
        "desc": "O clássico rodoviário. Equilíbrio perfeito entre conforto e consumo.",
    },
    {
        "id": "volvo_9700dd",
        "name": "Volvo 9700 DD",
        "brand": "Volvo",
        "seats": 76,
        "luggage": 12.4,
        "consumption": 31.8,
        "comfort": 5.0,
        "price": 310000,
        "power": 460,
        "desc": "Double decker enorme: o maior rendimento por viagem do jogo.",
    },
    {
        "id": "man_lions",
        "name": "MAN Lion's Coach",
        "brand": "MAN",
        "seats": 51,
        "luggage": 9.2,
        "consumption": 27.0,
        "comfort": 4.3,
        "price": 228000,
        "power": 400,
        "desc": "O mais económico da frota. Ideal para linhas regionais e urbanas.",
    },
]
COACH_BY_ID = {c["id"]: c for c in COACHES}

FUEL_PRICE = 1.62  # EUR / litro
TOLL_KM = 0.082   # EUR / km em vias rapidas
DRIVER_WAGE_H = 23.5


def city(cid):
    return CITY_BY_ID[cid]


def fmt_clock(minutes):
    """Minutos desde a meia-noite -> HH:MM (dá a volta ao dia)."""
    minutes = int(round(minutes)) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def cities_for_dlcs(dlcs):
    owned = set(dlcs) | {"base"}
    return [c for c in CITIES if c["dlc"] in owned]
