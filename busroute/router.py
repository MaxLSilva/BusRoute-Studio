"""Motor de geracao de rotas: grafo de cidades, tracado, horarios e economia."""
from __future__ import annotations

import heapq
import math
import random
from functools import lru_cache

from .data import (
    CITY_BY_ID,
    COACH_BY_ID,
    COACHES,
    DRIVER_WAGE_H,
    FUEL_PRICE,
    TOLL_KM,
    cities_for_dlcs,
    fmt_clock,
)

REST_AFTER_MIN = 270      # 4h30 de conducao (regra europeia)
REST_DURATION_MIN = 45
URBAN_PENALTY_MIN = 7     # manobra + embarque em cada terminal
GRAPH_NEIGHBOURS = 8      # vizinhos mais proximos de cada cidade
GRAPH_WIDE = 4            # saltos extra: 1 em 4 cidades chega ao extremo da Europa
GRAPH_LINK_KM = 450.0     # raio (km) das ligacoes regionais de longo alcance


def _haversine(a, b):
    lat1, lon1 = math.radians(a["lat"]), math.radians(a["lon"])
    lat2, lon2 = math.radians(b["lat"]), math.radians(b["lon"])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


@lru_cache(maxsize=8192)
def _road_km_cached(alad, alon, blat, blon):
    a = {"lat": alad, "lon": alon}
    b = {"lat": blat, "lon": blon}
    direct = _haversine(a, b)
    return direct * (1.18 + 0.10 * max(0.0, 1 - direct / 180))


def road_km(a, b):
    """Distancia aproximada de estrada entre duas cidades."""
    return _road_km_cached(a["lat"], a["lon"], b["lat"], b["lon"])


def _edge_weight(km, style):
    if style == "economica":
        # evita autoestradas: penaliza saltos longos, premia muitos saltos curtos
        return km * (1.0 + 0.95 * min(km / 220.0, 1.0))
    if style == "cenica":
        # rotas secundarias: trechos curtos e muitos waypoints
        return km * (1.0 + 0.30 * max(0.0, 1.0 - km / 150.0)) + 12.0
    if style == "conforto":
        # trechos mais calmos: prefere ligeiramente ligacoes directas
        return km * 1.01
    return km


@lru_cache(maxsize=32)
def build_graph(dlcs, k=GRAPH_NEIGHBOURS):
    """Grafo de cidades ligadas as k mais proximas (guardado por conjunto de DLCs).

    Sem cache, cada rota recalculava as distancias entre as 136 cidades (uma
    matriz completa) e só depois procurava o caminho -- de longe a parte mais
    cara. O resultante depende apenas dos DLCs ativos, por isso fica guardado.

    Ligar só as k mais vizinhas parte o grafo em pedacos: nenhuma ligacao salta
    o mar (a Islandia ficava inalcancavel) e as pontas da Europa ainda menos.
    Depois de ligar os vizinhos, junta-se ainda a vizinhanca grande (k_wide) e
    uma malha de 450 km, para nenhum par honesto ficar sem rota.
    """
    cities = cities_for_dlcs(dlcs)
    n = len(cities)
    wide = max(k, GRAPH_WIDE)
    pairs = []
    for i in range(n):
        a = cities[i]
        for j in range(n):
            if i != j:
                pairs.append((_haversine(a, cities[j]), a["id"], cities[j]["id"]))
    pairs.sort()

    graph = {c["id"]: set() for c in cities}
    count = {c["id"]: 0 for c in cities}
    def link(a, b, cap):
        if b != a and count[a] < cap and b not in graph[a]:
            graph[a].add(b)
            count[a] += 1

    for km, a, b in pairs:
        link(a, b, k)                # vizinhos mais proximos
        link(b, a, k)
        if km <= GRAPH_LINK_KM:
            link(a, b, wide)         # malha regional de longo alcance
            link(b, a, wide)
    for km, a, b in pairs:
        link(a, b, wide)             # garante que o grafo e ligado
        link(b, a, wide)

    return {cid: tuple(sorted(nbs)) for cid, nbs in graph.items()}


def _dijkstra(graph, origin, dest, style, avoid=frozenset()):
    """Caminho mais curto; ``avoid`` bloqueia cidades de passagem."""
    dist = {origin: 0.0}
    prev = {}
    pq = [(0.0, origin)]
    seen = set()
    while pq:
        d, node = heapq.heappop(pq)
        if node in seen:
            continue
        seen.add(node)
        if node == dest:
            break
        for nb in graph.get(node, ()):
            if nb in avoid:
                continue
            km = road_km(CITY_BY_ID[node], CITY_BY_ID[nb])
            nd = d + _edge_weight(km, style)
            if nd < dist.get(nb, 1e18):
                dist[nb] = nd
                prev[nb] = node
                heapq.heappush(pq, (nd, nb))
    if dest not in dist:
        return None
    path = [dest]
    while path[-1] != origin:
        path.append(prev[path[-1]])
    return list(reversed(path))


