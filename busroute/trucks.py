"""Catalogo de camioes, reboques e cargas do ETS2 (jogo base, 1.62).

Os numeros sao os do jogo/folheto quando existem (precos dos reboques e das
cargas) e estimativas marcadas como tal quando o jogo nao os publica (consumo
medio carregado, custo por km). Nada aqui depende da DLL de telemetria: e
apenas o catalogo que o gerador de cargas usa para calcular o trabalho.
"""
from __future__ import annotations

# custos de operacao (estimativas honestas, usadas no calculo do lucro)
DRIVER_COST_H = 26.5      # EUR/h, motorista profissional com diarias
TOLL_TRUCK_KM = 0.22      # EUR/km de portagem para 40 t (media europeia)
MAINT_KM = 0.075          # EUR/km de manutencao e pneus
ADBLUE_L100 = 3.4         # litros de AdBlue por 100 km
ADBLUE_PRICE = 0.72       # EUR/litro

# limites legais que o jogo aplica a combinacao de reboques
LCV_COUNTRIES = ("Dinamarca", "Finlândia", "Alemanha", "Países Baixos",
                 "Noruega", "Portugal", "Espanha", "Suécia")
HCT_COUNTRIES = ("Finlândia", "Suécia")
LONG_SINGLE_COUNTRIES = ("Finlândia", "Alemanha", "Rússia")

CHAIN_LABEL = {"single": "Simples", "double": "B-double", "hct": "HCT"}
CHAIN_CAPACITY = {"single": 1.0, "double": 1.45, "hct": 1.75}
CHAIN_SURCHARGE = {"single": 1.0, "double": 1.10, "hct": 1.18}

# ilhas: a rota so la chega de barco no jogo (aviso, nao erro)
ISLAND_CITIES = {
    "reykjavik": "Islândia", "hofn": "Islândia", "akureyri": "Islândia",
    "cagliari": "Sardenha", "palermo": "Sicília", "catania": "Sicília", "messina": "Sicília",
}

TRUCKS = [
    {"id": "scania_r", "brand": "Scania", "name": "Scania R 500", "power": 500,
     "torque": 2650, "consumption": 26.4, "tank": 850, "price": 296000,
     "desc": "O padrão das longas distâncias: força a baixo regime e consumo contido."},
    {"id": "volvo_fh", "brand": "Volvo", "name": "Volvo FH 500", "power": 500,
     "torque": 2600, "consumption": 26.8, "tank": 900, "price": 301000,
     "desc": "Depósito maior da lista: menos paragens a abastecer em viagens longas."},
    {"id": "daf_xg", "brand": "DAF", "name": "DAF XG+ 530", "power": 530,
     "torque": 2650, "consumption": 26.0, "tank": 845, "price": 292000,
     "desc": "O mais económico em autoestrada é o mais potente do catálogo base."},
    {"id": "man_tgx", "brand": "MAN", "name": "MAN TGX 510", "power": 510,
     "torque": 2600, "consumption": 26.9, "tank": 800, "price": 266000,
     "desc": "Equilibrado e barato de manter; bom para cargas médias."},
    {"id": "merc_actros", "brand": "Mercedes-Benz", "name": "Mercedes-Benz Actros 1851",
     "power": 510, "torque": 2600, "consumption": 26.1, "tank": 820, "price": 288000,
     "desc": "Cabina confortável e consumos baixos; o favorito das frotas grandes."},
    {"id": "renault_t", "brand": "Renault", "name": "Renault T 520", "power": 520,
     "torque": 2550, "consumption": 27.2, "tank": 760, "price": 252000,
     "desc": "O mais barato dos 500 cv: entra no trabalho sem grande investimento."},
    {"id": "iveco_sway", "brand": "Iveco", "name": "Iveco S-Way 490", "power": 490,
     "torque": 2450, "consumption": 27.4, "tank": 780, "price": 248000,
     "desc": "Chegou ao jogo na 1.62. Barato, mas o que mais bebe da lista."},
]
TRUCK_BY_ID = {t["id"]: t for t in TRUCKS}

