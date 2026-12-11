"""Implantacao de uma rota do BusRoute Studio no save do ETS2 (Coaches).

O ETS2 guarda as linhas de autocarro no save como ofertas
("line_offer_data") ligadas as paragens ("bus_stop"). Cada paragem lista as
suas ofertas em "lines_offer" e a economia mantem uma fila de eventos que
regera cada slot. Escrever estas tres pecas de forma coerente faz o jogo
carregar a rota como se tivesse sido gerada por ele.

O save pode estar cifrado (cabecalho "ScsC") ou em texto simples; este modulo
trabalha sempre com o texto e deixa a escrita para :mod:`busroute.saveinject`.
"""

import heapq
from dataclasses import dataclass, field

from . import sii

NOME_CLASSE = sii.NOME_CLASSE
MAX_PARAGENS = 12
VELOCIDADE_MEDIA = 74.0  # km/h (media das linhas de autocarro do jogo)


class ErroDeRota(ValueError):
    """Rota impossivel de implantar."""


@dataclass
class Troco:
    """Troco entre duas paragens consecutivas da rota."""

    origem: str
    destino: str
    km: int
    minutos: int
    estimado: bool = False


@dataclass
class PlanoDeRota:
    """Rota pronta a escrever no save."""

    paragens: list
    trocos: list = field(default_factory=list)
    avisos: list = field(default_factory=list)

    @property
    def distancia(self):
        return sum(troco.km for troco in self.trocos)

    @property
    def minutos(self):
        return sum(troco.minutos for troco in self.trocos)

    @property
    def estimativas(self):
        return sum(1 for troco in self.trocos if troco.estimado)


@dataclass
class ResultadoImplantacao:
    """Resumo do que foi escrito no save."""

    texto: str
    plano: PlanoDeRota
    oferta: str
    evento: str
    paragens_criadas: list
    ofertas_removidas: list
    expira: int
    partida: int


def limpar(nome):
    """Normaliza o nome de uma paragem (minimo, sem espacos nem classe)."""
    return sii.nome_curto(str(nome or "").strip().lower().replace(" ", ""))


def normalizar_rota(rota):
    """Valida a rota e devolve a lista de paragens sem repeticoes."""
    lista = []
    for paragem in rota or ():
        nome = limpar(paragem)
        if not nome or (lista and lista[-1] == nome):
            continue
        lista.append(nome)
    if len(lista) < 2:
        raise ErroDeRota("Escolha pelo menos duas paragens para a rota.")
    if len(lista) > MAX_PARAGENS:
        raise ErroDeRota("Uma linha do jogo tem no maximo %d paragens." % MAX_PARAGENS)
    repetidas = sorted({nome for nome in lista if lista.count(nome) > 1})
    if repetidas:
        raise ErroDeRota("A rota repete paragens: %s." % ", ".join(repetidas))
    return lista


def _caminho(grafo, origem, destino):
    """Caminho mais curto (km) entre duas paragens, ou None se isolado."""
    if origem == destino:
        return None
    vizinhos = {}
    for (a, b), (km, minutos) in grafo.items():
        vizinhos.setdefault(a, []).append((b, km, minutos))
        vizinhos.setdefault(b, []).append((a, km, minutos))
    if origem not in vizinhos or destino not in vizinhos:
        return None
    melhor = {origem: (0, 0)}
    pilha = [(0, 0, origem)]
    vistos = set()
    while pilha:
        km, minutos, no = heapq.heappop(pilha)
        if no in vistos:
            continue
        vistos.add(no)
        if no == destino:
            return km, minutos
        for vizinho, km_aresta, min_aresta in vizinhos.get(no, ()):
            novo = (km + km_aresta, minutos + min_aresta)
            if vizinho not in melhor or novo[0] < melhor[vizinho][0]:
                melhor[vizinho] = novo
                heapq.heappush(pilha, (novo[0], novo[1], vizinho))
    return None


def _troco(grafo, origem, destino):
    """Troco da rota: direto, invertido ou pelo caminho mais curto no grafo."""
    dados = grafo.get((origem, destino))
    if dados is not None:
        return Troco(origem, destino, int(dados[0]), int(dados[1]), False)
    dados = grafo.get((destino, origem))
    if dados is not None:
        return Troco(origem, destino, int(dados[0]), int(dados[1]), True)
    caminho = _caminho(grafo, origem, destino)
    if caminho is not None:
        return Troco(origem, destino, int(caminho[0]), int(caminho[1]), True)
    return None


