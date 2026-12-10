"""Implantacao segura de rotas no save do ETS2.

Responsabilidades deste modulo:

- descobrir perfis e slots de save do jogo;
- ler o save (texto simples ou cifrado ``ScsC``);
- escrever a rota com copia de seguranca, escrita atomica e validacao final;
- guardar o registo das ofertas criadas para as poder substituir depois.
"""

import datetime
import json
import os
import re
import shutil
import subprocess
import time

from dataclasses import dataclass, field

from . import coaches, ets2, sii

PASTA_ESTADO = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "BusRoute Studio",
)
REGISTO = os.path.join(PASTA_ESTADO, "implantacoes.json")
# duracao de jogo de cada save, guardada entre sessoes: ler o game.sii custa
# mais de um segundo por save e a janela tem de abrir logo.
RESUMOS = os.path.join(PASTA_ESTADO, "resumos.json")
# pasta de saves escolhida a mao no explorador de ficheiros
PASTA_ESCOLHIDA = os.path.join(PASTA_ESTADO, "pasta_saves.json")
COPIAS = "backups_busroute"
MAX_COPIAS = 5
PROCESSOS = ("eurotrucks2.exe", "eurotrucks2.exe.x64")


class ErroDeEscrita(RuntimeError):
    """Falha ao escrever no save (nada e alterado)."""