# preco de concessionario dos reboques proprios (ETS2) e categoria de carga
TRAILERS = [
    {"id": "curtainsider", "name": "Curtainsider", "price": 33700, "capacity": 25.0, "rate": 1.45},
    {"id": "dryfreighter", "name": "Dry Freighter", "price": 69610, "capacity": 25.0, "rate": 1.40},
    {"id": "refrigerated", "name": "Refrigerated", "price": 133735, "capacity": 24.0, "rate": 1.80},
    {"id": "insulated", "name": "Insulated", "price": 88310, "capacity": 24.0, "rate": 1.65},
    {"id": "container", "name": "Container Carrier", "price": 35510, "capacity": 28.0, "rate": 1.35},
    {"id": "flatbed_steel", "name": "Flatbed (aco)", "price": 50510, "capacity": 24.0, "rate": 1.55},
    {"id": "flatbed_wood", "name": "Flatbed (madeira)", "price": 30700, "capacity": 24.0, "rate": 1.50},
    {"id": "logger", "name": "Logger", "price": 47310, "capacity": 26.0, "rate": 1.55},
    {"id": "lowbed", "name": "Low Bed", "price": 55210, "capacity": 40.0, "rate": 2.30},
    {"id": "lowloader", "name": "Low Loader", "price": 58710, "capacity": 45.0, "rate": 2.45},
    {"id": "chemical", "name": "Chemical Tank", "price": 51100, "capacity": 26.0, "rate": 2.10},
    {"id": "food_tank", "name": "Food Tank", "price": 51100, "capacity": 26.0, "rate": 1.70},
    {"id": "fuel_tank", "name": "Fuel Tank", "price": 54950, "capacity": 26.0, "rate": 2.20},
    {"id": "gas_tank", "name": "Gas Tank", "price": 65270, "capacity": 24.0, "rate": 2.35},
    {"id": "silo", "name": "Silo", "price": 73895, "capacity": 30.0, "rate": 1.65},
    {"id": "dumper", "name": "Steel Dumper", "price": 52670, "capacity": 30.0, "rate": 1.70},
    {"id": "livestock", "name": "Livestock", "price": 75570, "capacity": 18.0, "rate": 1.95},
]