def shortest_path(graph, origin, dest, style="rapida"):
    """Tracado mais curto entre duas cidades (o mercado de cargas usa-o)."""
    return _dijkstra(graph, origin, dest, style)


def _pair_path(graph, a, b, style, avoid=frozenset()):
    """Tracado de a para b; numa ilha, o mesmo tracado lido ao contrario."""
    sub = _dijkstra(graph, a, b, style, avoid)
    if sub:
        return sub
    back = _dijkstra(graph, b, a, style, avoid)
    return list(reversed(back)) if back else None


def _chain_path(graph, chain, style):

    """Rota que passa por ``chain`` por ordem, sem repetir cidades.

    Devolve None se algum troco for inalcancavel ou se a ligacao entre dois
    trocos obrigar a voltar a uma cidade já visitada (A -> B -> A).
    """
    path = []
    hops = list(zip(chain, chain[1:]))
    targets = [b for _, b in hops]
    for i, (a, b) in enumerate(hops):
        # Nem as paragens seguintes nem cidades ja visitadas podem ser
        # atravessadas: o tracado passa por cada paragem e so depois segue.
        # Sem isto um desvio deixa a rota a repetir cidades (A -> B -> A).
        block = set(targets[i + 1:-1]) | set(path)
        sub = _pair_path(graph, a, b, style, block - {a, b})
        if not sub:
            return None
        path += sub if not path else sub[1:]
    # um desvio nunca pode repetir uma cidade (A -> B -> A); o encadeamento
    # pedido e entao impossivel tal como esta
    if len(set(path)) != len(path):
        return None
    return path


def _route_with_stops(graph, origin, wanted, dest, style):
    """Rota que passa pelas paragens pedidas, por ordem.

    Se alguma nunca couber num caminho (ilha sem ferry a partir dali), salta
    apenas essa e refaz com as outras. Devolve (path, forced) ou (None, []).
    """
    path = _chain_path(graph, [origin] + wanted + [dest], style)
    if path:
        return path, list(wanted)
    for skip in wanted:
        rest = [s for s in wanted if s != skip]
        sub = _chain_path(graph, [origin] + rest + [dest], style)
        if sub:
            return sub, rest
    return None, []

def _segment_speed(a, b, km, style="rapida"):
    base = 74.0
    if km > 180:
        base = 88.0
    elif km < 45:
        base = 58.0
    if a["tier"] == 3 or b["tier"] == 3:
        base -= 6.0
    if a["tier"] == 1 and b["tier"] == 1:
        base -= 5.0
    # o perfil tambem muda o ritmo, nao so o tracado
    if style == "conforto":
        base *= 0.90
    elif style == "cenica":
        base *= 0.92
    elif style == "economica":
        base *= 0.96
    return base



def _fmt_duration(minutes):
    minutes = int(round(minutes))
    h, m = divmod(minutes, 60)
    if h == 0:
        return f"{m} min"
    return f"{h}h{m:02d}"

