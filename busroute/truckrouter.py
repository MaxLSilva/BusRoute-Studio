"""Motor do mercado de cargas: percurso, prazos, custos e conquistas.

O tempo de conducao segue as regras que o ETS2 usa nos trabalhos de longo
curso: 4h30 de conducao entre pausas e um descanso diario de 11h. O prazo e
calculado a partir da distancia, como o mercado de cargas do jogo, para se ver
logo se o trabalho e apertado ou folgado.
"""
from __future__ import annotations

import math
import random

from . import trucks as TK
from .data import CITY_BY_ID, FUEL_PRICE, cities_for_dlcs, fmt_clock
from .router import _fmt_duration, _route_with_stops, build_graph, road_km, shortest_path

LOAD_MIN = 45          # carregar no expedidor
UNLOAD_MIN = 45        # descarregar no destinatario
FUEL_STOP_MIN = 12
BREAK_AFTER_MIN = 270  # 4h30
BREAK_MIN = 45
DAY_DRIVE_MIN = 540    # 9h de conducao por dia
DAY_REST_MIN = 660     # 11h de descanso diario
ESCORT_COST_H = 38.0   # escolta e batedor do Transporte Especial (EUR/h)


def _leg_speed(a, b, km, style, load):
    """Velocidade media do conjunto (km/h) para este troco."""
    base = 78.0 if km > 180 else (62.0 if km >= 45 else 46.0)
    if style == "economica":
        base -= 5.0
    elif style == "cenica":
        base -= 3.0
    if a["tier"] == 3 or b["tier"] == 3:
        base -= 7.0            # atravessar uma metropole custa tempo
    base -= 4.0 * load          # 40 t a subir nao andam como um autocarro
    return max(30.0, base)


def _parse_clock(text):
    try:
        hh, mm = (int(x) for x in str(text).replace("h", ":").split(":")[:2])
    except ValueError:
        hh, mm = 8, 0
    return (hh * 60 + mm) % (24 * 60)