# cls: as oito categorias da conquista "Experiencia ganha tudo!"
CARGOS = [
    {"name": "Paletes de mercearia", "cls": "fragil", "t": 22.0, "trailers": ("curtainsider", "dryfreighter")},
    {"name": "Rolos de papel", "cls": "granel", "t": 24.0, "trailers": ("curtainsider", "flatbed_wood")},
    {"name": "Moveis planos", "cls": "fragil", "t": 18.0, "trailers": ("curtainsider", "dryfreighter")},
    {"name": "Texteis em fardos", "cls": "fragil", "t": 20.0, "trailers": ("curtainsider", "dryfreighter")},
    {"name": "Garrafas de vidro", "cls": "fragil", "t": 21.0, "trailers": ("curtainsider", "dryfreighter")},
    {"name": "Electrodomesticos", "cls": "fragil", "t": 19.0, "trailers": ("dryfreighter", "curtainsider")},
    {"name": "Carne refrigerada", "cls": "refrigerado", "t": 22.0, "temp": True, "trailers": ("refrigerated", "insulated")},
    {"name": "Legumes frescos", "cls": "refrigerado", "t": 20.0, "temp": True, "trailers": ("refrigerated", "insulated")},
    {"name": "Fruta da estação", "cls": "refrigerado", "t": 21.0, "temp": True, "trailers": ("refrigerated",)},
    {"name": "Peixe congelado", "cls": "refrigerado", "t": 23.0, "temp": True, "trailers": ("refrigerated",)},
    {"name": "Chocolates", "cls": "refrigerado", "t": 15.0, "temp": True, "trailers": ("insulated", "refrigerated")},
    {"name": "Iogurtes", "cls": "refrigerado", "t": 16.0, "temp": True, "trailers": ("refrigerated", "insulated")},
    {"name": "Contentor de 20 pes", "cls": "contentor", "t": 24.0, "trailers": ("container",)},
    {"name": "Contentor de 40 pes", "cls": "contentor", "t": 28.0, "trailers": ("container",)},
    {"name": "Contentor cisterna", "cls": "contentor", "t": 26.0, "trailers": ("container",)},
    {"name": "Vigas de aco", "cls": "construcao", "t": 24.0, "trailers": ("flatbed_steel", "flatbed_wood")},
    {"name": "Tubos de aco", "cls": "construcao", "t": 23.0, "trailers": ("flatbed_steel",)},
    {"name": "Cimento em paletes", "cls": "construcao", "t": 24.0, "trailers": ("flatbed_wood", "curtainsider")},
    {"name": "Telhas", "cls": "construcao", "t": 20.0, "trailers": ("flatbed_wood",)},
    {"name": "Troncos", "cls": "granel", "t": 26.0, "trailers": ("logger",)},
    {"name": "Vigas de madeira", "cls": "granel", "t": 24.0, "trailers": ("logger", "flatbed_wood")},
    {"name": "Escavadora", "cls": "maquinaria", "t": 28.0, "trailers": ("lowbed", "lowloader")},
    {"name": "Pa-carregadora", "cls": "maquinaria", "t": 26.0, "trailers": ("lowbed", "lowloader")},
    {"name": "Empilhador", "cls": "maquinaria", "t": 12.0, "trailers": ("lowbed", "lowloader")},
    {"name": "Gerador industrial", "cls": "maquinaria", "t": 18.0, "trailers": ("flatbed_steel", "lowbed")},
    {"name": "Perfuradora de pocos", "cls": "maquinaria", "t": 20.0, "trailers": ("lowloader",)},
    {"name": "Camiao basculante", "cls": "maquinaria", "t": 32.0, "trailers": ("lowloader",), "oversize": True},
    {"name": "Ponte rolante", "cls": "maquinaria", "t": 38.0, "trailers": ("lowloader",), "oversize": True},
    {"name": "Acido sulfurico", "cls": "adr", "t": 24.0, "adr": True, "trailers": ("chemical",)},
    {"name": "Soda caustica", "cls": "adr", "t": 25.0, "adr": True, "trailers": ("chemical",)},
    {"name": "Gasoleo", "cls": "adr", "t": 26.0, "adr": True, "trailers": ("fuel_tank",)},
    {"name": "Gasolina", "cls": "adr", "t": 25.0, "adr": True, "trailers": ("fuel_tank",)},
    {"name": "GPL", "cls": "adr", "t": 22.0, "adr": True, "trailers": ("gas_tank",)},
    {"name": "Propano", "cls": "adr", "t": 23.0, "adr": True, "trailers": ("gas_tank",)},
    {"name": "Azeite", "cls": "liquidos", "t": 24.0, "trailers": ("food_tank",)},
    {"name": "Leite", "cls": "liquidos", "t": 25.0, "trailers": ("food_tank",)},
    {"name": "Vinho a granel", "cls": "liquidos", "t": 23.0, "trailers": ("food_tank",)},
    {"name": "Cimento a granel", "cls": "granel", "t": 28.0, "trailers": ("silo",)},
    {"name": "Farinha a granel", "cls": "granel", "t": 26.0, "trailers": ("silo",)},
    {"name": "Plastico granulado", "cls": "granel", "t": 27.0, "trailers": ("silo",)},
    {"name": "Areia", "cls": "granel", "t": 30.0, "trailers": ("dumper",)},
    {"name": "Gravilha", "cls": "granel", "t": 30.0, "trailers": ("dumper",)},
    {"name": "Minerio", "cls": "granel", "t": 29.0, "trailers": ("dumper",)},
    {"name": "Gado bovino", "cls": "granel", "t": 16.0, "trailers": ("livestock",)},
    {"name": "Ovinos", "cls": "granel", "t": 12.0, "trailers": ("livestock",)},
    {"name": "Suinos", "cls": "granel", "t": 15.0, "trailers": ("livestock",)},
    # Cargas Pesadas (Heavy Cargo Pack, 1.62): tonelagens reais do jogo. Nao
    # deslizam para o Low Loader para que "Cargas Pesadas" e "Transportes
    # Especiais" fiquem cada uma com o seu reboque proprio.
    {"name": "Asphalt Miller", "cls": "maquinaria", "t": 44.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Vigas de betao", "cls": "construcao", "t": 51.0, "heavy": True,
     "trailers": ("flatbed_steel",)},
    {"name": "Bulldozer de lagartas", "cls": "maquinaria", "t": 39.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Rolo de cabo industrial", "cls": "maquinaria", "t": 34.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Locomotiva Vossloh G6", "cls": "maquinaria", "t": 61.0, "heavy": True,
     "trailers": ("lowloader",)},
    {"name": "Metal Centering", "cls": "construcao", "t": 28.0, "heavy": True,
     "trailers": ("flatbed_steel",)},
    {"name": "Grua movel", "cls": "maquinaria", "t": 36.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Britadeira movel", "cls": "maquinaria", "t": 40.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Crivo movel", "cls": "maquinaria", "t": 39.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Stacker movel", "cls": "maquinaria", "t": 10.0, "heavy": True,
     "trailers": ("lowbed",)},
    {"name": "Transformador", "cls": "maquinaria", "t": 47.0, "heavy": True,
     "trailers": ("lowloader",)},
]