@dataclass
class Slot:
    """Um save do perfil (slot numerado ou automatico)."""

    chave: str
    caminho: str
    tempo_jogo: int = 0
    modificado: float = 0
    tamanho: int = 0
    lido: bool = False        # a duracao ja foi tirada do save (senao vem "..." )
    binario: bool = False     # save no formato binario do jogo: nao da para alterar

    @property
    def rotulo(self):
        if self.chave.startswith("autosave"):
            nome = "Auto-save"
        elif self.chave.isdigit():
            nome = "Slot %s" % self.chave
        else:
            nome = self.chave
        if self.modificado:
            quando = datetime.datetime.fromtimestamp(self.modificado)
            return "%s · %s" % (nome, quando.strftime("%d/%m/%Y %H:%M"))
        return nome

    @property
    def duracao(self):
        if self.binario:
            return "formato binário"
        if not self.lido:
            return "a ler…"
        if not self.tempo_jogo:
            return "-"
        return "%dd %02dh" % (self.tempo_jogo // 1440, (self.tempo_jogo % 1440) // 60)


@dataclass
class Perfil:
    """Perfil do jogo com os respetivos saves."""

    id: str
    nome: str
    empresa: str
    pasta: str
    slots: list = field(default_factory=list)

    @property
    def rotulo(self):
        if self.empresa:
            return "%s (%s)" % (self.nome or self.id, self.empresa)
        return self.nome or self.id


@dataclass
class ResultadoEscrita:
    """Resultado de uma implantacao no save."""

    caminho: str
    copia: str
    resultado: object
    segundos: float
    novo_save: str = ""      # caminho do save novo do jogo, quando houve sincronia
    antes: dict = field(default_factory=dict)   # marcas dos saves antes da escrita
    momento: float = 0.0     # instante da escrita (para reconhecer o save do jogo)
    validade_h: int = 24     # horas pedidas, reaproveitadas ao sincronizar
    slot: str = ""           # nome do save escrito (para as mensagens) aberto


def _pasta_save(perfil_pasta):
    return os.path.join(perfil_pasta, "save")


def _ler_resumos():
    """Duracao ja conhecida de cada save (ficheiro de cache)."""
    try:
        with open(RESUMOS, "r", encoding="utf-8") as ficheiro:
            dados = json.load(ficheiro)
    except Exception:
        return {}
    return dados if isinstance(dados, dict) else {}


def _guardar_resumos(dados):
    try:
        os.makedirs(PASTA_ESTADO, exist_ok=True)
        temporario = RESUMOS + ".tmp"
        with open(temporario, "w", encoding="utf-8") as ficheiro:
            json.dump(dados, ficheiro)
        os.replace(temporario, RESUMOS)
    except Exception:
        pass


def _resumo_valido(caminho, item):
    """O cache so serve se o ficheiro nao mudou desde a ultima leitura."""
    try:
        estado = os.stat(caminho)
    except OSError:
        return False
    return (item.get("tamanho") == estado.st_size
            and abs(float(item.get("modificado") or 0) - estado.st_mtime) < 1.0)


def _ler_resumo(caminho):
    """Tempo de jogo de um save (desencripta o ficheiro inteiro: e caro)."""
    dados = sii.SaveSii(ets2._read_sii(caminho))
    economia = dados.primeira("economy")
    return sii.inteiro(dados.valor(economia, "game_time", "0"))


def resumos(caminhos, progresso=None, cancelar=None):
    """Duracao de jogo dos saves indicados, sem repetir leituras ja feitas.

    Devolve ``{caminho absoluto: {"tempo": int, "lido": True}}``. O resultado
    fica em cache: abrir a janela outra vez nao volta a desencriptar 1,7 MB
    por save. ``progresso(feitos, total)`` e chamado a cada save lido.
    """
    cache = _ler_resumos()
    saida = {}
    novo = False
    total = len(list(caminhos))
    for indice, caminho in enumerate(caminhos, 1):
        if cancelar is not None and cancelar():
            break
        chave = os.path.abspath(caminho)
        item = cache.get(chave)
        if not item or not _resumo_valido(chave, item):
            try:
                estado = os.stat(chave)
                item = {"tamanho": estado.st_size, "modificado": estado.st_mtime,
                        "tempo": _ler_resumo(chave)}
                cache[chave] = item
                novo = True
            except ets2.SaveBinario:
                estado = os.stat(chave)
                item = {"tamanho": estado.st_size, "modificado": estado.st_mtime,
                        "binario": True}
                cache[chave] = item
                novo = True
            except Exception:
                item = None
        if item and item.get("binario"):
            saida[chave] = {"binario": True, "tempo": 0, "lido": False}
        elif item:
            saida[chave] = {"tempo": int(item.get("tempo") or 0), "lido": True}
        if progresso:
            try:
                progresso(indice, total)
            except Exception:
                pass
    if novo:
        # so ficam os ficheiros que ainda existem
        limpo = {c: v for c, v in cache.items() if os.path.isfile(c)}
        _guardar_resumos(limpo)
    return saida


def _slot_de(caminho, cache=None):
    """Slot a partir do caminho de um game.sii (sem ler o save)."""
    try:
        estado = os.stat(caminho)
    except OSError:
        return None
    if cache is None:
        cache = _ler_resumos()
    item = cache.get(os.path.abspath(caminho)) or {}
    lido = bool(item) and _resumo_valido(caminho, item)
    chave = os.path.basename(os.path.dirname(caminho)) or "save"
    return Slot(
        chave=chave,
        caminho=caminho,
        tempo_jogo=sii.inteiro(str(item.get("tempo") or 0)) if lido else 0,
        modificado=estado.st_mtime,
        tamanho=estado.st_size,
        lido=lido,
    )


def _ordenar_slots(lista):
    """Auto-saves no fim, o mais recente primeiro."""
    lista.sort(key=lambda slot: (slot.chave.startswith("autosave"), -slot.modificado))
    return lista


def _slots(perfil_pasta):
    """Slots existentes do perfil, do mais recente para o mais antigo.

    So olha para o disco (nome, data, tamanho) e aproveita a cache das
    duracoes: ler cada save levava segundos e a janela ficava vazia.
    """
    raiz = _pasta_save(perfil_pasta)
    if not os.path.isdir(raiz):
        return []
    cache = _ler_resumos()
    lista = []
    for chave in sorted(os.listdir(raiz)):
        caminho = os.path.join(raiz, chave, "game.sii")
        if not os.path.isfile(caminho):
            continue
        slot = _slot_de(caminho, cache)
        if slot is not None:
            lista.append(slot)
    return _ordenar_slots(lista)


# ------------------------------------------------------------------ pastas
# A detecao automatica encontra a pasta da Steam ou dos Documentos, mas o
# utilizador pode ter copias, perfis noutro disco ou uma pasta sincronizada.
# ``pasta_manual`` guarda a escolha e ``listar(pasta=...)`` le a pasta toda.
def pasta_manual():
    """Pasta de saves escolhida a mao ("" quando e detecao automatica)."""
    try:
        with open(PASTA_ESCOLHIDA, "r", encoding="utf-8") as ficheiro:
            dados = json.load(ficheiro)
    except Exception:
        return ""
    if not isinstance(dados, dict):
        return ""
    caminho = str(dados.get("pasta") or "")
    return caminho if os.path.isdir(caminho) else ""


def definir_pasta_manual(pasta):
    """Guarda a pasta escolhida ("" ou None volta a detecao automatica)."""
    if not pasta:
        try:
            if os.path.isfile(PASTA_ESCOLHIDA):
                os.remove(PASTA_ESCOLHIDA)
        except OSError:
            pass
        return ""
    pasta = os.path.abspath(str(pasta))
    try:
        os.makedirs(PASTA_ESTADO, exist_ok=True)
        temporario = PASTA_ESCOLHIDA + ".tmp"
        with open(temporario, "w", encoding="utf-8") as ficheiro:
            json.dump({"pasta": pasta}, ficheiro)
        os.replace(temporario, PASTA_ESCOLHIDA)
    except Exception:
        pass
    return pasta


# pastas que nunca interessam: copias de seguranca, cache, mods, etc.
_PASTAS_IGNORADAS = {"backups_busroute", "cache", "mod", "music",
                     "screenshots", "screenshot", "__pycache__"}


def _achar_saves(pasta, profundidade=6):
    """Todos os game.sii ate ``profundidade`` niveis abaixo de ``pasta``."""
    base = os.path.abspath(pasta)
    achados = []
    for raiz, pastas, ficheiros in os.walk(base):
        pastas[:] = [nome for nome in pastas
                     if nome.lower() not in _PASTAS_IGNORADAS]
        nivel = raiz[len(base):].count(os.sep)
        if nivel >= profundidade:
            pastas[:] = []
        if "game.sii" in ficheiros:
            achados.append(os.path.join(raiz, "game.sii"))
    return achados


def _perfil_do_save(caminho):
    """Pasta do perfil a que pertence um game.sii.

    Aceita <perfil>/save/<slot>/game.sii, <perfil>/save/game.sii e um
    <slot>/game.sii solto (a pasta escolhida foi a do proprio slot).
    """
    pasta = os.path.dirname(caminho)
    if os.path.basename(os.path.dirname(pasta)).lower() == "save":
        return os.path.dirname(os.path.dirname(pasta))
    if os.path.basename(pasta).lower() == "save":
        return os.path.dirname(pasta)
    return os.path.dirname(pasta)


def _perfis_de_pasta(pasta):
    """Perfis (e slots) encontrados dentro da pasta indicada."""
    grupos = {}
    # perfil/save/<slot>, perfil/save e <slot> solto (pasta do proprio slot)
    for caminho in _achar_saves(pasta, profundidade=4):
        grupos.setdefault(_perfil_do_save(caminho), []).append(caminho)
    perfis = []
    for perfil_pasta, caminhos in grupos.items():
        info = ets2._profile_info(perfil_pasta) or {}
        slots = []
        for caminho in sorted(caminhos):
            if os.path.basename(caminho) != "game.sii":
                continue
            slot = _slot_de(caminho)
            if slot is not None:
                slots.append(slot)
        if not slots:
            continue
        perfis.append(
            Perfil(
                id=os.path.basename(perfil_pasta.rstrip("\\")) or perfil_pasta,
                nome=info.get("name") or "",
                empresa=info.get("company") or "",
                pasta=perfil_pasta,
                slots=_ordenar_slots(slots),
            )
        )
    perfis.sort(
        key=lambda perfil: max(slot.modificado for slot in perfil.slots),
        reverse=True,
    )
    return perfis


def _perfis_automaticos():
    """Perfis na pasta da Steam ou dos Documentos (como sempre foi)."""
    perfis = []
    for dados in ets2.profiles():
        pasta = dados.get("folder") or ""
        slots = _slots(pasta)
        if not slots:
            continue
        perfis.append(
            Perfil(
                id=os.path.basename(pasta.rstrip("\\")) or pasta,
                nome=dados.get("name") or "",
                empresa=dados.get("company") or "",
                pasta=pasta,
                slots=slots,
            )
        )
    return perfis


def validar_pasta(pasta):
    """Confirma que a pasta escolhida tem saves e devolve (pasta, quantos).

    Procura o game.sii aqui e ate quatro pastas abaixo (a pasta do perfil, a
    pasta ``save``, ``profiles`` ou a pasta de dados da Steam servem todas).
    Devolve ``("", 0)`` quando nao ha nenhum save.
    """
    if not pasta or not os.path.isdir(pasta):
        return "", 0
    achados = _achar_saves(pasta, profundidade=4)
    if not achados:
        return "", 0
    return os.path.abspath(pasta), len(achados)


def listar(pasta=None):
    """Devolve a lista de :class:`Perfil` com saves utilizaveis.

    ``pasta`` le exatamente a pasta indicada (escolhida no explorador); sem
    ela usa a pasta guardada nas opcoes e, em ultimo caso, a detecao
    automatica da Steam/Documentos.
    """
    if pasta is not None:
        if not os.path.isdir(pasta):
            return []
        return _perfis_de_pasta(pasta)
    escolhida = pasta_manual()
    if escolhida:
        perfis = _perfis_de_pasta(escolhida)
        if perfis:
            return perfis
    return _perfis_automaticos()


def jogo_aberto():
    """True se o ETS2 estiver a correr (escrever no save seria perdido)."""
    try:
        saida = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.lower()
    except Exception:
        return False
    return any(nome in saida for nome in PROCESSOS)


# --------------------------------------------------------- sincronizar
# O jogo grava o save em disco quando o utilizador grava no jogo. A rota pode
# ser escrita com o ETS2 aberto, mas o jogo pode substituir o ficheiro por
# cima com a copia que tem em memoria. Por isso guardamos (tamanho, data) de
# todos os saves antes da escrita e procuramos o que o jogo gravar depois;
# a rota vai tambem para esse ficheiro, sem o utilizador fechar o jogo.
ESPERA_SAVE = 40          # segundos maximos a esperar por um save do jogo
PROCURA = 1.0             # intervalo entre leituras da pasta


def marcas(pasta):
    """{caminho: (tamanho, mtime, inode)} dos saves dentro de ``pasta``.

    A data do save pode vir da hora do jogo (atras do relogio) e um save
    regravado igual mantem o tamanho: a troca do ficheiro muda o inode, que
    e a marca que o jogo deixa ao gravar.
    """
    achados = {}
    for caminho in _achar_saves(pasta):
        try:
            estado = os.stat(caminho)
        except OSError:
            continue
        achados[os.path.abspath(caminho)] = (estado.st_size, estado.st_mtime,
                                            estado.st_ino)
    return achados


def _mais_recente(pasta, desde, antes=None):
    """Save gravado depois de ``desde`` (ou diferente de ``antes``).

    ``antes`` sao as :func:`marcas` tiradas antes da implantacao: um save com
    outra data ou tamanho foi gravado pelo jogo durante a sincronia.
    """
    if antes is not None:
        mudou = [c for c, estado in marcas(pasta).items()
                 if antes.get(c) != estado and estado[1] > desde]
        if mudou:
            return max(mudou, key=os.path.getmtime)
        return None
    melhor = None
    for caminho, estado in marcas(pasta).items():
        if estado[1] <= desde:
            continue
        if melhor is None or estado[1] > melhor[1]:
            melhor = (caminho, estado[1])
    return melhor[0] if melhor else None


def sincronizar(pasta, depois_de=None, instantaneo=False, parar=None,
                progresso=None, antes=None):
    """Descobre o save que o jogo acabou de gravar dentro de ``pasta``.

    ``antes``/:func:`marcas` e ``depois_de`` (epoch) marcam a implantacao: um
    save com outras marcas e gravado depois dessa altura e a sincronia. Sem
    essas pistas devolve o save mais recente. Com ``instantaneo`` devolve logo;
    senao espera ate ``ESPERA_SAVE`` segundos. ``parar()`` interrompe a espera
    e ``progresso(segundos)`` informa quanto falta.
    """
    if not os.path.isdir(pasta):
        raise ErroDeEscrita("A pasta de saves nao existe: %s" % pasta)
    desde = float(depois_de) if depois_de is not None else 0.0
    limite = time.time() + (0 if instantaneo else ESPERA_SAVE)
    while True:
        achado = _mais_recente(pasta, desde, antes)
        if achado:
            return achado
        agora = time.time()
        if agora >= limite:
            return None
        if progresso is not None:
            try:
                progresso(limite - agora)
            except Exception:
                pass
        if parar is not None and parar():
            return None
        time.sleep(PROCURA)
        time.sleep(PROCURA)


def ler_estado():
    """Le o registo de implantacoes (por caminho de save)."""
    try:
        with open(REGISTO, "r", encoding="utf-8") as ficheiro:
            dados = json.load(ficheiro)
    except Exception:
        return {}
    return dados if isinstance(dados, dict) else {}


def _guardar_estado(dados):
    os.makedirs(PASTA_ESTADO, exist_ok=True)
    temporario = REGISTO + ".tmp"
    with open(temporario, "w", encoding="utf-8") as ficheiro:
        json.dump(dados, ficheiro, indent=2, ensure_ascii=False)
    os.replace(temporario, REGISTO)


def rotas_implantadas(caminho):
    """Ofertas criadas por este aplicativo no save indicado."""
    dados = ler_estado().get(os.path.abspath(caminho)) or {}
    ofertas = dados.get("ofertas") or []
    return [str(nome) for nome in ofertas if nome]


def _prefixo(caminho):
    """Prefixo das copias de um save (cada slot tem as suas)."""
    chave = os.path.basename(os.path.dirname(caminho)) or "save"
    seguro = "".join(c if c.isalnum() or c in "-_" else "_" for c in chave)
    return "game_%s_" % seguro


def _copiar(caminho):
    """Copia o save para a pasta de seguranca e devolve o caminho da copia."""
    pasta = os.path.join(os.path.dirname(os.path.dirname(caminho)), COPIAS)
    os.makedirs(pasta, exist_ok=True)
    agora = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destino = os.path.join(pasta, "%s%s.sii" % (_prefixo(caminho), agora))
    contador = 1
    while os.path.exists(destino):
        destino = os.path.join(pasta, "%s%s_%d.sii" % (_prefixo(caminho), agora, contador))
        contador += 1
    shutil.copy2(caminho, destino)
    copias = sorted(
        (
            os.path.join(pasta, nome)
            for nome in os.listdir(pasta)
            if nome.startswith(_prefixo(caminho)) and nome.endswith(".sii")
        ),
        key=os.path.getmtime,
        reverse=True,
    )
    for antiga in copias[MAX_COPIAS:]:
        try:
            os.remove(antiga)
        except OSError:
            pass
    return destino


def _escrever(caminho, texto):
    """Escrita atomica: ficheiro temporario na mesma pasta + substituicao."""
    pasta = os.path.dirname(caminho)
    temporario = os.path.join(pasta, ".game.sii.busroute.tmp")
    dados = texto.encode("utf-8")
    with open(temporario, "wb") as ficheiro:
        ficheiro.write(dados)
        ficheiro.flush()
        os.fsync(ficheiro.fileno())
    os.replace(temporario, caminho)
    return len(dados)

def implantar(caminho, rota, horas=24, paragens_novas=None, distancia=None, minutos=None,
              bus_name="", com_jogo=False, pasta_sync=None):
    """Escreve a rota no save indicado (com copia e validacao).

    Devolve :class:`ResultadoEscrita`. Em caso de erro nada fica alterado:
    o save original e reposto a partir da copia de seguranca. ``com_jogo``
    permite escrever com o ETS2 aberto (o chamador sincroniza depois);
    ``pasta_sync`` fica em ``novo_save`` quando o jogo gravar por cima.
    """
    if not os.path.isfile(caminho):
        raise ErroDeEscrita("Save nao encontrado: %s" % caminho)
    if not com_jogo and jogo_aberto():
        raise ErroDeEscrita(
            "Feche o ETS2 antes de implantar a rota: o jogo substitui o save "
            "quando termina e a rota perder-se-ia."
        )
    inicio = datetime.datetime.now()
    antes = marcas(pasta_sync) if (com_jogo and pasta_sync) else {}
    original = ets2._read_sii(caminho)
    save = sii.SaveSii(original)
    anteriores = [
        nome
        for nome in rotas_implantadas(caminho)
        if nome in {unidade.nome for unidade in save.unidades_de("line_offer_data")}
    ]
    resultado = coaches.implantar_rota(
        save,
        rota,
        horas=horas,
        paragens_novas=paragens_novas,
        distancia=distancia,
        minutos=minutos,
        bus_name=bus_name or coaches.bus_name_existente(save),
        remover=anteriores,
    )
    _validar(original, resultado, anteriores)
    copia = _copiar(caminho)
    try:
        _escrever(caminho, resultado.texto)
        _conferir(caminho, resultado)
    except Exception:
        shutil.copy2(copia, caminho)
        raise
    dados = ler_estado()
    chave = os.path.abspath(caminho)
    registo = dados.get(chave) or {}
    ofertas = [nome for nome in (registo.get("ofertas") or []) if nome not in anteriores]
    ofertas.append(resultado.oferta)
    registo.update({
        "perfil": os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(caminho)))),
        "slot": os.path.basename(os.path.dirname(caminho)),
        "ofertas": ofertas[-4:],
        "paragens": sorted(
            set(registo.get("paragens") or []) | set(resultado.paragens_criadas)
        ),
        "rota": resultado.plano.paragens,
        "quando": inicio.strftime("%Y-%m-%d %H:%M:%S"),
        "expira": resultado.expira,
    })
    dados[chave] = registo
    _guardar_estado(dados)
    segundos = (datetime.datetime.now() - inicio).total_seconds()
    novo = ""
    if com_jogo and pasta_sync:
        # um save gravado a meio da implantacao pode ter ficado por cima:
        # quem sincroniza volta a escrever nele
        achado = sincronizar(pasta_sync, depois_de=inicio.timestamp(),
                             instantaneo=True, antes=antes)
        if achado and os.path.abspath(achado) != os.path.abspath(caminho):
            novo = achado
    return ResultadoEscrita(
        caminho=caminho,
        copia=copia,
        resultado=resultado,
        segundos=segundos,
        novo_save=novo,
        antes=antes or {},
        momento=inicio.timestamp(),
        validade_h=int(horas),
        slot=os.path.basename(os.path.dirname(caminho)) or "save",
    )