def planejar_rota(save, rota, distancia=None, minutos=None):
    """Calcula distancias e tempos da rota a partir dos trocos do save."""
    paragens = normalizar_rota(rota)
    grafo = save.destinos()
    trocos = []
    avisos = []
    for origem, destino in zip(paragens, paragens[1:]):
        troco = _troco(grafo, origem, destino)
        if troco is None:
            km = _distancia_tipica(grafo)
            trocos.append(
                Troco(origem, destino, km, max(1, int(round(km * 60 / VELOCIDADE_MEDIA))), True)
            )
            avisos.append("Troco %s - %s estimado (sem dados no save)." % (origem, destino))
        else:
            trocos.append(troco)
            if troco.estimado:
                avisos.append(
                    "Troco %s - %s calculado por paragens intermedia." % (origem, destino)
                )
    plano = PlanoDeRota(paragens=paragens, trocos=trocos, avisos=avisos)
    return _ajustar(plano, distancia, minutos)


def _distancia_tipica(grafo):
    """Distancia mediana dos trocos conhecidos (ultimo recurso)."""
    valores = sorted(km for km, _minutos in grafo.values())
    if not valores:
        return 200
    return max(30, int(valores[len(valores) // 2]))


def _ajustar(plano, distancia, minutos):
    """Escala os trocos para a distancia/duracao indicada pelo utilizador."""
    km_atual = plano.distancia
    if distancia and km_atual > 0:
        factor = float(distancia) / km_atual
        for troco in plano.trocos:
            troco.km = max(1, int(round(troco.km * factor)))
    if minutos:
        total = sum(troco.minutos for troco in plano.trocos) or 1
        factor = float(minutos) / total
        for troco in plano.trocos:
            troco.minutos = max(1, int(round(troco.minutos * factor)))
    return plano

class _Ids:
    """Atribui nomes unicos "_nameless.<porta>.<valor>" para unidades novas."""

    def __init__(self, save, porta="3329"):
        self.usados = set(save.por_nome)
        self.porta = porta
        valores = [
            sii.inteiro(nome.rsplit(".", 1)[-1], 0)
            for nome in self.usados
            if nome.startswith("_nameless.") and len(nome.rsplit(".", 1)[-1]) == 4
        ]
        self.proximo = (max(valores) if valores else 0) + 0x10

    def novo(self):
        """Nome livre no porto escolhido (formato igual ao do save)."""
        while True:
            valor = self.proximo
            self.proximo += 0x10
            candidato = "_nameless.1c5.%s.%04x" % (self.porta, valor & 0xFFFF)
            if candidato not in self.usados:
                self.usados.add(candidato)
                return candidato


def _bloco(tipo, nome, campos, fim):
    """Texto de uma unidade com os campos por ordem."""
    partes = ["%s : %s {" % (tipo, nome), fim]
    for chave, valor in campos:
        partes.append(" %s: %s" % (chave, valor))
        partes.append(fim)
    partes.append("}")
    partes.append(fim)
    return "".join(partes)


def _campos_paragem(ofertas, descoberta):
    """Campos da unidade bus_stop (descoberta + lista de ofertas)."""
    campos = [
        ("discovered", "true" if descoberta else "false"),
        ("lines_offer", len(ofertas)),
    ]
    for indice, referencia in enumerate(ofertas):
        campos.append(("lines_offer[%d]" % indice, referencia))
    return campos


def _campos_oferta(plano, partida, expira, bus_name):
    """Campos da unidade line_offer_data com a rota."""
    destinos = plano.paragens[1:]
    campos = [
        ("type", "regular"),
        ("source", "%s.%s" % (NOME_CLASSE, plano.paragens[0])),
        ("saved_targets", len(destinos)),
    ]
    for indice, destino in enumerate(destinos):
        campos.append(("saved_targets[%d]" % indice, '"%s"' % destino))
    campos.append(("targets_distances", len(plano.trocos)))
    for indice, troco in enumerate(plano.trocos):
        campos.append(("targets_distances[%d]" % indice, troco.km))
    campos.append(("targets_times", len(plano.trocos)))
    for indice, troco in enumerate(plano.trocos):
        campos.append(("targets_times[%d]" % indice, troco.minutos))
    campos.append(("departure_time_of_day", partida))
    if bus_name:
        campos.append(("bus_name", '"%s"' % bus_name))
    campos.append(("expiration_time", expira))
    return campos


def hora_de_partida(tempo_jogo, adiar=60):
    """Hora do dia da partida, alinhada ao marcador das linhas do jogo."""
    partida = (int(tempo_jogo) % 1440 + int(adiar)) % 1440
    return (partida + (1 - partida % 10) % 10) % 1440


def ofertas_por_paragem(save):
    """Mapa paragem -> lista de ofertas de linha (por ordem do save)."""
    resultado = {}
    for unidade in save.unidades_de(NOME_CLASSE):
        _escalares, listas = save.campos(unidade)
        resultado[unidade.nome] = [
            referencia.strip()
            for referencia in listas.get("lines_offer", [])
            if referencia.strip()
        ]
    return resultado


def _eventos(save):
    """Le a fila de eventos da economia: (unidade, [(tempo, link, param, nome)])."""
    fila = save.primeira("economy_event_queue")
    if fila is None:
        raise ErroDeRota("O save não tem a fila de eventos da economia.")
    _escalares, listas = save.campos(fila)
    eventos = []
    for referencia in listas.get("data", []):
        unidade = save.por_nome.get(referencia.strip())
        if unidade is None or unidade.tipo != "economy_event":
            continue
        escalares, _outras = save.campos(unidade)
        eventos.append((
            sii.inteiro(escalares.get("time", "0")),
            escalares.get("unit_link", ""),
            sii.inteiro(escalares.get("param", "0")),
            unidade.nome,
        ))
    return fila, eventos


def bus_name_existente(save):
    """Modelo de autocarro usado nas linhas existentes ("" se não houver)."""
    for unidade in save.unidades_de("line_offer_data"):
        escalares, _listas = save.campos(unidade)
        nome = sii.sem_aspas(escalares.get("bus_name", ""))
        if nome:
            return nome
    return ""

def remover_rotas(save, ids=(), paragens=()):
    """Remove ofertas (e eventos) do BusRoute Studio; devolve (texto, removidas).

    ``ids`` são os nomes das ofertas gravados na ultima implantacao e
    ``paragens`` as paragens que essa implantacao criou no save.
    """
    alvos = {str(nome) for nome in ids or () if nome}
    existentes = {unidade.nome for unidade in save.unidades_de("line_offer_data")}
    alvos = {nome for nome in alvos if nome in existentes}
    criadas = {
        sii.nome_completo(sii.nome_curto(nome))
        for nome in paragens or ()
        if str(nome or "").strip()
    }
    if not alvos and not criadas:
        return save.texto, []
    ofertas = ofertas_por_paragem(save)
    eventos_remover = set()
    for paragem, referencias in ofertas.items():
        indices = {
            indice
            for indice, referencia in enumerate(referencias)
            if referencia in alvos
        }
        if not indices:
            continue
        ofertas[paragem] = [ref for ref in referencias if ref not in alvos]
        for tempo, ligacao, indice, nome in _eventos(save)[1]:
            if ligacao == paragem and indice in indices:
                eventos_remover.add(nome)
    fila, eventos = _eventos(save)
    eventos = [evento for evento in eventos if evento[3] not in eventos_remover]
    # paragens criadas pela implantacao e que ficaram sem linhas: saem tambem
    vivas = {unidade.nome for unidade in save.unidades_de(NOME_CLASSE)}
    apagar = {nome for nome in criadas if nome in vivas and not ofertas.get(nome)}
    substituicoes = _substituicoes_paragens(save, ofertas)
    substituicoes[fila.nome] = _bloco(
        "economy_event_queue",
        fila.nome,
        [("data", len(eventos))]
        + [("data[%d]" % i, evento[3]) for i, evento in enumerate(eventos)],
        save.fim_de_linha,
    )
    if apagar:
        substituicoes.update(
            _adicionar_a_economia(save, (), save.fim_de_linha, remover=apagar)
        )
    texto = save.eliminar(
        save.aplicar(substituicoes), alvos | eventos_remover | apagar
    )
    return texto, sorted(alvos)

def _substituicoes_paragens(save, ofertas):
    """Blocos bus_stop completos com as listas de ofertas dadas."""
    fim = save.fim_de_linha
    substituicoes = {}
    for paragem, referencias in ofertas.items():
        unidade = save.por_nome.get(paragem)
        if unidade is None:
            continue
        escalares, _listas = save.campos(unidade)
        descoberta = sii.sem_aspas(escalares.get("discovered", "false")) == "true"
        substituicoes[paragem] = _bloco(
            NOME_CLASSE,
            paragem,
            _campos_paragem(referencias, descoberta),
            fim,
        )
    return substituicoes


def _adicionar_a_economia(save, novas, fim, remover=()):
    """Acrescenta (e tira) paragens na lista ``economy.bus_stops``."""
    economia = save.primeira("economy")
    if economia is None:
        raise ErroDeRota("O save não tem a unidade economy.")
    _escalares, listas = save.campos(economia)
    atuais = [referencia.strip() for referencia in listas.get("bus_stops", [])]
    for nome in novas:
        completo = "%s.%s" % (NOME_CLASSE, nome)
        if completo not in atuais:
            atuais.append(completo)
    if remover:
        fora = {str(nome) for nome in remover}
        atuais = [referencia for referencia in atuais if referencia not in fora]
    campos = [("bus_stops", len(atuais))]
    for indice, referencia in enumerate(atuais):
        campos.append(("bus_stops[%d]" % indice, referencia))
    corpo = []
    substituido = False
    for linha in economia.corpo:
        limpa = linha.rstrip("\r\n")
        if limpa.strip().startswith("bus_stops"):
            if not substituido:
                for chave, valor in campos:
                    corpo.append(" %s: %s" % (chave, valor))
                substituido = True
            continue
        corpo.append(limpa)
    if not substituido:
        for chave, valor in campos:
            corpo.append(" %s: %s" % (chave, valor))
    partes = ["economy : %s {" % economia.nome, fim]
    for linha in corpo:
        partes.append(linha)
        partes.append(fim)
    partes.append("}")
    partes.append(fim)
    return {economia.nome: "".join(partes)}


def implantar_rota(
    save,
    rota,
    horas=24,
    paragens_novas=None,
    distancia=None,
    minutos=None,
    bus_name="",
    remover=(),
):
    """Escreve a rota no save e devolve :class:`ResultadoImplantacao`.

    - ``paragens_novas``: paragens que ainda não existem no save mas que o
      utilizador autorizou criar (``bus_stop.<nome>`` + ``economy.bus_stops``).
    - ``bus_name``: modelo de autocarro (vazio = deixar o jogo decidir).
    - ``remover``: ofertas da implantacao anterior (na mesma paragem).
    """
    plano = planejar_rota(save, rota, distancia, minutos)
    horas = max(1, int(horas or 24))
    fim = save.fim_de_linha
    remover = {str(nome) for nome in remover or () if nome}
    base = save
    if remover:
        texto, _removidas = remover_rotas(save, remover)
        base = sii.SaveSii(texto)
    ofertas = ofertas_por_paragem(base)
    existentes = set(ofertas)
    novas = []
    for nome in paragens_novas or ():
        nome = limpar(nome)
        if nome and ("%s.%s" % (NOME_CLASSE, nome)) not in existentes and nome not in novas:
            novas.append(nome)
    for paragem in plano.paragens:
        if "%s.%s" % (NOME_CLASSE, paragem) not in existentes and paragem not in novas:
            raise ErroDeRota(
                'A paragem "%s" ainda não existe no save. Autorize a criacao de '
                "paragens novas para a adicionar." % paragem
            )
    ids = _Ids(base)
    oferta_id = ids.novo()
    evento_id = ids.novo()
    tempo_jogo = base.tempo_jogo()
    expira = tempo_jogo + horas * 60
    partida = hora_de_partida(tempo_jogo)
    inicio = "%s.%s" % (NOME_CLASSE, plano.paragens[0])
    lista = ofertas.setdefault(inicio, [])
    lista.append(oferta_id)
    indice = len(lista) - 1
    for nome in novas:
        ofertas.setdefault("%s.%s" % (NOME_CLASSE, nome), [])
    fila, eventos = _eventos(base)
    eventos.append((expira + 1, inicio, indice, evento_id))
    eventos.sort(key=lambda evento: evento[0])
    substituicoes = _substituicoes_paragens(base, ofertas)
    blocos_novos = [
        _bloco(NOME_CLASSE, "%s.%s" % (NOME_CLASSE, nome), _campos_paragem([], True), fim)
        for nome in novas
    ]
    substituicoes.update(_adicionar_a_economia(base, novas, fim))
    substituicoes[fila.nome] = _bloco(
        "economy_event_queue",
        fila.nome,
        [("data", len(eventos))]
        + [("data[%d]" % i, evento[3]) for i, evento in enumerate(eventos)],
        fim,
    )
    texto = base.aplicar(substituicoes)
    corpo = texto.rstrip()
    if not corpo.endswith("}"):
        raise ErroDeRota("O save não tem o fecho do bloco SiiNunit.")
    blocos = blocos_novos + [
        _bloco(
            "line_offer_data",
            oferta_id,
            _campos_oferta(plano, partida, expira, bus_name),
            fim,
        ),
        _bloco(
            "economy_event",
            evento_id,
            [("time", expira + 1), ("unit_link", inicio), ("param", indice)],
            fim,
        ),
    ]
    # se o save fecha colado ao ultimo bloco, o acrescento tambem fecha
    folga = "" if sii.fecho_colado(base.texto) else fim
    texto = corpo[:-1].rstrip() + fim + fim + "".join(blocos) + folga + "}" + fim
    return ResultadoImplantacao(
        texto=texto,
        plano=plano,
        oferta=oferta_id,
        evento=evento_id,
        paragens_criadas=["%s.%s" % (NOME_CLASSE, nome) for nome in novas],
        ofertas_removidas=sorted(remover),
        expira=expira,
        partida=partida,
    )