# Transportes Especiais (Special Transport, 1.62): carga + dimensoes em metros.
SPECIAL_CARGOS = [
    {"name": "Articulated Dumper", "cls": "maquinaria", "t": 43.0, "dim": (12.0, 4.2, 4.3)},
    {"name": "Boiler Part", "cls": "maquinaria", "t": 45.0, "dim": (6.0, 6.0, 4.9)},
    {"name": "Escada de construcao", "cls": "construcao", "t": 50.0, "dim": (20.0, 5.6, 4.7)},
    {"name": "Balde de escavadora", "cls": "maquinaria", "t": 25.0, "dim": (3.5, 4.9, 2.9)},
    {"name": "Silo gigante", "cls": "construcao", "t": 40.0, "dim": (20.1, 4.6, 4.6)},
    {"name": "Chassis de dumper", "cls": "maquinaria", "t": 55.0, "dim": (8.3, 6.0, 4.1)},
    {"name": "Permutador de calor", "cls": "maquinaria", "t": 70.0, "dim": (18.0, 4.8, 5.0)},
    {"name": "Dispositivo high-tech", "cls": "maquinaria", "t": 45.0, "dim": (6.0, 6.0, 1.3)},
    {"name": "Pneus gigantes", "cls": "maquinaria", "t": 20.0, "dim": (12.1, 4.0, 3.2)},
    {"name": "Condensador industrial", "cls": "maquinaria", "t": 60.0, "dim": (12.0, 5.4, 4.7)},
    {"name": "Reservatorio grande", "cls": "liquidos", "t": 45.0, "dim": (7.8, 4.8, 4.4)},
    {"name": "Locomotiva CZ LOKO", "cls": "maquinaria", "t": 80.0, "dim": (16.3, 3.1, 4.6)},
    {"name": "Peca tecnica enorme", "cls": "maquinaria", "t": 44.0, "dim": (6.0, 6.0, 5.0)},
    {"name": "Vagao de comboio", "cls": "maquinaria", "t": 39.0, "dim": (20.0, 3.7, 4.6)},
    {"name": "Barco de servico", "cls": "maquinaria", "t": 25.0, "dim": (16.1, 5.0, 5.3)},
    {"name": "Carregadora subterranea", "cls": "maquinaria", "t": 54.0, "dim": (12.0, 3.1, 3.1)},
    {"name": "Pa de aerogerador", "cls": "maquinaria", "t": 5.0, "dim": (25.3, 3.1, 4.6)},
]
for _st in SPECIAL_CARGOS:
    CARGOS.append({"name": _st["name"], "cls": _st["cls"], "t": _st["t"], "oversize": True,
                   "special": True, "dim": _st["dim"], "trailers": ("special_low",)})