def _validar(original, resultado, anteriores):
    """Confere o texto gerado antes de tocar no save."""
    novo = sii.SaveSii(resultado.texto)
    if len(novo.unidades) <= len(sii.SaveSii(original).unidades) - len(anteriores):
        raise ErroDeEscrita("A rota nao acrescentou nenhuma unidade ao save.")
    nomes = {unidade.nome for unidade in novo.unidades}
    if len(nomes) != len(novo.unidades):
        raise ErroDeEscrita("O save gerado tem nomes de unidade repetidos.")
    if resultado.oferta not in nomes or resultado.evento not in nomes:
        raise ErroDeEscrita("A oferta ou o evento ficaram fora do save gerado.")
    origem = novo.por_nome.get("%s.%s" % (coaches.NOME_CLASSE, resultado.plano.paragens[0]))
    if origem is None:
        raise ErroDeEscrita("A paragem de origem desapareceu do save.")
    if resultado.oferta not in "".join(origem.corpo):
        raise ErroDeEscrita("A paragem de origem nao referencia a oferta criada.")
    if novo.tempo_jogo() != sii.SaveSii(original).tempo_jogo():
        raise ErroDeEscrita("O relogio do jogo foi alterado durante a implantacao.")


def _conferir(caminho, resultado):
    """Rele o ficheiro do disco e confirma que a rota esta la."""
    texto = ets2._read_sii(caminho)
    if resultado.oferta not in texto or resultado.evento not in texto:
        raise ErroDeEscrita("O ficheiro escrito nao contem a rota.")
    if len(texto) != len(resultado.texto):
        raise ErroDeEscrita("O ficheiro escrito tem um tamanho inesperado.")


