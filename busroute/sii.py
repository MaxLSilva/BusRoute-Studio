"""Leitura e edicao do save do ETS2 (texto SII de unidades).

O save e um ficheiro de texto com blocos do tipo::

    units_count: 4
    line_offer_data : _nameless.1c5.387b.6300 {
     type: regular
     saved_targets: 2
     saved_targets[0]: "curitiba"
    }

Este modulo converte esse texto numa lista de unidades com inicio/fim de
linhas, para que cada edicao aconteca por substituicao de blocos inteiros
(nunca por posicao de caracteres). Assim um erro de leitura nunca escreve
um save invalido: o texto final e sempre composto de blocos validos.
"""

import re
from dataclasses import dataclass, field

# "nome : id {" no inicio de uma linha (o id pode ter espacos, ex.: mods).
_CABECALHO_UNIDADE = re.compile(r"^(\w+)\s*:\s*(\S(?:.*\S)?)\s*\{\s*$")
# "campo: valor" ou "campo[i]: valor".
_CAMPO = re.compile(r"^\s*([A-Za-z0-9_]+)\s*(?:\[(\d+)\])?\s*:\s*(.*?)\s*$")


@dataclass
class Unidade:
    """Bloco de uma unidade do save."""

    tipo: str
    nome: str
    inicio: int
    fim: int  # indice da linha seguinte ao "}"
    corpo: list[str] = field(default_factory=list)


@dataclass
class Rede:
    """Resultado de :func:`consultar_rede`: paragens, destinos e ofertas."""

    paragens: dict[str, str]  # nome completo -> nome curto ("city.curitiba")
    empresas: list[tuple[str, str]]  # (empresa, nome completo da paragem)
    segmentos: dict[tuple[str, str], tuple[int, int]]  # (km, minutos)
    paragens_descobertas: list[str]
    ofertas: int
    jogos_origem: list[str]  # nomes completos das paragens com ofertas livres
    tempo_jogo: int


def partir_campos(corpo):
    """Devolve (escalares, listas) de um corpo de unidade."""
    escalares = {}
    brutos = {}
    for linha in corpo:
        dados = _CAMPO.match(linha.rstrip("\r\n"))
        if not dados:
            continue
        chave, indice, valor = dados.group(1), dados.group(2), dados.group(3).strip()
        if indice is None:
            if valor:
                escalares[chave] = valor
        else:
            brutos.setdefault(chave, []).append((int(indice), valor))
    listas = {
        chave: [valor for _indice, valor in sorted(itens, key=lambda item: item[0])]
        for chave, itens in brutos.items()
    }
    return escalares, listas


def sem_aspas(valor):
    """Remove as aspas de um valor SII (se existirem)."""
    valor = (valor or "").strip()
    if len(valor) >= 2 and valor[0] == '"' and valor[-1] == '"':
        return valor[1:-1]
    return valor


def inteiro(valor, por_omissao=0):
    """Converte um valor SII em inteiro, tolerante a falhas."""
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return por_omissao


def nome_completo(paragem):
    """Garante o prefixo desta classe de unidades na paragem."""
    paragem = (paragem or "").strip()
    if not paragem:
        return paragem
    return paragem if paragem.startswith(NOME_CLASSE + ".") else NOME_CLASSE + "." + paragem


def nome_curto(paragem):
    """Devolve o nome da paragem sem a classe (para o campo saved_targets)."""
    paragem = (paragem or "").strip()
    return paragem[len(NOME_CLASSE) + 1:] if paragem.startswith(NOME_CLASSE + ".") else paragem


NOME_CLASSE = "bus_stop"


def estimar_minutos(distancia, ferry=0):
    """Estimativa de minutos de viagem de autocarro (74 km/h + ferry)."""
    return max(1, int(round(int(distancia or 0) * 60 / 74.0)) + int(ferry or 0))


def nome_completo(nome):
    """Nome de unidade completo para uma paragem (``bus_stop.<cidade>``)."""
    nome = str(nome or "").strip()
    if not nome:
        return ""
    return nome if "." in nome else "%s.%s" % (NOME_CLASSE, nome)


def fecho_colado(texto):
    """True quando o ultimo bloco esta colado ao fecho ``SiiNunit``."""
    linhas = texto.rstrip("\r\n").splitlines()
    return len(linhas) >= 2 and linhas[-1].strip() == "}" and linhas[-2].strip() == "}"