def plan_route(origin, dest, coach_id="scania_touring", dlcs=("base",), style="rapida",
               depart="08:00", pax_factor=1.0, night=False, seed=None, stops=None,
               terminals=True):
    """Gera a rota completa entre duas cidades.

    stops (lista de ids) forca paragens intermedas: o tracado passa
    obrigatoriamente por essas cidades, pela ordem indicada.

    Estilos:
      rapida/direta/economica/cenica  -> so para onde o utilizador escolheu
      conforto                        -> para nas cidades intermedas (tier 2+)
                                         e em trocos longos (terminals)
      direta                          -> zero paragens: devolve apenas a origem
                                         e o destino, sem descansos a meio.
    """
    if origin == dest:
        raise ValueError("Origem e destino precisam ser diferentes.")
    for cid in (origin, dest):
        if cid not in CITY_BY_ID:
            raise ValueError(f"Cidade desconhecida: {cid}")

    dlcs = tuple(dlcs or ("base",))
    ids = {c["id"] for c in cities_for_dlcs(dlcs)}
    if origin not in ids or dest not in ids:
        raise ValueError("Cidade fora dos DLCs selecionados.")

    graph = build_graph(dlcs)

    direct = style == "direta"
    # paragens escolhidas no mapa: o tracado passa por elas pela ordem pedida.
    # Uma rota direta nao tem paragens: e mesmo so origem -> destino.
    wanted = []
    if not direct:
        for cid in (stops or []):
            if cid in ids and cid not in (origin, dest) and cid not in wanted:
                wanted.append(cid)
    path, forced = _route_with_stops(graph, origin, wanted, dest, style)
    if path is None:
        # caminhos encadeados podem ter lacos (A->B->A); a rota direta e fiavel
        path, forced = _route_with_stops(graph, origin, [], dest, style)
    if path is None:
        raise ValueError("Não foi possível ligar as cidades com os DLCs ativos.")
    forced_set = set(forced)

    coach = COACH_BY_ID.get(coach_id, COACHES[0])
    rng = random.Random(seed if seed is not None else f"{origin}-{dest}-{style}")
    capacity = coach["seats"]

    try:
        hh, mm = (int(x) for x in str(depart).replace("h", ":").split(":")[:2])
    except ValueError:
        hh, mm = 8, 0
    depart_min = (hh * 60 + mm) % (24 * 60)

    pts = [CITY_BY_ID[cid] for cid in path]

    # ocupacao inicial influenciada por horario, porte das cidades e fator do usuario
    weight = sum(p["tier"] for p in pts) / max(1, len(pts))
    peak = 1.22 if (depart_min <= 9 * 60 or 16 * 60 <= depart_min <= 20 * 60) else 0.96
    base_load = min(0.97, 0.42 + 0.10 * weight) * peak
    if night:
        base_load *= 0.88
    start_pax = max(4, min(capacity, int(capacity * base_load * pax_factor * rng.uniform(0.9, 1.08))))

    def _point(city, kind, km, arrive, pax_after, board, alight, dwell, stop, rest=False):
        return {
            "id": city["id"],
            "name": city["name"],
            "country": city["country"],
            "cc": city["cc"],
            "lat": city["lat"],
            "lon": city["lon"],
            "tier": city["tier"],
            "kind": kind,
            "km_from_start": round(km, 1),
            "arrive": fmt_clock(arrive),
            "arrive_min": int(round(arrive)),
            "depart": fmt_clock(arrive + dwell),
            "depart_min": int(round(arrive + dwell)),
            "board": board,
            "alight": alight,
            "pax_on": pax_after,
            "dwell": dwell,
            "stop": stop,
            "rest": rest,
            "forced": bool(city["id"] in forced_set),
        }

    TERMINAL_MIN = 10
    clock = float(depart_min)
    cumulative = 0.0
    drive_acc = 0.0          # conducao seguida desde o ultimo descanso
    drive_min = 0.0          # conducao total (sem descansos nem esperas)
    rest_stops = 0
    boarded = start_pax

    # o relogio so anda depois do embarque: o servico parte na hora marcada
    points = [_point(pts[0], "origin", 0.0, clock, start_pax, start_pax, 0, TERMINAL_MIN, True)]
    clock += TERMINAL_MIN
    pax = start_pax

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        km = road_km(a, b)
        seg_min = km / _segment_speed(a, b, km, style) * 60.0
        clock += seg_min
        cumulative += km
        drive_acc += seg_min
        drive_min += seg_min

        rest = False
        # rota direta: sem descansos a meio (o servico e mesmo de ponta a ponta)
        if drive_acc >= REST_AFTER_MIN and not direct:
            clock += REST_DURATION_MIN
            drive_acc = 0.0
            rest_stops += 1
            rest = True

        kind = "dest" if i + 1 == len(pts) - 1 else "via"
        # paragens automaticas so no perfil conforto; nos restantes so param
        # as cidades que o utilizador escolheu (rota direta = nenhuma)
        auto_stop = style == "conforto" and (b["tier"] >= 2 or km > 130)
        is_stop = kind == "dest" or b["id"] in forced_set or auto_stop

        if kind == "dest":
            alight, board = pax, 0
        elif is_stop:
            alight = min(pax, int(pax * rng.uniform(0.10, 0.30)))
            room = capacity - (pax - alight)
            bump = 4 if b["tier"] == 3 else 0
            board = max(0, min(room, int(capacity * rng.uniform(0.06, 0.22)) + bump))
        else:
            alight = board = 0

        pax = pax - alight + board
        boarded += board
        if kind == "dest":
            pax = 0
        urban = URBAN_PENALTY_MIN + (5 if (style == "conforto" and is_stop) else 0)
        dwell = (urban if is_stop else 0) + (REST_DURATION_MIN if rest else 0)
        if kind == "dest":
            dwell = 0                          # o servico termina na chegada

        points.append(_point(b, kind, cumulative, clock, pax, board, alight, dwell, is_stop, rest))
        clock += dwell

    # ---- rota direta: colapsa tudo a origem -> destino -------------------
    if direct:
        origem = dict(points[0])
        destino = dict(points[-1])
        chegada = int(round(depart_min + TERMINAL_MIN + drive_min))
        destino.update({
            "km_from_start": round(cumulative, 1),
            "arrive_min": chegada,
            "arrive": fmt_clock(chegada),
            "depart_min": chegada,
            "depart": fmt_clock(chegada),
            "alight": start_pax,
            "board": 0,
            "pax_on": 0,
            "dwell": 0,
            "stop": True,
            "rest": False,
            "forced": False,
            "kind": "dest",
        })
        origem["stop"] = True
        origem["forced"] = False
        points = [origem, destino]
        rest_stops = 0

    # ---- economia -----------------------------------------------------
    total_km = cumulative
    # a duracao vem dos pontos: inclui descansos e esperas nos terminais
    total_min = points[-1]["arrive_min"] - depart_min
    if total_min <= 0:
        total_min += 24 * 60

    fare_per_km = 0.091 * (coach["comfort"] / 4.5)
    revenue = 0.0
    for i in range(len(points) - 1):
        seg = points[i + 1]["km_from_start"] - points[i]["km_from_start"]
        revenue += points[i]["pax_on"] * seg * fare_per_km
    revenue = max(revenue, total_km * 0.55)

    fuel_l = total_km * coach["consumption"] / 100.0
    # o perfil economico evita autoestradas: menos portagens, mais estrada
    fator_toll = 0.45 if style == "economica" else 1.0
    costs = {
        "fuel": round(fuel_l * FUEL_PRICE, 2),
        "tolls": round(total_km * 0.6 * TOLL_KM * fator_toll, 2),
        "driver": round(drive_min / 60.0 * DRIVER_WAGE_H, 2),
        "maint": round(total_km * 0.055, 2),
    }
    costs_total = round(sum(costs.values()), 2)
    revenue = round(revenue, 2)
    profit = round(revenue - costs_total, 2)

    stop_points = [p for p in points if p["stop"] and p["kind"] == "via"]
    scenic = min(100, int(len(points) * 4 + len({p["cc"] for p in points}) * 9 + (18 if style == "cenica" else 0)))
    difficulty = min(100, int(total_km / 26 + (12 if night else 0) + rest_stops * 5))
    xp = int(total_km * 1.7 + boarded * 2.5 + len(stop_points) * 15)
    leg = "Manha" if depart_min < 12 * 60 else ("Tarde" if depart_min < 18 * 60 else "Noite")

    return {
        "id": f"BR-{rng.randint(1000, 9999)}",
        "origin": CITY_BY_ID[origin],
        "destination": CITY_BY_ID[dest],

        "points": points,
        "stops": stop_points,
        "coach": coach,
        "style": style,
        "direct": direct,
        "night": bool(night),
        "depart_min": depart_min,
        "depart": fmt_clock(depart_min),
        "arrive": points[-1]["arrive"],
        "arrive_min": points[-1]["arrive_min"],
        "leg": leg,
        "total_km": round(total_km, 1),
        "drive_min": round(drive_min),
        "total_min": round(total_min),
        "drive_human": _fmt_duration(drive_min),
        "rest_stops": rest_stops,
        "revenue": revenue,
        "costs": costs,
        "costs_total": costs_total,
        "profit": profit,
        "profit_per_km": round(profit / max(total_km, 1), 2),
        "fuel_l": round(fuel_l, 1),
        "pax_total": boarded,
        "capacity": capacity,
        "xp": xp,
        "scenic": scenic,
        "difficulty": difficulty,
        "days": 1 if total_min < 12 * 60 else 2,
        "polyline": [[p["lon"], p["lat"]] for p in points],
        "title": f"{points[0]['name']} → {points[-1]['name']}",
    }


def random_trip(dlcs=("base",), style="rapida", coach_id="scania_touring", seed=None,
                origin=None, dest=None):
    """Sorteia uma rota interessante (distancia media/longa).

    origin/dest, quando dados, fixam uma ponta e sorteiam só a outra.
    """
    rng = random.Random(seed)
    pool = [c["id"] for c in cities_for_dlcs(tuple(dlcs or ("base",)))]
    if len(pool) < 2:
        raise ValueError("Precisas de pelo menos duas cidades nos DLCs ativos.")

    def ends():
        a = origin if origin in pool else rng.choice(pool)
        b = dest if (dest in pool and dest != a) else rng.choice([c for c in pool if c != a])
        return CITY_BY_ID[a], CITY_BY_ID[b]

    a, b = ends()
    for _ in range(80):
        a, b = ends()
        if 180 <= road_km(a, b) <= 1500:
            break
    return plan_route(a["id"], b["id"], coach_id=coach_id, dlcs=dlcs, style=style, seed=seed)