def copias(caminho):
    """Copias de seguranca existentes para o save indicado."""
    pasta = os.path.join(os.path.dirname(os.path.dirname(caminho)), COPIAS)
    if not os.path.isdir(pasta):
        return []
    return sorted(
        (
            os.path.join(pasta, nome)
            for nome in os.listdir(pasta)
            if nome.startswith(_prefixo(caminho)) and nome.endswith(".sii")
        ),
        key=os.path.getmtime,
        reverse=True,
    )


def restaurar(caminho, copia, com_jogo=False):
    """Repoe um save a partir de uma copia de seguranca.

    ``com_jogo`` aceita escrever com o ETS2 aberto (o chamador avisa e
    sincroniza depois); sem ele a escrita e recusada.
    """
    if not os.path.isfile(copia):
        raise ErroDeEscrita("Copia de seguranca nao encontrada.")
    if not com_jogo and jogo_aberto():
        raise ErroDeEscrita("Feche o ETS2 antes de restaurar o save.")
    dados = open(copia, "rb").read()
    if len(dados) < 100:
        raise ErroDeEscrita("A copia de seguranca parece incompleta.")
    temporario = caminho + ".busroute.tmp"
    with open(temporario, "wb") as ficheiro:
        ficheiro.write(dados)
        ficheiro.flush()
        os.fsync(ficheiro.fileno())
    os.replace(temporario, caminho)
    return len(dados)


