# -*- coding: utf-8 -*-
"""Testes da implantacao de linhas Coaches no save do ETS2."""
import os
import tempfile
import time
import unittest
from unittest import mock

from busroute import coaches, saveinject, sii


def save_falso():
    """Mini save SII com 3 paragens, 3 terminais e 2 segmentos."""
    corpo = [
        "SiiNunit",
        "{",
        "economy : _nameless.1c5.0001.0001 {",
        " game_time: 600",
        " bus_stops: 3",
        " bus_stops[0]: bus_stop.alpha",
        " bus_stops[1]: bus_stop.beta",
        " bus_stops[2]: bus_stop.gama",
        "}",
        "",
        "bus_stop : bus_stop.alpha {",
        " discovered: false",
        " lines_offer: 0",
        "}",
        "",
        "bus_stop : bus_stop.beta {",
        " discovered: true",
        " lines_offer: 0",
        "}",
        "",
        "bus_stop : bus_stop.gama {",
        " discovered: false",
        " lines_offer: 0",
        "}",
        "",
        "company : company.volatile.rodoviaria01.alpha {",
        " job_offer: 1",
        " job_offer[0]: _nameless.1c5.0001.0010",
        "}",
        "",
        "company : company.volatile.rodoviaria02.beta {",
        " job_offer: 1",
        " job_offer[0]: _nameless.1c5.0001.0011",
        "}",
        "",
        "company : company.volatile.rodoviaria03.delta {",
        " job_offer: 0",
        "}",
        "",
        "job_offer_data : _nameless.1c5.0001.0010 {",
        ' target: "company.volatile.rodoviaria02.beta"',
        " shortest_distance_km: 120",
        " ferry_time: 0",
        "}",
        "",
        "job_offer_data : _nameless.1c5.0001.0011 {",
        ' target: "company.volatile.rodoviaria03.delta"',
        " shortest_distance_km: 130",
        " ferry_time: 0",
        "}",
        "",
        "economy_event_queue : _nameless.1c5.0001.0002 {",
        " data: 1",
        " data[0]: _nameless.1c5.0001.0003",
        "}",
        "",
        "economy_event : _nameless.1c5.0001.0003 {",
        " time: 700",
        " unit_link: company.volatile.rodoviaria01.alpha",
        " param: 0",
        "}",
        "}",
    ]
    return "\n".join(corpo) + "\n"


class CoachesTest(unittest.TestCase):
    def setUp(self):
        self.texto = save_falso()
        self.save = sii.SaveSii(self.texto)

    def test_paragens_possiveis(self):
        existentes, faltam = self.save.paragens_possiveis()
        self.assertEqual(sorted(existentes), ["bus_stop.alpha", "bus_stop.beta", "bus_stop.gama"])
        self.assertEqual(sorted(faltam), ["delta"])

    def test_plano_soma_segmentos(self):
        plano = coaches.planejar_rota(self.save, ["alpha", "beta", "gama"])
        self.assertEqual(plano.distancia, 250)
        self.assertEqual(plano.paragens, ["alpha", "beta", "gama"])
        self.assertEqual(len(plano.trocos), 2)

    def test_implantar_cria_oferta_e_evento(self):
        resultado = coaches.implantar_rota(self.save, ["alpha", "beta", "gama"], horas=48)
        novo = sii.SaveSii(resultado.texto)
        ofertas = list(novo.unidades_de("line_offer_data"))
        self.assertEqual(len(ofertas), 1)
        escalares, _ = novo.campos(ofertas[0])
        self.assertEqual(escalares["source"], "bus_stop.alpha")
        self.assertEqual(escalares["expiration_time"], "3480")
        fila = novo.primeira("economy_event_queue")
        _e, listas = novo.campos(fila)
        self.assertEqual(len(listas["data"]), 2)
        self.assertTrue(resultado.evento in listas["data"])

    def test_criar_paragem_nova_entra_na_economia(self):
        resultado = coaches.implantar_rota(
            self.save, ["alpha", "delta"], horas=12, paragens_novas=["delta"]
        )
        novo = sii.SaveSii(resultado.texto)
        self.assertEqual(resultado.paragens_criadas, ["bus_stop.delta"])
        self.assertIsNotNone(novo.por_nome.get("bus_stop.delta"))
        economia = novo.primeira("economy")
        _e, listas = novo.campos(economia)
        self.assertIn("bus_stop.delta", listas["bus_stops"])
        self.assertEqual(len(listas["bus_stops"]), 4)

    def test_paragem_nova_sem_autorizacao_falha(self):
        with self.assertRaises(coaches.ErroDeRota):
            coaches.implantar_rota(self.save, ["alpha", "delta"])

    def test_remover_volta_exactamente_ao_original(self):
        resultado = coaches.implantar_rota(self.save, ["alpha", "beta", "gama"])
        texto, removidas = coaches.remover_rotas(sii.SaveSii(resultado.texto), [resultado.oferta])
        self.assertEqual(removidas, [resultado.oferta])
        self.assertEqual(texto, self.texto)

    def test_remover_apaga_paragem_criada(self):
        resultado = coaches.implantar_rota(
            self.save, ["alpha", "delta"], paragens_novas=["delta"]
        )
        texto, _removidas = coaches.remover_rotas(
            sii.SaveSii(resultado.texto), [resultado.oferta], resultado.paragens_criadas
        )
        self.assertEqual(texto, self.texto)

    def test_fecho_do_save_com_linha_em_branco(self):
        """Saves que fecham com linha em branco ficam tambem iguais ao original."""
        corpo, _cauda = self.texto.rsplit("}", 1)
        texto = corpo + "\n}\n"
        resultado = coaches.implantar_rota(sii.SaveSii(texto), ["alpha", "beta"])
        volta, _r = coaches.remover_rotas(sii.SaveSii(resultado.texto), [resultado.oferta])
        self.assertEqual(volta, texto)

    def test_hora_de_partida_no_marcador_do_jogo(self):
        self.assertEqual(coaches.hora_de_partida(600) % 10, 1)


