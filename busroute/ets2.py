# -*- coding: utf-8 -*-
"""Leitura local do ETS2: DLCs no disco, perfis guardados e estado das conquistas."""
from __future__ import annotations

import glob
import os
import shutil
import re
import functools
import struct
import zlib

APPID = "227300"
GAME_DIR = "Euro Truck Simulator 2"


# --------------------------------------------------------------- Steam
def _steam_roots():
    out = []
    env = os.environ
    for key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "PROGRAMW6432"):
        base = env.get(key)
        if base:
            out.append(os.path.join(base, "Steam"))
    local = env.get("LOCALAPPDATA")
    if local:
        out.append(os.path.join(local, "Steam"))
    return [p for p in out if os.path.isdir(p)]


def find_steam():
    for path in _steam_roots():
        if os.path.isdir(os.path.join(path, "steamapps")):
            return path
    return None


def library_folders(steam=None):
    steam = steam or find_steam()
    if not steam:
        return []
    folders = [steam]
    vdf = os.path.join(steam, "steamapps", "libraryfolders.vdf")
    try:
        with open(vdf, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    except OSError:
        return folders
    for m in re.finditer(r'"path"\s+"([^"]+)"', raw):
        path = m.group(1).replace("\\\\", "\\")
        if os.path.isdir(path) and path not in folders:
            folders.append(path)
    return folders


def find_game(steam=None):
    """Pasta de instalacao do ETS2 (a que tiver bin/)."""
    for lib in library_folders(steam):
        cand = os.path.join(lib, "steamapps", "common", GAME_DIR)
        if os.path.isdir(os.path.join(cand, "bin")):
            return cand
    return None



# --------------------------------------------------------------- perfis
def _documentos():
    """Pasta Documentos do Windows (a do OneDrive, se for essa a usada)."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        ) as chave:
            valor, _tipo = winreg.QueryValueEx(chave, "Personal")
        valor = os.path.expandvars(valor)
        if os.path.isdir(valor):
            return valor
    except Exception:
        pass
    for chave in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        base = os.environ.get(chave)
        if not base:
            continue
        for nome in ("Documentos", "Documents"):
            candidata = os.path.join(base, nome)
            if os.path.isdir(candidata):
                return candidata
    for chave in ("USERPROFILE", "HOME"):
        base = os.environ.get(chave)
        if base:
            return os.path.join(base, "Documents")
    return None


def profiles_root():
    """Pasta ``profiles`` do ETS2: Documentos\\Euro Truck Simulator 2\\profiles."""
    docs = _documentos()
    if not docs:
        return None
    return os.path.join(docs, GAME_DIR, "profiles")


def saves_root():
    """Pasta de dados do jogo (``profiles`` ou a nuvem da Steam, em alternativa)."""
    raiz = profiles_root()
    if raiz and os.path.isdir(raiz):
        return os.path.dirname(raiz)
    for chave in ("USERPROFILE", "HOME"):
        base = os.environ.get(chave)
        if not base:
            continue
        for nome in ("Documents", "Documentos"):
            candidata = os.path.join(base, nome, GAME_DIR)
            if os.path.isdir(candidata):
                return candidata
    steam_dir = find_steam()
    if steam_dir:
        found = sorted(glob.glob(os.path.join(steam_dir, "userdata", "*", APPID, "remote")))
        for candidata in found:
            if os.path.isdir(os.path.join(candidata, "profiles")):
                return candidata
    return None


def _profile_info(folder):
    """Le profile.sii de um perfil e devolve nome, empresa e nivel."""
    path = os.path.join(folder, "profile.sii")
    if not os.path.isfile(path):
        return None
    info = {"folder": folder, "name": os.path.basename(folder), "company": "",
            "level": 0, "money": 0, "distance": 0, "saves": 0, "newest": ""}
    try:
        text = _read_sii(path)
    except Exception:
        return None
    if not text:
        return None
    name = _first(text, r"profile_name:\s*(.+)") or _first(text, r"name:\s*\"([^\"]+)\"")
    if name:
        info["name"] = name.strip().strip("")
    info["company"] = _first(text, r"company_name:\s*\"([^\"]*)\"") or ""
    info["company"] = info["company"].strip().strip("")
    level = _first(text, r"level:\s*(\\d+)")
    if level:
        info["level"] = int(level)
    money = _first(text, r"money:\s*(\\d+)")
    if money:
        info["money"] = int(money)
    return info


def _first(text, pattern):
    m = re.search(pattern, text)
    return m.group(1) if m else None

def profiles():
    """Lista de perfis em Documentos\\Euro Truck Simulator 2\\profiles."""
    raiz = profiles_root()
    if not raiz or not os.path.isdir(raiz):
        if saves_root():
            raiz = os.path.join(saves_root(), "profiles")
        else:
            return []
    out = []
    for folder in glob.glob(os.path.join(raiz, "*")):
        if not os.path.isdir(folder) or not os.path.isfile(os.path.join(folder, "profile.sii")):
            continue
        info = _profile_info(folder)
        if not info:
            continue
        saves = sorted(glob.glob(os.path.join(folder, "save", "*")),
                       key=lambda p: os.path.getmtime(p), reverse=True)
        info["saves"] = len(saves)
        if saves:
            info["newest"] = saves[0]
            info["name"] = info["name"] or os.path.basename(saves[0])
        out.append(info)
    out.sort(key=lambda p: os.path.getmtime(p["folder"]), reverse=True)
    return out


def active_profile(profiles_list=None):
    profs = profiles_list if profiles_list is not None else profiles()
    return profs[0] if profs else None


def save_file(profile):
    """game.sii do save mais recente do perfil."""
    if not profile:
        return None
    for slot in ("save/1", "save/2", "save/3", "save/autosave"):
        cand = os.path.join(profile["folder"], *slot.split("/"), "game.sii")
        if os.path.isfile(cand):
            return cand
    saves = sorted(glob.glob(os.path.join(profile["folder"], "save", "*")),
                   key=lambda p: os.path.getmtime(p), reverse=True)
    for slot in saves:
        cand = os.path.join(slot, "game.sii")
        if os.path.isfile(cand):
            return cand
    return None


# ------------------------------------------------------------ ficheiros
def _read_sii(path):
    """Devolve o texto SII de um ficheiro (texto, ScsC cifrado ou BSII binario)."""
    with open(path, "rb") as fh:
        data = fh.read()
    if not data:
        return ""
    sig = data[:4]
    if sig == b"ScsC":
        try:
            return _decrypt_scsc(data)
        except SaveBinario:
            raise
        except Exception:
            # save cifrado que nao se deixa abrir: fica tratado como binario
            raise SaveBinario()
    if sig == b"BSII":
        try:
            return decode_bsii(data)
        except SaveBinario:
            raise
        except Exception:
            # versao/estrutura que o leitor ainda nao conhece: trata-se como
            # save binario (o utilizador pode passar o jogo a gravar em texto)
            raise SaveBinario()
    if sig == b"SiiN":
        return data.decode("utf-8", "replace")
    return data.decode("utf-8", "replace")

# -------------------------------------------------------------- AES-256
_AES_SBOX = None


def _rotl8(value, shift):
    return ((value << shift) | (value >> (8 - shift))) & 0xFF


def _aes_tables():
    """S-box do AES (Rijndael sobre GF(2^8) com x^8+x^4+x^3+x+1)."""
    global _AES_SBOX
    if _AES_SBOX is not None:
        return _AES_SBOX
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ (p << 1) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ _rotl8(q, 1) ^ _rotl8(q, 2) ^ _rotl8(q, 3) ^ _rotl8(q, 4)
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    _AES_SBOX = sbox
    return sbox


def _gmul(a, b):
    """Produto no campo GF(2^8) (duplicacoes sucessivas)."""
    out = 0
    for _ in range(8):
        if b & 1:
            out ^= a
        a = ((a << 1) ^ (0x1B if a & 0x80 else 0)) & 0xFF
        b >>= 1
    return out


_AES_MIX = (2, 3, 1, 1)
_AES_INV_MIX = (14, 11, 13, 9)


def _aes_expand(key):
    """Chave expandida: lista de palavras (colunas) + numero de rounds."""
    sbox = _aes_tables()
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4 * (nr + 1)):
        temp = list(w[i - 1])
        if i % nk == 0:
            temp = [sbox[temp[1]], sbox[temp[2]], sbox[temp[3]], sbox[temp[0]]]
            temp[0] ^= rcon
            rcon = _gmul(rcon, 2)
        elif nk > 6 and i % nk == 4:
            temp = [sbox[b] for b in temp]
        w.append([w[i - nk][j] ^ temp[j] for j in range(4)])
    return w, nr


def _ror(x, n):
    """Roda 32 bits para a direita."""
    return ((x >> n) | (x << (32 - n))) & 0xFFFFFFFF


def _aes_t_tables():
    """Tabelas T do AES (forma rapida: 4 lookups por coluna em vez de 4x GMUL)."""
    global _AES_TE0, _AES_TD0
    try:
        return _AES_TE0, _AES_TD0
    except NameError:
        pass
    sbox = _aes_tables()
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i

    def rotl(x, n):
        return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF

    te0 = [0] * 256
    td0 = [0] * 256
    for x in range(256):
        s = sbox[x]
        te0[x] = ((_gmul(s, 2) << 24) | (s << 16) | (s << 8) | _gmul(s, 3))
        i = inv[x]
        td0[x] = ((_gmul(i, 14) << 24) | (_gmul(i, 9) << 16) | (_gmul(i, 13) << 8) | _gmul(i, 11))
    _AES_TE0, _AES_TD0 = te0, td0
    return te0, td0


def _aes_shift_rows(state, inverse=False):
    """ShiftRows: a linha r roda r posicoes dentro das colunas."""
    out = [[0] * 4 for _ in range(4)]
    for c in range(4):
        for r in range(4):
            src = (c - r) % 4 if inverse else (c + r) % 4
            out[c][r] = state[src][r]
    return out

def _aes_round_keys(key):
    """Chave expandida como 4 (nr+1) palavras de 32 bits."""
    words, _nr = _aes_expand(key)
    return [int.from_bytes(bytes(w), "big") for w in words]



@functools.lru_cache(maxsize=8)
def _aes_inv_tables(key):
    """Chave expandida + Sbox inversa, calculadas uma vez por chave."""
    sbox = _aes_tables()
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    words, nr = _aes_expand(key)
    return tuple(tuple(w) for w in words), nr, tuple(inv), tuple(sbox)


def _aes_decrypt_block(block, key):
    """Inverte um bloco de 16 bytes do AES (sem GMUL por bloco).

    A inversa com a S-box "de decifrar" (inv) e a forma habitual: 4 consultas
    e uma mistura de colunas por coluna. Os saves grandes tem ~1.4 MB: da
    vezes a leitura do save era o que prendia a vista de conquistas.
    """
    words, nr, inv, _sbox = _aes_inv_tables(key)
    state = [list(block[4 * i:4 * i + 4]) for i in range(4)]
    for c in range(4):
        w = words[4 * nr + c]
        col = state[c]
        col[0] ^= w[0]
        col[1] ^= w[1]
        col[2] ^= w[2]
        col[3] ^= w[3]
    for rnd in range(nr - 1, -1, -1):
        state = _aes_shift_rows(state, inverse=True)
        base = 4 * rnd
        for c in range(4):
            w = words[base + c]
            col = state[c]
            col[0] = inv[col[0]] ^ w[0]
            col[1] = inv[col[1]] ^ w[1]
            col[2] = inv[col[2]] ^ w[2]
            col[3] = inv[col[3]] ^ w[3]
        if rnd:
            state = [_mix_col(col) for col in state]
    return bytes([b for col in state for b in col])


def _aes_encrypt_block(block, key):
    """Cifra um bloco de 16 bytes do AES (necessario para reescrever saves)."""
    sbox = _aes_tables()
    words, nr = _aes_expand(key)
    state = [list(block[4 * i:4 * i + 4]) for i in range(4)]
    for c in range(4):
        w = words[c]
        col = state[c]
        col[0] ^= w[0]
        col[1] ^= w[1]
        col[2] ^= w[2]
        col[3] ^= w[3]
    for rnd in range(1, nr + 1):
        base = 4 * rnd
        state = [[sbox[state[c][r]] for r in range(4)] for c in range(4)]
        state = _aes_shift_rows(state)
        if rnd != nr:
            state = [_mix_col_inv(col) for col in state]
        state = [[state[c][r] ^ words[base + c][r] for r in range(4)]
                 for c in range(4)]
    return bytes([b for col in state for b in col])


def _mix_col_inv(col):
    """MixColumns de cifrar (tabelas de GF(2^8))."""
    a0, a1, a2, a3 = col
    return [
        _GMUL2[a0] ^ _GMUL3[a1] ^ a2 ^ a3,
        a0 ^ _GMUL2[a1] ^ _GMUL3[a2] ^ a3,
        a0 ^ a1 ^ _GMUL2[a2] ^ _GMUL3[a3],
        _GMUL3[a0] ^ a1 ^ a2 ^ _GMUL2[a3],
    ]


def _mix_col(col):
    """InvMixColumns expandido com tabelas de GF(2^8) (sem GMUL por bloco)."""
    a0, a1, a2, a3 = col
    return [
        _GMUL14[a0] ^ _GMUL11[a1] ^ _GMUL13[a2] ^ _GMUL9[a3],
        _GMUL9[a0] ^ _GMUL14[a1] ^ _GMUL11[a2] ^ _GMUL13[a3],
        _GMUL13[a0] ^ _GMUL9[a1] ^ _GMUL14[a2] ^ _GMUL11[a3],
        _GMUL11[a0] ^ _GMUL13[a1] ^ _GMUL9[a2] ^ _GMUL14[a3],
    ]


def _gmul_table(n):
    return tuple(_gmul(x, n) for x in range(256))


_GMUL2 = _gmul_table(2)
_GMUL3 = _gmul_table(3)
_GMUL9 = _gmul_table(9)
_GMUL11 = _gmul_table(11)
_GMUL13 = _gmul_table(13)
_GMUL14 = _gmul_table(14)

# Chave AES-256 fixa usada pela SCS nos ficheiros ScsC (publica, dos mods SII_Decrypt).
_SCSC_KEY = bytes.fromhex(
    "2a5fcb1791d22fb60245b3d8369ed0b2"
    "c27371563fbf1f3c9edf6b11825a5d0a"
)


class SaveBinario(ValueError):
    """Save no formato binario do ETS2 (g_save_format 0): sem paragens legiveis."""

    def __init__(self, motivo=""):
        texto = ("O ETS2 está a guardar em formato binário (g_save_format 0) e a app "
                 "não consegue ler as paragens deste save. Carrega em «Saves em texto» "
                 "(com o jogo fechado) e depois em «Sincronizar com o jogo».")
        if motivo:
            texto = motivo + " " + texto
        ValueError.__init__(self, texto)


def _decrypt_scsc(data):
    """ScsC: 56 bytes de cabecalho ("ScsC", HMAC-32, IV-16, tamanho u32) + AES-256-CBC + zlib.

    A chave AES-256 e a chave fixa do jogo, conhecida da comunidade de mods.
    """
    iv = data[36:52]
    size = struct.unpack_from("<I", data, 52)[0]
    payload = data[56:]
    out = bytearray()
    prev = iv
    pos = 0
    while pos + 16 <= len(payload):
        block = payload[pos:pos + 16]
        pos += 16
        plain = _aes_decrypt_block(block, _SCSC_KEY)
        out += bytes(a ^ b for a, b in zip(plain, prev))
        prev = block
    pad = out[-1] if out else 0
    if 1 <= pad <= 16 and len(out) >= pad:
        out = out[:-pad]
    if size and size <= len(out):
        out = out[:size]
    blob = bytes(out)
    for wbits in (zlib.MAX_WBITS, -zlib.MAX_WBITS):
        try:
            blob = zlib.decompress(blob, wbits)
            break
        except zlib.error:
            continue
    if blob[:4] == b"BSII":
        return decode_bsii(blob)
    return blob.decode("utf-8", "replace")


# ------------------------------------------------------- BSII (binario)
_VALUE_TYPES = {0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C,
                0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x17, 0x18, 0x19, 0x1A, 0x25, 0x26,
                0x27, 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2F, 0x31, 0x32, 0x33, 0x34, 0x35,
                0x36, 0x37, 0x38, 0x39, 0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x41}

_ALPHA = "0123456789abcdefghijklmnopqrstuvwxyz_"


def _decode_id(value):
    value &= ~(1 << 63)
    out = []
    while value:
        idx = value % 38
        value //= 38
        if not 1 <= idx <= 37:
            return ""
        out.append(_ALPHA[idx - 1])
    return "".join(reversed(out))


class _BSII:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def u8(self):
        v = self.data[self.pos]
        self.pos += 1
        return v

    def u16(self):
        v = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return v

    def u32(self):
        v = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return v

    def u64(self):
        v = struct.unpack_from("<Q", self.data, self.pos)[0]
        self.pos += 8
        return v

    def f32(self):
        v = struct.unpack_from("<f", self.data, self.pos)[0]
        self.pos += 4
        return v

    def string(self):
        n = self.u32()
        s = self.data[self.pos:self.pos + n]
        self.pos += n
        return s.decode("utf-8", "replace")

    def ident(self):
        """Le um ID (pointer) e devolve o texto usado no SII."""
        length = self.u8()
        if length == 0:
            return "null"
        if length == 0xFF:
            name = "_nameless"
            while True:
                v = self.u64()
                if not v:
                    break
                name += ".%x" % v
            return name
        parts = [_decode_id(self.u64()) for _ in range(length)]
        return ".".join(p for p in parts if p)

def _bsii_value(rd, vtype):
    if vtype == 0x01:
        return rd.string()
    if vtype == 0x03:
        return _decode_id(rd.u64())
    if vtype == 0x05:
        return rd.f32()
    if vtype == 0x07:
        return (rd.f32(), rd.f32())
    if vtype == 0x09:
        return (rd.f32(), rd.f32(), rd.f32())
    if vtype == 0x0B:
        return (rd.f32(), rd.f32(), rd.f32(), rd.f32())
    if vtype == 0x19:
        return (rd.f32(), rd.f32(), rd.f32(), rd.f32(), rd.f32(), rd.f32(), rd.f32(), rd.f32())
    if vtype == 0x25:
        return rd.u32() - 0x100000000
    if vtype == 0x27:
        return rd.u32()
    if vtype == 0x29:
        return rd.u16() - 0x10000
    if vtype == 0x2B:
        return rd.u16()
    if vtype == 0x2F:
        return rd.u32()
    if vtype == 0x31:
        return rd.u64() - 0x10000000000000000
    if vtype == 0x33:
        return rd.u64()
    if vtype == 0x35:
        return rd.u8() != 0
    if vtype == 0x37:
        return rd.u32()
    if vtype in (0x39, 0x3B, 0x3D):
        return rd.ident()
    if vtype == 0x41:
        return (rd.u32(), rd.u32())
    raise ValueError("tipo binário não suportado: 0x%x" % vtype)


def _bsii_array(rd, vtype):
    n = rd.u32()
    base = {0x02: 0x01, 0x04: 0x03, 0x06: 0x05, 0x08: 0x08, 0x0A: 0x09, 0x0C: 0x0B,
            0x0E: 0x0D, 0x10: 0x0F, 0x12: 0x11, 0x18: 0x17, 0x1A: 0x19, 0x26: 0x25,
            0x28: 0x27, 0x2A: 0x29, 0x2C: 0x2B, 0x32: 0x31, 0x34: 0x33, 0x36: 0x35,
            0x38: 0x37, 0x3A: 0x39, 0x3C: 0x3B, 0x3E: 0x3D}.get(vtype, vtype)
    return [_bsii_value(rd, base) for _ in range(n)]


def decode_bsii(data):
    """Converte um save binario (BSII) no texto SII equivalente."""
    out = []
    rd = _BSII(data)
    if rd.data[:4] != b"BSII":
        raise ValueError("não é um ficheiro BSII")
    rd.pos = 4
    version = rd.u32()
    if version not in (1, 2, 3):
        raise ValueError("versão BSII desconhecida: %d" % version)
    structs = {}
    order = []
    while rd.pos < len(data):
        block = rd.u32()
        if block == 0:
            valid = rd.u8()
            if not valid:
                continue
            sid = rd.u32()
            sname = rd.string()
            fields = []
            while True:
                vt = rd.u32()
                if vt == 0:
                    break
                vname = rd.string()
                extra = None
                if vt == 0x37:
                    extra = {}
                    for _ in range(rd.u32()):
                        key = rd.u32()
                        extra[key] = rd.string()
                fields.append((vt, vname, extra))
            structs[sid] = (sname, fields)
            order.append(sid)
            continue
        if block not in structs:
            raise ValueError("estrutura %d desconhecida" % block)
        sname, fields = structs[block]
        ident = rd.ident()
        lines = ["%s : %s {" % (sname, ident)]
        for vt, vname, extra in fields:
            if vt in (0x02, 0x04, 0x06, 0x08, 0x0A, 0x0C, 0x0E, 0x10, 0x12, 0x18, 0x1A,
                      0x26, 0x28, 0x2A, 0x2C, 0x32, 0x34, 0x36, 0x38, 0x3A, 0x3C, 0x3E):
                values = _bsii_array(rd, vt)
                lines.append("  %s: %d" % (vname, len(values)))
                for i, v in enumerate(values):
                    lines.append('  %s[%d]: %s' % (vname, i, _sii_repr(v)))
            else:
                v = _bsii_value(rd, vt)
                if extra and isinstance(v, int) and v in extra:
                    v = extra[v]
                lines.append("  %s: %s" % (vname, _sii_repr(v)))
        lines.append("}")
        out.append("\n".join(lines))
    return "SiiNunit\n{\n" + "\n".join(out) + "\n}\n"


def _sii_repr(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return "%.6f" % value
    if isinstance(value, tuple):
        return "(" + ", ".join("%.6f" % v if isinstance(v, float) else str(v) for v in value) + ")"
    if isinstance(value, str):
        if re.fullmatch(r"[A-Za-z0-9_.\-]+", value):
            return value
        return '"' + value.replace('"', '\\"') + '"'
    return str(value)

# ------------------------------------------------------------ progresso
def _bkv(data):
    """Le um ficheiro BKV da Valve (esquema/estatisticas) para dicionarios Python."""
    size = len(data)
    int32 = struct.Struct("<i")
    float32 = struct.Struct("<f")
    uint32 = struct.Struct("<I")
    int64 = struct.Struct("<q")

    def cstr(pos):
        end = data.find(b"\x00", pos)
        if end < 0:
            end = size
        return data[pos:end].decode("utf-8", "replace"), end + 1

    def value(pos, vtype):
        if vtype in (0x01, 0x05, 0x06):
            return cstr(pos)
        if vtype == 0x02:
            return int32.unpack_from(data, pos)[0], pos + 4
        if vtype == 0x03:
            return float32.unpack_from(data, pos)[0], pos + 4
        if vtype == 0x04:
            return uint32.unpack_from(data, pos)[0], pos + 4
        if vtype in (0x07, 0x0A):
            return int64.unpack_from(data, pos)[0], pos + 8
        raise ValueError("BKV: tipo desconhecido 0x%02x" % vtype)

    def obj(pos):
        out = {}
        while pos < size:
            vtype = data[pos]
            pos += 1
            if vtype == 0x08:
                return out, pos
            key, pos = cstr(pos)
            if vtype == 0x00:
                out[key], pos = obj(pos)
            else:
                out[key], pos = value(pos, vtype)
        return out, pos

    return obj(0)[0]


def _steam_userdata(steam_dir):
    folder = os.path.join(steam_dir or "", "userdata")
    try:
        return [os.path.join(folder, n) for n in sorted(os.listdir(folder))
                if n.isdigit() and os.path.isdir(os.path.join(folder, n))]
    except OSError:
        return []


def _steam_stats_dirs(steam_dir):
    """Pastas com o esquema e as estatisticas do jogo (cache + userdata)."""
    if not steam_dir:
        return []
    dirs = [os.path.join(steam_dir, "appcache", "stats")]
    dirs += [os.path.join(u, APPID) for u in _steam_userdata(steam_dir)]
    return dirs


def _achievement_schema(search_dirs):
    """Indice bit->nome e id->nome do progresso, lidos dos esquemas da Steam."""
    bits = {}
    progress = {}
    for folder in search_dirs:
        try:
            files = [n for n in os.listdir(folder) if n.startswith("UserGameStatsSchema_%s" % APPID) and n.endswith(".bin")]
        except OSError:
            continue
        for name_file in sorted(files):
            path = os.path.join(folder, name_file)
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as fh:
                    app = _bkv(fh.read()).get(APPID) or {}
                stats = app.get("stats") or {}
            except (OSError, ValueError):
                continue
            for stat_id, stat in stats.items():
                for bit, item in (stat.get("bits") or {}).items():
                    name = item.get("name")
                    if name:
                        bits[(str(stat_id), str(bit))] = name
                name = stat.get("name") or ""
                if isinstance(name, str) and name.endswith("-progress"):
                    progress[str(stat_id)] = name[:-len("-progress")]
        if bits:
            break
    return bits, progress


def steam_achievements():
    """Le o estado das conquistas guardado pela Steam na maquina."""
    steam_dir = find_steam()
    search_dirs = _steam_stats_dirs(steam_dir)
    bits, progress_names = _achievement_schema(search_dirs)
    accounts = [os.path.basename(os.path.normpath(u)) for u in _steam_userdata(steam_dir)]
    info = {"unlocked": {}, "progress": {}, "account": accounts[0] if accounts else "",
            "steam": steam_dir, "ok": False, "motivo": "sem esquema da Steam"}
    if not bits and not progress_names:
        return info
    paths = []
    for folder in search_dirs:
        if not os.path.isdir(folder):
            continue
        paths += sorted(glob.glob(os.path.join(folder, "UserGameStats_*_%s.bin" % APPID)))
    for path in paths:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "rb") as fh:
                cache = _bkv(fh.read()).get("cache") or {}
        except (OSError, ValueError):
            continue
        mask_entry = cache.get("4")
        if isinstance(mask_entry, dict):
            mask = int(mask_entry.get("data", 0)) & 0xFFFFFFFF
            times = mask_entry.get("AchievementTimes") or {}
            for (stat_id, bit), name in bits.items():
                if int(stat_id) != 4:
                    continue
                index = int(bit)
                if mask & (1 << index):
                    try:
                        unlocked = int(times.get(str(index), 0))
                    except (TypeError, ValueError):
                        unlocked = 0
                    info["unlocked"][name] = max(info["unlocked"].get(name, 0), unlocked)
        for stat_id, name in progress_names.items():
            entry = cache.get(stat_id)
            if isinstance(entry, dict) and "data" in entry:
                try:
                    info["progress"][name] = int(entry["data"])
                except (TypeError, ValueError):
                    continue
        if info["unlocked"] or info["progress"]:
            info["ok"] = True
            info["motivo"] = "Steam"
            account = re.search(r"UserGameStats_(\\d+)_", os.path.basename(path))
            if account:
                info["account"] = account.group(1)
            # Estatisticas presentes no esquema mas sem valor guardado = 0 real.
            # As que nem constam do esquema nao sao desta versao do jogo.
            info["known"] = sorted(set(progress_names.values()) | set(bits.values()))
            break
    return info


# --------------------------------------------------------- save do jogo
def _rt(value):
    """Converte float "&3b672c0e" (IEEE-754 em hex) para numero."""
    if value is None:
        return 0.0
    value = value.strip()
    if value.startswith("&"):
        try:
            return struct.unpack("<f", struct.pack("<I", int(value[1:], 16)))[0]
        except (ValueError, struct.error):
            return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _sii_units(text):
    """Divide o texto SII em blocos {"type", "id", "body"}."""
    units = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("}"):
            if current:
                units.append(current)
                current = None
            continue
        head = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(\S+)\s*\{", line)
        if head:
            current = {"type": head.group(1), "id": head.group(2), "body": {}}
            continue
        if current is None:
            continue
        field = re.match(r"^([A-Za-z_][A-Za-z0-9_]*(?:\[\d+\])?)\s*:\s*(.*)$", line)
        if field:
            current["body"][field.group(1)] = field.group(2).strip()
    if current:
        units.append(current)
    return units


def save_state(path=None):
    """Le o save ativo do jogo e resume o estado util para as conquistas."""
    profile = active_profile()
    if path is None:
        path = save_file(profile)
    info = {"ok": False, "path": path, "profile": profile, "motivo": "",
            "money": 0.0, "hq_city": "", "garages": 0, "garage_cities": [],
            "big_garages": 0, "owned_trucks": 0, "drivers": 0, "trailers": 0,
            "job": None, "distance_km": 0.0, "cities": 0, "sleeping": 0,
            "accessory_slots": 0, "slots": [], "multiplayer": False, "mods": []}
    if not path or not os.path.isfile(path):
        info["motivo"] = "sem save do jogo"
        return info
    try:
        text = _read_sii(path)
    except Exception:
        info["motivo"] = "save ilegivel"
        return info
    if not text or not text.startswith("SiiNunit"):
        info["motivo"] = "save ilegivel"
        return info
    units = _sii_units(text)
    for unit in units:
        body = unit["body"]
        if unit["type"] == "bank":
            info["money"] = _rt(body.get("money_account"))
        elif unit["type"] == "player":
            info["hq_city"] = body.get("hq_city") or ""
            info["drivers"] = int(_rt(body.get("drivers")))
            info["trailers"] = int(_rt(body.get("trailers")))
            info["sleeping"] = int(_rt(body.get("sleeping_count")))
            info["accessory_slots"] = int(_rt(body.get("customization")))
        elif unit["type"] == "garage":
            info["garages"] += 1
            city = unit["id"].split(".", 1)[-1] if "." in unit["id"] else ""
            if city:
                info["garage_cities"].append(city)
            # garage.city = grande (5 vagas) na terminologia do jogo
            if "big_garage" in body or _rt(body.get("status")) >= 0:
                pass
        elif unit["type"] == "player_job":
            info["job"] = {
                "cargo": body.get("cargo") or "",
                "source": body.get("source_company") or "",
                "target": body.get("target_company") or "",
                "km": _rt(body.get("planned_distance_km")),
                "adr": body.get("cargo") or "",
                "articulated": (body.get("is_articulated") or "false") == "true",
                "online": (body.get("online_job_id") or "nil") != "nil",
                "units": _rt(body.get("units_count")),
                "fill": _rt(body.get("fill_ratio")),
            }
        elif unit["type"] == "game_progress":
            info["owned_trucks"] = int(_rt(body.get("owned_trucks")))
            info["distance_km"] = _rt(body.get("distance"))
    if profile:
        info["mods"] = []
        info["cities"] = 0
    info["ok"] = True
    info["motivo"] = "save do jogo"
    return info


# --------------------------------------------------- formato dos saves
def config_cfg():
    """Caminho do ``config.cfg`` do ETS2 (ao lado da pasta ``profiles``)."""
    raiz = saves_root()
    if not raiz:
        return None
    return os.path.join(raiz, "config.cfg")


def ativar_saves_texto():
    """Muda o ETS2 para gravar em texto (``g_save_format "2"``).

    Os saves binarios não deixam ler nem escrever as paragens; em texto a app
    consegue implantar a rota. Guarda uma copia do config.cfg antes de mexer.
    Devolve ``(ok, mensagem)`` pronta a mostrar.
    """
    from . import saveinject
    if saveinject.jogo_aberto():
        return False, ("Fecha o ETS2 primeiro: o jogo reescreve o config.cfg "
                       "quando sai.")
    cfg = config_cfg()
    if not cfg or not os.path.isfile(cfg):
        return False, "Não encontrei o config.cfg do ETS2"
    try:
        with open(cfg, "r", encoding="utf-8", errors="replace") as fh:
            texto = fh.read()
    except OSError as exc:
        return False, "Não consegui ler o config.cfg: %s" % exc
    novo, mudou = re.subn(r'(?m)^(\s*uset\s+g_save_format\s+)"[^"]*"', r'\1"2"', texto)
    if not mudou:
        return False, "O config.cfg não tem a linha g_save_format"
    if novo == texto:
        return True, "O ETS2 já está configurado para gravar em texto"
    copia = cfg + ".busroute.bak"
    try:
        if not os.path.exists(copia):
            shutil.copy2(cfg, copia)
        with open(cfg, "w", encoding="utf-8", newline="") as fh:
            fh.write(novo)
    except OSError as exc:
        return False, "Não consegui escrever o config.cfg: %s" % exc
    return True, ("Pronto: o ETS2 passa a gravar em texto. Abre o jogo e grava "
                  "uma vez; depois carrega em «Sincronizar com o jogo».")