def remover(caminho, com_jogo=False):
    """Retira do save as rotas criadas pelo BusRoute Studio.

    ``com_jogo`` aceita escrever com o ETS2 aberto (o chamador sincroniza).
    """
    if not com_jogo and jogo_aberto():
        raise ErroDeEscrita("Feche o ETS2 antes de alterar o save.")
    ofertas = rotas_implantadas(caminho)
    registo = ler_estado().get(os.path.abspath(caminho)) or {}
    criadas = [str(nome) for nome in (registo.get("paragens") or []) if nome]
    if not ofertas and not criadas:
        return []
    original = ets2._read_sii(caminho)
    texto, removidas = coaches.remover_rotas(
        sii.SaveSii(original), ofertas, criadas
    )
    if not removidas:
        return []
    copia = _copiar(caminho)
    try:
        _escrever(caminho, texto)
        if len(ets2._read_sii(caminho)) != len(texto):
            raise ErroDeEscrita("O save ficou com um tamanho inesperado.")
    except Exception:
        shutil.copy2(copia, caminho)
        raise
    dados = ler_estado()
    chave = os.path.abspath(caminho)
    registo = dados.get(chave) or {}
    registo["ofertas"] = [nome for nome in (registo.get("ofertas") or []) if nome not in removidas]
    registo["paragens"] = []
    registo["quando"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    dados[chave] = registo
    _guardar_estado(dados)
    return removidas