class ListagemDeSavesTest(unittest.TestCase):
    """A janela de implantar tem de abrir depressa: a lista nao le os saves."""

    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="brs_lista_")
        self.perfil = os.path.join(self.pasta, "profiles", "12345678")
        self.slot = os.path.join(self.perfil, "save", "1")
        os.makedirs(self.slot)
        self.caminho = os.path.join(self.slot, "game.sii")
        with open(self.caminho, "w", encoding="utf-8") as ficheiro:
            ficheiro.write(save_falso())
        self.estado = os.path.join(self.pasta, "estado")
        os.makedirs(self.estado)
        self.perfis = lambda: [{"folder": self.perfil, "name": "Teste", "company": "MxRBR"}]
        # a pasta escolhida a mao pelo utilizador nao pode entrar nestes testes
        self._escolhida = os.path.join(self.estado, "sem_escolha.json")
        self._patches = [
            mock.patch.object(saveinject, "PASTA_ESTADO", self.estado),
            mock.patch.object(saveinject, "REGISTO", os.path.join(self.estado, "implantacoes.json")),
            mock.patch.object(saveinject, "RESUMOS", os.path.join(self.estado, "resumos.json")),
            mock.patch.object(saveinject, "PASTA_ESCOLHIDA", self._escolhida),
            mock.patch("busroute.ets2.profiles", self.perfis),
        ]
        for patch in self._patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self._patches):
            patch.stop()

    def test_listar_nao_desencripta_os_saves(self):
        def explodir(*_a, **_k):
            raise AssertionError("listar() nao pode ler o game.sii")

        with mock.patch("busroute.ets2._read_sii", explodir):
            perfis = saveinject.listar()
        self.assertEqual(len(perfis), 1)
        self.assertEqual(len(perfis[0].slots), 1)
        slot = perfis[0].slots[0]
        self.assertFalse(slot.lido)
        self.assertEqual(slot.duracao, "a ler…")

    def test_resumos_ficam_em_cache(self):
        caminhos = [self.caminho]
        with mock.patch.object(saveinject, "_ler_resumo", return_value=600) as leitura:
            primeiro = saveinject.resumos(caminhos)
            segundo = saveinject.resumos(caminhos)
        self.assertEqual(leitura.call_count, 1)
        self.assertEqual(primeiro[os.path.abspath(self.caminho)]["tempo"], 600)
        self.assertEqual(segundo, primeiro)
        # a lista seguinte ja mostra a duracao sem voltar a ler
        slot = saveinject.listar()[0].slots[0]
        self.assertTrue(slot.lido)
        self.assertEqual(slot.duracao, "0d 10h")

    def test_cache_invalida_quando_o_save_muda(self):
        with mock.patch.object(saveinject, "_ler_resumo", return_value=600):
            saveinject.resumos([self.caminho])
        with open(self.caminho, "a", encoding="utf-8") as ficheiro:
            ficheiro.write("\n")
        with mock.patch.object(saveinject, "_ler_resumo", return_value=720) as leitura:
            dados = saveinject.resumos([self.caminho])
        self.assertEqual(leitura.call_count, 1)
        self.assertEqual(dados[os.path.abspath(self.caminho)]["tempo"], 720)


class EscritaNoSaveTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="brs_teste_")
        self.slot = os.path.join(self.pasta, "save", "1")
        os.makedirs(self.slot)
        self.caminho = os.path.join(self.slot, "game.sii")
        with open(self.caminho, "w", encoding="utf-8") as ficheiro:
            ficheiro.write(save_falso())
        self.estado = os.path.join(self.pasta, "estado")
        self._patches = [
            mock.patch.object(saveinject, "PASTA_ESTADO", self.estado),
            mock.patch.object(saveinject, "REGISTO", os.path.join(self.estado, "implantacoes.json")),
            mock.patch.object(saveinject, "jogo_aberto", lambda: False),
        ]
        for patch in self._patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self._patches):
            patch.stop()

    def test_implantar_e_desfazer(self):
        original = open(self.caminho, encoding="utf-8").read()
        escrita = saveinject.implantar(self.caminho, ["alpha", "beta"], horas=24)
        self.assertTrue(os.path.isfile(escrita.copia))
        self.assertEqual(len(saveinject.rotas_implantadas(self.caminho)), 1)
        self.assertEqual(len(saveinject.copias(self.caminho)), 1)
        self.assertIn(escrita.resultado.oferta, open(self.caminho, encoding="utf-8").read())
        removidas = saveinject.remover(self.caminho)
        self.assertEqual(removidas, [escrita.resultado.oferta])
        self.assertEqual(open(self.caminho, encoding="utf-8").read(), original)

    def test_copias_sao_por_slot(self):
        saveinject.implantar(self.caminho, ["alpha", "beta"])
        outro = os.path.join(self.pasta, "save", "autosave")
        os.makedirs(outro)
        caminho = os.path.join(outro, "game.sii")
        with open(caminho, "w", encoding="utf-8") as ficheiro:
            ficheiro.write(save_falso())
        saveinject.implantar(caminho, ["alpha", "gama"])
        self.assertEqual(len(saveinject.copias(self.caminho)), 1)
        self.assertEqual(len(saveinject.copias(caminho)), 1)
        self.assertNotEqual(saveinject.copias(self.caminho), saveinject.copias(caminho))

    def test_reimplantar_substitui_a_anterior(self):
        primeira = saveinject.implantar(self.caminho, ["alpha", "beta"])
        segunda = saveinject.implantar(self.caminho, ["alpha", "gama"])
        self.assertEqual(segunda.resultado.plano.paragens, ["alpha", "gama"])
        self.assertEqual(len(saveinject.rotas_implantadas(self.caminho)), 1)
        texto = open(self.caminho, encoding="utf-8").read()
        modelo = sii.SaveSii(texto)
        ofertas = list(modelo.unidades_de("line_offer_data"))
        self.assertEqual(len(ofertas), 1)
        _escalares, listas_oferta = modelo.campos(ofertas[0])
        self.assertEqual(listas_oferta["saved_targets"], ['"gama"'])
        fila = modelo.primeira("economy_event_queue")
        _e, listas = modelo.campos(fila)
        self.assertEqual(len(listas["data"]), 2)
        self.assertEqual(len(saveinject.copias(self.caminho)), 2)

    def test_restaurar_copia(self):
        original = open(self.caminho, encoding="utf-8").read()
        escrita = saveinject.implantar(self.caminho, ["alpha", "beta"])
        saveinject.restaurar(self.caminho, escrita.copia)
        self.assertEqual(open(self.caminho, encoding="utf-8").read(), original)

    def test_com_jogo_aberto_salta_a_guarda(self):
        with mock.patch.object(saveinject, "jogo_aberto", lambda: True):
            with self.assertRaises(saveinject.ErroDeEscrita):
                saveinject.implantar(self.caminho, ["alpha", "beta"])
            escrita = saveinject.implantar(self.caminho, ["alpha", "beta"],
                                           com_jogo=True, pasta_sync=self.pasta)
            self.assertEqual(escrita.slot, "1")
            self.assertEqual(escrita.novo_save, "")
            self.assertEqual(set(escrita.antes), {os.path.abspath(self.caminho)})
            saveinject.remover(self.caminho, com_jogo=True)
            saveinject.restaurar(self.caminho, escrita.copia, com_jogo=True)


