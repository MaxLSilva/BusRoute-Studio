# -*- coding: utf-8 -*-
"""Leitor de tiles vectoriais (Mapbox Vector Tile, protocolo 2) sem dependencias.

O mapa ao vivo do HaulMP serve as estradas em /tiles/{z}/{x}/{y}.pbf, exactamente
o mesmo formato que a app vai desenhar: estradas reais, portagens, ferries e
areas. As coordenadas vem em extensao (inteiros de 0 a 8192) e sao convertidas
para lon/lat com a projecao Web Mercator.
"""
from __future__ import annotations

import math

EXTENT = 8192
_MERC_MAX = 85.05112878


def _varint(buf, i):
    """Le um varint (LEB128) e devolve (valor, indice seguinte)."""
    result = 0
    shift = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, i
        shift += 7


def _svarint(value):
    return (value >> 1) ^ -(value & 1)


def _decode_geometry(raw, base=0):
    """Decodifica um campo geometry (comandos MoveTo/LineTo/ClosePath)."""
    i = 0
    x = y = 0
    parts = []
    current = None
    while i < len(raw):
        cmd, i = _varint(raw, i)
        cid = cmd & 0x7
        count = cmd >> 3
        if cid == 7:  # ClosePath: o anel volta ao inicio
            if current:
                current.append(current[0])
            continue
        if cid in (1, 2):  # MoveTo / LineTo
            for _ in range(count):
                dx, i = _varint(raw, i)
                dy, i = _varint(raw, i)
                dx, dy = _svarint(dx), _svarint(dy)
                x += dx
                y += dy
                if cid == 1:
                    current = [(x, y)]
                    parts.append(current)
                elif current is None:
                    current = [(x, y)]
                    parts.append(current)
                else:
                    current.append((x, y))
        else:
            break
    return parts


def _clamp_lat(lat):
    return max(-_MERC_MAX, min(_MERC_MAX, lat))

def lonlat_to_tile(lon, lat, z):
    """Tile que contem (lon, lat) no zoom z."""
    n = 2 ** z
    lat = _clamp_lat(lat)
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def parse_tile(data, z, x, y):
    """Devolve uma lista de geometrias: dict(layer, kind, props, rings).

    kind: 'line' (1), 'poly' (3) ou 'point' (2). As coordenadas sao lon/lat.
    O servico entrega um protobuf 'Tile' com camadas; cada camada traz o nome,
    as chaves/valores das propriedades e, por feature, uma mensagem com as
    etiquetas, o tipo e a geometria codificada.
    """
    n = 2.0 ** z
    out = []
    i = 0
    size = len(data)
    while i < size:
        try:
            key, i = _varint(data, i)
        except IndexError:
            break
        field, wire = key >> 3, key & 7
        if wire == 2:
            length, i = _varint(data, i)
            end = i + length
            if field == 3:
                _parse_layer(data[i:end], z, x, y, n, out)
            i = end
            continue
        i = _skip(data, i, wire)
    return out


def _skip(buf, i, wire):
    if wire == 0:
        _, i = _varint(buf, i)
        return i
    if wire == 1:
        return i + 8
    if wire == 5:
        return i + 4
    length, i = _varint(buf, i)
    return i + length


def _nested_value(sub):
    """Valor da tabela: mensagem com uma string (1) ou um numero (5)."""
    i = 0
    while i < len(sub):
        try:
            key, i = _varint(sub, i)
        except IndexError:
            break
        field, wire = key >> 3, key & 7
        if wire == 2:
            length, i = _varint(sub, i)
            if field == 1:
                return sub[i:i + length].decode("utf-8", "replace")
            i += length
            continue
        if wire == 0:
            value, i = _varint(sub, i)
            if field == 5:
                return value
            continue
        i = _skip(sub, i, wire)
    return None


def _layer_fields(buf):
    """Camada: nome (1), features (2), chaves (3), valores (4) e extent (5).

    Cada feature e uma mensagem com as etiquetas (2), o tipo (3) e a
    geometria (4). As etiquetas sao pares (indice de chave, indice de valor).
    O extent declarado pela camada importa: o servico do HaulMP usa 4096 e
    um parser que assuma outro valor comprime todo o conteudo para o canto
    do tile (foi o que partia a malha entre tiles e tirava a rota das vias).
    """
    name = ""
    keys = []
    values = []
    feats = []
    extent = 0
    i = 0
    size = len(buf)
    while i < size:
        try:
            key, i = _varint(buf, i)
        except IndexError:
            break
        field, wire = key >> 3, key & 7
        if wire != 2:
            if wire == 0:
                value, i = _varint(buf, i)
                if field == 5:
                    extent = value
            else:
                i = _skip(buf, i, wire)
            continue
        length, i = _varint(buf, i)
        sub = buf[i:i + length]
        i += length
        if field == 1:
            name = sub.decode("utf-8", "replace")
        elif field == 2:
            feats.append(sub)
        elif field == 3:
            keys.append(sub.decode("utf-8", "replace"))
        elif field == 4:
            values.append(_nested_value(sub))
    return name, keys, values, feats, extent


def _parse_layer(buf, z, x, y, n, out):
    name, keys, values, feats, extent = _layer_fields(buf)
    for feat in feats:
        try:
            _parse_feature(feat, name, keys, values, z, x, y, n, out, extent)
        except Exception:
            continue


def _parse_feature(buf, layer, keys, values, z, x, y, n, out, extent=0):
    """Uma feature: etiquetas (2), tipo (3) e geometria (4)."""
    gtype = 0
    geom = b""
    tags = b""
    i = 0
    size = len(buf)
    while i < size:
        try:
            key, i = _varint(buf, i)
        except IndexError:
            break
        field, wire = key >> 3, key & 7
        if wire != 2:
            i = _skip(buf, i, wire)
            continue
        length, i = _varint(buf, i)
        sub = buf[i:i + length]
        i += length
        if field == 2:
            tags = sub
        elif field == 3:
            gtype = sub[0] if sub else 0
        elif field == 4:
            geom = sub
    props = {}
    j = 0
    while j < len(tags):
        try:
            k, j = _varint(tags, j)
            v, j = _varint(tags, j)
        except IndexError:
            break
        if k < len(keys) and v < len(values):
            props[keys[k]] = values[v]
    if not geom:
        return
    parts = _decode_geometry(geom)
    if not parts:
        return

    def conv(pt):
        largura = extent or EXTENT
        lon = -180.0 + (x + pt[0] / largura) / n * 360.0
        lat_merc = 1 - 2 * (y + pt[1] / largura) / n
        return (lon, math.degrees(math.atan(math.sinh(math.pi * lat_merc))))

    kind = {1: "point", 2: "line", 3: "poly"}.get(gtype)
    if kind is None:
        kind = "poly" if len(parts[0]) > 2 else "line"
    out.append({"layer": layer, "kind": kind, "props": props,
                "rings": [[conv(p) for p in part] for part in parts]})