def plan_job(origin, dest, truck_id="scania_r", trailer_id="curtainsider",
             cargo_name=None, mass_t=None, dlcs=("base",), style="rapida",
             depart="08:00", urgent=False, chain="single", own_trailer=True,
             seed=None, job_type="freight", stops=None, career=None,
             edition="standard", accessories=()):
    """Gera um trabalho de carga completo entre duas cidades.

    Devolve o mesmo tipo de dicionario que plan_route: pontos do percurso,
    relogio, custos, lucro, avisos e as conquistas que o trabalho serve.
    """
    if origin == dest:
        raise ValueError("Origem e destino precisam de ser diferentes.")
    for cid in (origin, dest):
        if cid not in CITY_BY_ID:
            raise ValueError("Cidade desconhecida: %s" % cid)

    dlcs = tuple(dlcs or ("base",))
    ids = {c["id"] for c in cities_for_dlcs(dlcs)}
    if origin not in ids or dest not in ids:
        raise ValueError("Cidade fora dos DLCs selecionados.")
    if chain not in TK.CHAIN_CAPACITY:
        raise ValueError("Combinação desconhecida: %s" % chain)
    if job_type not in TK.JOB_TYPE_LABEL:
        raise ValueError("Tipo de trabalho desconhecido: %s" % job_type)
    if job_type in ("special", "heavy"):
        chain = "single"      # o reboque destes DLC nao encadeia

    stops = [s for s in (stops or []) if s in ids and s not in (origin, dest)]
    tr = TK.truck(truck_id)
    wanted = TK.cargo_by_name(cargo_name) if cargo_name else None
    econ = TK.job_econ(job_type)
    # Pesadas e Especiais trazem o reboque do DLC: a carga manda no conjunto,
    # senao um Asphalt Miller de 44 t ficava num Curtainsider de 25 t.
    cargo = None
    tl = None
    if job_type in ("heavy", "special"):
        if wanted is None:
            wanted = random.Random(seed).choice(TK.cargos_for_job(job_type))
        for tid in wanted["trailers"]:
            if tid and wanted in TK.cargos_for_job(job_type, tid):
                tl = TK.trailer(tid)
                cargo = wanted
                break
    if tl is None:
        tl = TK.trailer(TK.trailer_for_job(job_type, trailer_id))
        valid = TK.cargos_for_job(job_type, tl["id"]) or TK.cargos_for(tl["id"])
        cargo = next((c for c in valid if wanted and c["name"] == wanted["name"]), None) or valid[0]
    capacity = round(tl["capacity"] * TK.CHAIN_CAPACITY[chain], 1)
    mass = float(mass_t if mass_t is not None else cargo["t"])
    clamped = False
    if mass > capacity:
        mass, clamped = capacity, True
    mass = max(1.0, mass)
    load = min(1.0, mass / max(capacity, 1.0))

    graph = build_graph(dlcs)
    if stops:
        path, passed = _route_with_stops(graph, origin, stops, dest, style)
        if not path:
            path = shortest_path(graph, origin, dest, style)
            passed = []
            if path:
                stops = []
    else:
        path = shortest_path(graph, origin, dest, style)
        passed = []
    if not path:
        raise ValueError("Não foi possível ligar as cidades com os DLCs ativos.")
    pts = [CITY_BY_ID[cid] for cid in path]

    # Com seed fixo o trabalho e reproduzivel (testes); sem seed cada clique em
    # "Gerar" sorteia um mercado novo, senao o botao parecia morto.
    rng = random.Random() if seed is None else random.Random(seed)
    pool = TK.companies_for(cargo)
    shipper = rng.choice(pool)
    receiver = rng.choice([c for c in pool if c != shipper] or pool)

    depart_min = _parse_clock(depart)
    clock = float(depart_min)
    points = [_point(pts[0], "origin", 0.0, clock, LOAD_MIN, day=1)]
    clock += LOAD_MIN

    consumption = tr["consumption"] * (0.80 + 0.32 * load)   # L/100 km carregado
    fuel_left = tr["tank"] * 0.95
    since_fuel = 0.0
    km_acc = 0.0
    drive_acc = 0.0
    drive_today = 0.0
    drive_min = 0.0
    rests = 0
    day = 1

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        km = road_km(a, b)
        minutes = km / _leg_speed(a, b, km, style, load) * 60.0
        clock += minutes
        km_acc += km
        drive_acc += minutes
        drive_today += minutes
        drive_min += minutes
        fuel_left -= km * consumption / 100.0
        since_fuel += km

        rest = fuel = False
        if drive_acc >= BREAK_AFTER_MIN:
            clock += BREAK_MIN
            drive_acc = 0.0
            rests += 1
            rest = True
        if drive_today >= DAY_DRIVE_MIN:
            clock += DAY_REST_MIN
            drive_today = 0.0
            drive_acc = 0.0
            day += 1
            rest = True
        if since_fuel >= 620 or fuel_left < 90:
            clock += FUEL_STOP_MIN
            fuel_left = tr["tank"] * 0.95
            since_fuel = 0.0
            fuel = True

        kind = "dest" if i + 1 == len(pts) - 1 else ("stop" if b["id"] in passed else "via")
        point = _point(b, kind, km_acc, clock, 0, day=day, rest=rest, fuel=fuel)
        point["stop"] = kind == "stop"
        point["forced"] = point["stop"]
        points.append(point)
        if kind == "dest":
            break

    arrive = points[-1]["arrive_abs"]
    total_km = km_acc
    total_min = arrive - depart_min
    if total_min <= 0:
        total_min += 24 * 60

    # O prazo do mercado ja conta com as pausas legais: o que sobra e a folga.
    # Nos trabalhos urgentes essa folga e curta (e por isso o trabalho paga mais).
    buffer_min = rng.randint(45, 150) if urgent else rng.randint(300, 720)
    deadline_abs = arrive + buffer_min
    slack = buffer_min

    fuel_l = total_km * consumption / 100.0
    adblue_l = total_km * TK.ADBLUE_L100 / 100.0
    # Quick Job paga a viagem ao motorista: combustivel, portagens e reparacoes
    # ficam com a empresa, o que explica o pagamento mais baixo.
    costs = {
        "fuel": round(fuel_l * FUEL_PRICE * econ["fuel"], 2),
        "adblue": round(adblue_l * TK.ADBLUE_PRICE * econ["adblue"], 2),
        "tolls": round(total_km * 0.62 * TK.TOLL_TRUCK_KM * econ["tolls"], 2),
        "driver": round(drive_min / 60.0 * TK.DRIVER_COST_H, 2),
        "maint": round(total_km * TK.MAINT_KM * econ["maint"], 2),
        "escort": 0.0,
    }
    if job_type == "special":
        escort_h = max(3.0, total_km / 62.0)
        costs["escort"] = round(escort_h * ESCORT_COST_H, 2)
    costs = {k: v for k, v in costs.items() if v}
    costs_total = round(sum(costs.values()), 2)

    rate = tl["rate"] * TK.CHAIN_SURCHARGE[chain] * (0.88 + 0.30 * load) * econ["revenue"]
    if urgent:
        rate *= 1.15
    if cargo.get("adr"):
        rate *= 1.08
    if not own_trailer:
        rate *= 0.92          # o mercado paga um pouco menos ao reboque alheio
    revenue = round(total_km * rate, 2)
    # bonus de companhia: cada companhia nova entregue rende mais nas seguintes
    company_bonus = career.company_reward(shipper, revenue) if career is not None else 0.0
    revenue = round(revenue + company_bonus, 2)
    profit = round(revenue - costs_total, 2)

    countries = [p["country"] for p in pts]
    allowed, why = TK.chain_allowed(chain, countries)
    warnings = []
    if job_type in ("heavy", "special"):
        over = mass - TK.LEGAL_MAX_T
        if over > 0:
            warnings.append(("warn", "Conjunto de %.1f t: %.1f t acima das 44 t legais. A escolta "
                                     "e as permissoes tratam do excedente." % (mass, over)))
        if cargo.get("dim"):
            lon, wid, hei = cargo["dim"]
            warnings.append(("info", "Dimensoes %.1f x %.1f x %.1f m: verifica alturas de pontes e "
                                     "linhas eletricas no percurso." % (lon, wid, hei)))
    if job_type == "quick":
        warnings.append(("info", "Quick Job: o camiao e o reboque sao da empresa e o combustivel, "
                                 "as portagens e as reparacoes vao por conta dela."))
    if job_type == "freight":
        warnings.append(("info", "Freight Market: vais com o teu camiao e o reboque da empresa. "
                                 "O GPS leva-te a empresa para engatar."))
    if job_type == "cargo" and not own_trailer:
        warnings.append(("bad", "Cargo Market so aceita reboque proprio: liga Reboque proprio "
                                "ou escolhe Freight Market."))
    if not allowed:
        warnings.append(("bad", why))
    if clamped:
        warnings.append(("warn", "Carga acima da capacidade do conjunto: baixei para %.1f t." % capacity))
    islands = sorted({TK.ISLAND_CITIES[c] for c in path if c in TK.ISLAND_CITIES})
    if islands:
        warnings.append(("info", "Rota com travessia de ferry (%s): reserva tempo para o embarque." % ", ".join(islands)))
    if cargo.get("adr"):
        warnings.append(("warn", "Carga ADR: nos tuneis e obrigatorio respeitar a sinalizacao laranja."))
    if cargo.get("oversize"):
        warnings.append(("warn", "Carga sobredimensionada: escolta e permissao de circulacao."))
    if slack < 0:
        warnings.append(("bad", "Com os descansos legais chegas %s depois do prazo. Sais mais cedo ou escolhes um trabalho menos apertado." % _fmt_duration(-slack)))
    elif slack < 60:
        warnings.append(("warn", "Chegas com apenas %s de folga: qualquer desvio ou engarrafamento entrega fora de horas." % _fmt_duration(slack)))
    if day > 1:
        warnings.append(("info", "Trabalho de %d dias: %d descansos diarios de 11h." % (day, day - 1)))

    xp = int(total_km * 1.2 + mass * 8 + (60 if urgent else 0) + (40 if cargo.get("adr") else 0)
             + (180 if job_type == "special" else 90 if job_type == "heavy" else 0))
    difficulty = min(100, int(total_km / 30 + mass * 1.4 + (12 if cargo.get("adr") else 0)
                             + (10 if cargo.get("oversize") else 0) + (8 if urgent else 0)))

    job = {
        "id": "CG-%d" % rng.randint(1000, 9999),
        "origin": CITY_BY_ID[origin],
        "destination": CITY_BY_ID[dest],
        "truck": tr,
        "trailer": tl,
        "cargo": cargo,
        "mass_t": round(mass, 1),
        "capacity_t": capacity,
        "load": round(load, 3),
        "chain": chain,
        "job_type": job_type,
        "job_label": TK.JOB_TYPE_LABEL[job_type],
        "stops": list(passed),
        "chain_label": TK.CHAIN_LABEL[chain],
        "style": style,
        "urgent": bool(urgent),
        "own_trailer": bool(own_trailer),
        "edition": edition if edition in TK.editions_for(truck_id) else "standard",
        "edition_label": TK.EDITION_LABEL.get(edition if edition in TK.editions_for(truck_id) else "standard", ""),
        "accessories": list(accessories or ()),
        "accessory_cost": TK.accessories_for(accessories),
        "governor": "governor" in (accessories or ()),
        "beacons": "beacons" in (accessories or ()),
        "truck_price": TK.price_of(truck_id, edition),
        "shipper": shipper,
        "receiver": receiver,
        "points": points,
        "path": list(path),
        "depart_min": depart_min,
        "depart": fmt_clock(depart_min),
        "arrive": points[-1]["arrive"],
        "arrive_min": points[-1]["arrive_abs"],
        "arrive_day": points[-1].get("day", 1),
        "deadline": fmt_clock(deadline_abs),
        "deadline_day": int(deadline_abs // (24 * 60)) + 1,
        "slack": slack,
        "total_km": round(total_km, 1),
        "drive_min": round(drive_min),
        "drive_human": _fmt_duration(drive_min),
        "total_min": round(total_min),
        "total_human": _fmt_duration(total_min),
        "rest_stops": rests,
        "days": day,
        "revenue": revenue,
        "company_bonus": round(company_bonus, 2),
        "costs": costs,
        "costs_total": costs_total,
        "profit": profit,
        "profit_per_km": round(profit / max(total_km, 1), 2),
        "rate_km": round(rate, 2),
        "fuel_l": round(fuel_l, 1),
        "adblue_l": round(adblue_l, 1),
        "xp": xp,
        "difficulty": difficulty,
        "warnings": warnings,
        "polyline": [[p["lon"], p["lat"]] for p in points],
        "title": "%s -> %s" % (points[0]["name"], points[-1]["name"]),
    }
    job["hits"] = achievement_hits(job)
    return job


def _point(city, kind, km, clock, dwell, day=1, rest=False, fuel=False):
    arrive = int(round(clock))
    return {
        "id": city["id"],
        "name": city["name"],
        "country": city["country"],
        "cc": city["cc"],
        "lat": city["lat"],
        "lon": city["lon"],
        "tier": city["tier"],
        "kind": kind,
        "km": round(km, 1),
        "km_from_start": round(km, 1),
        "arrive": fmt_clock(arrive),
        "arrive_abs": arrive,
        "depart": fmt_clock(arrive + dwell),
        "dwell": dwell,
        "stop": False,
        "forced": False,
        "day": day,
        "rest": rest,
        "fuel": fuel,
    }


def achievement_hits(job):
    """Conquistas reais do catalogo que este trabalho ajuda a cumprir."""
    hits = []
    seen = set()

    def add(key, reason):
        if key not in seen:
            seen.add(key)
            hits.append({"key": key, "reason": reason})

    km = job["total_km"]
    if km >= 2000:
        add("job_2000_km", "%s km numa entrega unica (precisa de 2 000)." % f"{km:,.0f}".replace(",", " "))
    if job["urgent"] and km >= 550:
        add("job_urgent", "Urgente com %s km: o prazo fica curto, como a conquista pede." % f"{km:,.0f}".replace(",", " "))
    if km >= 1000:
        add("perfect_delivery", "Entrega perfeita exige 1 000 km ou mais e zero danos.")
    if job["revenue"] >= 130000 and km >= 2200:
        add("job_no_ferry", "Acima de 130 000 EUR e 2 200 km.")
    elif km >= 2200 and job["revenue"] >= 130000 * 0.8:
        add("job_no_ferry", "Faltam %.0f EUR de receita: uma carga mais pesada ou urgente "
            "resolve." % (130000 - job["revenue"]))
    if job["mass_t"] >= 25:
        add("hc_250t5jobs", "Esta carga pesa %.0f t: cinco destas somam 250 t." % job["mass_t"])
    if job["cargo"].get("oversize"):
        add("st_first_cargo", "Carga sobredimensionada, como as do Transporte Especial.")
    cargo = job["cargo"]
    if cargo.get("special"):
        add("st_first_cargo", "Carga do Transporte Especial (sobredimensionada, com escolta).")
        add("st_all_cargos", "Uma das 17 cargas especiais do DLC (a conquista pede dez).")
        add("job_all_trailer_types", "As cargas especiais contam para o tipo Maquinaria.")
    elif cargo.get("heavy"):
        add("hc_firstjob", "Carga do Heavy Cargo Pack: %.0f t." % cargo["t"])
        add("hc_allcargos", "Uma das onze cargas do Heavy Cargo Pack (a conquista pede oito).")
        if cargo["name"] == "Silo gigante":
            add("st_silo", "E o Silo gigante do Transporte Especial.")
        if cargo["name"] == "Chassis de dumper":
            add("st_cat_785c", "E o chassis do camiao basculante do Transporte Especial.")
        if cargo["name"] == "Barco de servico":
            add("st_pilot_boat", "E o barco de servico do Transporte Especial.")
        add("job_all_trailer_types", 'Cobre a categoria "%s" dos oito tipos de carga da conquista.'
            % TK.CLASS_LABEL.get(cargo.get("cls"), "Carga"))
    else:
        add("job_all_trailer_types",
            'Cobre a categoria "%s" dos oito tipos de carga da conquista.' % TK.CLASS_LABEL.get(cargo.get("cls"), "Carga"))
    if job.get("job_type") == "quick":
        add("quick_travel_to_hq", "O Quick Job arranca o camiao na empresa, como a viagem rapida.")
        add("job_15_companies", "Fica para a empresa de %s." % job["shipper"])
    if job.get("edition") and job.get("edition") != "standard":
        add("metallic_multi_color_paint",
            "Escolheste a %s: as edicoes da 1.62 saem com pintura propria." % job["edition_label"])
    if job.get("accessories"):
        add("metallic_multi_color_paint",
            "Levas %d acessorios montados no concessionario." % len(job["accessories"]))
    if job.get("governor") and job.get("beacons"):
        add("st_first_cargo", "Pirilampos de escolta e limitador 90: o conjunto do Transporte Especial.")
    add("jobs_30_cargo", '"%s" conta como uma das 30 cargas diferentes.' % job["cargo"]["name"])
    add("999_km_with_each_brand", "999 km com um %s teu." % job["truck"]["brand"])
    return hits


def random_job(dlcs=("base",), style="rapida", truck_id="scania_r", seed=None,
               origin=None, dest=None, trailer_id=None, depart="08:00", urgent=False,
               chain="single", own_trailer=True, job_type="freight"):
    """Sorteia um trabalho com distancia de mercado (250 a 2 200 km)."""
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
        if 250 <= road_km(a, b) <= 2200:
            break
    if job_type in ("heavy", "special"):
        pool = TK.cargos_for_job(job_type)
        cargo = rng.choice(pool)
        trailer_id = trailer_id or cargo["trailers"][0]
    elif trailer_id and TK.cargos_for_job(job_type, trailer_id):
        cargo = rng.choice(TK.cargos_for_job(job_type, trailer_id))
    else:
        trailer = rng.choice([t for t in TK.TRAILERS if TK.cargos_for_job(job_type, t["id"])])
        trailer_id = trailer["id"]
        cargo = rng.choice(TK.cargos_for_job(job_type, trailer_id))
    return plan_job(a["id"], b["id"], truck_id=truck_id, trailer_id=trailer_id,
                    cargo_name=cargo["name"], dlcs=dlcs, style=style, seed=seed,
                    depart=depart, urgent=urgent, chain=chain, own_trailer=own_trailer,
                    job_type=job_type)