class SincronizacaoTest(unittest.TestCase):
    """O save que o jogo grava depois da implantacao recebe a rota tambem."""

    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="brs_sync_")
        self.perfil = os.path.join(self.pasta, "profiles", "123")
        self.um = os.path.join(self.perfil, "save", "1")
        self.auto = os.path.join(self.perfil, "save", "autosave")
        for slot in (self.um, self.auto):
            os.makedirs(slot)
            with open(os.path.join(slot, "game.sii"), "w", encoding="utf-8") as ficheiro:
                ficheiro.write(save_falso())
        self.estado = os.path.join(self.pasta, "estado")
        self._patches = [
            mock.patch.object(saveinject, "PASTA_ESTADO", self.estado),
            mock.patch.object(saveinject, "REGISTO", os.path.join(self.estado, "implantacoes.json")),
            mock.patch.object(saveinject, "jogo_aberto", lambda: False),
        ]
        for patch in self._patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self._patches):
            patch.stop()

    def _regravar(self, slot):
        """O jogo grava outra vez (troca do ficheiro, como o ETS2 faz)."""
        with open(os.path.join(self.um, "game.sii"), encoding="utf-8") as origem:
            texto = origem.read()
        alvo = os.path.join(slot, "game.sii")
        with open(alvo + ".tmp", "w", encoding="utf-8") as ficheiro:
            ficheiro.write(texto)
        os.replace(alvo + ".tmp", alvo)
        return alvo

    def test_sincroniza_com_o_save_que_o_jogo_gravou(self):
        antes = saveinject.marcas(self.perfil)
        alvo = self._regravar(self.auto)
        achado = saveinject.sincronizar(self.perfil, depois_de=0.0, antes=antes,
                                         instantaneo=True)
        self.assertEqual(achado, alvo)

    def test_sem_save_novo_devolve_none(self):
        antes = saveinject.marcas(self.perfil)
        self.assertIsNone(saveinject.sincronizar(self.perfil, antes=antes,
                                                 instantaneo=True))

    def test_parar_interrompe_a_espera(self):
        inicio = time.time()
        achado = saveinject.sincronizar(
            self.perfil, antes=saveinject.marcas(self.perfil),
            parar=lambda: time.time() - inicio > 1.2)
        self.assertIsNone(achado)
        self.assertLess(time.time() - inicio, saveinject.ESPERA_SAVE)

    def test_pasta_inexistente(self):
        with self.assertRaises(saveinject.ErroDeEscrita):
            saveinject.sincronizar(os.path.join(self.pasta, "nada"), instantaneo=True)

    def test_validar_pasta_conta_os_saves(self):
        caminho, total = saveinject.validar_pasta(self.perfil)
        self.assertEqual(caminho, os.path.abspath(self.perfil))
        self.assertEqual(total, 2)
        self.assertEqual(saveinject.validar_pasta(self.pasta)[1], 2)
        self.assertEqual(saveinject.validar_pasta(os.path.join(self.pasta, "x")), ("", 0))

    def test_pasta_escolhida_fica_guardada(self):
        escolhida = saveinject.pasta_manual()   # a escolha real do utilizador
        saveinject.definir_pasta_manual(self.pasta)
        self.assertEqual(saveinject.pasta_manual(), self.pasta)
        self.assertEqual([(p.id, len(p.slots)) for p in saveinject.listar()], [("123", 2)])
        self.assertEqual(saveinject.definir_pasta_manual(""), "")
        self.assertFalse(saveinject.pasta_manual())
        if escolhida:      # devolve a escolha real do utilizador ao lugar
            saveinject.definir_pasta_manual(escolhida)


if __name__ == "__main__":
    unittest.main()