# peso maximo que um camiao de 4 eixos pode puxar dentro da lei (44 t)
LEGAL_MAX_T = 44.0

TRAILERS.append({"id": "special_low", "name": "Special Transport", "price": 0,
                 "capacity": 80.0, "rate": 3.10, "dlc": "special"})
TRAILER_BY_ID = {t["id"]: t for t in TRAILERS}

# tipos de trabalho do mercado (o jogo tem estes cinco)
JOB_TYPES = [
    ("quick", "Quick Job", "Camiao e reboque da empresa: nao pagas combustivel, portagens nem reparacoes."),
    ("freight", "Freight Market", "O teu camiao com reboque da empresa: pagas tudo e ganhas mais."),
    ("cargo", "Cargo Market", "O teu camiao e o teu reboque proprio: a carga tem de coincidir com o reboque."),
    ("heavy", "Cargas Pesadas", "Carga do Heavy Cargo Pack: reboque de eixos direcionais e ate 61 t."),
    ("special", "Transporte Especial", "Carga sobredimensionada com escolta: 20 m de comprimento e 6 m de largura."),
]
JOB_TYPE_LABEL = {k: label for k, label, _d in JOB_TYPES}
# rotulo curto para o seletor da aba Cargas (cabe em cinco colunas)
JOB_TYPES_SHORT = {"quick": "Quick", "freight": "Freight", "cargo": "Cargo",
                   "heavy": "Pesadas", "special": "Especial"}
JOB_TYPE_NOTE = {k: note for k, _l, note in JOB_TYPES}
# multiplicador de receita e de custo por tipo de trabalho
JOB_ECON = {
    "quick": {"revenue": 0.78, "fuel": 0.0, "tolls": 0.0, "maint": 0.0, "adblue": 0.0},
    "freight": {"revenue": 1.00, "fuel": 1.0, "tolls": 1.0, "maint": 1.0, "adblue": 1.0},
    "cargo": {"revenue": 1.04, "fuel": 1.0, "tolls": 1.0, "maint": 1.0, "adblue": 1.0},
    "heavy": {"revenue": 1.18, "fuel": 1.0, "tolls": 1.32, "maint": 1.25, "adblue": 1.0},
    "special": {"revenue": 1.42, "fuel": 1.0, "tolls": 1.45, "maint": 1.35, "adblue": 1.0},
}
# camioes de teste: o Cargo Market so deixa usar um camiao que seja teu
TEST_TRUCKS = {
    "scania_r": "empregador", "volvo_fh": "empregador", "daf_xg": "proprio",
    "man_tgx": "proprio", "merc_actros": "proprio", "renault_t": "empresa",
    "iveco_sway": "concessionario",
}
# margem sobre a receita base por cada companhia nova entregue. A conquista
# "Empresario de confianca" pede 15 companhias: com dezoito no catalogo ha
# trabalho a fazer, e cada trilho mostra quantas faltam.
COMPANY_BONUS = 0.012   # +1,2 % de receita por companhia
COMPANY_REWARD = 1500   # EUR de bonus por companhia que entrega a primeira vez
# em que condicoes os sete camioes do catalogo entram no trabalho
TRUCK_STATUS_LABEL = {
    "empregador": "da empresa (Quick Job)",
    "empresa": "da empresa (Quick Job)",
    "proprio": "proprio",
    "concessionario": "concessionario",
}
# das 7 marcas do jogo, quantas tem camiao proprio no catalogo (conquista
# "999 km com cada marca": Volvo, Scania, DAF, MAN, Mercedes-Benz)
OWNED_BRANDS = ("Scania", "Volvo", "DAF", "MAN", "Mercedes-Benz")

