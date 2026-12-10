"""Janela para implantar a rota diretamente no save do ETS2 (Coaches).

O utilizador escolhe o perfil e o save do jogo; a aplicacao le o save, mostra
as paragens que existem (e as cidades com terminal que podem ser criadas) e
escreve a rota no save com copia de seguranca.
"""

from __future__ import annotations

import os
import threading
import tkinter as tk

from busroute import coaches, registo, saveinject, sii

from . import theme as T
from .widgets import ChoiceDialog, RBtn, ScrollFrame, Switch


def hora_do_dia(minutos):
    """Converte minutos de jogo em HH:MM."""
    minutos = int(minutos) % 1440
    return "%02d:%02d" % (minutos // 60, minutos % 60)


def duracao(minutos):
    """Tempo de jogo legivel (dias e horas)."""
    minutos = max(0, int(minutos))
    return "%dd %02dh" % (minutos // 1440, (minutos % 1440) // 60)


def _contagem(numero, singular, plural):
    """"1 perfil" / "3 perfis" — sem parenteses de manual."""
    return "%d %s" % (numero, singular if numero == 1 else plural)


class SaveInjectionDialog(tk.Toplevel):
    """Escolha de perfil/save + implantacao da rota."""

    def __init__(self, master, rota=None, on_done=None, width=920, height=780):
        super().__init__(master)
        self.on_done = on_done
        self.sugestao = list(rota or [])
        self.perfis = []
        self.perfil = None
        self.slot = None
        self.dados = None
        self.plan = None
        self.existentes = {}
        self.faltam = {}
        self.ofertas = {}
        self.rota = []
        self._filtro = ""
        self._seq = 0
        self._resumos_seq = 0
        self._ocupado = False
        self._chip_hits = []
        self._pesquisa = None
        self._sync_seq = 0
        self._sincronizado = None      # ultima escrita ja sincronizada com o jogo
        self._pasta = saveinject.pasta_manual() or ""   # "" = detecao automatica

        self.configure(bg=T.BG)
        self.transient(master)
        self.title("Implantar rota no save")
        mw, mh = master.winfo_width(), master.winfo_height()
        x = master.winfo_rootx() + max(10, (mw - width) // 2)
        y = master.winfo_rooty() + max(10, (mh - height) // 2)
        # a janela nunca pode ser mais alta do que o ecra (senao os botoes do
        # fundo ficavam cortados nas resolucoes pequenas)
        height = min(height, max(620, self.winfo_screenheight() - 90))
        self.geometry("%dx%d+%d+%d" % (width, height, max(4, x), max(4, y)))
        self.minsize(820, 620)

        cabeca = tk.Frame(self, bg=T.BG)
        cabeca.pack(fill="x", padx=22, pady=(16, 4))
        tk.Label(cabeca, text="Implantar rota no save", bg=T.BG, fg=T.TXT,
                 font=T.font(16, "bold")).pack(anchor="w")
        tk.Label(cabeca, text="A rota fica no jogo como uma linha da Coaches: entra no save, abre o jogo e o autocarro espera-te no terminal.",
                 bg=T.BG, fg=T.MUTED, font=T.font(9)).pack(anchor="w", pady=(3, 0))

        self._build_pasta()

        corpo = tk.Frame(self, bg=T.BG)
        corpo.pack(fill="both", expand=True, padx=22, pady=(8, 0))
        corpo.columnconfigure(1, weight=1)
        corpo.rowconfigure(0, weight=1)
        self._build_lado(corpo)
        self._build_rota(corpo)

        self._build_rodape()
        self.bind("<Escape>", lambda e: self.destroy())
        # sem grab: o dialogo e modal de facto (transient + foco), mas o grab
        # do Tk 9 no Windows rebentava ao fechar e a regra da equipa proibe-o
        self._carregar_perfis()
    # ------------------------------------------------------------- layout
    def _cartao(self, master, titulo, sub=""):
        caixa = tk.Frame(master, bg=T.PANEL, highlightthickness=1,
                        highlightbackground=T.LINE)
        cabeca = tk.Frame(caixa, bg=T.PANEL)
        cabeca.pack(fill="x", padx=12, pady=(10, 6))
        tk.Label(cabeca, text=titulo, bg=T.PANEL, fg=T.TXT,
                 font=T.font(8.5, "bold")).pack(side="left")
        if sub:
            tk.Label(cabeca, text=sub, bg=T.PANEL, fg=T.DIM,
                     font=T.font(7.5)).pack(side="right")
        return caixa

    def _build_pasta(self):
        """Barra com a pasta de saves em uso e os atalhos para a mudar."""
        barra = tk.Frame(self, bg=T.PANEL, highlightthickness=1,
                         highlightbackground=T.LINE)
        barra.pack(fill="x", padx=22, pady=(10, 0))
        self.pasta_label = tk.Label(barra, text="", bg=T.PANEL, fg=T.MUTED,
                                    font=T.font(8), anchor="w", justify="left")
        self.btn_auto = RBtn(barra, text="Deteção automática", command=self._pasta_auto,
                             height=26, radius=8, fill=T.mix(T.PANEL, "#ffffff", 0.05),
                             hover=T.RAISE, fg=T.MUTED, font=T.font(7.8), padx=10,
                             bg=T.PANEL)
        self.btn_auto.pack(side="right", padx=(0, 8), pady=6)
        self.btn_pasta = RBtn(barra, text="Escolher pasta…", command=self._pasta_escolher,
                              height=26, radius=8, fill=T.mix(T.PANEL, T.AMBER, 0.2),
                              hover=T.mix(T.PANEL, T.AMBER, 0.3), fg=T.AMBER2,
                              font=T.font(7.8, "bold"), padx=10, bg=T.PANEL)
        self.btn_pasta.pack(side="right", padx=(0, 8), pady=6)
        # a etiqueta entra por ultimo: os botoes ficam sempre com o seu espaco
        # mesmo quando o caminho da pasta e enorme (senao o botao da esquerda
        # ficava fora da barra e nao se podia clicar).
        self.pasta_label.pack(side="left", fill="x", expand=True, padx=(11, 8), pady=8)
        self._mostrar_pasta()

    @staticmethod
    def _encurtar(caminho, limite=62):
        """Caminho curto para caber na barra (guarda o inicio e o fim)."""
        texto = str(caminho)
        if len(texto) <= limite:
            return texto
        resto = limite - 3
        return texto[: resto // 2] + "..." + texto[-(resto - resto // 2):]

    def _mostrar_pasta(self):
        if self._pasta:
            texto = "Pasta de saves: %s" % self._encurtar(self._pasta)
            if not os.path.isdir(self._pasta):
                texto += "  (ja nao existe)"
        else:
            from busroute import ets2
            raiz = ets2.saves_root() or "nao encontrada"
            texto = "Pasta de saves (deteção automática): %s" % self._encurtar(raiz)
        try:
            self.pasta_label.configure(text=texto)
            self.btn_auto.set_enabled(bool(self._pasta))
        except tk.TclError:
            pass

    def _pasta_escolher(self):
        """Explorador de ficheiros: a pasta com os saves do jogo."""
        from . import winutil
        escolhida = winutil.escolher_pasta(
            self, "Escolhe a pasta onde estao os saves do ETS2", self._pasta or "")
        if not escolhida:
            return
        caminho, _ = saveinject.validar_pasta(escolhida)
        if not caminho:
            self._dizer("Nenhum save (game.sii) encontrado em %s. Escolhe a pasta que tem o "
                        "perfil ou a pasta save dele." % escolhida, "err")
            return
        self._pasta = saveinject.definir_pasta_manual(caminho)
        self._mostrar_pasta()
        self._dizer("Pasta escolhida: %s. A ler os saves que estao la dentro..." % caminho)
        self._carregar_perfis()

    def _pasta_auto(self):
        self._pasta = saveinject.definir_pasta_manual("")
        self._mostrar_pasta()
        self._dizer("A voltar a detecao automatica dos saves do jogo...")
        self._carregar_perfis()

    def _build_lado(self, master):
        lado = tk.Frame(master, bg=T.BG, width=310)
        lado.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        lado.pack_propagate(False)
        caixa = self._cartao(lado, "PERFIL DO JOGO")
        caixa.pack(fill="x")
        self.lista_perfis = ScrollFrame(caixa, bg=T.PANEL, height=132)
        self.lista_perfis.pack(fill="x", padx=10, pady=(0, 10))
        caixa2 = self._cartao(lado, "SAVE", "mais recente primeiro")
        caixa2.pack(fill="both", expand=True, pady=(10, 0))
        self.lista_slots = ScrollFrame(caixa2, bg=T.PANEL, height=170)
        self.lista_slots.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.lado_estado = tk.Label(lado, text="A procurar os perfis do jogo…",
                                    bg=T.BG, fg=T.DIM, font=T.font(8),
                                    justify="left", wraplength=300)
        self.lado_estado.pack(fill="x", pady=(8, 0))

    def _build_rota(self, master):
        direito = tk.Frame(master, bg=T.BG)
        direito.grid(row=0, column=1, sticky="nsew")
        direito.rowconfigure(1, weight=1)
        caixa = self._cartao(direito, "PARAGENS DA ROTA", "clica para ordenar")
        caixa.grid(row=0, column=0, sticky="ew")
        self.chips = tk.Canvas(caixa, bg=T.PANEL, highlightthickness=0, bd=0,
                               height=64)
        self.chips.pack(fill="x", padx=12, pady=(0, 6))
        self.chips.bind("<Configure>", lambda e: self._desenhar_chips())

        self.resumo = tk.Label(caixa, text="", bg=T.PANEL, fg=T.MUTED,
                               font=T.font(8.5), justify="left", anchor="w")
        self.resumo.pack(fill="x", padx=12, pady=(0, 10))

        caixa2 = self._cartao(direito, "PARAGENS DISPONIVEIS")
        caixa2.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        procura = tk.Frame(caixa2, bg=T.PANEL2, highlightthickness=1,
                           highlightbackground=T.LINE)
        procura.pack(fill="x", padx=12, pady=(0, 6))
        self.pesquisa = tk.Entry(procura, bg=T.PANEL2, fg=T.TXT,
                                 insertbackground=T.TXT, relief="flat",
                                 font=T.font(9), highlightthickness=0)
        self.pesquisa.pack(fill="x", ipady=5, padx=9)
        self.pesquisa.bind("<KeyRelease>", lambda e: self._filtrar())
        self.pesquisa.bind("<FocusIn>", self._procura_entrar)
        self.pesquisa.bind("<FocusOut>", self._procura_sair)
        self._dica = True
        self.pesquisa.insert(0, "Procurar cidade")
        self.pesquisa.configure(fg=T.DIM)
        self.lista_paragens = ScrollFrame(caixa2, bg=T.PANEL)
        self.lista_paragens.pack(fill="both", expand=True, padx=10,
                                 pady=(0, 10))

    def _build_rodape(self):
        rodape = tk.Frame(self, bg=T.BG)
        rodape.pack(fill="x", padx=22, pady=(10, 16))
        opcoes = tk.Frame(rodape, bg=T.BG)
        opcoes.pack(fill="x")
        tk.Label(opcoes, text="Validade", bg=T.BG, fg=T.MUTED,
                 font=T.font(8.5)).pack(side="left")
        self.horas = tk.Entry(opcoes, width=5, bg=T.PANEL2, fg=T.TXT,
                              insertbackground=T.TXT, relief="flat",
                              justify="center", font=T.font(9, "bold"),
                              highlightthickness=1, highlightbackground=T.LINE2)
        self.horas.insert(0, "48")
        self.horas.pack(side="left", ipady=3, padx=(6, 4))
        tk.Label(opcoes, text="horas de jogo", bg=T.BG, fg=T.DIM,
                 font=T.font(8)).pack(side="left")
        self.switch_criar = Switch(opcoes, text="Criar paragens em falta",
                                   value=True, bg=T.BG)
        self.switch_criar.pack(side="left", padx=(18, 0))
        self.btn_desfazer = RBtn(opcoes, text="Desfazer última", command=self._desfazer,
                                 height=28, radius=8, fill=T.mix(T.BG, "#ffffff", 0.05),
                                 hover=T.RAISE, fg=T.MUTED, font=T.font(8), padx=12,
                                 bg=T.BG)
        self.btn_desfazer.pack(side="right")
        self.btn_copias = RBtn(opcoes, text="Cópias", command=self._restaurar_copia,
                               height=28, radius=8, fill=T.mix(T.BG, "#ffffff", 0.05),
                               hover=T.RAISE, fg=T.MUTED, font=T.font(8), padx=12,
                               bg=T.BG)
        self.btn_copias.pack(side="right", padx=(0, 8))
        self.btn_texto = RBtn(opcoes, text="Saves em texto", command=self._saves_texto,
                              height=28, radius=8, fill=T.mix(T.BG, T.AMBER, 0.16),
                              hover=T.mix(T.BG, T.AMBER, 0.26), fg=T.AMBER2,
                              font=T.font(8), padx=12, bg=T.BG)
        self.btn_texto.pack(side="right", padx=(0, 8))

        self.estado = tk.Label(rodape, text="", bg=T.BG, fg=T.MUTED,
                               font=T.font(8.5), justify="left", anchor="w",
                               wraplength=700)
        self.estado.pack(fill="x", pady=(8, 8))
        botoes = tk.Frame(rodape, bg=T.BG)
        botoes.pack(fill="x")
        RBtn(botoes, text="Fechar", command=self.destroy, height=32, radius=9,
             fill=T.mix(T.BG, "#ffffff", 0.05), hover=T.RAISE, fg=T.MUTED,
             font=T.font(8.5, "bold"), padx=16, bg=T.BG).pack(side="left")
        self.btn_implantar = RBtn(botoes, text="Implantar no save",
                                  command=self._implantar, height=32, radius=9,
                                  fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT,
                                  font=T.font(8.8, "bold"), padx=18, bg=T.BG)
        self.btn_implantar.pack(side="right")
        self.btn_sync = RBtn(botoes, text="Sincronizar com o jogo",
                             command=self._sincronizar_manual, height=32, radius=9,
                             fill=T.mix(T.BG, T.AMBER, 0.18),
                             hover=T.mix(T.BG, T.AMBER, 0.28), fg=T.AMBER2,
                             font=T.font(8.5, "bold"), padx=14, bg=T.BG)
        self.btn_sync.pack(side="right", padx=(0, 8))
        self.btn_sync.set_enabled(False)
        self._atualizar_resumo()
    # ------------------------------------------------------------- estado
    def _resumo_escrita(self, escrita):
        """Texto curto sobre uma escrita, usado nas mensagens da sincronia."""
        plano = escrita.resultado.plano
        return "Rota com %d paragens, %d km, no save %s." % (
            len(plano.paragens), plano.distancia, escrita.slot or "?")

    def _dizer(self, texto, tom="info"):
        cor = {"ok": T.GREEN, "err": T.RED, "info": T.MUTED}[tom]
        if not hasattr(self, "estado"):
            return
        try:
            self.estado.configure(text=texto, fg=cor)
        except tk.TclError:
            pass

    def _async(self, tarefa, pronto, falha=None):
        """Corre ``tarefa`` fora da thread da interface e devolve o resultado."""
        self._seq += 1
        seq = self._seq

        def correr():
            try:
                resultado = tarefa()
            except Exception as exc:  # a falha e mostrada na interface
                resultado = exc
                registo.registar(exc, contexto="save")
            try:
                self.after(0, lambda: terminar(resultado))
            except tk.TclError:
                pass

        def terminar(resultado):
            if seq != self._seq or not self.winfo_exists():
                return
            if isinstance(resultado, Exception):
                if falha:
                    falha(resultado)
                else:
                    self._dizer(str(resultado), "err")
            else:
                pronto(resultado)

        threading.Thread(target=correr, daemon=True).start()

    def _linha(self, master, titulo, meta, comando, ativo=False, tom=None):
        """Linha clicavel das listas (perfis, saves, paragens)."""
        fundo = T.RAISE if ativo else T.PANEL
        linha = tk.Frame(master, bg=fundo)
        linha.pack(fill="x", pady=1)
        nome = tk.Label(linha, text=titulo, bg=fundo,
                        fg=T.AMBER2 if ativo else T.TXT, font=T.font(8.8),
                        anchor="w", justify="left")
        nome.pack(fill="x", padx=8, pady=(5, 0))
        nota = tk.Label(linha, text=meta, bg=fundo,
                        fg=tom or (T.AMBER if ativo else T.DIM),
                        font=T.font(7.4), anchor="w", justify="left")
        nota.pack(fill="x", padx=8, pady=(0, 5))
        for alvo in (linha, nome, nota):
            alvo.bind("<Button-1>", lambda e, c=comando: c())
            alvo.configure(cursor="hand2")
        return linha

    def _linha_compacta(self, master, titulo, meta, comando, ativo=False):
        """Linha de uma so altura para a lista de paragens."""
        fundo = T.RAISE if ativo else T.PANEL
        linha = tk.Frame(master, bg=fundo)
        linha.pack(fill="x", pady=(0, 1))
        nome = tk.Label(linha, text=titulo, bg=fundo,
                        fg=T.AMBER2 if ativo else T.TXT, font=T.font(8.8),
                        anchor="w")
        nome.pack(side="left", padx=(9, 4), pady=5)
        nota = tk.Label(linha, text=meta, bg=fundo,
                        fg=T.AMBER if ativo else T.DIM, font=T.font(7.5),
                        anchor="e")
        nota.pack(side="right", padx=(4, 9), pady=5)
        alvos = (linha, nome, nota)

        def pintar(cor):
            for alvo in alvos:
                alvo.configure(bg=cor)

        for alvo in alvos:
            alvo.bind("<Button-1>", lambda e, c=comando: c())
            alvo.bind("<Enter>", lambda e: pintar(T.mix(fundo, "#ffffff", 0.05)))
            alvo.bind("<Leave>", lambda e: pintar(fundo))
            alvo.configure(cursor="hand2")
        return linha

    def _carregar_perfis(self):
        def pronto(perfis):
            self.perfis = perfis
            self._desenhar_perfis()
            if not perfis:
                if self._pasta:
                    self._dizer("Nenhum save (game.sii) encontrado em %s. Escolhe outra pasta."
                                % self._pasta, "err")
                    self.lado_estado.configure(text="Essa pasta nao tem saves do jogo.")
                else:
                    self._dizer("Nenhum perfil com save encontrado. Abre o ETS2 e grava uma vez, "
                                "ou escolhe a pasta onde estão os saves.", "err")
                    self.lado_estado.configure(
                        text="Sem perfis: confirma que o ETS2 ja criou um save neste PC.")
                return
            self.lado_estado.configure(
                text="%s. Clica no save que queres usar."
                % _contagem(len(perfis), "perfil", "perfis"))
            self._escolher_perfil(perfis[0])
            self._pedir_resumos()

        pasta = self._pasta or None
        self._sync_seq += 1          # uma espera de sincronia antiga morre aqui
        self._async(lambda: saveinject.listar(pasta), pronto,
                    lambda exc: self._dizer("Falha a ler os perfis: %s" % exc, "err"))

    def _pedir_resumos(self):
        """Le a duracao de cada save em segundo plano e preenche a lista.

        Desencriptar 1,7 MB por save leva segundos; a lista aparece logo com a
        data e o tamanho, e a duracao entra quando fica pronta.
        """
        self._resumos_seq += 1
        seq = self._resumos_seq
        caminhos = [slot.caminho for perfil in self.perfis for slot in perfil.slots]
        if not caminhos:
            return
        total = len(caminhos)

        def progresso(feitos, quantos):
            def mostrar():
                if seq == self._resumos_seq and self.winfo_exists() and self.slot is None:
                    self.lado_estado.configure(
                        text="A ler a duracao dos saves… %d/%d" % (feitos, quantos))
            try:
                self.after(0, mostrar)
            except tk.TclError:
                pass

        def correr():
            parar = lambda: seq != self._resumos_seq
            try:
                dados = saveinject.resumos(caminhos, progresso, cancelar=parar)
            except Exception as exc:
                dados = exc
            try:
                self.after(0, lambda: terminar(dados))
            except tk.TclError:
                pass

        def terminar(dados):
            if seq != self._resumos_seq or not self.winfo_exists():
                return
            if isinstance(dados, Exception):
                if self.slot is None:
                    self.lado_estado.configure(
                        text="Não foi possível ler a duração dos saves: %s" % dados)
                return
            self._aplicar_resumos(dados)
            if self.slot is None:
                self.lado_estado.configure(
                    text="%s · %s. Clica no save que queres usar."
                    % (_contagem(len(self.perfis), "perfil", "perfis"),
                       _contagem(total, "save", "saves")))

        threading.Thread(target=correr, daemon=True).start()

    def _aplicar_resumos(self, dados):
        for perfil in self.perfis:
            for slot in perfil.slots:
                info = dados.get(os.path.abspath(slot.caminho))
                if not info:
                    continue
                slot.lido = True
                slot.tempo_jogo = int(info.get("tempo") or 0)
                slot.binario = bool(info.get("binario"))
        self._desenhar_slots()

    def _desenhar_perfis(self):
        for filho in self.lista_perfis.inner.winfo_children():
            filho.destroy()
        if not self.perfis:
            tk.Label(self.lista_perfis.inner, text="Sem perfis",
                     bg=T.PANEL, fg=T.DIM, font=T.font(8)).pack(pady=10)
            return
        for perfil in self.perfis:
            self._linha(
                self.lista_perfis.inner,
                perfil.nome or perfil.id,
                "%s · %s" % (perfil.empresa or "perfil",
                              _contagem(len(perfil.slots), "save", "saves")),
                lambda p=perfil: self._escolher_perfil(p),
                ativo=self.perfil is not None and perfil.id == self.perfil.id,
            )

    def _escolher_perfil(self, perfil):
        """Muda de perfil e pede ao utilizador que escolha o save.

        Antes o save mais recente ficava escolhido sozinho e a janela comecava
        a ler 1,7 MB sem ninguem ter pedido. Agora a escolha e dele.
        """
        self.perfil = perfil
        self.slot = None
        self.dados = None
        self.rota = []
        self._desenhar_perfis()
        self._desenhar_slots()
        self._desenhar_paragens()
        self._desenhar_chips()
        if perfil.slots:
            self._dizer("Escolhe o save de %s que queres usar." % (perfil.nome or perfil.id))
        else:
            self._dizer("Este perfil nao tem saves.", "err")

    def _desenhar_slots(self):
        for filho in self.lista_slots.inner.winfo_children():
            filho.destroy()
        if not self.perfil:
            return
        if not self.perfil.slots:
            tk.Label(self.lista_slots.inner, text="Este perfil nao tem saves",
                     bg=T.PANEL, fg=T.DIM, font=T.font(8)).pack(pady=10)
            return
        for slot in self.perfil.slots:
            ativo = self.slot is not None and slot.caminho == self.slot.caminho
            if slot.binario:
                meta = "binário · %s KB · não editável" % round(slot.tamanho / 1024)
            else:
                meta = "%s de jogo · %s KB" % (slot.duracao, round(slot.tamanho / 1024))
            if ativo:
                meta = "em uso · " + meta
                titulo = "✓ " + slot.rotulo
            else:
                titulo = slot.rotulo
            self._linha(
                self.lista_slots.inner,
                titulo,
                meta,
                lambda s=slot: self._escolher_slot(s),
                ativo=ativo,
            )

    def _escolher_slot(self, slot):
        self.slot = slot
        self.dados = None
        self.rota = []
        self.plan = None
        self._desenhar_slots()
        self._desenhar_chips()
        if getattr(slot, "binario", False):
            # formato binario conhecido: nem vale a pena tentar abrir (leva segundos)
            from busroute import ets2
            self._save_falhou(ets2.SaveBinario())
            return
        self._dizer("A ler o save %s…" % slot.rotulo)
        self._async(lambda: self._abrir_save(slot.caminho),
                    lambda pacote: self._save_lido(pacote, True),
                    self._save_falhou)

    def _save_falhou(self, exc):
        """Save que nao se deixa ler (tipicamente binario): explica e marca o slot."""
        from busroute import ets2
        if isinstance(exc, ets2.SaveBinario):
            if self.slot is not None:
                self.slot.binario = True
            self._desenhar_slots()
            try:
                self.lado_estado.configure(text="Save em formato binário: não editável")
                self.resumo.configure(
                    text="Save em formato binário: as paragens não são legíveis. "
                         "Passa o ETS2 a gravar em texto (Saves em texto) e volta a tentar.",
                    fg=T.RED)
            except Exception:
                pass
            self._dizer(str(exc), "err")
            return
        self._dizer("Não foi possível ler o save: %s" % exc, "err")

    @staticmethod
    def _abrir_save(caminho):
        from busroute import ets2
        dados = sii.SaveSii(ets2._read_sii(caminho))
        existentes, faltam = dados.paragens_possiveis()
        return dados, existentes, faltam

    def _save_lido(self, pacote, silencioso=False):
        dados, existentes, faltam = pacote
        self.dados = dados
        self.existentes = existentes
        self.faltam = faltam
        self.ofertas = coaches.ofertas_por_paragem(dados)
        self._autocompletar()
        self._desenhar_paragens()
        self._desenhar_chips()
        if self.slot is not None:
            self.lado_estado.configure(text="Save em uso: %s" % self.slot.rotulo)
        if silencioso:
            return
        if any(not s.lido for s in self.perfil.slots):
            self._pedir_resumos()      # as duracoes que ficaram a meio
        self._dizer(
            "Save lido: %d paragens no save, %d cidades com terminal por descobrir."
            % (len(existentes), len(faltam)),
            "ok",
        )
    # ----------------------------------------------------------- paragens
    @staticmethod
    def _bonito(nome):
        texto = sii.nome_curto(str(nome or "")).replace("_", " ").strip()
        return " ".join(parte[:1].upper() + parte[1:] for parte in texto.split())

    def _autocompletar(self):
        """Aproveita a rota ja gerada no planeador quando as cidades coincidem."""
        if not self.sugestao or self.rota:
            return
        disponiveis = {sii.nome_curto(nome) for nome in self.existentes}
        disponiveis |= set(self.faltam)
        escolhidas = []
        for nome in self.sugestao:
            curto = coaches.limpar(nome)
            if curto in disponiveis and curto not in escolhidas:
                escolhidas.append(curto)
        if len(escolhidas) >= 2:
            self.rota = escolhidas
            self._dizer("Rota do planeador aplicada a este save: %d paragens."
                        % len(escolhidas), "ok")

    def _procura_entrar(self, _=None):
        if not getattr(self, "_dica", False):
            return
        self._dica = False
        self.pesquisa.delete(0, "end")
        self.pesquisa.configure(fg=T.TXT)

    def _procura_sair(self, _=None):
        if self.pesquisa.get().strip() or getattr(self, "_dica", False):
            return
        self._dica = True
        self.pesquisa.insert(0, "Procurar cidade")
        self.pesquisa.configure(fg=T.DIM)

    def _filtrar(self):
        texto = self.pesquisa.get() if self.pesquisa else ""
        if getattr(self, "_dica", False):
            texto = ""
        self._filtro = texto.strip().lower()
        self._desenhar_paragens()

    def _desenhar_paragens(self):
        for filho in self.lista_paragens.inner.winfo_children():
            filho.destroy()
        if self.dados is None:
            tk.Label(self.lista_paragens.inner, text="Escolhe um save para ver as paragens.",
                     bg=T.PANEL, fg=T.DIM, font=T.font(8)).pack(pady=12)
            return
        filtro = self._filtro
        itens = []
        for nome in sorted(self.existentes):
            curto = sii.nome_curto(nome)
            if filtro and filtro not in curto.lower():
                continue
            quantas = len(self.ofertas.get(nome, ()))
            meta = ("no save · " + _contagem(quantas, "linha", "linhas")
                    if quantas else "no save · sem linhas")
            itens.append((curto, meta, False))
        for cidade in sorted(self.faltam):
            if filtro and filtro not in cidade.lower():
                continue
            itens.append((cidade, "criar paragem nova neste save", True))
        if not itens:
            tk.Label(self.lista_paragens.inner, text="Nada encontrado.",
                     bg=T.PANEL, fg=T.DIM, font=T.font(8)).pack(pady=12)
            return
        for curto, meta, nova in itens:
            escolhida = curto in self.rota
            titulo = ("%d. " % (self.rota.index(curto) + 1) if escolhida else "") + self._bonito(curto)
            if escolhida:
                meta = "na rota · tira"
            elif nova:
                meta = "criar neste save"
            self._linha_compacta(
                self.lista_paragens.inner,
                titulo,
                meta,
                lambda n=curto: self._alternar(n),
                ativo=escolhida,
            )

    def _alternar(self, nome):
        nome = sii.nome_curto(str(nome or ""))      # nunca "bus_stop.barueri" na rota
        if not nome:
            return
        if nome in self.rota:
            self.rota.remove(nome)
        else:
            if len(self.rota) >= coaches.MAX_PARAGENS:
                self._dizer("Uma linha leva no maximo %d paragens." % coaches.MAX_PARAGENS, "err")
                return
            self.rota.append(nome)
        self._desenhar_paragens()
        self._desenhar_chips()

    def _desenhar_chips(self):
        tela = self.chips
        tela.delete("all")
        self._chip_hits = []
        largura = max(160, tela.winfo_width())
        fonte = T.font(8.8, "bold")
        if not self.rota:
            tela.configure(height=64)
            tela.create_text(2, 10, anchor="nw", fill=T.DIM, font=T.font(8),
                             text="1. clica numa paragem para a pôr na rota\n2. clica outra vez para a tirar\n3. implanta no save")
            self._atualizar_resumo()
            return
        x, y, altura = 2, 4, 26
        for indice, nome in enumerate(self.rota):
            texto = "%d  %s" % (indice + 1, self._bonito(nome))
            w = T.measure(fonte, texto) + 56
            if x + w > largura - 4 and x > 2:
                x = 2
                y += altura + 6
            etiqueta = "chip%d" % indice
            T.round_rect(tela, x, y, x + w, y + altura, 9,
                         fill=T.mix(T.PANEL, T.AMBER, 0.22),
                         outline=T.mix(T.PANEL, T.AMBER, 0.5), tags=(etiqueta,))
            tela.create_text(x + 11, y + altura / 2, text=texto, anchor="w",
                             fill=T.AMBER2, font=fonte, tags=(etiqueta,))
            tela.create_text(x + w - 11, y + altura / 2, text="×", anchor="e",
                             fill=T.MUTED, font=T.font(9, "bold"), tags=(etiqueta,))
            tela.tag_bind(etiqueta, "<Button-1>",
                          lambda e, n=nome: self._alternar(n))
            tela.tag_bind(etiqueta, "<Enter>",
                          lambda e: tela.configure(cursor="hand2"))
            tela.tag_bind(etiqueta, "<Leave>",
                          lambda e: tela.configure(cursor=""))
            self._chip_hits.append((etiqueta, nome))
            x += w + 6
        tela.configure(height=max(64, y + altura + 8))
        self._atualizar_resumo()

    def _atualizar_resumo(self):
        self.plan = None
        if not hasattr(self, "btn_implantar"):
            return                  # ainda a construir o dialogo
        if self.slot is None:
            self.resumo.configure(
                text="1. escolhe o perfil   2. escolhe o save   3. monta a rota",
                fg=T.DIM)
            self.btn_implantar.set_enabled(False)
            return
        if self.dados is None:
            self.resumo.configure(text="A ler o save %s…" % self.slot.rotulo, fg=T.DIM)
            self.btn_implantar.set_enabled(False)
            return
        if len(self.rota) < 2:
            self.resumo.configure(text="Escolhe pelo menos duas paragens (origem e destino).",
                                  fg=T.DIM)
            self.btn_implantar.set_enabled(False)
            return
        faltam = [n for n in self.rota if n not in {sii.nome_curto(x) for x in self.existentes}]
        try:
            plano = coaches.planejar_rota(self.dados, self.rota)
        except Exception as exc:
            self.resumo.configure(text=str(exc), fg=T.RED)
            self.btn_implantar.set_enabled(False)
            return
        self.plan = plano
        partes = ["%d km" % plano.distancia,
                  "%d h %02d de viagem" % (plano.minutos // 60, plano.minutos % 60),
                  "partida às %s" % hora_do_dia(coaches.hora_de_partida(self.dados.tempo_jogo())),
                  {"regular": "linha regular"}.get("regular")]
        if plano.estimativas:
            partes.append("%d troco(s) estimado(s)" % plano.estimativas)
        if faltam:
            partes.append(_contagem(len(faltam), "paragem nova", "paragens novas"))
        self.resumo.configure(text=" · ".join(partes), fg=T.MUTED)
        self.btn_implantar.set_enabled(True)
    # -------------------------------------------------------- implantacao
    def _horas_valor(self):
        try:
            valor = int(float(self.horas.get().strip().replace(",", ".")))
        except Exception:
            raise ValueError("Indica a validade em horas (1 a 720).")
        if valor < 1 or valor > 720:
            raise ValueError("A validade tem de ficar entre 1 e 720 horas.")
        return valor



    # ------------------------------------------------------- sincronizar
    # O ETS2 pode estar aberto: a rota e escrita no save em disco e, quando o
    # jogo gravar por cima, o ficheiro novo recebe a mesma rota. Assim o
    # utilizador so precisa de gravar no jogo, sem o fechar.
    def _sync_automatica(self, escrita):
        pasta = self._pasta_pesquisa()
        if not pasta:
            return
        self._sync_seq += 1
        seq = self._sync_seq
        momento = escrita.momento
        rotulo = escrita.slot
        self._dizer("%s. A esperar que o jogo grave, para a rota ir tambem "
                    "para o save do jogo..." % self._resumo_escrita(escrita), "ok")

        def correr():
            parar = lambda: seq != self._sync_seq
            try:
                achado = saveinject.sincronizar(pasta, depois_de=momento, parar=parar,
                                                 antes=escrita.antes,
                                                 progresso=lambda faltam: self._ui(
                                                     lambda: self._espera_sync(faltam)))
            except Exception as exc:
                achado = exc
            self._ui(lambda: terminar(achado))

        def terminar(achado):
            if seq != self._sync_seq or not self.winfo_exists():
                return
            if isinstance(achado, Exception):
                self._dizer("Rota implantada em %s com o jogo aberto, mas nao "
                            "foi possivel esperar pelo save do jogo: %s" % (rotulo, achado),
                            "err")
                return
            if not achado:
                self._dizer("%s. Nenhum save novo do jogo apareceu; grava no "
                            "jogo e carrega em Sincronizar com o jogo."
                            % self._resumo_escrita(escrita), "ok")
                return
            self._escrever_no_save_novo(achado, escrita)

        threading.Thread(target=correr, daemon=True).start()

    def _espera_sync(self, faltam):
        try:
            self.estado.configure(text="A esperar que o jogo grave... (%ds)"
                                   % max(0, int(faltam)))
        except tk.TclError:
            pass

    def _escrever_no_save_novo(self, caminho, escrita):
        """O jogo gravou: a mesma rota vai para o save que ele escreveu."""
        self._dizer("%s. O jogo gravou: a escrever a rota no save novo..."
                    % self._resumo_escrita(escrita), "ok")

        def tarefa():
            return saveinject.implantar(caminho, escrita.plano.paragens,
                                        horas=escrita.validade_h,
                                        paragens_novas=list(escrita.resultado.paragens_criadas),
                                        com_jogo=True)

        self._async(tarefa, lambda nova: self._sync_pronta(nova, escrita),
                    lambda exc: self._dizer("Rota implantada, mas o save novo do "
                                             "jogo nao recebeu a rota: %s" % exc, "err"))

    def _sync_pronta(self, escrita, original):
        self._dizer("%s. Sincronizado: o save novo do jogo tambem ficou com a "
                    "rota. Podes continuar no jogo." % self._resumo_escrita(escrita), "ok")
        self._sincronizado = escrita.caminho
        if self.slot is not None:
            self._recarregar()

    def _sincronizar_manual(self):
        """Botao Sincronizar com o jogo: leva a ultima rota ao save atual."""
        if self._ocupado:
            return
        escrita = self._sincronizado
        if escrita is None:
            self._dizer("Ainda nao implantei nenhuma rota desde que abri a "
                        "janela. Gera e implanta primeiro.", "err")
            return
        pasta = self._pasta_pesquisa()
        if not pasta:
            self._dizer("Não sei onde ficam os saves do jogo: escolhe a pasta primeiro.", "err")
            return
        self._ocupado = True
        self.btn_sync.set_enabled(False)
        self._dizer("A procurar o save do jogo...")

        def achou(caminho):
            self._ocupado = False
            self.btn_sync.set_enabled(True)
            if caminho:
                self._escrever_no_save_novo(caminho, escrita)
            else:
                self._dizer("Nenhum save novo do jogo desde a implantacao (%s). "
                            "Grava no jogo e tenta outra vez, ou volta a implantar."
                            % escrita.slot, "err")

        def falhou(exc):
            self._ocupado = False
            self.btn_sync.set_enabled(True)
            self._dizer("Não foi possível sincronizar: %s" % exc, "err")

        self._async(lambda: saveinject.sincronizar(pasta, instantaneo=True,
                                                  antes=escrita.antes),
                    achou, falhou)

    def _avisar_jogo_aberto(self):
        """Com o ETS2 aberto, a alteracao so vale depois de gravar no jogo."""
        if saveinject.jogo_aberto():
            self._dizer("O ETS2 esta aberto: grava no jogo (Esc, Guardar) para "
                        "que a alteracao fique no save do jogo.", "ok")

    def _pasta_pesquisa(self):
        """Pasta onde procurar o save novo: a escolhida ou a do perfil em uso."""
        if self._pasta and os.path.isdir(self._pasta):
            return self._pasta
        if self.perfil is not None and os.path.isdir(self.perfil.pasta):
            return self.perfil.pasta
        return ""

    def _ui(self, funcao):
        try:
            self.after(0, funcao)
        except tk.TclError:
            pass

    def _saves_texto(self):
        """Muda o ETS2 para gravar em texto: os binarios nao sao editaveis."""
        if saveinject.jogo_aberto():
            self._dizer("Fecha o ETS2 primeiro: o jogo reescreve o config.cfg "
                        "quando sai.", "err")
            return
        from busroute import ets2
        ok, mensagem = ets2.ativar_saves_texto()
        self._dizer(mensagem, "ok" if ok else "err")

    def _implantar(self):
        if self._ocupado:
            return
        if self.dados is None or self.slot is None:
            self._dizer("Escolhe primeiro o save do jogo.", "err")
            return
        if len(self.rota) < 2:
            self._dizer("A rota precisa de origem e destino.", "err")
            return
        try:
            horas = self._horas_valor()
        except ValueError as exc:
            self._dizer(str(exc), "err")
            return
        nomes = {sii.nome_curto(x) for x in self.existentes}
        novas = [n for n in self.rota if n not in nomes]
        if novas and not self.switch_criar.value:
            self._dizer("A rota usa paragens que ainda não existem: %s. Liga a opção de criar paragens."
                        % ", ".join(self._bonito(n) for n in novas), "err")
            return
        self._ocupado = True
        self.btn_implantar.set_enabled(False)
        self.btn_desfazer.set_enabled(False)
        self._dizer("A escrever a rota no save…")
        caminho = self.slot.caminho
        rota = list(self.rota)
        # com o jogo aberto o save em disco pode estar a ser substituido:
        # escreve-se agora e sincroniza-se quando o jogo gravar
        com_jogo = saveinject.jogo_aberto()
        pasta = self._pasta_pesquisa() if com_jogo else None

        def tarefa():
            return saveinject.implantar(caminho, rota, horas=horas,
                                        paragens_novas=novas, com_jogo=com_jogo,
                                        pasta_sync=pasta)

        self._async(tarefa, self._implantado, self._falhou)

    def _implantado(self, escrita):
        self._ocupado = False
        self.btn_desfazer.set_enabled(True)
        resultado = escrita.resultado
        plano = resultado.plano
        validade = resultado.expira - self.dados.tempo_jogo()
        partes = [
            "Rota implantada no save %s." % self.slot.rotulo,
            "%d paragens · %d km · partida às %s · válida %d h." % (
                len(plano.paragens), plano.distancia,
                hora_do_dia(resultado.partida), validade // 60),
            "Cópia de segurança guardada antes da escrita.",
        ]
        if resultado.paragens_criadas:
            partes.insert(2, "%s criada(s): %s." % (
                _contagem(len(resultado.paragens_criadas), "paragem", "paragens"),
                ", ".join(self._bonito(sii.nome_curto(n)) for n in resultado.paragens_criadas)))
        if plano.avisos:
            partes.append(plano.avisos[0])
        self._dizer("\n".join(partes), "ok")
        self.btn_implantar.set_text("Implantar outra vez")
        self.btn_implantar.set_enabled(True)
        self.btn_sync.set_enabled(True)
        self._sincronizado = escrita
        if saveinject.jogo_aberto():
            self._sync_automatica(escrita)
        if self.on_done:
            try:
                self.on_done(escrita)
            except Exception:
                pass
        self._recarregar()

    def _falhou(self, exc):
        self._ocupado = False
        self.btn_implantar.set_enabled(True)
        self.btn_desfazer.set_enabled(True)
        self._dizer("Não foi possível implantar: %s" % exc, "err")

    def _recarregar(self):
        if self.slot is None:
            return
        slot = self.slot
        self._async(lambda: self._abrir_save(slot.caminho),
                    lambda pacote: self._save_lido(pacote, True),
                    lambda exc: self._dizer(
                        "Save escrito, mas não foi possível relê-lo: %s" % exc, "err"))

    def _restaurar_copia(self):
        """Repoe o save a partir de uma copia de seguranca."""
        if self._ocupado or self.slot is None:
            return
        lista = saveinject.copias(self.slot.caminho)
        if not lista:
            self._dizer("Este save ainda nao tem copias de seguranca.", "err")
            return
        prefixo = saveinject._prefixo(self.slot.caminho)
        opcoes = []
        for caminho in lista:
            nome = os.path.basename(caminho)
            quando = nome[len(prefixo):-4].replace("_", " ")
            opcoes.append({"key": caminho, "name": quando,
                           "sub": "%d KB" % (os.path.getsize(caminho) // 1024)})
        ChoiceDialog(self, "Restaurar copia do save", opcoes,
                     subtitle="Repoe o ficheiro tal como estava antes de uma escrita.",
                     on_pick=self._repuser)

    def _repuser(self, copia):
        if self._ocupado or self.slot is None:
            return
        self._ocupado = True
        self.btn_copias.set_enabled(False)
        self._dizer("A restaurar a copia de seguranca…")
        caminho = self.slot.caminho

        def pronto(tamanho):
            self._ocupado = False
            self.btn_copias.set_enabled(True)
            self._dizer("Save reposto a partir da copia (%d KB)." % (tamanho // 1024), "ok")
            self._recarregar()
            self._avisar_jogo_aberto()

        def falha(exc):
            self._ocupado = False
            self.btn_copias.set_enabled(True)
            self._dizer("Não foi possível restaurar: %s" % exc, "err")

        self._async(lambda: saveinject.restaurar(caminho, copia, com_jogo=True), pronto, falha)

    def _desfazer(self):
        if self._ocupado or self.slot is None:
            return
        self._ocupado = True
        self.btn_desfazer.set_enabled(False)
        self.btn_implantar.set_enabled(False)
        self._dizer("A retirar a rota do save…")
        caminho = self.slot.caminho

        def pronto(removidas):
            self._ocupado = False
            self.btn_desfazer.set_enabled(True)
            if removidas:
                self._dizer("Rota retirada do save (%s). O save ficou como estava antes."
                            % _contagem(len(removidas), "linha", "linhas"), "ok")
                self._avisar_jogo_aberto()
            else:
                self._dizer("Não há nenhuma rota desta aplicação neste save.", "err")
            self._recarregar()

        def falha(exc):
            self._ocupado = False
            self.btn_desfazer.set_enabled(True)
            self.btn_implantar.set_enabled(True)
            self._dizer("Não foi possível desfazer: %s" % exc, "err")

        self._async(lambda: saveinject.remover(caminho, com_jogo=True), pronto, falha)