class SaveSii:
    """Save do ETS2 em memoria, editavel por substituicao de unidades."""

    def __init__(self, texto):
        self.texto = texto or ""
        self.linhas = self.texto.splitlines(keepends=True)
        self.fim_de_linha = "\r\n" if "\r\n" in self.texto else "\n"
        self.unidades = self._ler_unidades()
        self.por_nome = {unidade.nome: unidade for unidade in self.unidades}

    # ---------------------------------------------------------------- leitura

    def _ler_unidades(self):
        """Localiza todas as unidades e os limites de cada bloco."""
        unidades = []
        indice = 0
        total = len(self.linhas)
        while indice < total:
            dados = _CABECALHO_UNIDADE.match(self.linhas[indice].rstrip("\r\n"))
            if not dados:
                indice += 1
                continue
            inicio = indice
            profundidade = 1  # o cabecalho abre o bloco
            indice += 1
            while indice < total and profundidade > 0:
                profundidade += self.linhas[indice].count("{") - self.linhas[indice].count("}")
                indice += 1
            corpo = self.linhas[inicio + 1:indice - 1] if indice - inicio >= 2 else []
            unidades.append(Unidade(dados.group(1), dados.group(2), inicio, indice, corpo))
        return unidades

    def unidades_de(self, tipo):
        """Itera as unidades de um tipo ("bus_stop", "company", ...)."""
        return (unidade for unidade in self.unidades if unidade.tipo == tipo)

    def primeira(self, tipo):
        """Devolve a primeira unidade de um tipo (ou None)."""
        for unidade in self.unidades:
            if unidade.tipo == tipo:
                return unidade
        return None

    def campos(self, unidade):
        """Campos (escalares, listas) de uma unidade."""
        return partir_campos(unidade.corpo)

    def valor(self, unidade, chave, por_omissao=""):
        """Valor escalar de um campo de uma unidade."""
        escalares, _listas = self.campos(unidade)
        return escalares.get(chave, por_omissao)

    # --------------------------------------------------------------- edicao

    def aplicar(self, substituicoes):
        """Aplica {nome: bloco} de uma vez e devolve o texto final.

        As substituicoes sao aplicadas de baixo para cima para que os indices
        das unidades seguintes continuem validos.
        """
        alvos = [unidade for unidade in self.unidades if unidade.nome in substituicoes]
        alvos.sort(key=lambda unidade: unidade.inicio, reverse=True)
        linhas = list(self.linhas)
        for unidade in alvos:
            novo = substituicoes[unidade.nome].splitlines(keepends=True)
            if novo and not novo[-1].endswith("\n"):
                novo[-1] += self.fim_de_linha
            linhas[unidade.inicio:unidade.fim] = novo
        return "".join(linhas)

    # ---------------------------------------------------------------- rede

    def paragens(self):
        """Todas as paragens do save (nome completo -> descoberta)."""
        resultado = {}
        for unidade in self.unidades_de(NOME_CLASSE):
            escalares, _listas = self.campos(unidade)
            resultado[unidade.nome] = escalares.get("discovered", "false") == "true"
        return resultado

    def tempo_jogo(self):
        """Minutos de jogo da economy (0 se nao existir)."""
        economia = self.primeira("economy")
        if economia is None:
            return 0
        return inteiro(self.valor(economia, "game_time", "0"))

    def destinos(self):
        """Segmentos conhecidos (origem -> paragem) com km e minutos."""
        ofertas = {}
        for unidade in self.unidades_de("job_offer_data"):
            escalares, _listas = self.campos(unidade)
            ofertas[unidade.nome] = (
                sem_aspas(escalares.get("target", "")),
                inteiro(escalares.get("shortest_distance_km", "0")),
                inteiro(escalares.get("ferry_time", "0")),
            )
        segmentos = {}
        for unidade in self.unidades_de("company"):
            if not unidade.nome.startswith("company.volatile."):
                continue
            escalares, listas = self.campos(unidade)
            origem = unidade.nome.rsplit(".", 1)[-1]
            for referencia in listas.get("job_offer", []) or []:
                dados = ofertas.get(referencia)
                if dados is None:
                    continue
                alvo, distancia, ferry = dados
                if not alvo or distancia <= 0:
                    continue
                destino = alvo.rsplit(".", 1)[-1]
                if not destino or destino == origem:
                    continue
                atual = segmentos.get((origem, destino))
                if atual is None or distancia < atual[0]:
                    segmentos[(origem, destino)] = (distancia, estimar_minutos(distancia, ferry))
        return segmentos


    def terminais(self):
        """Cidades com terminal de autocarros (``company.volatile.rodoviaria``)."""
        cidades = {}
        for unidade in self.unidades_de("company"):
            if not unidade.nome.startswith("company.volatile.rodoviaria"):
                continue
            cidade = unidade.nome.rsplit(".", 1)[-1]
            if cidade and cidade not in cidades:
                cidades[cidade] = unidade.nome
        return cidades

    def paragens_possiveis(self):
        """Paragens existentes e cidades com terminal ainda sem paragem."""
        existentes = self.paragens()
        terminais = self.terminais()
        faltam = {
            cidade: terminal
            for cidade, terminal in terminais.items()
            if ("%s.%s" % (NOME_CLASSE, cidade)) not in existentes
        }
        return existentes, faltam
    def consultar_rede(self):
        """Resume tudo o que a interface precisa de saber sobre o save."""
        paragens = self.paragens()
        ofertas = list(self.unidades_de("line_offer_data"))
        return Rede(
            paragens={nome: nome_curto(nome) for nome in paragens},
            empresas=[],
            segmentos=self.destinos(),
            paragens_descobertas=[nome for nome, vista in paragens.items() if vista],
            ofertas=len(ofertas),
            jogos_origem=[],
            tempo_jogo=self.tempo_jogo(),
        )
    def eliminar(self, texto, nomes):
        """Remove unidades inteiras do texto (uma linha em branco por bloco)."""
        alvos = {str(nome) for nome in nomes or () if nome}
        if not alvos:
            return texto
        outro = SaveSii(texto)
        linhas = list(outro.linhas)
        alvo = [u for u in outro.unidades if u.nome in alvos]
        alvo.sort(key=lambda unidade: unidade.inicio, reverse=True)
        for unidade in alvo:
            fim = unidade.fim
            while fim < len(linhas) and not linhas[fim].strip():
                fim += 1
            del linhas[unidade.inicio:fim]
        resultado = "".join(linhas)
        if fecho_colado(texto):
            # o bloco removido era o ultimo: o fecho volta a ficar colado
            corpo = resultado.rstrip("\r\n")
            separador = "\r\n" if "\r\n" in resultado else "\n"
            if corpo.endswith(separador + separador + "}"):
                cauda = resultado[len(corpo):]
                resultado = corpo[: -len(separador + "}")] + "}" + cauda
        return resultado