CLASS_LABEL = {
    "maquinaria": "Maquinaria", "adr": "Cargas ADR", "contentor": "Contentores",
    "refrigerado": "Refrigerados", "liquidos": "Cargas liquidas",
    "fragil": "Cargas frageis", "construcao": "Construcao", "granel": "Carga a vulso",
}

# Empresas do jogo (mapa base), agrupadas pelo tipo de mercadoria que
# expedem. A conquista "Empresario de confianca" conta as companhias
# diferentes: ficam aqui dezoito para caber o respetivo progresso.
SHIPPERS = {
    "retail": ["Kaarfor", "SellPlan", "Eurogoodies", "ITCC"],
    "food": ["Eurogoodies", "FCP", "Dulcis", "Polaris Lines"],
    "industry": ["Tradeaux", "Transinet", "Stokes", "Posped", "Konstnorr"],
    "construction": ["Sanbuilders", "BCP", "Trameri", "Brick & Mortar"],
    "chemical": ["WGCC", "NBF", "LKWLog", "ChemChem"],
    "forest": ["Tree-ET", "Euroacres"],
}

CARGO_COMPANY = {
    "maquinaria": "construction", "construcao": "construction", "granel": "industry",
    "contentor": "industry", "adr": "chemical", "liquidos": "food",
    "refrigerado": "food", "fragil": "retail",
}


def trailer(trailer_id):
    return TRAILER_BY_ID.get(trailer_id, TRAILERS[0])


def truck(truck_id):
    return TRUCK_BY_ID.get(truck_id, TRUCKS[0])


def cargos_for(trailer_id):
    """Cargas que este reboque pode levar (a primeira e a sugestao)."""
    return [c for c in CARGOS if trailer_id in c["trailers"]]


def cargo_by_name(name, trailer_id=None):
    if trailer_id is None:
        for c in CARGOS:
            if c["name"] == name:
                return c
        return CARGOS[0]
    for c in CARGOS:
        if c["name"] == name and trailer_id in c["trailers"]:
            return c
    return cargos_for(trailer_id)[0]


def cargos_for_job(job_type, trailer_id=None):
    """Cargas validas para um tipo de trabalho e reboque (o caso cogido da 1.62).

    Sem reboque devolve todas as cargas do tipo; com reboque so as que ele leva.
    """
    if job_type == "special":
        return cargos_for("special_low")
    if job_type == "heavy":
        return [c for c in CARGOS if c.get("heavy")
                and (trailer_id is None or trailer_id in c["trailers"])]
    if trailer_id is None:
        return [c for c in CARGOS if not c.get("heavy") and not c.get("special")]
    if trailer_id == "special_low":
        return [c for c in CARGOS if c.get("special")]
    return [c for c in cargos_for(trailer_id) if not c.get("heavy") and not c.get("special")]


def trailer_for_job(job_type, trailer_id):
    """Reboque de um tipo de trabalho: Pesadas e Especiais nao usam o do jogador."""
    if job_type == "special":
        return "special_low"
    if job_type == "heavy":
        return trailer_id if trailer_id in ("lowbed", "lowloader") else "lowbed"
    return trailer_id


def job_econ(job_type):
    return JOB_ECON.get(job_type, JOB_ECON["freight"])


def job_needs_own_truck(job_type):
    """Quick Job e o unico tipo que da o camiao da empresa."""
    return job_type != "quick"


def job_needs_own_trailer(job_type):
    """Cargo Market, Pesadas e Especiais so com reboque proprio."""
    return job_type in ("cargo", "heavy", "special")


def chain_allowed(chain, countries):
    """(permitido, motivo) para a combinacao em todos os paises da rota."""
    countries = [c for c in countries if c]
    if chain == "hct":
        bad = [c for c in countries if c not in HCT_COUNTRIES]
        if bad:
            return False, "HCT só é legal na Finlândia e na Suécia; esta rota passa por " + ", ".join(sorted(set(bad))[:3]) + "."
    elif chain == "double":
        bad = [c for c in countries if c not in LCV_COUNTRIES]
        if bad:
            return False, "B-double só é legal em " + ", ".join(LCV_COUNTRIES[:4]) + " e mais alguns; esta rota passa por " + ", ".join(sorted(set(bad))[:3]) + "."
    return True, ""


# dica curta por pacote de carga, para as conquistas que so tem DLC
DLC_HINT = {
    "hc": "Aba Cargas: escolhe o tipo Carga Pesada e uma carga do pacote.",
    "st": "Aba Cargas: escolhe o tipo Transporte Especial (com escolta).",
}


def companies_for(cargo):
    pool = SHIPPERS.get(CARGO_COMPANY.get(cargo.get("cls"), "industry"), SHIPPERS["industry"])
    return pool


# ------------------------------------------------- equipamento do camiao
# Edicoes e acessorios que a 1.62 trouxe (DAF XG+ Emerald, Sapphire e 30 Anos
# na Republica Checa) e os pacotes que o mercado de concessionarios vende.
EDITION_LABEL = {
    "standard": "De serie",
    "emerald": "Edition Emerald",
    "sapphire": "Edition Sapphire",
    "czech30": "30 Anos na Republica Checa",
}
EDITION_SURCHARGE = {"standard": 0.0, "emerald": 0.075, "sapphire": 0.075, "czech30": 0.09}
# modelos que tem as edicoes especiais da 1.62
EDITION_MODELS = {"daf_xg", "daf_ngd"}
ACCESSORIES = [
    {"id": "bullbar", "name": "Bull bar", "price": 1250},
    {"id": "strobe", "name": "Luzes de aviso (feixe)", "price": 780},
    {"id": "lightbars", "name": "Barra de luzes", "price": 1440},
    {"id": "sideguard", "name": "Saias laterais", "price": 690},
    {"id": "cabchrome", "name": "Cromagem de cabine", "price": 1120},
    {"id": "mirrors", "name": "Espelhos aquecidos", "price": 520},
    {"id": "beacons", "name": "Pirilampos de escolta", "price": 310},
    {"id": "governor", "name": "Limitador 90 km/h", "price": 0},
    {"id": "fridge", "name": "Frigorifico de cabine", "price": 890},
]
INTERIOR_LABEL = {
    "argentanatura": "Argenta 2025 / Natura 2025",
    "classic": "Classico",
    "premium": "Premium",
}


def editions_for(truck_id):
    """Edicoes disponiveis para o camiao (so o DAF tem as da 1.62)."""
    if truck_id in EDITION_MODELS:
        return ["standard", "emerald", "sapphire", "czech30"]
    return ["standard"]


def edition_surcharge(truck_id, edition):
    return EDITION_SURCHARGE.get(edition, 0.0) if edition in editions_for(truck_id) else 0.0


def price_of(truck_id, edition="standard"):
    """Preco de concessionario do camiao com a edicao escolhida."""
    base = truck(truck_id)["price"]
    return round(base * (1.0 + edition_surcharge(truck_id, edition)), 2)


def accessories_for(ids):
    """Soma o preco dos acessorios escolhidos (ids desconhecidos ficam a zero)."""
    wanted = set(ids or ())
    return sum(int(a["price"]) for a in ACCESSORIES if a["id"] in wanted)


def edition_name(truck_id, edition):
    label = EDITION_LABEL.get(edition, EDITION_LABEL["standard"])
    return "%s - %s" % (truck(truck_id)["name"], label)