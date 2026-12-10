"""Janela principal do BusRoute Studio."""
from __future__ import annotations

import json
import math
import os
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser

from busroute import achievements as ACH
from busroute import goals, gamemap, haulmp, registo, telemetry
from busroute.data import CITIES, COACHES, DLC_ORDER, cities_for_dlcs, fmt_clock
from busroute.router import plan_route, random_trip

from . import gfx
from . import theme as T
from . import winutil
from .achievementsview import AchievementsView
from .hudwindow import HudWindow
from .mapview import MapView
from .savedialog import SaveInjectionDialog
from .truckview import TruckView
from busroute.career import Career
from .widgets import Bar, ChoiceDialog, ComboButton, Pill, RBtn, Segmented, Slider, Switch, Toast
from .widgets import ScrollFrame

APP_DIR = (getattr(sys, "_MEIPASS", None)                       # executavel PyInstaller
           or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SETTINGS_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "BusRouteStudio")
SETTINGS_PATH = os.path.join(SETTINGS_DIR, "settings.json")
EXPORT_DIR = os.path.join(os.environ.get("USERPROFILE") or os.path.expanduser("~"), "Documents", "BusRoute Studio")
_FADE_FEITO = False          # o fade de entrada so acontece no primeiro arranque

DEFAULTS = {
    "dlcs": [d for d, _ in DLC_ORDER],
    "coach": COACHES[0]["id"],
    "style": "rapida",
    "pax": 100,
    "depart": "08:00",
    "night": False,
    "terminals": True,
    "theme": "midnight",
    "origin": "lisboa",
    "dest": "paris",
    "hmp_name": "",
    "hmp_server": "europe1",
    "truck_origin": "lisboa",
    "truck_dest": "madrid",
    "truck_model": "scania_r",
    "truck_trailer": "curtainsider",
    "truck_cargo": "Paletes de mercearia",
    "truck_mass": 22.0,
    "truck_style": "rapida",
    "truck_depart": "08:00",
    "truck_urgent": False,
    "truck_chain": "single",
    "truck_own": True,
    "truck_job_type": "freight",
    "truck_stops": [],
    "truck_edition": "standard",
    "truck_acc": [],
}

class _Ghost:
    """Widget fantasma: aceita qualquer chamada e devolve o proprio objecto.

    Serve para tirar pecas visuais sem tocar nas rotinas que as actualizavam:
    `self.hmp_title.configure(...)` continua a correr e simplesmente nao desenha
    nada, por isso nenhuma vista fica pendurada num atributo inexistente.
    """

    def __getattr__(self, name):
        return self

    def __call__(self, *args, **kwargs):
        return self

    def get(self):
        return ""


VIEW_META = {
    "plan": ("Planejar rota", "Gere serviços rodoviários e acompanhe tudo em tempo real dentro do jogo."),
    "cargas": ("Cargas & camiões", "Cria a carga e a rota de camião: tipo de trabalho, paragens, lucro, conquistas e exportação."),
    "haulmp": ("Mapa HaulMP", "Jogadores do HaulMP no site, com o resumo do servidor aqui dentro."),
    "live": ("Copiloto ao vivo", "Telemetria do ônibus, próxima paragem e horários atualizados ao segundo."),
    "conquistas": ("Conquistas", "O que já tens, o que falta e a rota que te leva lá, lida do teu save e da Steam."),
    "fleet": ("Frota & ajustes", "Os três ônibus do DLC Coaches e a configuração do Studio."),
}


def fmt(n, d=0):
    s = f"{n:,.{d}f}"                 # 1234.5 -> "1,234.5"
    int_part, _, dec_part = s.partition(".")
    int_part = int_part.replace(",", ".")
    return f"{int_part},{dec_part}" if dec_part else int_part


def eur(n):
    return "€" + fmt(round(n))


# ---------------------------------------------------------------- nav item
class NavItem(tk.Canvas):
    def __init__(self, master, key, title, icon, command):
        super().__init__(master, bg=T.SIDEBAR, highlightthickness=0, bd=0, height=44)
        self.key = key
        self.title = title
        self.icon = icon
        self.command = command
        self.active = False
        self.hover = False
        self._ht = 0.0           # brilho do hover animado
        self._hanim = None
        self._cache = None
        self.configure(cursor="hand2")
        self.bind("<Button-1>", lambda e: command(key))
        self.bind("<Enter>", lambda e: self._h(True))
        self.bind("<Leave>", lambda e: self._h(False))
        self.bind("<Configure>", lambda e: self._draw())

    def _h(self, v):
        self.hover = v
        alvo = 1.0 if v else 0.0
        if self._hanim is not None:
            try:
                self.after_cancel(self._hanim)
            except tk.TclError:
                pass
            self._hanim = None

        def passo():
            self._hanim = None
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            diff = alvo - self._ht
            if abs(diff) < 0.03:
                self._ht = alvo
            else:
                self._ht += diff * 0.4
                self._hanim = self.after(16, passo)
            self._draw()

        passo()

    def _redesenhar(self):
        if self._cache is None and self.winfo_exists():
            self._draw()

    def set_active(self, v):
        self.active = v
        self._cache = None         # o traco muda de cor: nada de imagens antigas
        self._draw()

    def _gfx_ok(self):
        return gfx.DISPOE

    def _icone_tk(self, color, x, y):
        """Traco do icone em Tk puro: usado quando o motor grafico falta."""
        if self.icon == "bus":
            self.create_rectangle(x - 8, y - 7, x + 8, y + 4, outline=color, width=1.6)
            self.create_line(x - 7, y - 1, x + 7, y - 1, fill=color, width=1.3)
            self.create_oval(x - 6, y + 5, x - 2, y + 9, outline=color, width=1.4)
            self.create_oval(x + 2, y + 5, x + 6, y + 9, outline=color, width=1.4)
        elif self.icon == "truck":
            self.create_rectangle(x - 9, y - 7, x + 1, y + 3, outline=color, width=1.5)
            self.create_rectangle(x + 3, y - 4, x + 9, y + 3, outline=color, width=1.5)
            self.create_line(x + 3, y - 4, x + 3, y + 3, fill=color, width=1.3)
            self.create_oval(x - 7, y + 3, x - 3, y + 8, outline=color, width=1.4)
            self.create_oval(x + 4, y + 3, x + 8, y + 8, outline=color, width=1.4)
        elif self.icon == "globe":
            self.create_oval(x - 7, y - 7, x + 7, y + 7, outline=color, width=1.6)
            self.create_oval(x - 3, y - 7, x + 3, y + 7, outline=color, width=1.2)
            self.create_line(x - 7, y, x + 7, y, fill=color, width=1.2)
        elif self.icon == "radio":
            self.create_oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, outline=color, width=1.6)
            self.create_arc(x - 8, y - 8, x + 8, y + 8, start=200, extent=140, style="arc", outline=color, width=1.5)
            self.create_arc(x - 4, y - 4, x + 4, y + 4, start=200, extent=140, style="arc", outline=color, width=1.4)
        elif self.icon == "trophy":
            self.create_line(x - 6, y - 8, x + 6, y - 8, fill=color, width=1.6)
            self.create_line(x - 5, y - 8, x - 3, y - 1, fill=color, width=1.4)
            self.create_line(x + 5, y - 8, x + 3, y - 1, fill=color, width=1.4)
            self.create_arc(x - 9, y - 8, x - 3, y - 1, start=90, extent=-180, style="arc", outline=color, width=1.3)
            self.create_arc(x + 3, y - 8, x + 9, y - 1, start=270, extent=180, style="arc", outline=color, width=1.3)
            self.create_line(x - 3, y - 1, x + 3, y - 1, fill=color, width=1.4)
            self.create_line(x, y - 1, x, y + 4, fill=color, width=1.4)
            self.create_line(x - 5, y + 6, x + 5, y + 6, fill=color, width=1.6)
        else:
            for i, wid in enumerate((16, 11, 14)):
                self.create_line(x - 8, y - 5 + i * 5, x - 8 + wid, y - 5 + i * 5, fill=color, width=1.7, capstyle="round")

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 20:
            return
        if self.active:
            T.round_rect(self, 0, 2, w, h - 2, 11, fill=T.mix(T.SIDEBAR, T.AMBER, 0.13), outline=T.mix(T.SIDEBAR, T.AMBER, 0.22))
            self.create_rectangle(0, h / 2 - 10, 3, h / 2 + 10, fill=T.AMBER, outline="")
        elif self._ht > 0.01:
            T.round_rect(self, 0, 2, w, h - 2, 11,
                         fill=T.mix(T.SIDEBAR, "#ffffff", 0.045 * self._ht), outline="")
        color = T.AMBER2 if self.active else (T.TXT if self.hover else T.MUTED)
        x, y = 16, h / 2
        if self._gfx_ok() and not getattr(self, "_sem_imagem", False):
            # traco do icone e texto desenhados pelo motor grafico (suavizado).
            # O motor so fica pronto ~1 s depois de arrancar; se ele responder
            # agora e ainda nao ha fotografias, redesenha-se uma vez.
            if self._cache is None:
                self.after_idle(self._redesenhar)
            ciclo = (color, self.active, self.hover)
            if self._cache is None or self._cache[0] != ciclo:
                self._cache = (ciclo, gfx.foto_icone(self.icon, color, 19),
                               gfx.foto_texto(self.title, T.FAMILY, 13, 1 if self.active else 0, color))
            _, icone, foto = self._cache
            try:
                if icone is not None:
                    self.create_image(x, y, image=icone, anchor="center")
                if foto is not None:
                    self.create_image(38, y, image=foto, anchor="w")
                else:
                    self.create_text(38, y, text=self.title, anchor="w", fill=color,
                                     font=T.font(10, "bold" if self.active else "normal"))
            except tk.TclError:
                # imagem de uma raiz Tk que ja morreu (testes, troca de tema):
                # esquece o cache, nao volta a pedir imagens e cai no traco do
                # proprio Tk (pedir outra vez em idle era um ciclo sem fim)
                self._cache = None
                self._sem_imagem = True
                self._icone_tk(color, x, y)
                self.create_text(38, y, text=self.title, anchor="w", fill=color,
                                 font=T.font(10, "bold" if self.active else "normal"))
        else:
            self._icone_tk(color, x, y)
            self.create_text(38, y, text=self.title, anchor="w", fill=color,
                             font=T.font(10, "bold" if self.active else "normal"))
        if self.key == "live" and getattr(self, "live_on", False):
            self.create_oval(w - 18, h / 2 - 3, w - 12, h / 2 + 3, fill=T.GREEN, outline="")


class ThemeButton(Pill):
    """Botão de tema com a miniatura das 3 cores do tema atual.

    A miniatura são três círculos num espaço de 40x14 à esquerda do texto,
    desenhados no próprio canvas do botão depois do desenho normal do Pill;
    o texto desloca-se para a direita para não ficar por baixo dela.
    """

    SWATCH_W = 64          # 40 de miniatura + 24 de folga ate ao texto

    def __init__(self, master, cores, *a, **kw):
        self._cores = tuple(cores)[:3]
        super().__init__(master, *a, **kw)
        # espaco extra para a miniatura + o desvio do texto
        self._base_w += self.SWATCH_W
        self.configure(width=self._base_w)

    def _draw(self):
        super()._draw()
        try:
            if not self.winfo_exists():
                return
            w = self.winfo_width() or self._base_w
            h = self.winfo_height() or 34
        except tk.TclError:
            return
        for item in self.find_all():
            if self.type(item) == "text":
                # alinhado com a miniatura (nao centrado no botao inteiro):
                # a 232 px o nome ficava a 73 px dos circulos
                self.itemconfigure(item, anchor="w")
                self.coords(item, self.SWATCH_W + 12, h / 2 + 0.5)
        y = h / 2
        for i, cor in enumerate(self._cores):
            cx = 20 + i * 14
            self.create_oval(cx - 6, y - 6, cx + 6, y + 6, fill=cor, outline=T.LINE2)


class _StopChip(tk.Canvas):
    """Paragem escolhida: cartão suave com hover e um ✕ com alvo de 24 px.

    O chip inteiro tira a paragem (é o comportamento antigo); o alvo do ✕ tem
    24 px de lado e acende-se quando o rato passa por cima, para se perceber
    que é uma ação e não decoração.
    """

    ALTURA = 28
    ALVO = 24

    def __init__(self, master, text, command):
        self._text = text
        self._cmd = command
        self._hover = False
        self._hot_x = False
        self._fonte = T.font(8, "bold")
        largura = int(T.measure(self._fonte, text)) + 10 + self.ALVO + 8
        super().__init__(master, width=largura, height=self.ALTURA, bg=master.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2", takefocus=1)
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._hover_em(True))
        self.bind("<Leave>", self._sair)
        self.bind("<Motion>", self._mover)
        self.bind("<Button-1>", lambda e: self._cmd())
        self.bind("<Return>", lambda e: self._cmd())
        self.bind("<space>", lambda e: self._cmd())
        self.bind("<FocusIn>", lambda e: self._draw())
        self.bind("<FocusOut>", lambda e: self._draw())
        self._draw()

    def _hover_em(self, valor):
        self._hover = valor
        if not valor:
            self._hot_x = False
        self._draw()

    def _sair(self, _e=None):
        self._hover_em(False)

    def _mover(self, e):
        w = self.winfo_width() or int(self.cget("width"))
        quente = e.x >= w - self.ALVO - 4
        if quente != self._hot_x:
            self._hot_x = quente
            self._draw()

    def _draw(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.delete("all")
        w = self.winfo_width() or int(self.cget("width"))
        h = self.ALTURA
        if w < 10:
            return
        t = 1.0 if self._hover else 0.0
        # fundo muito leve: o texto ciano tem de ficar acima de 4.5:1 no tema
        # claro; o hover ganha no contorno e no ✕, nao a escurecer o texto
        cheio = T.mix(T.PANEL, T.CYAN, 0.06 + 0.04 * t)
        T.round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, 8, fill=cheio,
                     outline=T.mix(T.PANEL, T.CYAN, 0.34 + 0.21 * t))
        bx = w - self.ALVO - 4
        if self._hot_x:
            T.round_rect(self, bx + 2, (h - self.ALVO) / 2 + 2, w - 6, (h + self.ALVO) / 2 - 2, 6,
                         fill=T.mix(T.PANEL, T.RED, 0.20), outline="")
        self.create_text(10, h / 2 + 0.5, text=self._text, anchor="w", fill=T.CYAN,
                         font=self._fonte)
        self.create_text(bx + self.ALVO / 2 - 1, h / 2 + 0.5, text="✕", anchor="center",
                         fill=T.RED if self._hot_x else T.CYAN, font=T.font(8, "bold"))
        if self.focus_get() is self:
            T.round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, 7, fill="",
                         outline=T.AMBER2, width=1)

# ------------------------------------------------------------------ app
class AppWindow:
    def __init__(self, root):
        self.root = root
        root._app = self
        self.settings = self._load_settings()
        T.set_theme(self.settings.get("theme") or "midnight")
        self.route = None
        self.tel = {"message": "procurando plugin"}
        self.live = {}
        self.demo = False
        self.demo_t0 = time.time()
        self.stops = list(self.settings.get("stops") or [])
        self.hud = None
        self.hud_click = False
        self.q = queue.Queue()
        self.gen_q = queue.Queue()
        self._gen_token = 0
        self._gen_pending = 0
        self._count_after = {}
        self._fullscreen = False
        self._running = True
        self._last_tick = 0.0
        self._hmp_stamp = 0.0
        self._hmp_players = []
        self._hmp_armed = None
        self._hmp_at = 0.0
        # resumo do mapa do site (sidebar e aba): 3 s chega, o mapa ao vivo
        # saiu da app e um pedido por segundo so pesava a rede e a thread
        self._feed = haulmp.Feed(interval=3.0, servers_every=15.0)
        # Estradas reais do ETS2 para os mapas de rota (tiles vectoriais do
        # HaulMP). Nos testes fica desligado: nada de rede a mais no unittest.
        self._estradas = None
        if not os.environ.get("BRS_SEM_REDE"):
            try:
                self._estradas = gamemap.TileCache(workers=4)
            except Exception:
                self._estradas = None

        self._setup_window()
        self._build_sidebar()
        self._build_main()
        self._start_feed()
        self._start_telemetry()
        self._tick_after = self.root.after(150, self._tick)
        self._init_after = self.root.after(600, self._initial_route)
        self._gfx_after = self.root.after(1600, self._gfx_on)
        # enquanto o motor nao responde, uma passagem rapida garante que o
        # titulo e os icones suavizados aparecem assim que estiver pronto
        self.module = self.root.after(120, self._gfx_on)
        # pre-construir as restantes vistas em fundo: a primeira visita a cada
        # aba deixa de custar uma reconstrucao inteira no momento do clique
        self._prebuild_after = self.root.after(2600, self._prebuild_passo,
                                               [k for k in self._view_builders if k != "plan"])

    def _prebuild_passo(self, fila):
        """Constroi as vistas que faltam, uma por lote espacado.

        A primeira visita a cada aba custava a reconstrucao completa no momento
        do clique; espacado em fundo, o utilizador encontra tudo pronto. Cada
        lote espera 500 ms pelo seguinte para nunca competir com interacoes.
        """
        if not self._running:
            return
        if not fila:
            return
        chave, resto = fila[0], fila[1:]
        if chave not in self.views:
            try:
                self._view(chave)
            except Exception:
                pass
        self._prebuild_after = self.root.after(500, self._prebuild_passo, resto)

    # -------------------------------------------------------------- setup
    def _setup_window(self):
        r = self.root
        r.title("BusRoute Studio · ETS2 Coaches")
        r.configure(bg=T.BG)
        w, h = 1360, 850
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 10)
        r.geometry(f"{w}x{h}+{x}+{y}")
        r.minsize(1180, 720)
        r.protocol("WM_DELETE_WINDOW", self._on_close)
        # barra de titulo escura so nos temas escuros: no claro ficava uma
        # faixa preta por cima da janela branca
        if T.DARK:
            self._dark_after = self.root.after(150, lambda: winutil.dark_title(self.root))
        r.bind("<Control-g>", lambda e: self._shortcut("generate"))
        r.bind("<Control-r>", lambda e: self._shortcut("random"))
        r.bind("<Control-h>", lambda e: self._shortcut("hud"))
        r.bind("<Control-d>", lambda e: self._shortcut("demo"))
        r.bind("<Control-e>", lambda e: self._shortcut("export"))
        r.bind("<Control-Shift-E>", lambda e: self._shortcut("save"))
        r.bind("<F11>", lambda e: self._toggle_fullscreen())
        # entrada da janela: fade suave so no primeiro arranque (a troca de
        # tema reconstrói a app na mesma raiz e nao deve piscar)
        global _FADE_FEITO
        if not _FADE_FEITO:
            _FADE_FEITO = True
            try:
                r.attributes("-alpha", 0.0)
                r.after(40, self._fade_entrada, 0)
            except Exception:
                pass

    def _fade_entrada(self, passo=0):
        """Abertura suave: alpha 0 -> 1 com smoothstep em ~230 ms.

        Movimentar a janela cabe ao SO; o que a app controla e a forma como
        entra e sai do ecra, e um fade curto tira a sensacao de "pop".
        """
        try:
            a = min(1.0, (passo + 1) / 14.0)
            self.root.attributes("-alpha", a * a * (3 - 2 * a))
            if passo < 13:
                self.root.after(16, self._fade_entrada, passo + 1)
        except tk.TclError:
            pass

    def _fade_saida(self, passo=0):
        """Fecho suave: a janela desvanece (~150 ms) antes de sair."""
        try:
            a = max(0.0, 1.0 - (passo + 1) / 9.0)
            self.root.attributes("-alpha", a)
        except tk.TclError:
            return
        if passo < 8:
            try:
                self.root.after(16, self._fade_saida, passo + 1)
            except tk.TclError:
                return
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # --------------------------------------------------------- tipografia
    def _gfx_on(self):
        """Primeiro desenho do texto quando o motor antialiased ja responde."""
        if not self._running:
            return
        try:
            if not gfx.pronto():
                self._gfx_after = self.root.after(250, self._gfx_on)
                return
            # os itens de navegacao nasceram antes do motor: redesenham-se
            # agora para os icones e o texto ficarem iguais aos do resto
            for item in getattr(self, "nav_items", {}).values():
                try:
                    item._cache = None
                    item._draw()
                except tk.TclError:
                    pass
            self._gfx_estilo(17, T.TXT)
        except Exception:
            pass

    # No Tk 9, uma imagem PNG com alfa num Label nao e composta: o titulo
    # ficava invisivel (o mesmo bitmap num Canvas funciona). Fica o texto do
    # proprio Tk, que tambem acompanha o tema. Voltar a ligar so depois de
    # validar o alfa no Label na versao de Tk em uso.
    TITULO_BITMAP = False

    def _gfx_estilo(self, px, cor, text=None):
        """Desenha o titulo da vista com o motor grafico num Label-imagem.

        O GDI do Tk pinta o texto com franjas coloridas em fundo escuro; o GDI+
        pinta em tons de cinza. O Label fica no mesmo sitio e com a mesma
        altura para o resto da grelha nao se mover.
        """
        if not self.TITULO_BITMAP or not gfx.DISPOE:
            self.title.configure(image="", text=getattr(self, "_title_txt", "") or self.title.cget("text"))
            return
        if text is None:
            text = getattr(self, "_title_txt", "") or self.title.cget("text")
        if not text:
            return
        self._title_txt = text
        # o titulo redesenha-se a cada troca de aba: sem cache, cada aba custava
        # uma ida e volta ao processo do GDI+ (dezenas de ms) a meio do pacote.
        cache = self._titulos
        chave = (text, px, cor)
        foto = cache.get(chave)
        if foto is None:
            foto = gfx.quadro_texto(text, T.FAMILY, px, 1, cor)
            if foto is None:
                return
            if len(cache) > 24:
                cache.clear()
            cache[chave] = foto
        img, larg, alt = foto
        # O GDI+ pode devolver uma superficie vazia (fonte em falta): nesse caso
        # fica o texto normal em vez de um titulo invisivel.
        if int(larg) < int(gfx.medir(text, T.FAMILY, px, 1) or 0):
            self.title.configure(image="", text=text, font=T.font(px, "bold"),
                                 width=0, height=0)
            return
        self.title.configure(image=img, text="", font=T.font(px, "bold"), width=larg, height=alt)
        self._title_img = img

    def _shortcut(self, what):
        """Atalhos seguem a aba activa.

        As vistas sao destruidas ao trocar de aba, por isso um Ctrl+G global
        (que existia antes) mexia em widgets ja mortos e rebentava com TclError
        assim que se saisse do planeador. Aqui cada tecla so toca na vista viva.
        """
        if self.view == "cargas":
            tv = getattr(self, "cargas", None)
            if tv is None or not tv.winfo_exists():
                return
            if what == "generate":
                tv.generate()
            elif what == "random":
                tv._random()
            elif what == "export":
                tv._export()
            return
        if self.view != "plan":
            return
        {"generate": self._generate, "random": self._random, "hud": self._toggle_hud,
         "demo": self._toggle_demo, "export": self._export,
         "save": self._open_save_dialog}[what]()

    def _load_settings(self):
        data = dict(DEFAULTS)
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
                data.update(json.load(fh) or {})
        except Exception:
            pass
        return self._sanitize_settings(data)

    @staticmethod
    def _sanitize_settings(data):
        """Aceita so valores do tipo certo. Um settings.json editado a mao
        (ou meio escrito) trazia "muitos" para um slider e rebentava o desenho
        com TypeError; aqui cada chave volta ao valor por omissao se nao bater.
        """
        out = dict(DEFAULTS)
        for key, default in DEFAULTS.items():
            value = data.get(key, default)
            if isinstance(default, bool):
                out[key] = bool(value) if isinstance(value, (bool, int)) else default
            elif isinstance(default, float):
                try:
                    out[key] = float(value)
                except (TypeError, ValueError):
                    out[key] = default
            elif isinstance(default, int):
                try:
                    out[key] = int(value)
                except (TypeError, ValueError):
                    out[key] = default
            elif isinstance(default, list):
                if isinstance(value, (list, tuple)):
                    out[key] = [v for v in value if isinstance(v, str)]
                else:
                    out[key] = list(default)
            elif isinstance(default, str):
                out[key] = value if isinstance(value, str) else default
        # valores fora do dominio conhecido voltam ao inicio
        if out["coach"] not in {c["id"] for c in COACHES}:
            out["coach"] = DEFAULTS["coach"]
        if out["style"] not in ("rapida", "cenica", "economica"):
            out["style"] = DEFAULTS["style"]
        if out["theme"] not in T.THEMES:
            out["theme"] = DEFAULTS["theme"]
        if out["pax"] < 10 or out["pax"] > 100:
            out["pax"] = DEFAULTS["pax"]
        valid = {c["id"] for c in CITIES}
        for key in ("origin", "dest"):
            if out[key] not in valid:
                out[key] = DEFAULTS[key]
        for key in ("truck_origin", "truck_dest"):
            if out[key] not in valid:
                out[key] = DEFAULTS[key]
        know_dlc = {d for d, _ in DLC_ORDER}
        out["dlcs"] = [d for d in out["dlcs"] if d in know_dlc] or list(DEFAULTS["dlcs"])
        return out

    def _save_settings(self):
        try:
            os.makedirs(SETTINGS_DIR, exist_ok=True)
            with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
                json.dump(self.settings, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _start_feed(self):
        """Arranca (ou reinicia) o feed do mapa do HaulMP so para o resumo.

        O mapa ao vivo saiu da app: o feed so serve para a contagem de
        jogadores da sidebar e do cartao, por isso ficou mais lento.
        """
        try:
            self._feed.start(self.settings.get("hmp_server") or "europe1")
        except Exception:
            pass

    def _parar(self):
        """Para timers, feed e fios sem destruir a janela.

        Serve o fecho normal e a troca de tema, que reconstroi a interface:
        sem isto ficavam dois relogios e dois fios de telemetria a competir.
        """
        self._running = False
        for attr in ("_tick_after", "_init_after", "_ach_after", "_dark_after",
                     "_gfx_after", "module", "_prebuild_after"):
            ident = getattr(self, attr, None)
            if ident:
                try:
                    self.root.after_cancel(ident)
                except Exception:
                    pass
                setattr(self, attr, None)
        try:
            self._feed.stop()
        except Exception:
            pass
        estradas = getattr(self, "_estradas", None)
        if estradas is not None:
            try:
                estradas.stop()
            except Exception:
                pass
            self._estradas = None

    def _on_close(self):
        self._parar()
        self._save_settings()
        self._fade_saida()

    def aplicar_tema(self, nome):
        """Troca a paleta e reconstroi a janela.

        Os widgets leem ``T.BG``/``T.PANEL``/... no instante em que nascem, por
        isso nao basta mudar as constantes: a janela antiga sai e uma nova
        entra por cima da mesma raiz, com a rota e as paragens do settings.
        """
        if nome not in T.THEMES or nome == T.CURRENT:
            return
        self.settings["theme"] = nome
        self._save_settings()
        self._parar()
        for filho in list(self.root.winfo_children()):
            try:
                filho.destroy()
            except Exception:
                pass
        T.set_theme(nome)
        T.init(self.root)
        try:
            self.root.configure(bg=T.BG)
        except Exception:
            pass
        novo = AppWindow(self.root)
        novo._toast("Tema %s aplicado." % T.theme_label(nome), "ok")

    # ------------------------------------------------------------ sidebar
    def _build_sidebar(self):
        self.side = tk.Frame(self.root, bg=T.SIDEBAR, width=264)
        side = self.side
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        brand = tk.Frame(side, bg=T.SIDEBAR)
        brand.pack(fill="x", padx=16, pady=(20, 16))
        logo = tk.Canvas(brand, bg=T.SIDEBAR, width=40, height=40, highlightthickness=0, bd=0)
        logo.pack(side="left")
        T.round_rect(logo, 0, 0, 40, 40, 12, fill=T.AMBER, outline="")
        T.round_rect(logo, 0, 0, 40, 20, 12, fill=T.AMBER2, outline="")
        T.round_rect(logo, 8, 11, 32, 28, 5, fill=T.ON_ACCENT, outline="")
        logo.create_rectangle(12, 15, 20, 20, fill=T.AMBER2, outline="")
        logo.create_rectangle(22, 15, 28, 20, fill=T.AMBER2, outline="")
        logo.create_oval(11, 27, 17, 33, fill=T.ON_ACCENT, outline=T.AMBER)
        logo.create_oval(23, 27, 29, 33, fill=T.ON_ACCENT, outline=T.AMBER)
        txt = tk.Frame(brand, bg=T.SIDEBAR)
        txt.pack(side="left", padx=(12, 0))
        tk.Label(txt, text="BusRoute", bg=T.SIDEBAR, fg=T.TXT, font=T.font(14, "bold")).pack(anchor="w")
        tk.Label(txt, text="STUDIO · ETS2 COACHES", bg=T.SIDEBAR, fg=T.DIM,
                 font=T.font(6.8, "bold")).pack(anchor="w")

        nav = tk.Frame(side, bg=T.SIDEBAR)
        # 44 de item + 2+2 de folga: 48 px por linha, o mesmo ritmo do rodape
        nav.pack(fill="x", padx=16)
        self.nav_items = {}
        for key, title, icon in (("plan", "Planejar rota", "bus"),
                                 ("cargas", "Cargas & camiões", "truck"),
                                 ("haulmp", "Mapa HaulMP", "globe"),
                                 ("live", "Copiloto ao vivo", "radio"),
                                 ("conquistas", "Conquistas", "trophy"),
                                 ("fleet", "Frota & ajustes", "gear")):
            item = NavItem(nav, key, title, icon, lambda k, _set=self._set_view: _set(k))
            item.pack(fill="x", pady=2)
            self.nav_items[key] = item
        self.nav_items["plan"].set_active(True)

        # O rodape e reservado primeiro: os pills dos DLC crescem com a lista e,
        # empacotados antes, empurravam as tres linhas de estado para fora.
        foot = tk.Frame(side, bg=T.SIDEBAR)
        foot.pack(side="bottom", fill="x", padx=16, pady=(12, 12))

        # DLCs
        dlc_wrap = tk.Frame(side, bg=T.SIDEBAR)
        dlc_wrap.pack(side="top", fill="both", expand=True, padx=16, pady=(12, 0))
        head = tk.Frame(dlc_wrap, bg=T.SIDEBAR)
        head.pack(fill="x")
        tk.Label(head, text="D L C S", bg=T.SIDEBAR, fg=T.DIM, font=T.font(7.5, "bold")).pack(side="left")
        self.dlc_count = tk.Label(head, text="", bg=T.SIDEBAR, fg=T.MUTED, font=T.mono_font(8, "bold"))
        self.dlc_count.pack(side="right")
        # Uma coluna com scroll: a 850 px os 12 pills pedem 372 e o tamanho minimo
        # da janela (1180x720) deixa 247. Duas colunas nao servem porque a barra
        # lateral pode ficar mais estreita que os 264 px e cortam-se os textos.
        scroll = ScrollFrame(dlc_wrap, bg=T.SIDEBAR)
        scroll.pack(fill="both", expand=True, pady=(6, 0))
        grid = scroll.inner          # os pills entram no frame de dentro, o que roda
        self.dlc_pills = {}
        fnt = T.font(8, "bold")
        for i, (dlc_id, name) in enumerate(DLC_ORDER):
            p = Pill(grid, text=name, height=27, radius=13, padx=11, font=fnt)
            p.configure(width=min(240, max(96, T.measure(fnt, name) + 26)))
            p.grid(row=i, column=0, sticky="w", pady=2)
            p._cmd = (lambda d=dlc_id: self._toggle_dlc(d))
            self.dlc_pills[dlc_id] = p
        self._refresh_dlc_pills()

        # o Pill mostra as 3 cores do tema atual a esquerda do nome: da para
        # comparar os temas sem abrir a lista
        tema = ThemeButton(foot, T.swatch(T.CURRENT), text=T.theme_label(), command=self._pick_theme,
                           height=40, fill=T.mix(T.SIDEBAR, "#ffffff", 0.05), hover=T.RAISE,
                           fg=T.MUTED, font=T.font(8.6, "bold"), padx=12)
        tema.pack(fill="x", pady=(0, 8))
        self.tema_btn = tema

        box = tk.Frame(foot, bg=T.mix(T.SIDEBAR, "#ffffff", 0.035), highlightthickness=1,
                       highlightbackground=T.LINE)
        box.pack(fill="x")
        self.dot_game, self.lbl_game = self._status_row(box, "ETS2: a verificar…")
        self.dot_tel, self.lbl_tel = self._status_row(box, "Telemetria: a verificar…")
        self.dot_hmp, self.lbl_hmp = self._status_row(box, "HaulMP: a ligar…")

    def _pick_theme(self):
        """Escolhe o tema: a lista mostra as cores de cada um antes de aplicar."""
        opcoes = [{"key": chave,
                   "name": T.THEMES[chave]["label"],
                   "sub": T.THEMES[chave]["hint"],
                   "swatch": T.swatch(chave),
                   "meta": "em uso" if chave == T.CURRENT else ""}
                  for chave in T.ORDER]
        ChoiceDialog(self.root, "Tema da aplicação", opcoes, current=T.CURRENT,
                     subtitle="Troca as cores da janela toda; a rota e as paragens ficam como estão.",
                     on_pick=self.aplicar_tema)

    def _status_row(self, parent, text):
        row = tk.Frame(parent, bg=T.mix(T.SIDEBAR, "#ffffff", 0.035))
        row.pack(fill="x", padx=8, pady=4)
        dot = tk.Canvas(row, width=8, height=8, bg=row.cget("bg"), highlightthickness=0, bd=0)
        dot.pack(side="left")
        dot.create_oval(1, 1, 7, 7, fill=T.DIM, outline="", tags="d")
        lbl = tk.Label(row, text=text, bg=row.cget("bg"), fg=T.MUTED, font=T.font(8))
        lbl.pack(side="left", padx=(8, 0))
        return dot, lbl

    def _set_dot(self, canvas, color):
        canvas.itemconfigure("d", fill=color)

    def _refresh_dlc_pills(self):
        owned = set(self.settings["dlcs"]) | {"base"}
        nomes = dict(DLC_ORDER)
        for dlc_id, pill in self.dlc_pills.items():
            on = dlc_id in owned
            nome = nomes.get(dlc_id, dlc_id)
            # indicador de estado dentro do proprio pill: visto leva um check,
            # o jogo base leva um ponto e o resto fica pronto a ser ligado
            if on and dlc_id != "base":
                pill.set_text("✓  " + nome)
            elif dlc_id == "base":
                pill.set_text("•  " + nome)
            else:
                pill.set_text("·  " + nome)
            pill.restyle(fill=T.mix(T.SIDEBAR, T.AMBER, 0.16) if on else T.mix(T.SIDEBAR, "#ffffff", 0.045),
                         fg=T.AMBER2 if on else T.DIM,
                         border=T.mix(T.SIDEBAR, T.AMBER, 0.38) if on else T.mix(T.SIDEBAR, "#ffffff", 0.07))
            pill._enabled = dlc_id != "base"
        self.dlc_count.configure(text=str(len(owned)))

    def _toggle_dlc(self, dlc_id):
        if dlc_id == "base":
            return
        owned = set(self.settings["dlcs"])
        owned.discard(dlc_id) if dlc_id in owned else owned.add(dlc_id)
        owned.add("base")
        self.settings["dlcs"] = [d for d, _ in DLC_ORDER if d in owned]
        self._refresh_dlc_pills()
        self._save_settings()
        if self.view == "cargas" and getattr(self, "cargas", None):
            self.cargas.on_dlcs_changed()
        elif "plan" in self.views:
            # desligar um DLC nao pode deixar a origem/destino fora do mapa
            self._fix_plan_cities()

    def _fix_plan_cities(self):
        """Garante que origem, destino e paragens existem nos DLCs ativos."""
        owned = [c["id"] for c in self._owned_cities()]
        if len(owned) < 2:
            return
        origin, dest = self.settings.get("origin"), self.settings.get("dest")
        changed = False
        if origin not in owned:
            origin = owned[0]
            changed = True
        if dest not in owned or dest == origin:
            dest = next((cid for cid in owned if cid != origin), owned[-1])
            changed = True
        stops = [s for s in self.stops if s in owned and s not in (origin, dest)]
        if stops != self.stops:
            self.stops = stops
            self.settings["stops"] = list(stops)
            changed = True
        if not changed:
            return
        self.settings["origin"], self.settings["dest"] = origin, dest
        self._sync_combos()
        self._save_settings()
        self._generate(silent=True)

    # --------------------------------------------------------------- main
    def _build_main(self):
        main = tk.Frame(self.root, bg=T.BG)
        main.pack(side="left", fill="both", expand=True)

        top = tk.Frame(main, bg=T.BG)
        top.pack(fill="x", padx=22, pady=(14, 10))
        left = tk.Frame(top, bg=T.BG)
        # fill+expand: a coluna do titulo leva a largura que sobra. Sem isto o
        # pack fixa-a na largura do titulo e a linha de contexto (mais longa)
        # ficava cortada dos dois lados, em especial nos temas claros.
        left.pack(side="left", fill="x", expand=True)
        self.title = tk.Label(left, text=VIEW_META["plan"][0], bg=T.BG, fg=T.TXT, font=T.font(17, "bold"))
        self._titulos = {}          # titulos ja desenhados pelo GDI+ (por texto, px e cor)
        # O titulo-imagem limpa o texto do Label; guardar a legenda a parte
        # evita que a proxima pintura desenhe uma imagem de texto vazio.
        self._title_txt = VIEW_META["plan"][0]
        self.title.pack(anchor="w")
        # linha de contexto: o texto solto de antes passa a dizer onde vai a
        # rota (origem -> destino, paragens e km) em T.MUTED
        self.subtitle = tk.Label(left, text=self._header_text("plan"), bg=T.BG, fg=T.MUTED,
                                 font=T.font(9))
        self.subtitle.pack(anchor="w", pady=(2, 0))

        right = tk.Frame(top, bg=T.BG)
        right.pack(side="right")
        self.demo_btn = Pill(right, text="Modo demo", command=self._toggle_demo, height=34)
        self.demo_btn.pack(side="left", padx=(0, 8))
        # so o "Gerar rota" fica com o acento cheio: aqui o botao e tonal, para
        # o ecra ter uma unica accao primaria
        self.hud_btn = Pill(right, text="Adicionar ao jogo", command=self._toggle_hud, height=34,
                            fill=T.mix(T.PANEL, T.AMBER, 0.16), hover=T.mix(T.PANEL, T.AMBER, 0.26),
                            fg=T.AMBER2, font=T.font(9.5, "bold"), padx=16)
        self.hud_btn.pack(side="left")

        # linha-guia fina por baixo do cabecalho: da estrutura sem pesar
        tk.Frame(main, bg=T.LINE, height=1).pack(fill="x", padx=22, pady=(0, 12))

        self.content = tk.Frame(main, bg=T.BG)
        self.content.pack(fill="both", expand=True, padx=22, pady=(0, 18))
        # carreira do jogador na app: companhias, series e historico de trabalhos
        self.career = Career(os.path.join(SETTINGS_DIR, "career.json"))
        self.views = {}
        self._view_builders = {"plan": self._build_plan, "cargas": self._build_cargas,
                               "haulmp": self._build_haulmp, "live": self._build_live,
                               "conquistas": self._build_conquistas, "fleet": self._build_fleet}
        self.view = None
        self._set_view("plan")

    def _view(self, key):
        """Constroi a vista na primeira visita e mantem as restantes vivas.

        Destruir a vista anterior custava 200 a 1300 ms por troca (centenas de
        widgets recriados): era o maior engasgo da interface. Agora cada vista
        nasce uma vez e as trocas so fazem pack_forget/pack (milissegundos).
        As actualizacoes periodicas testam self.view antes de escrever em
        vistas escondidas, por isso o custo extra e so de memoria.
        """
        if key not in self.views:
            self.views[key] = self._view_builders[key]()
            if key == "plan" and self.route is not None:
                self._render_route()      # a rota continua ao voltar a esta aba
        return self.views[key]

    def _destruir_vista(self, vista):
        """Tira a vista antiga do ecra ja e destroi-a no instante livre seguinte.

        O destroy de 170 widgets custa 150 a 250 ms, e o Tk repinta a janela a
        meio do percurso: o conteudo antigo desaparecia e so depois entrava a
        vista nova. Com a destruicao adiada, a vista nova entra no primeiro
        fotograma e a antiga (ja fora do ecra) e libertada logo a seguir.
        """
        try:
            vista.pack_forget()
        except tk.TclError:
            return
        try:
            self.root.after_idle(lambda v=vista: self._destruir_agora(v))
        except tk.TclError:
            self._destruir_agora(vista)

    def _wheel_form(self, evento):
        """Roda o formulario quando o rato esta por cima dele.

        O ScrollFrame so ouve o evento no proprio frame; como os campos
        cobrem toda a area, o rato nunca chega a entrar no frame. Aqui
        sobe-se a hierarquia do widget que apanhou o evento.
        """
        alvo = getattr(evento, "widget", None)
        scroller = getattr(self, "_form_scroll", None)
        if alvo is None or scroller is None:
            return
        try:
            while alvo is not None and alvo is not self.root:
                if alvo is scroller:
                    scroller._rolar(-46 if evento.delta > 0 else 46)
                    return
                alvo = alvo.master
        except tk.TclError:
            return

    @staticmethod
    def _destruir_agora(vista):
        try:
            if vista.winfo_exists():
                vista.destroy()
        except tk.TclError:
            pass

    def _header_text(self, key=None):
        """Linha de contexto do cabeçalho: origem → destino · paragens · km.

        Na aba de planeamento o subtítulo deixa de ser uma frase solta e passa
        a resumir a viagem; nas outras abas mantém-se a descrição da vista.
        """
        key = key or getattr(self, "view", None) or "plan"
        if key != "plan":
            return VIEW_META[key][1]
        from busroute.data import CITY_BY_ID
        o = CITY_BY_ID.get(self.settings.get("origin")) or {}
        d = CITY_BY_ID.get(self.settings.get("dest")) or {}
        if not (o.get("name") and d.get("name")):
            return VIEW_META["plan"][1]
        partes = ["%s → %s" % (o["name"], d["name"])]
        n = len(self.stops)
        partes.append(("1 paragem" if n == 1 else "%d paragens" % n) if n else "direto")
        if self.route:
            partes.append("%s km" % fmt(self.route["total_km"]))
        return "   ·   ".join(partes)

    def _set_view(self, key):
        for k, v in self.views.items():
            v.pack_forget()
        self._view(key).pack(fill="both", expand=True)
        for k, item in self.nav_items.items():
            item.set_active(k == key)
        self.view = key
        self._title_txt = VIEW_META[key][0]
        self.title.configure(text=VIEW_META[key][0])
        self.subtitle.configure(text=self._header_text(key))
        # o titulo e uma imagem: refaz-se para cada aba (com o motor pronto)
        self._gfx_estilo(17, T.TXT, VIEW_META[key][0])
        if key == "live":
            self._sync_live_map()
        elif key == "conquistas":
            self._refresh_conquistas()
        elif key == "haulmp":
            # mostra logo o ultimo resumo conhecido em vez de "a ligar…"
            self._hmp_refresh_text()

    # ------------------------------------------------------------- painel
    def _panel(self, master, bg=None):
        bg = bg or T.PANEL
        outer = tk.Frame(master, bg=T.LINE)
        inner = tk.Frame(outer, bg=bg)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        return outer, inner

    def _label(self, master, text, size=7.5, color=None, weight="bold", **kw):
        return tk.Label(master, text=text, bg=master.cget("bg"), fg=color or T.DIM,
                        font=T.font(size, weight), **kw)

    def _build_plan(self):
        view = tk.Frame(self.content, bg=T.BG)
        view.grid_columnconfigure(1, weight=1)
        view.grid_rowconfigure(0, weight=1)

        # ---------------- coluna esquerda: formulario
        form_outer, form = self._panel(view)
        form_outer.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        form_outer.configure(width=300)
        form_outer.grid_propagate(False)
        form.configure(padx=16, pady=16)
        # Os campos rolam; "Gerar rota" fica fixo no fundo do painel. Sem isto
        # o formulario pedia 879 px e a 850 px o botao primario nem chegava a
        # ser desenhado (o pack simplesmente nao o mapeava).
        scroller = ScrollFrame(form, bg=T.PANEL)
        foot = tk.Frame(form, bg=T.PANEL)
        foot.pack(side="bottom", fill="x", pady=(12, 0))
        scroller.pack(fill="both", expand=True)
        body = scroller.inner
        self._form_scroll = scroller
        # trocar de tema cria outra AppWindow na mesma raiz: tira-se o handler
        # antigo para nao acumular um por tema visitado
        anterior = getattr(self.root, "_brs_wheel_func", None)
        if anterior:
            try:
                self.root.unbind("<MouseWheel>", anterior)
            except tk.TclError:
                pass
        self.root._brs_wheel_func = self.root.bind("<MouseWheel>", self._wheel_form, add="+")

        # o trajeto vive dentro de um cartao unico: origem e destino deixam de
        # ser dois botoes soltos e passam a ler-se como uma viagem (A -> B).
        # Ritmo do formulario: 8 entre rotulo e campo, 12 entre grupos, 16 nas
        # margens do cartao.
        trajeto = tk.Frame(body, bg=T.PANEL2, highlightthickness=1, highlightbackground=T.LINE)
        trajeto.pack(fill="x", pady=(0, 12))
        topo = tk.Frame(trajeto, bg=T.PANEL2)
        topo.pack(fill="x", padx=12, pady=(10, 0))
        self._label(topo, "TRAJETO", 7.2, T.DIM).pack(side="left")
        # o resumo do cartao ("direto" / "2 paragens") usa MUTED: DIM sobre o
        # PANEL2 claro ficava no limite dos 4.5:1
        self.trajeto_lbl = self._label(topo, "", 7.2, T.MUTED, "normal")
        self.trajeto_lbl.pack(side="right")

        self._label(trajeto, "ORIGEM", 7.2, T.DIM).pack(anchor="w", padx=12, pady=(8, 0))
        self.combo_origin = ComboButton(trajeto, command=lambda: self._pick_city("origin"), bg=T.PANEL2)
        self.combo_origin.pack(fill="x", padx=10, pady=(8, 0))
        self.combo_origin.configure(height=46)

        swap_row = tk.Frame(trajeto, bg=T.PANEL2)
        swap_row.pack(fill="x", padx=12, pady=6)
        tk.Frame(swap_row, bg=T.LINE, height=1).pack(side="left", fill="x", expand=True)
        swap = RBtn(swap_row, text="⇅", command=self._swap, width=26, height=22, radius=11,
                    fill=T.RAISE, hover=T.LINE2, fg=T.MUTED, font=T.font(9, "bold"), padx=0)
        swap.pack(side="left", padx=8)
        tk.Frame(swap_row, bg=T.LINE, height=1).pack(side="left", fill="x", expand=True)

        self._label(trajeto, "DESTINO", 7.2, T.DIM).pack(anchor="w", padx=12)
        self.combo_dest = ComboButton(trajeto, command=lambda: self._pick_city("dest"), bg=T.PANEL2)
        self.combo_dest.pack(fill="x", padx=10, pady=(8, 12))
        self.combo_dest.configure(height=46)

        self._label(body, "PARAGENS INTERMÉDIAS").pack(anchor="w")
        stop_row = self.stop_row = tk.Frame(body, bg=T.PANEL)
        stop_row.pack(fill="x", pady=(8, 8))
        self.stops_btn = RBtn(stop_row, text="Paragens intermédias", command=self._pick_stops, height=32, radius=9,
                              fill=T.mix(T.PANEL, T.CYAN, 0.06), hover=T.mix(T.PANEL, T.CYAN, 0.10), fg=T.CYAN,
                              font=T.font(8.5, "bold"))
        self.stops_btn.pack(side="left", fill="x", expand=True)
        self.stops_clear = RBtn(stop_row, text="Limpar", command=self._clear_stops, height=32, radius=9,
                                fill=T.mix(T.PANEL, "#ffffff", 0.03), hover=T.RAISE, fg=T.MUTED,
                                font=T.font(8, "bold"), padx=10, border=T.LINE)
        self.stops_clear.pack(side="left", padx=(6, 0))

        self.stops_chips = tk.Frame(body, bg=T.PANEL)
        self.stops_chips.pack(fill="x")
        # estado vazio: sem paragens o espaco nao pode ficar morto; diz o que
        # acontece a rota e da a acao que muda isso
        self.stops_empty = tk.Frame(body, bg=T.mix(T.PANEL, "#ffffff", 0.025),
                                    highlightthickness=1, highlightbackground=T.LINE)
        vazio = tk.Label(self.stops_empty, text="Sem paragens — a rota segue direta",
                         bg=self.stops_empty.cget("bg"), fg=T.MUTED, font=T.font(8),
                         anchor="w", justify="left", wraplength=168)
        vazio.pack(fill="x", padx=10, pady=(8, 0))
        RBtn(self.stops_empty, text="Escolher paragens", command=self._pick_stops,
             height=28, radius=8, fill=T.mix(T.PANEL, T.CYAN, 0.08),
             hover=T.mix(T.PANEL, T.CYAN, 0.12), fg=T.CYAN, font=T.font(8, "bold"),
             padx=10, bg=self.stops_empty.cget("bg")).pack(anchor="w", padx=10, pady=(6, 8))
        self.stops_empty.pack(fill="x", pady=(0, 12))

        self._label(body, "ÔNIBUS DO DLC COACHES").pack(anchor="w")
        coaches = tk.Frame(body, bg=T.PANEL)
        coaches.pack(fill="x", pady=(8, 12))
        self.coach_rows = {}
        for c in COACHES:
            row = self._coach_row(coaches, c)
            row.pack(fill="x", pady=2)
            self.coach_rows[c["id"]] = row

        self._label(body, "PERFIL DA VIAGEM").pack(anchor="w")
        self.seg = Segmented(body, [("rapida", "Rápida"), ("cenica", "Cénica"), ("economica", "Económica")],
                             value=self.settings.get("style", "rapida"), command=self._on_style,
                             height=34, bg=T.PANEL)
        self.seg.pack(fill="x", pady=(8, 12))

        row = tk.Frame(body, bg=T.PANEL)
        row.pack(fill="x")
        left = tk.Frame(row, bg=T.PANEL)
        left.pack(side="left")
        self._label(left, "PARTIDA").pack(anchor="w")
        self.entry_depart = tk.Entry(left, width=7, bg=T.PANEL2, fg=T.TXT, insertbackground=T.TXT,
                                     relief="flat", justify="center", font=T.mono_font(11, "bold"),
                                     highlightthickness=1, highlightbackground=T.LINE2,
                                     highlightcolor=T.AMBER)
        self.entry_depart.insert(0, self.settings.get("depart", "08:00"))
        self.entry_depart.pack(anchor="w", pady=(8, 0), ipady=5)
        self.entry_depart.bind("<FocusOut>", self._normalize_depart)

        right = tk.Frame(row, bg=T.PANEL)
        right.pack(side="left", fill="x", expand=True, padx=(16, 0))
        head = tk.Frame(right, bg=T.PANEL)
        head.pack(fill="x")
        self._label(head, "OCUPAÇÃO ESPERADA").pack(side="left")
        self.pax_lbl = self._label(head, f'{self.settings.get("pax", 100)}%', 9, T.AMBER, "bold")
        self.pax_lbl.pack(side="right")
        self.slider = Slider(right, 40, 100, self.settings.get("pax", 100), self._on_pax, height=30, bg=T.PANEL)
        self.slider.pack(fill="x", pady=(2, 0))
        self._label(right, "quanta gente apanha o autocarro à saída", 7.5, T.DIM, "normal").pack(anchor="w")

        switches = tk.Frame(body, bg=T.PANEL)
        switches.pack(fill="x", pady=(12, 8))
        self.sw_night = Switch(switches, "Noturna", bool(self.settings.get("night")), self._on_night, bg=T.PANEL)
        self.sw_night.pack(side="left")
        self.sw_stops = Switch(switches, "Paragens em terminais", bool(self.settings.get("terminals", True)),
                               self._on_terminals, bg=T.PANEL)
        self.sw_stops.pack(side="left", padx=(6, 0))

        self.gen_btn = RBtn(foot, text="Gerar rota", command=self._generate, height=44, radius=12,
                            fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT, font=T.font(11, "bold"))
        self.gen_btn.pack(fill="x", pady=(4, 8))
        # secundario discreto: sem preenchimento, so o contorno separa-o do cartao
        self.rand_btn = RBtn(foot, text="Surpreenda-me com uma rota", command=self._random, height=32,
                             radius=9, fill=T.mix(T.PANEL, "#ffffff", 0.03), hover=T.RAISE, fg=T.MUTED,
                             font=T.font(8.5, "bold"), border=T.LINE2)
        self.rand_btn.pack(fill="x")

        # ---------------- coluna central
        center = tk.Frame(view, bg=T.BG)
        center.grid(row=0, column=1, sticky="nsew")
        center.grid_rowconfigure(0, weight=3)
        center.grid_rowconfigure(1, weight=2)
        center.grid_columnconfigure(0, weight=1)

        map_outer, map_body = self._panel(center)
        map_outer.grid(row=0, column=0, sticky="nsew")
        mhead = tk.Frame(map_body, bg=T.PANEL)
        mhead.pack(fill="x", padx=16, pady=(14, 8))
        self.map_badge = tk.Label(mhead, text="—", bg=T.mix(T.PANEL, T.AMBER, 0.14), fg=T.AMBER2,
                                  font=T.mono_font(8.5, "bold"), padx=10, pady=4)
        self.map_badge.pack(side="right")
        mleft = tk.Frame(mhead, bg=T.PANEL)
        mleft.pack(side="left", fill="x", expand=True)
        self.map_title = self._label(mleft, "Nenhuma rota ainda", 12, T.TXT, "bold", anchor="w", justify="left")
        self.map_title.pack(anchor="w")
        self.map_sub = self._label(mleft, "Escolha origem e destino e gere a rota.", 8.5, T.DIM, "normal",
                                   anchor="w", justify="left")
        self.map_sub.pack(anchor="w", pady=(2, 0))

        def _fit_map_head(event):
            # a largura real da coluna do titulo, nao uma estimativa: quando o
            # badge do horario cresce, o texto deixava de caber e era cortado.
            room = max(110, event.width)
            self.map_title.configure(wraplength=room)
            self.map_sub.configure(wraplength=room)
        mleft.bind("<Configure>", _fit_map_head)
        self.map = MapView(map_body, bg=T.PANEL, height=250, width=120)
        self.map.attach_basemap(self._estradas)
        self.map.pack(fill="both", expand=True, padx=3, pady=(2, 8))

        itin_outer, itin = self._panel(center)
        itin_outer.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        ihead = tk.Frame(itin, bg=T.PANEL)
        ihead.pack(fill="x", padx=16, pady=(14, 4))
        self._label(ihead, "Itinerário", 11, T.TXT, "bold").pack(side="left")
        self.itin_sub = self._label(ihead, "", 8, T.DIM, "normal", anchor="e", justify="right")
        self.itin_sub.pack(side="right")
        ihead.bind("<Configure>", lambda e: self.itin_sub.configure(wraplength=max(70, e.width - 96)))

        wrap = tk.Frame(itin, bg=T.PANEL)
        wrap.pack(fill="both", expand=True, padx=8, pady=(4, 10))
        self.itin_canvas = tk.Canvas(wrap, bg=T.PANEL, highlightthickness=0, bd=0, width=180)
        self.itin_canvas.pack(side="left", fill="both", expand=True)
        self.itin_bar = tk.Canvas(wrap, bg=T.PANEL, highlightthickness=0, bd=0, width=8)
        self.itin_bar.pack(side="right", fill="y")
        self.itin_thumb = self.itin_bar.create_rectangle(1, 10, 6, 60, fill=T.LINE2, outline="")
        self.itin_canvas.bind("<MouseWheel>", lambda e: (self.itin_canvas.yview_scroll(int(-e.delta / 120), "units"),
                                                         self._draw_itin_thumb()))
        self.itin_canvas.bind("<Configure>", lambda e: self._draw_itin_thumb())

        # ---------------- coluna direita
        right_col = tk.Frame(view, bg=T.BG)
        right_col.grid(row=0, column=2, sticky="n", padx=(12, 0))
        right_col.configure(width=316)
        right_col.grid_propagate(False)

        sum_outer, sum_body = self._panel(right_col)
        sum_outer.pack(fill="x")
        sum_body.configure(padx=16, pady=16)
        self.ticket = tk.Canvas(sum_body, bg=T.PANEL, height=132, highlightthickness=0, bd=0, width=268)
        self.ticket.pack(fill="x")
        self.ticket.bind("<Configure>", lambda e: self._draw_ticket())

        metrics = tk.Frame(sum_body, bg=T.PANEL)
        metrics.pack(fill="x", pady=(12, 0))
        self.metrics = {}
        for i, (key, title, accent) in enumerate((("revenue", "Receita", False), ("costs", "Custos", False),
                                                  ("profit", "Lucro", True), ("xp", "XP", False))):
            cell = tk.Frame(metrics, bg=T.mix(T.PANEL, T.GREEN, 0.12) if accent else T.mix(T.PANEL, "#ffffff", 0.035),
                            highlightthickness=1,
                            highlightbackground=T.mix(T.PANEL, T.GREEN, 0.28) if accent else T.LINE)
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=3, pady=3)
            metrics.grid_columnconfigure(i % 2, weight=1)
            inner = tk.Frame(cell, bg=cell.cget("bg"))
            inner.pack(fill="x", padx=10, pady=8)
            self._label(inner, title.upper(), 7, T.DIM).pack(anchor="w")
            val = tk.Label(inner, text="—", bg=inner.cget("bg"), fg=T.GREEN if accent else T.TXT,
                           font=T.mono_font(14, "bold"))
            val.pack(anchor="w")
            sub = tk.Label(inner, text="", bg=inner.cget("bg"), fg=T.DIM, font=T.font(7))
            sub.pack(anchor="w")
            self.metrics[key] = (val, sub)

        bars = tk.Frame(sum_body, bg=T.PANEL)
        bars.pack(fill="x", pady=(12, 0))
        self.bar_rows = {}
        for key, title, color in (("pax", "Passageiros", T.AMBER), ("scenic", "Potencial cénico", T.CYAN),
                                  ("diff", "Dificuldade", T.VIOLET)):
            row = tk.Frame(bars, bg=T.PANEL)
            row.pack(fill="x", pady=(0, 7))
            head = tk.Frame(row, bg=T.PANEL)
            head.pack(fill="x")
            self._label(head, title, 8, T.MUTED, "normal").pack(side="left")
            val = self._label(head, "—", 8, T.TXT, "bold")
            val.pack(side="right")
            bar = Bar(row, height=6, color=color, bg=T.PANEL)
            bar.pack(fill="x", pady=(4, 0))
            self.bar_rows[key] = (val, bar)

        # painel "no jogo"
        game_outer, game = self._panel(right_col)
        game_outer.pack(fill="x", pady=(12, 0))
        ghead = tk.Frame(game, bg=T.PANEL)
        ghead.pack(fill="x", padx=14, pady=(12, 6))
        gleft = tk.Frame(ghead, bg=T.PANEL)
        gleft.pack(side="left")
        self._label(gleft, "NO JOGO AGORA", 8.5, T.TXT, "bold").pack(anchor="w")
        self.game_hint = self._label(gleft, "A espera do jogo", 7.5, T.DIM, "normal")
        self.game_hint.pack(anchor="w")
        self.game_dot = tk.Canvas(ghead, width=10, height=10, bg=T.PANEL, highlightthickness=0, bd=0)
        self.game_dot.pack(side="right")
        self.game_dot.create_oval(1, 1, 9, 9, fill=T.DIM, outline="", tags="d")

        live = tk.Frame(game, bg=T.PANEL)
        live.pack(fill="x", padx=14, pady=(2, 0))
        self.mini = {}
        for key, title in (("next", "Próxima paragem"), ("in", "Faltam"), ("eta", "Chegada")):
            row = tk.Frame(live, bg=T.PANEL)
            row.pack(fill="x", pady=1)
            self._label(row, title, 8, T.DIM, "normal").pack(side="left")
            v = self._label(row, "—", 8.5, T.TXT, "bold")
            v.pack(side="right")
            self.mini[key] = v
        self.mini_bar = Bar(live, height=6, color=T.AMBER, bg=T.PANEL)
        self.mini_bar.pack(fill="x", pady=(6, 0))

        acts = tk.Frame(game, bg=T.PANEL)
        acts.pack(fill="x", padx=14, pady=(12, 12))
        # o unico botao com o acento cheio e o "Gerar rota"; a implantacao e
        # tonal (mais forte que os restantes, sem competir com a primaria)
        self.save_btn = RBtn(acts, text="Implantar no save do jogo", command=self._open_save_dialog,
                              height=32, radius=8, fill=T.mix(T.PANEL, T.AMBER, 0.16),
                              hover=T.mix(T.PANEL, T.AMBER, 0.26), fg=T.AMBER2,
                              font=T.font(8.4, "bold"), border=T.mix(T.PANEL, T.AMBER, 0.35))
        self.save_btn.pack(fill="x", pady=(0, 8))
        self.export_btn = RBtn(acts, text="Exportar rota (.txt)", command=self._export, height=30, radius=8,
                               fill=T.mix(T.PANEL, "#ffffff", 0.03), hover=T.RAISE, fg=T.MUTED,
                               font=T.font(8.2, "bold"), border=T.LINE)
        self.export_btn.pack(fill="x")
        self.copy_btn = RBtn(acts, text="Copiar resumo da rota", command=self._copy_route,
                              height=30, radius=8, fill=T.mix(T.PANEL, "#ffffff", 0.03), hover=T.RAISE,
                              fg=T.MUTED, font=T.font(8.2, "bold"), border=T.LINE)
        self.copy_btn.pack(fill="x", pady=(8, 0))
        self.hud_note = self._label(game, "", 7, T.DIM, "normal", wraplength=280, justify="left")
        self.hud_note.pack(fill="x", padx=14, pady=(0, 12))

        self._refresh_coaches()
        self._sync_combos()
        self._render_stop_chips()     # mostra ja o estado vazio ou os chips
        return view

    def _build_cargas(self):
        view = tk.Frame(self.content, bg=T.BG)
        self.cargas = TruckView(
            view,
            settings=self.settings,
            save=self._save_settings,
            pick_city=self._pick_truck_city,
            toast=self._toast,
            export_dir=EXPORT_DIR,
            on_achievements=lambda: self._set_view("conquistas"),
            snapshot_provider=goals.cached_snapshot,
            career=self.career,
        )
        self.cargas.pack(fill="both", expand=True)
        return view

    def _city_options(self, cities):
        """Cidades agrupadas por pais, com o codigo do pais a direita.

        A ordem do dados de jogo nao serve para escolher: 238 cidades em
        fila. Agrupar por pais e ordenar por nome deixa a lista legivel e
        faz a pesquisa por "esp" encontrar Espanha no cabecalho.
        """
        ordenadas = sorted(cities, key=lambda c: (c.get("country", ""), c["name"]))
        return [{"key": c["id"], "name": c["name"], "group": c.get("country", ""),
                 "meta": c.get("cc", "")} for c in ordenadas]

    def _pick_truck_city(self, role, on_pick):
        other = self.settings.get("truck_dest" if role == "truck_origin" else "truck_origin")
        cities = [c for c in self._owned_cities() if c["id"] != other]
        ChoiceDialog(self.root, "Origem da carga" if role == "truck_origin" else "Destino da carga",
                     self._city_options(cities), current=self.settings.get(role),
                     subtitle="Escreve para procurar e clica na cidade.",
                     on_pick=lambda cid: on_pick(role, cid))

    # --------------------------------------------------------- subwidgets
    def _coach_row(self, master, coach):
        frame = tk.Frame(master, bg=T.mix(T.PANEL, "#ffffff", 0.03), highlightthickness=1,
                         highlightbackground=T.LINE, cursor="hand2")
        inner = tk.Frame(frame, bg=frame.cget("bg"), cursor="hand2")
        inner.pack(fill="x", padx=10, pady=7)
        dot = tk.Canvas(inner, width=16, height=16, bg=inner.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        dot.pack(side="left")
        dot.create_oval(1, 1, 15, 15, outline=T.LINE2, width=1.5, tags="ring")
        dot.create_oval(5, 5, 11, 11, fill=T.AMBER, outline="", tags="dot")
        names = tk.Frame(inner, bg=inner.cget("bg"), cursor="hand2")
        names.pack(side="left", padx=(9, 0))
        name = tk.Label(names, text=coach["name"], bg=inner.cget("bg"), fg=T.TXT, font=T.font(9.5, "bold"), cursor="hand2")
        name.pack(anchor="w")
        sub = tk.Label(names, text=f'{coach["seats"]} lugares · {coach["consumption"]} L/100', bg=inner.cget("bg"),
                       fg=T.DIM, font=T.font(7.5), cursor="hand2")
        sub.pack(anchor="w")
        frame._dot = dot
        frame._coach = coach
        for widget in (frame, inner, names, name, sub, dot):
            widget.bind("<Button-1>", lambda e, cid=coach["id"]: self._select_coach(cid))
            widget.bind("<Enter>", lambda e, c=coach["id"]: self._hover_coach(c, True))
            widget.bind("<Leave>", lambda e, c=coach["id"]: self._hover_coach(c, False))
        return frame

    def _hover_coach(self, cid, on):
        row = self.coach_rows.get(cid)
        if not row or cid == self.settings.get("coach"):
            return
        bg = T.mix(T.PANEL, "#ffffff", 0.06) if on else T.mix(T.PANEL, "#ffffff", 0.03)
        row.configure(bg=bg)
        for child in row.winfo_children():
            child.configure(bg=bg)
            for sub in child.winfo_children():
                sub.configure(bg=bg)

    def _refresh_coaches(self):
        sel = self.settings.get("coach")
        for cid, row in self.coach_rows.items():
            if not row.winfo_exists():
                continue
            on = cid == sel
            bg = T.mix(T.PANEL, T.AMBER, 0.12) if on else T.mix(T.PANEL, "#ffffff", 0.03)
            try:
                row.configure(bg=bg, highlightbackground=T.mix(T.PANEL, T.AMBER, 0.45) if on else T.LINE)
                for child in row.winfo_children():
                    child.configure(bg=bg, highlightbackground=bg)
                    for sub in child.winfo_children():
                        sub.configure(bg=bg)
                row._dot.itemconfigure("dot", state="normal" if on else "hidden")
                row._dot.itemconfigure("ring", outline=T.AMBER if on else T.LINE2)
            except tk.TclError:
                continue

    def _select_coach(self, cid):
        self.settings["coach"] = cid
        self._refresh_coaches()
        self._save_settings()
        if self.route and "plan" in self.views:
            self._generate(silent=True)

    def _sync_combos(self):
        from busroute.data import CITY_BY_ID
        o = CITY_BY_ID.get(self.settings.get("origin"))
        d = CITY_BY_ID.get(self.settings.get("dest"))
        if o:
            self.combo_origin.set(o["name"], o["country"].upper())
        if d:
            self.combo_dest.set(d["name"], d["country"].upper())
        self._update_trajeto()
        if getattr(self, "view", None) == "plan":
            self.subtitle.configure(text=self._header_text("plan"))

    def _update_trajeto(self):
        """Resumo do cartao TRAJETO: "direto" ou "N paragens".

        Fica num unico sitio para o cartao, o cabecalho e o seletor nao
        discordarem quando as paragens mudam por fora do combo (aplicar,
        remover, limpar).
        """
        lbl = getattr(self, "trajeto_lbl", None)
        if lbl is None:
            return
        from busroute.data import CITY_BY_ID
        o = CITY_BY_ID.get(self.settings.get("origin"))
        d = CITY_BY_ID.get(self.settings.get("dest"))
        n = len([s for s in self.stops if s not in (o and o["id"], d and d["id"])])
        texto = ("%d paragem" % n) if n == 1 else ("%d paragens" % n)
        lbl.configure(text=texto if n else "direto")

    def _owned_cities(self):
        return cities_for_dlcs(self.settings.get("dlcs") or ["base"])

    def _pick_city(self, role):
        other = self.settings.get("dest" if role == "origin" else "origin")
        cities = [c for c in self._owned_cities() if c["id"] != other]
        current = self.settings.get(role)
        hint = "Origem do serviço" if role == "origin" else "Destino do serviço"
        ChoiceDialog(self.root, hint, self._city_options(cities), current=current,
                     subtitle="Escreve para procurar, ↑ ↓ para andar e Enter para escolher.",
                     width=680, height=650,
                     on_pick=lambda cid: self._on_city(role, cid))

    def _pick_stops(self):
        origin, dest = self.settings.get("origin"), self.settings.get("dest")
        cities = [c for c in self._owned_cities() if c["id"] not in (origin, dest)]
        ChoiceDialog(self.root, "Paragens intermédias", self._city_options(cities),
                     current=[s for s in self.stops if s not in (origin, dest)], multi=True,
                     subtitle="A ordem em que marcas é a ordem da rota: 1, 2, 3...",
                     width=680, height=660,
                     on_apply=self._apply_stops)

    def _apply_stops(self, ids):
        origin, dest = self.settings.get("origin"), self.settings.get("dest")
        self.stops = [i for i in ids if i not in (origin, dest)]
        self.settings["stops"] = list(self.stops)
        self._save_settings()
        self._render_stop_chips()
        self._generate(silent=True)
        if self.stops:
            self._toast(f"{len(self.stops)} paragem(ns) na rota", "ok")
        else:
            self._toast("Sem paragens escolhidas: segue pelo traçado mais rápido.", "info")

    def _remove_stop(self, cid):
        """Tira uma paragem escolhida sem abrir a janela de seleção."""
        if cid not in self.stops:
            return
        self._apply_stops([s for s in self.stops if s != cid])

    def _clear_stops(self):
        if not self.stops:
            self._toast("Não há paragens escolhidas para remover.", "info")
            return
        self.stops = []
        self.settings["stops"] = []
        self._save_settings()
        self._render_stop_chips()
        self._generate(silent=True)
        self._toast("Paragens escolhidas removidas: rota direta.", "info")

    def _render_stop_chips(self):
        """Chips das paragens escolhidas: cada uma sai com um clique no ✕."""
        frame = getattr(self, "stops_chips", None)
        if frame is None:
            return
        try:
            if not frame.winfo_exists():
                return
        except tk.TclError:
            return
        for w in frame.winfo_children():
            w.destroy()
        from busroute.data import CITY_BY_ID
        # duas por linha: a coluna da esquerda e estreita e as paragens tem
        # nomes compridos ("Frankfurt am Main"); assim nada fica cortado.
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_columnconfigure(1, weight=1)
        for indice, cid in enumerate(self.stops):
            nome = (CITY_BY_ID.get(cid) or {}).get("name", cid)
            _StopChip(frame, nome, lambda c=cid: self._remove_stop(c)).grid(
                row=indice // 2, column=indice % 2, sticky="w", padx=(0, 4), pady=(0, 4))
        self._sync_stop_state()

    def _sync_stop_state(self):
        """Alterna o seletor e o estado vazio das paragens.

        Com paragens escolhidas, o seletor (e o "Limpar") fica visivel; sem
        nenhuma, o cartao de estado vazio toma o lugar para nao haver duas
        accoes iguais a dizer a mesma coisa.
        """
        row = getattr(self, "stop_row", None)
        chips = getattr(self, "stops_chips", None)
        vazio = getattr(self, "stops_empty", None)
        try:
            if row is not None and row.winfo_exists() and chips is not None:
                if self.stops and not row.winfo_manager():
                    row.pack(fill="x", pady=(8, 8), before=chips)
                elif not self.stops:
                    row.pack_forget()
            if vazio is not None and vazio.winfo_exists() and chips is not None:
                if self.stops:
                    vazio.pack_forget()
                elif not vazio.winfo_manager():
                    vazio.pack(fill="x", pady=(0, 12), after=chips)
            self._update_trajeto()
            if getattr(self, "view", None) == "plan":
                self.subtitle.configure(text=self._header_text("plan"))
        except tk.TclError:
            pass

    def _on_city(self, role, cid):
        from busroute.data import CITY_BY_ID
        other_role = "dest" if role == "origin" else "origin"
        old = self.settings.get(role)
        self.settings[role] = cid
        # escolher a cidade que ja era o outro extremo nao pode deixar a rota
        # com origem == destino: o extremo antigo passa a ser o novo "outro".
        if self.settings.get(other_role) == cid:
            alt = old if old and old != cid else next(
                (c["id"] for c in self._owned_cities() if c["id"] != cid), cid)
            self.settings[other_role] = alt
        for stop in list(self.stops):
            if stop in (self.settings.get("origin"), self.settings.get("dest")):
                self.stops.remove(stop)
        self.settings["stops"] = list(self.stops)
        self._sync_combos()
        self._save_settings()
        self._generate(silent=True)

    def _swap(self):
        self.settings["origin"], self.settings["dest"] = self.settings.get("dest"), self.settings.get("origin")
        self._sync_combos()
        self._save_settings()
        self._generate(silent=True)

    def _on_style(self, value):
        self.settings["style"] = value
        self._save_settings()
        if self.route:
            self._generate(silent=True)

    def _on_pax(self, value):
        self.pax_lbl.configure(text=f"{int(value)}%")
        self.settings["pax"] = int(value)
        self._save_settings()
        if self.route:
            self._generate(silent=True)      # a ocupacao muda a receita

    def _on_night(self, value):
        self.settings["night"] = value
        self._save_settings()
        if self.route:
            self._generate(silent=True)

    def _on_terminals(self, value):
        self.settings["terminals"] = bool(value)
        self._save_settings()
        if self.route:
            self._generate(silent=True)

    def _normalize_depart(self, _=None):
        if "plan" not in self.views:
            return
        txt = self.entry_depart.get().strip().replace(".", ":").replace("h", ":")
        parts = txt.split(":")
        try:
            h = max(0, min(23, int(parts[0])))
            m = max(0, min(59, int(parts[1]) if len(parts) > 1 else 0))
        except Exception:
            h, m = 8, 0
        txt = f"{h:02d}:{m:02d}"
        self.entry_depart.delete(0, "end")
        self.entry_depart.insert(0, txt)
        if txt == self.settings.get("depart"):
            return
        self.settings["depart"] = txt
        self._save_settings()
        if self.route:
            self._generate(silent=True)      # os horarios do bilhete mudam

    # ------------------------------------------------------------- gerar
    def _initial_route(self):
        # os campos ficam na vista "plan": sem ela visivel nao ha o que gerar
        if "plan" not in self.views:
            return
        self._generate(silent=True)

    def _generate(self, silent=False):
        """Calcula a rota em segundo plano para a interface nunca bloquear."""
        self._normalize_depart()
        origin = self.settings.get("origin")
        dest = self.settings.get("dest")
        if origin == dest:
            self._toast("Origem e destino iguais - escolha outra cidade.", "err")
            return
        kwargs = dict(coach_id=self.settings.get("coach"),
                      dlcs=self.settings.get("dlcs"),
                      style=self.settings.get("style", "rapida"),
                      depart=self.settings.get("depart", "08:00"),
                      pax_factor=int(self.slider.value) / 100.0,
                      terminals=bool(self.settings.get("terminals", True)),
                      night=bool(self.settings.get("night")),
                      stops=list(self.stops))
        self._gen_token += 1
        token = self._gen_token
        if not silent:
            # o botao vive na vista "plan": se o utilizador mudou de aba antes
            # deste pedido, o widget ja foi destruido e nao se toca nele.
            self._set_gen_btn(False)

        def launch():
            # so a rota mais recente interessa: arrastar o slider ou trocar de
            # estilo dispara um pedido por si, por isso espera-se pelo silencio
            if token != self._gen_token:
                return
            self._gen_pending += 1
            threading.Thread(target=self._gen_worker, args=(token, origin, dest, kwargs, silent),
                             daemon=True).start()
            self.root.after(40, self._pump_gen)

        self.root.after(90, launch)

    def _gen_worker(self, token, origin, dest, kwargs, silent):
        try:
            route = plan_route(origin, dest, **kwargs)
            self.gen_q.put((token, route, None, silent))
        except Exception as exc:
            registo.registar(exc, contexto="rota")
            self.gen_q.put((token, None, exc, silent))

    def _set_gen_btn(self, enabled):
        """O botao "Gerar rota" vive na vista "plan": se o utilizador mudou de
        aba entre o pedido e a resposta, o widget ja foi destruido."""
        btn = getattr(self, "gen_btn", None)
        if btn is None:
            return
        try:
            if not btn.winfo_exists():
                return
            btn.set_enabled(enabled)
            btn.set_text("Gerar rota" if enabled else "A gerar...")
        except tk.TclError:
            pass

    def _pump_gen(self):
        if not self._running:
            return
        try:
            while True:
                token, route, exc, silent = self.gen_q.get_nowait()
                self._gen_pending = max(0, self._gen_pending - 1)
                if token != self._gen_token:
                    continue
                if not silent:
                    self._set_gen_btn(True)
                if exc is not None:
                    if not silent:
                        self._toast(str(exc), "err")
                    continue
                self.route = route
                self._render_route()
                if not silent:
                    self._toast(f'Rota {route["id"]} · {fmt(route["total_km"])} km · '
                                f'{len(route["stops"])} paragens', "ok")
        except queue.Empty:
            pass
        if self._gen_pending > 0:
            self.root.after(40, self._pump_gen)

    def _random(self):
        # a pesquisa do router faz pedidos HTTP: nunca no fio do Tk
        def work():
            try:
                route = random_trip(dlcs=self.settings.get("dlcs"),
                                    style=self.settings.get("style", "rapida"),
                                    coach_id=self.settings.get("coach"))
            except Exception as exc:
                registo.registar(exc, contexto="sorteio")

                def falhou():
                    self._random_busy = False
                    self._toast(str(exc), "err")
                self._ui(falhou)
                return
            self._ui(lambda: self._random_done(route))
        if getattr(self, "_random_busy", False):
            return
        self._random_busy = True
        self._toast("A sortear um serviço…", "ok")
        threading.Thread(target=work, daemon=True).start()

    def _ui(self, fn):
        """Executa fn no fio do Tk (a partir de um fio de trabalho)."""
        def later():
            try:
                fn()
            except Exception as exc:
                registo.registar(exc, contexto="interface")
                self._toast(str(exc), "err")
        try:
            self.after(0, later)
        except Exception:
            pass

    def _random_done(self, route):
        self._random_busy = False
        self.settings["origin"] = route["origin"]["id"]
        self.settings["dest"] = route["destination"]["id"]
        self.stops = []
        self.settings["stops"] = []
        if "plan" in self.views:
            self._sync_combos()
        self._save_settings()
        self.route = route
        self._render_route()
        self._toast("Rota sorteada: " + route["title"], "ok")

    def _render_route(self):
        r = self.route
        if "live" in self.views:
            self._sync_live_map()
        if "plan" not in self.views:
            return              # o bilhete e o mapa vivem na vista "plan"
        self.subtitle.configure(text=self._header_text("plan"))
        self.map.set_route(r, self._owned_cities())
        self.map_title.configure(text=r["title"])
        style_name = {"rapida": "rápido", "cenica": "cénico", "economica": "económico"}.get(r["style"], r["style"])
        # sem repetir a contagem de paragens: essa vive no cabecalho e no cartao
        self.map_sub.configure(text=f'{len(r["points"])} pontos · perfil {style_name}')
        self.map_badge.configure(text=f'{r["depart"]} → {r["arrive"]}')
        n_stops = len([p for p in r["points"] if p.get("forced")])
        self.stops_btn.set_text("Paragens intermédias")
        # fundo leve: ciano sobre ciano a 26% caia para ~2:1 no tema claro
        self.stops_btn.restyle(fill=T.mix(T.PANEL, T.CYAN, 0.06 if n_stops else 0.04),
                               hover=T.mix(T.PANEL, T.CYAN, 0.10), fg=T.CYAN)
        self._render_stop_chips()
        self.itin_sub.configure(text=f'{r["leg"]} · {r["coach"]["name"]}')
        self._draw_ticket()
        self._draw_itinerary()
        self._render_metrics()

    # ------------------------------------------------------------- bilhete
    def _draw_ticket(self):
        c = self.ticket
        c.delete("all")
        w = c.winfo_width() or 300
        h = 132
        T.round_rect(c, 0, 0, w, h, 14, fill=T.mix(T.PANEL, T.AMBER, 0.15), outline=T.mix(T.PANEL, T.AMBER, 0.3))
        r = self.route
        c.create_text(14, 16, text="SERVIÇO", anchor="w", fill=T.mix(T.AMBER2, T.PANEL, 0.25), font=T.font(7, "bold"))
        c.create_text(14, 32, text=(r["id"] if r else "—"), anchor="w", fill=T.TXT, font=T.mono_font(12, "bold"))
        # qr decorativo
        x0, y0 = w - 44, 12
        for i in range(4):
            for j in range(4):
                if (i * 4 + j * 7) % 3 != 0:
                    c.create_rectangle(x0 + i * 7, y0 + j * 7, x0 + i * 7 + 5, y0 + j * 7 + 5,
                                       fill=T.mix(T.PANEL, T.AMBER2, 0.45), outline="")
        if not r:
            c.create_text(w / 2, h / 2 + 22, text="Sem rota ativa", fill=T.DIM, font=T.font(9))
            return
        o, d = r["origin"], r["destination"]
        c.create_text(14, 58, text=o["name"], anchor="w", fill=T.TXT, font=T.font(12, "bold"))
        c.create_text(14, 74, text=o["country"], anchor="w", fill=T.DIM, font=T.font(7.5))
        c.create_text(w - 14, 58, text=d["name"], anchor="e", fill=T.TXT, font=T.font(12, "bold"))
        c.create_text(w - 14, 74, text=d["country"], anchor="e", fill=T.DIM, font=T.font(7.5))
        mid = w / 2
        c.create_line(mid - 30, 64, mid + 22, 64, fill=T.mix(T.PANEL, T.AMBER2, 0.5), dash=(3, 4))
        c.create_line(mid + 24, 60, mid + 29, 64, mid + 24, 68, fill=T.mix(T.PANEL, T.AMBER2, 0.7))
        cols = (("PARTIDA", r["depart"]), ("CHEGADA", r["arrive"]), ("DURAÇÃO", r["drive_human"]),
                ("DISTÂNCIA", f'{fmt(r["total_km"])} km'))
        cw = w / 4
        for i, (k, v) in enumerate(cols):
            x = 14 + i * (cw - 3)
            c.create_text(x, 100, text=k, anchor="w", fill=T.mix(T.DIM, T.AMBER, 0.25), font=T.font(6.5, "bold"))
            c.create_text(x, 116, text=v, anchor="w", fill=T.TXT, font=T.mono_font(8.6, "bold"))

    def _draw_itinerary(self):
        c = self.itin_canvas
        c.delete("all")
        if not self.route:
            c.create_text(c.winfo_width() / 2 or 200, 60, text="Gere uma rota para ver o itinerário",
                          fill=T.DIM, font=T.font(9))
            return
        w = max(200, c.winfo_width())
        y = 6
        pts = self.route["points"]
        for i, p in enumerate(pts):
            row_h = 44
            # linha vertical
            if i < len(pts) - 1:
                c.create_line(64, y + 22, 64, y + row_h + 22, fill=T.LINE2, width=1)
            # hora
            c.create_text(12, y + 14, text=p["arrive"], anchor="w", fill=T.TXT, font=T.mono_font(9, "bold"))
            if p["dwell"]:
                c.create_text(12, y + 28, text=p["depart"], anchor="w", fill=T.DIM, font=T.mono_font(7.5))
            # no
            color = T.GREEN if p["kind"] == "origin" else T.ORANGE if p["kind"] == "dest" else T.AMBER
            r = 5.5 if p["kind"] != "via" else 3.5
            c.create_oval(64 - r, y + 16 - r, 64 + r, y + 16 + r, fill=color, outline=T.PANEL, width=2)
            # nome
            c.create_text(80, y + 10, text=p["name"], anchor="w", fill=T.TXT, font=T.font(9.5, "bold"))
            c.create_text(80, y + 26, text=f'{fmt(p["km_from_start"])} km · {p["country"]}', anchor="w",
                          fill=T.DIM, font=T.font(7.5))
            # etiquetas
            tx = w - 12
            labels = []
            if p["board"]:
                labels.append((f"+{p['board']} embarcam", T.GREEN))
            if p["alight"]:
                labels.append((f"−{p['alight']} descem", T.RED))
            if p.get("forced"):
                labels.append(("escolhida", T.CYAN))
            if p["rest"]:
                labels.append(("descanso", T.CYAN))
            for text, col in reversed(labels[-2:]):
                tw = T.measure(T.font(7.5, "bold"), text) + 12
                T.round_rect(c, tx - tw, y + 9, tx, y + 25, 6, fill=T.mix(T.PANEL, col, 0.16), outline="")
                c.create_text(tx - tw / 2, y + 17, text=text, fill=col, font=T.font(7.5, "bold"))
                tx -= tw + 5
            y += row_h
        c.configure(scrollregion=(0, 0, w, y + 8))
        self._draw_itin_thumb()

    def _draw_itin_thumb(self):
        try:
            first, last = self.itin_canvas.yview()
            h = self.itin_bar.winfo_height() or 200
            self.itin_bar.coords(self.itin_thumb, 1, first * h, 6, max(last * h, first * h + 20))
        except Exception:
            pass

    def _count(self, key, target, fmtf):
        """Animacao curta do valor numerico (contagem)."""
        widget = self.metrics[key][0]
        try:
            start = float(getattr(widget, "_val", target))
        except Exception:
            start = float(target)
        widget._val = float(target)
        pending = self._count_after.pop(key, None)
        if pending:
            try:
                self.root.after_cancel(pending)
            except Exception:
                pass
        if abs(target - start) < 1 or not self.root.winfo_viewable():
            widget.configure(text=fmtf(target))
            return
        steps = 9

        def step(i):
            try:
                if not widget.winfo_exists():
                    self._count_after.pop(key, None)
                    return
                if i >= steps:
                    widget.configure(text=fmtf(target))
                    self._count_after.pop(key, None)
                    return
                widget.configure(text=fmtf(start + (target - start) * (i / steps)))
                self._count_after[key] = self.root.after(26, step, i + 1)
            except tk.TclError:
                self._count_after.pop(key, None)

        step(1)

    def _render_metrics(self):
        r = self.route
        if not r:
            return
        self._count("revenue", r["revenue"], eur)
        self.metrics["revenue"][1].configure(text=f'{eur(r["revenue"] / max(1, r["total_km"]))} por km')
        self._count("costs", r["costs_total"], eur)
        self.metrics["costs"][1].configure(text=f'{r["fuel_l"]} L · portagens {eur(r["costs"]["tolls"])}')
        self._count("profit", r["profit"], eur)
        self.metrics["profit"][1].configure(text=f'{eur(r["profit_per_km"])} por km')
        self._count("xp", r["xp"], lambda v: fmt(v))
        self.metrics["xp"][1].configure(text=f'{r["days"]} dia(s) · {r["rest_stops"]} descanso(s)')
        cap = r["capacity"] * max(1, len(r["stops"]) + 1)
        self.bar_rows["pax"][0].configure(text=f'{r["pax_total"]} pax')
        self.bar_rows["pax"][1].set(min(1.0, r["pax_total"] / cap))
        self.bar_rows["scenic"][0].configure(text=f'{r["scenic"]}/100')
        self.bar_rows["scenic"][1].set(r["scenic"] / 100)
        self.bar_rows["diff"][0].configure(text=f'{r["difficulty"]}/100')
        self.bar_rows["diff"][1].set(r["difficulty"] / 100)

    # --------------------------------------------------------------- live
    def _start_telemetry(self):
        def loop():
            while self._running:
                try:
                    self.q.put(telemetry.snapshot())
                except Exception:
                    pass
                time.sleep(0.4)
        threading.Thread(target=loop, daemon=True).start()

    def _compute_live(self):
        route = self.route
        out = {"mode": "idle", "progress": 0.0, "remaining_km": 0.0, "speed_kmh": 0.0,
               "next": None, "next_in_km": None, "eta": None, "game_time": None,
               "mode_label": "a espera do jogo"}
        if not route:
            return out
        total_m = max(1.0, route["total_km"] * 1000.0)
        travelled = 0.0
        speed = 0.0
        if self.demo:
            period = 200.0
            elapsed = (time.time() - self.demo_t0) % period
            frac = elapsed / period
            travelled = total_m * frac
            speed = 72 + 24 * (0.5 + 0.5 * math.sin(elapsed / 7.0))
            out["mode"] = "demo"
            out["mode_label"] = "modo demo"
            out["game_time"] = fmt_clock(route["depart_min"] + frac * route["total_min"])
        elif self.tel.get("active"):
            out["mode"] = "game"
            out["mode_label"] = "ao vivo · jogo"
            rd = float(self.tel.get("route_distance") or 0.0)
            if rd > 0:
                travelled = max(0.0, min(total_m, total_m - rd))
            speed = float(self.tel.get("speed") or 0.0) * 3.6
            if self.tel.get("time_abs"):
                out["game_time"] = fmt_clock(self.tel["time_abs"])
            coord = self.tel.get("coord")
            if coord and len(coord) == 3:
                try:
                    out["pos"] = haulmp.to_lonlat(float(coord[0]), float(coord[2]))
                except (TypeError, ValueError):
                    pass
        else:
            out["mode"] = "waiting"
            out["mode_label"] = "aguardando telemetria"

        progress = max(0.0, min(1.0, travelled / total_m))
        out["progress"] = progress
        out["remaining_km"] = (total_m - travelled) / 1000.0
        out["speed_kmh"] = speed
        km_now = travelled / 1000.0
        out["km_now"] = km_now
        upcoming = [p for p in route["points"] if p["km_from_start"] > km_now + 0.2]
        if upcoming:
            nxt = upcoming[0]
            out["next"] = {"name": nxt["name"], "scheduled": nxt["arrive"], "kind": nxt["kind"]}
            out["next_in_km"] = nxt["km_from_start"] - km_now
            out["eta"] = nxt["arrive"]
        return out

    def _tick(self):
        if not self._running:
            return
        try:
            while True:
                self.tel = self.q.get_nowait()
        except queue.Empty:
            pass
        self.live = self._compute_live()
        self._render_live()
        if time.time() - self._hmp_at > 0.5:
            self._hmp_at = time.time()
            self._hmp_tick()      # so o resumo dos servidores (sem mapa)
        self._tick_after = self.root.after(200, self._tick)

    def _render_live(self):
        tel = self.tel or {}
        live = self.live or {}
        connected = tel.get("active")

        # estado na sidebar (sempre visivel)
        game_on = bool(tel.get("game"))
        self._set_dot(self.dot_game, T.GREEN if game_on else T.AMBER)
        self._set_text(self.lbl_game, "ETS2: em execução" if game_on else "ETS2: não detetado")
        if connected:
            self._set_dot(self.dot_tel, T.GREEN)
            self._set_text(self.lbl_tel, "Telemetria: ao vivo")
        elif tel.get("plugin"):
            self._set_dot(self.dot_tel, T.AMBER)
            self._set_text(self.lbl_tel, "Telemetria: a espera do jogo")
        else:
            self._set_dot(self.dot_tel, T.DIM)
            self._set_text(self.lbl_tel, "Telemetria: plugin ausente")

        if self.view == "plan" and "plan" in self.views:
            nxt = live.get("next")
            if nxt:
                self._set_text(self.mini["next"], nxt["name"])
                self._set_text(self.mini["in"], f'{fmt(live["next_in_km"], 1)} km')
                self._set_text(self.mini["eta"], live.get("eta") or "—")
            elif self.route:
                self._set_text(self.mini["next"], "Serviço concluído")
                self._set_text(self.mini["in"], "—")
                self._set_text(self.mini["eta"], self.route["arrive"])
            self.mini_bar.set(live.get("progress", 0))
            self._set_text(self.game_hint, "Simulação ativa" if self.demo else
                           ("Conectado ao jogo" if connected else "A espera do jogo"))
            self.game_dot.itemconfigure("d", fill=T.AMBER if self.demo else (T.GREEN if connected else T.DIM))
            if self.route:
                self.map.set_progress(live.get("progress", 0))

        # vista copiloto
        if self.view == "live" and "live" in self.views:
            self._render_copilot(tel, live)

        # hud (janela separada, sempre no topo)
        if self.hud and self.hud.winfo_exists():
            self.hud.update_live(live, self.route)

    def _set_text(self, widget, text):
        if getattr(widget, "_txt", None) == text:
            return
        widget._txt = text
        try:
            widget.configure(text=text)
        except Exception:
            pass

    def _set_fg(self, widget, color):
        if getattr(widget, "_fgc", None) == color:
            return
        widget._fgc = color
        try:
            widget.configure(fg=color)
        except Exception:
            pass

    # --------------------------------------------------------- HaulMP (sobrio)
    def _build_haulmp(self):
        """Aba HaulMP sem o mapa ao vivo.

        O mapa nativo (tiles, agua e feed dos jogadores) pesava demasiado e nao
        ficava igual ao do site: fica so o resumo do servidor e o atalho para o
        mapa de verdade, no browser.
        """
        view = tk.Frame(self.content, bg=T.BG)
        view.grid_columnconfigure(0, weight=1)
        view.grid_columnconfigure(1, weight=0)

        head = tk.Frame(view, bg=T.BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        wrap = tk.Frame(head, bg=T.BG)
        wrap.pack(side="left", fill="x", expand=True)
        self._label(wrap, "M A P A   H A U L M P", 6.8, T.DIM).pack(anchor="w")
        self.hmp_title = self._label(wrap, "Transito em tempo real", 17, T.TXT, "bold")
        self.hmp_title.pack(anchor="w", pady=(2, 1))
        self.hmp_sub = self._label(wrap, "A ligar ao servidor...", 8.5, T.MUTED)
        self.hmp_sub.pack(anchor="w")

        tools = tk.Frame(head, bg=T.BG)
        tools.pack(side="right", padx=(12, 0))
        RBtn(tools, text="Abrir no browser", command=self._hmp_open_browser,
             height=34, radius=9, fill=T.AMBER, hover=T.AMBER2, fg=T.ON_ACCENT,
             font=T.font(9, "bold"), padx=16).pack(side="right")

        # resumo do servidor: quantos jogadores e onde
        outer, inner = self._panel(view)
        outer.grid(row=1, column=0, sticky="new", padx=(0, 12))
        box = tk.Frame(inner, bg=T.PANEL)
        box.pack(fill="x", padx=16, pady=14)
        row = tk.Frame(box, bg=T.PANEL)
        row.pack(anchor="w")
        self.hmp_dot = tk.Canvas(row, width=8, height=8, bg=T.PANEL,
                                 highlightthickness=0, bd=0)
        self.hmp_dot.pack(side="left", padx=(0, 8))
        self.hmp_dot.create_oval(0, 0, 8, 8, fill=T.DIM, outline="", tags="d")
        self.hmp_count = tk.Label(row, text="a ligar...", bg=T.PANEL, fg=T.TXT,
                                  font=T.font(12, "bold"))
        self.hmp_count.pack(side="left")
        self.hmp_note = tk.Label(box, text="map.haulmp.com · esquema da Europa",
                                 bg=T.PANEL, fg=T.DIM, font=T.font(8))
        self.hmp_note.pack(anchor="w", pady=(4, 0))
        self.hmp_hint = tk.Label(
            box,
            text="O mapa ao vivo corre no site: o Studio so o abre no browser.",
            bg=T.PANEL, fg=T.MUTED, font=T.font(8.5), justify="left",
            wraplength=380)
        self.hmp_hint.pack(anchor="w", pady=(10, 0))

        # em viagem / parado / tu: o que os pontos do site significam
        legend = tk.Frame(inner, bg=T.PANEL)
        legend.pack(anchor="w", padx=16, pady=(0, 14))
        for text, col in (("em viagem", T.CYAN), ("parado", T.mix(T.PANEL, T.CYAN, 0.62)),
                          ("tu", T.AMBER2)):
            dot = tk.Canvas(legend, width=7, height=7, bg=T.PANEL,
                            highlightthickness=0, bd=0)
            dot.pack(side="left", padx=(0, 5))
            dot.create_oval(0, 0, 7, 7, fill=col, outline="")
            tk.Label(legend, text=text, bg=T.PANEL, fg=T.DIM,
                     font=T.font(7.5)).pack(side="left", padx=(0, 12))

        # servidores do site: o activo e o que o feed resume
        self._hmp_server_btns = {}
        for chave, nome in list(haulmp.SERVER_NAMES.items())[:6]:
            ativo = (chave == (self.settings.get("hmp_server") or "europe1"))
            btn = RBtn(inner, text=nome, command=lambda c=chave: self._hmp_server(c),
                       height=30, radius=8, padx=12,
                       fill=T.AMBER if ativo else T.mix(T.PANEL, "#ffffff", 0.05),
                       hover=T.AMBER2 if ativo else T.RAISE,
                       fg=T.ON_ACCENT if ativo else T.MUTED, font=T.font(8, "bold"))
            btn.pack(anchor="w", padx=16, pady=(0, 6))
            self._hmp_server_btns[chave] = btn

        self._hmp_refresh_text()
        return view

    def _hmp_server(self, chave):
        """Troca o servidor do HaulMP (o feed continua, muda de servidor)."""
        self.settings["hmp_server"] = chave
        self._save_settings()
        try:
            self._feed.set_server(chave)
        except Exception:
            pass
        self._hmp_ok = None
        self._hmp_count = 0
        for nome, btn in getattr(self, "_hmp_server_btns", {}).items():
            ativo = nome == chave
            try:
                btn.configure(fill=T.AMBER if ativo else T.mix(T.PANEL, "#ffffff", 0.05),
                              fg=T.ON_ACCENT if ativo else T.MUTED)
            except Exception:
                pass
        self._hmp_refresh_text()

    def _hmp_refresh_text(self):
        """Texto do cartao e da sidebar com o ultimo resumo do servidor."""
        ok = getattr(self, "_hmp_ok", None)
        count = getattr(self, "_hmp_count", 0)
        server = getattr(self, "_hmp_server", "") or "europe1"
        nome = haulmp.SERVER_NAMES.get(server, server)
        if ok:
            sub = f"{nome} · {count} jogadores no mapa"
        elif ok is False:
            sub = "Sem ligacao ao HaulMP - nova tentativa em instantes"
        else:
            sub = "A ligar ao servidor..."
        # a aba e construida na primeira visita: sem ela nao ha cartao para pintar
        if not getattr(self, "views", {}).get("haulmp"):
            return
        self._set_text(self.hmp_sub, sub)
        self._set_text(self.hmp_count, f"{count} jogadores" if ok else
                       ("a ligar..." if ok is None else "sem ligacao"))
        self._set_text(self.hmp_note, f"map.haulmp.com · {nome}")
        try:
            self.hmp_dot.itemconfigure("d", fill=T.GREEN if ok else
                                       (T.RED if ok is False else T.DIM))
        except (tk.TclError, AttributeError):
            pass

    def _hmp_open_browser(self):
        try:
            webbrowser.open_new_tab("https://map.haulmp.com/")
            self._toast("Mapa HaulMP aberto no browser", "info")
        except Exception as exc:
            registo.registar(exc, contexto="browser", aviso=True)
            self._toast(f"Nao foi possivel abrir o browser: {exc}", "err")

    def _hmp_tick(self, force=False):
        """Passa o ultimo resumo do feed para a sidebar e para o cartao."""
        snap = self._feed.snapshot()
        stamp = snap.get("stamp") or 0
        if not force and stamp == self._hmp_stamp:
            return
        self._hmp_stamp = stamp
        players = snap.get("players") or []
        ok = bool(snap.get("ok"))
        self._hmp_ok = ok
        self._hmp_count = len(players)
        self._hmp_server = snap.get("server") or self.settings.get("hmp_server") or "europe1"
        own = (self.settings.get("hmp_name") or "").strip().lower()
        mine = ok and any(own and str(p.get("name", "")).lower() == own for p in players)
        self._set_dot(self.dot_hmp, T.GREEN if ok else T.DIM)
        if not ok:
            self._set_text(self.lbl_hmp, "HaulMP: sem ligacao")
        elif mine:
            self._set_text(self.lbl_hmp, f"HaulMP: {len(players)} jogadores · tu a bordo")
        else:
            self._set_text(self.lbl_hmp, f"HaulMP: {len(players)} jogadores")
        self._hmp_refresh_text()

    # ----------------------------------------------------------- copiloto
    def _build_live(self):
        view = tk.Frame(self.content, bg=T.BG)
        view.grid_columnconfigure(0, weight=1)
        view.grid_columnconfigure(1, weight=0)
        view.grid_rowconfigure(0, weight=1)

        hero_outer, hero = self._panel(view)
        hero_outer.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        hero.configure(padx=22, pady=18)

        head = tk.Frame(hero, bg=T.PANEL)
        head.pack(fill="x")
        left_wrap = tk.Frame(head, bg=T.PANEL)
        left_wrap.pack(side="left", fill="both", expand=True)
        left = tk.Frame(left_wrap, bg=T.PANEL)
        left.place(x=0, rely=0.5, anchor="w")
        self.live_mode = self._label(left, "AGUARDANDO", 8, T.AMBER)
        self.live_mode.pack(anchor="w")
        self.live_title = self._label(left, "Nenhuma rota ativa", 17, T.TXT, "bold")
        self.live_title.pack(anchor="w", pady=(4, 2))
        self.live_sub = self._label(left, "Gere uma rota na aba de planeamento.", 8.5, T.MUTED, "normal")
        self.live_sub.pack(anchor="w")

        self.gauge = tk.Canvas(head, width=142, height=142, bg=T.PANEL, highlightthickness=0, bd=0)
        self.gauge.pack(side="right")
        self._draw_gauge(0)

        road = tk.Frame(hero, bg=T.PANEL)
        road.pack(fill="x", pady=(12, 4))
        self.road = Bar(road, height=10, color=T.AMBER, bg=T.PANEL)
        self.road.pack(fill="x")
        ends = tk.Frame(hero, bg=T.PANEL)
        ends.pack(fill="x", pady=(4, 0))
        self.road_from = self._label(ends, "—", 8, T.DIM, "normal")
        self.road_from.pack(side="left")
        self.road_to = self._label(ends, "—", 8, T.DIM, "normal")
        self.road_to.pack(side="right")

        cards = tk.Frame(hero, bg=T.PANEL)
        cards.pack(fill="x", pady=(24, 0))
        self.live_cards = {}
        for i, (key, title) in enumerate((("next", "Próxima paragem"), ("eta", "Chegada prevista"),
                                         ("clock", "Hora no jogo"), ("remain", "Restantes"))):
            cards.grid_columnconfigure(i, weight=1, uniform="livecard")
            cell = tk.Frame(cards, bg=T.mix(T.PANEL, "#ffffff", 0.035), highlightthickness=1,
                            highlightbackground=T.LINE)
            cell.grid(row=0, column=i, sticky="nsew", padx=3)
            inner = tk.Frame(cell, bg=cell.cget("bg"))
            inner.pack(fill="x", padx=10, pady=10)
            self._label(inner, title.upper(), 6.8, T.DIM).pack(anchor="w")
            big = tk.Label(inner, text="—", bg=inner.cget("bg"), fg=T.TXT, font=T.font(11.5, "bold"),
                           anchor="w", justify="left")
            big.pack(anchor="w", fill="x", pady=(2, 0))
            small = tk.Label(inner, text="", bg=inner.cget("bg"), fg=T.MUTED, font=T.font(7.5),
                             anchor="w", justify="left")
            small.pack(anchor="w", fill="x")

            def _fit_card(event, b=big, s=small):
                wrap = max(70, event.width - 20)
                b.configure(wraplength=wrap)
                s.configure(wraplength=wrap)
            cell.bind("<Configure>", _fit_card)
            self.live_cards[key] = (big, small)

        map_wrap = tk.Frame(hero, bg=T.PANEL)
        map_wrap.pack(fill="both", expand=True, pady=(20, 0))
        self.live_map = MapView(map_wrap, bg=T.PANEL, height=170, width=120)
        self.live_map.attach_basemap(self._estradas)
        self.live_map.pack(fill="both", expand=True)

        # coluna telemetria
        tel_outer, tel_body = self._panel(view)
        tel_outer.grid(row=0, column=1, sticky="nsew")
        tel_outer.configure(width=330)
        tel_outer.grid_propagate(False)
        tel_body.configure(padx=16, pady=16)
        self._label(tel_body, "Telemetria", 11, T.TXT, "bold").pack(anchor="w")
        self.tel_status = self._label(tel_body, "a procurar plugin…", 7.5, T.DIM, "normal", wraplength=290,
                                      justify="left")
        self.tel_status.pack(anchor="w", pady=(2, 10))
        grid = tk.Frame(tel_body, bg=T.PANEL)
        grid.pack(fill="x")
        self.tel_cells = {}
        specs = (("speed", "Velocidade"), ("gear", "Marcha"), ("rpm", "RPM"), ("fuel", "Combustível"),
                 ("limit", "Limite"), ("odo", "Odómetro"))
        for i, (key, title) in enumerate(specs):
            cell = tk.Frame(grid, bg=T.mix(T.PANEL, "#ffffff", 0.035), highlightthickness=1,
                            highlightbackground=T.LINE)
            cell.grid(row=i // 2, column=i % 2, sticky="nsew", padx=2, pady=2)
            grid.grid_columnconfigure(i % 2, weight=1)
            inner = tk.Frame(cell, bg=cell.cget("bg"))
            inner.pack(fill="x", padx=9, pady=6)
            self._label(inner, title.upper(), 6.5, T.DIM).pack(anchor="w")
            val = tk.Label(inner, text="—", bg=inner.cget("bg"), fg=T.TXT, font=T.mono_font(10, "bold"))
            val.pack(anchor="w")
            self.tel_cells[key] = val
        for key, title in (("truck", "Veículo"), ("job", "Serviço")):
            cell = tk.Frame(grid, bg=T.mix(T.PANEL, "#ffffff", 0.035), highlightthickness=1,
                            highlightbackground=T.LINE)
            cell.grid(row=6 + (key == "job"), column=0, columnspan=2, sticky="nsew", padx=2, pady=2)
            inner = tk.Frame(cell, bg=cell.cget("bg"))
            inner.pack(fill="x", padx=9, pady=6)
            self._label(inner, title.upper(), 6.5, T.DIM).pack(anchor="w")
            val = tk.Label(inner, text="—", bg=inner.cget("bg"), fg=T.TXT, font=T.font(9, "bold"),
                           width=15, anchor="w")
            val.pack(anchor="w")
            self.tel_cells[key] = val

        help_box = tk.Frame(tel_body, bg=T.mix(T.PANEL, T.CYAN, 0.07), highlightthickness=1,
                            highlightbackground=T.mix(T.PANEL, T.CYAN, 0.22))
        help_box.pack(fill="x", pady=(14, 0))
        hb = tk.Frame(help_box, bg=help_box.cget("bg"))
        hb.pack(fill="x", padx=12, pady=10)
        tk.Label(hb, text="Como ligar a telemetria", bg=hb.cget("bg"), fg=T.CYAN, font=T.font(8.5, "bold")).pack(anchor="w")
        tk.Label(hb, text="Instale o plugin gratuito SCS SDK (scs-sdk-plugin) em bin/win_x64/plugins do ETS2. "
                          "Com o jogo aberto, este painel passa a mostrar os dados do ônibus em tempo real.",
                 bg=hb.cget("bg"), fg=T.MUTED, font=T.font(7.5), wraplength=272, justify="left").pack(anchor="w", pady=(4, 0))
        self.tel_help = help_box

        self._label(tel_body, "PRÓXIMAS PARAGENS", 6.6, T.DIM).pack(anchor="w", pady=(16, 6))
        self.next_rows = []
        for _ in range(4):
            row = tk.Frame(tel_body, bg=T.PANEL)
            row.pack(fill="x", pady=2)
            dot = tk.Canvas(row, width=8, height=8, bg=T.PANEL, highlightthickness=0, bd=0)
            dot.pack(side="left", pady=5)
            dot.create_oval(0, 0, 8, 8, fill=T.AMBER, outline="", tags="d")
            nm = tk.Label(row, text="", bg=T.PANEL, fg=T.MUTED, font=T.font(8.5, "bold"),
                          width=18, anchor="w")
            nm.pack(side="left", padx=(8, 0))
            eta = tk.Label(row, text="", bg=T.PANEL, fg=T.DIM, font=T.mono_font(8), width=6, anchor="e")
            eta.pack(side="right")
            self.next_rows.append((row, dot, nm, eta))
        # a rota pode ter sido gerada noutra aba: o mapa tem de a receber agora,
        # senao a aba Copiloto abria com "Gere uma rota para ver o percurso".
        self._sync_live_map()
        return view

    def _sync_live_map(self):
        if not self.route:
            return
        live_map = getattr(self, "live_map", None)
        if live_map is None or not live_map.winfo_exists():
            return
        live_map.set_route(self.route, self._owned_cities())
        live_map.set_progress((self.live or {}).get("progress", 0))

    def _render_next_rows(self, live):
        rows = getattr(self, "next_rows", None)
        if not rows:
            return
        if not self.route:
            for _, _, nm, eta in rows:
                self._set_text(nm, "")
                self._set_text(eta, "")
            return
        km_now = live.get("km_now", 0)
        ahead = [p for p in self.route["points"] if p["stop"] and p["km_from_start"] > km_now + 0.5]
        for i, (row, dot, nm, eta) in enumerate(rows):
            if i < len(ahead):
                p = ahead[i]
                self._set_text(nm, p["name"])
                self._set_text(eta, p["arrive"])
                dot.itemconfigure("d", fill=T.ORANGE if p["kind"] == "dest" else T.AMBER)
            else:
                self._set_text(nm, "")
                self._set_text(eta, "")

    def _draw_gauge(self, speed):
        if getattr(self, "_gauge_val", None) == round(speed):
            return
        self._gauge_val = round(speed)
        g = self.gauge
        g.delete("all")
        cx, cy, r = 71, 71, 56
        # aro de fundo + marcas de velocidade a cada 20 km/h (as de 40 sao mais fortes)
        g.create_oval(cx - r, cy - r, cx + r, cy + r, outline=T.PANEL2, width=9)
        for v in range(0, 121, 20):
            ang = math.radians(90 - 359.9 * (v / 120.0))
            x1, y1 = cx + (r + 6) * math.cos(ang), cy - (r + 6) * math.sin(ang)
            x2, y2 = cx + (r + 10) * math.cos(ang), cy - (r + 10) * math.sin(ang)
            forte = v % 40 == 0
            g.create_line(x1, y1, x2, y2,
                          fill=T.mix(T.PANEL, "#ffffff", 0.15 if forte else 0.07),
                          width=1.5 if forte else 1.0, capstyle="round")
        frac = min(1.0, max(0.0, speed / 120.0))
        if frac > 0.002:
            g.create_arc(cx - r, cy - r, cx + r, cy + r, start=90, extent=-359.9 * frac,
                         style="arc", outline=T.AMBER, width=9)
            # botao luminoso no fim do arco: mostra para onde a agulha aponta
            ang = math.radians(90 - 359.9 * frac)
            ex, ey = cx + r * math.cos(ang), cy - r * math.sin(ang)
            g.create_oval(ex - 5.5, ey - 5.5, ex + 5.5, ey + 5.5, fill=T.AMBER, outline="")
            g.create_oval(ex - 2.2, ey - 2.2, ex + 2.2, ey + 2.2, fill=T.ON_ACCENT, outline="")
        g.create_text(cx, cy - 6, text=f"{speed:.0f}", fill=T.TXT, font=T.mono_font(21, "bold"))
        g.create_text(cx, cy + 15, text="km/h", fill=T.DIM, font=T.font(7.5))

    def _render_copilot(self, tel, live):
        self._draw_gauge(live.get("speed_kmh", 0))
        mode = live.get("mode")
        self._set_text(self.live_mode, (live.get("mode_label") or "").upper())
        self._set_fg(self.live_mode, T.GREEN if mode == "game" else (T.AMBER if mode == "demo" else T.DIM))
        if self.route:
            r = self.route
            self._set_text(self.live_title, r["title"])
            self._set_text(self.live_sub, f'{r["id"]} · {r["coach"]["name"]} · {fmt(r["total_km"])} km · saída {r["depart"]}')
            self._set_text(self.road_from, r["origin"]["name"])
            self._set_text(self.road_to, r["destination"]["name"])
        self.road.set(live.get("progress", 0))
        nxt = live.get("next")
        big, small = self.live_cards["next"]
        self._set_text(big, nxt["name"] if nxt else "—")
        self._set_text(small, f'a {fmt(live["next_in_km"], 1)} km · previsto {nxt["scheduled"]}' if nxt else "")
        big, small = self.live_cards["eta"]
        self._set_text(big, live.get("eta") or "—")
        self._set_text(small, "destino final" if nxt and nxt["kind"] == "dest" else "terminal" if nxt else "")
        big, small = self.live_cards["clock"]
        self._set_text(big, live.get("game_time") or "—")
        self._set_text(small, "hora no jogo" if live.get("game_time") else "sem jogo ligado")
        big, small = self.live_cards["remain"]
        self._set_text(big, f'{fmt(live.get("remaining_km", 0), 1)} km')
        self._set_text(small, f'de {fmt(self.route["total_km"])} km' if self.route else "")

        if hasattr(self, "live_map") and self.route:
            self.live_map.set_progress(live.get("progress", 0))
        self._render_next_rows(live)

        active = bool(tel.get("active"))
        self._set_text(self.tel_status,
                       (tel.get("truck") or "conectado") if active else (tel.get("message") or "—"))
        cells = self.tel_cells
        if active:
            self._set_text(cells["speed"], f'{int((tel.get("speed") or 0) * 3.6)} km/h')
            gear = tel.get("gear") or 0
            self._set_text(cells["gear"], "N" if gear == 0 else (f"R{abs(gear)}" if gear < 0 else str(gear)))
            self._set_text(cells["rpm"], f'{int(tel.get("rpm") or 0)}')
            self._set_text(cells["fuel"], f'{int(tel.get("fuel") or 0)} L')
            lim = tel.get("speed_limit") or 0
            self._set_text(cells["limit"], f'{int(lim * 3.6)} km/h' if lim else "—")
            self._set_text(cells["odo"], f'{fmt(tel.get("odometer") or 0)} km')
            self._set_text(cells["truck"], tel.get("truck") or "—")
            if tel.get("on_job"):
                self._set_text(cells["job"], f'{tel.get("city_src") or "?"} → {tel.get("city_dst") or "?"}')
            else:
                self._set_text(cells["job"], "sem serviço ativo")
        else:
            for v in cells.values():
                self._set_text(v, "—")

    # -------------------------------------------------------------- frota
    # ------------------------------------------------------ conquistas
    def _build_conquistas(self):
        view = tk.Frame(self.content, bg=T.BG)
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(0, weight=1)
        self.ach_view = AchievementsView(view, on_plan=self._plan_achievement,
                                         on_refresh=lambda v: self._refresh_conquistas(force=True),
                                         on_select=self._show_achievement)
        self.ach_view.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        self._ach_snap = None
        self._ach_busy = False

        bar = tk.Frame(view, bg=T.mix(T.BG, "#ffffff", 0.03), highlightthickness=1,
                       highlightbackground=T.LINE)
        bar.grid(row=1, column=0, sticky="ew")
        inner = tk.Frame(bar, bg=bar.cget("bg"))
        inner.pack(fill="x", padx=14, pady=9)
        self.ach_bar_title = tk.Label(inner, text="Passa o cursor por uma conquista", bg=inner.cget("bg"),
                                      fg=T.TXT, font=T.font(9, "bold"), anchor="w", justify="left")
        self.ach_bar_title.pack(anchor="w", fill="x")
        self.ach_bar_desc = tk.Label(inner,
                                     text="A descrição completa aparece aqui, com a dica de como chegar lá.",
                                     bg=inner.cget("bg"), fg=T.MUTED, font=T.font(8), anchor="w",
                                     justify="left", wraplength=920)
        self.ach_bar_desc.pack(anchor="w", fill="x", pady=(2, 0))
        return view

    def _refresh_conquistas(self, force=False):
        """Le a Steam e o save num processo a parte (nunca bloqueia a interface)."""
        if "conquistas" not in self.views:
            return
        if not force:
            snap = goals.cached_snapshot()
            if snap is not None:
                # a lista ja esta montada: so actualiza os dados, sem remedir a grelha
                fresh = self._ach_snap is None
                self._ach_snap = snap
                self.ach_view.set_snapshot(snap, relayout=fresh)
                return
        if self._ach_busy or not self._running:
            return
        self._ach_busy = True
        try:
            goals.start_reader(APP_DIR)
        except Exception as exc:
            self._ach_busy = False
            if "conquistas" in self.views:
                self.ach_view.refresh_text("Não consegui ler as conquistas: %s" % exc)
            self._toast("Leitor de conquistas indisponível", "err")
            return
        self._ach_after = self.root.after(60, self._pump_ach)

    def _pump_ach(self):
        if not self._running:
            return
        result = goals.poll_reader()
        if result is None:
            if self._ach_busy:
                self._ach_after = self.root.after(80, self._pump_ach)
            return
        kind, payload = ("ach", result[1]) if result[0] == "ok" else ("ach_err", result[1])
        self._ach_busy = False
        if kind == "ach":
            self._ach_snap = payload
            if "conquistas" in self.views:
                self.ach_view.set_snapshot(payload)
        else:
            if "conquistas" in self.views:
                self.ach_view.refresh_text("Não consegui ler as conquistas: %s" % payload)

    def _show_achievement(self, row):
        """Barra inferior com a descricao completa da conquista em foco."""
        if not hasattr(self, "ach_bar_title"):
            return
        self._set_text(self.ach_bar_title, row["name"])
        extra = []
        if row["max"] > 1:
            extra.append("progresso %d/%d" % (row["current"], row["max"]))
        if row["dlc_labels"]:
            extra.append(", ".join(row["dlc_labels"]))
        if row["hint"]:
            extra.append(row["hint"])
        self._set_text(self.ach_bar_desc, "  ·  ".join([row["desc"]] + extra))

    def _plan_achievement(self, row):
        """Configura o planejador para a conquista escolhida e abre a aba."""
        kind = row.get("plan_kind") or "auto"
        dlcs = list(row.get("plan_dlcs") or [])
        if kind == "nenhum":
            self._toast(row["name"] + ": esta conquista resolve-se dentro do jogo, sem rota.", "info")
            return
        owned = set(self.settings.get("dlcs") or []) | {"base"}
        missing = [d for d in dlcs if d not in owned]
        if missing:
            labels = ", ".join(ACH.DLC_LABEL.get(d, d) for d in missing)
            self._toast("Precisas do DLC " + labels + " - liga-o na barra lateral.", "err")
            return
        if dlcs:
            owned |= set(dlcs)
            self.settings["dlcs"] = [d for d, _n in DLC_ORDER if d in owned]
            self._refresh_dlc_pills()
            self._save_settings()
        from busroute.data import cities_for_dlcs
        pool = cities_for_dlcs(self.settings["dlcs"])
        scope = cities_for_dlcs(dlcs) if dlcs else pool
        if len(scope) < 2:
            self._toast("Sem cidades suficientes para esta conquista.", "err")
            return
        self.settings["origin"], self.settings["dest"] = scope[0]["id"], scope[-1]["id"]
        self.stops = []
        self.settings["stops"] = []
        if kind == "auto":
            coach = next((c["id"] for c in COACHES if "touring" in c["id"]), None)
            if coach:
                self.settings["coach"] = coach
                self._refresh_coaches()
        self._sync_combos()
        self._save_settings()
        self._set_view("plan")
        self._generate()
        self._toast('Rota preparada para "' + row["name"] + '" - podes ajustar origem/destino no planeamento.', "ok")

    def _build_fleet(self):
        view = tk.Frame(self.content, bg=T.BG)
        top = tk.Frame(view, bg=T.BG)
        top.pack(fill="x")
        for i, c in enumerate(COACHES):
            outer, body = self._panel(top)
            outer.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 14, 0))
            top.grid_columnconfigure(i, weight=1)
            body.configure(padx=18, pady=16)
            head = tk.Frame(body, bg=T.PANEL)
            head.pack(fill="x")
            ic = tk.Canvas(head, width=42, height=42, bg=T.PANEL, highlightthickness=0, bd=0)
            ic.pack(side="left")
            T.round_rect(ic, 0, 0, 42, 42, 13, fill=T.mix(T.PANEL, T.AMBER, 0.16), outline="")
            ic.create_rectangle(11, 15, 31, 26, outline=T.AMBER, width=1.6)
            ic.create_line(12, 21, 30, 21, fill=T.AMBER, width=1.2)
            ic.create_oval(13, 27, 18, 32, outline=T.AMBER, width=1.4)
            ic.create_oval(24, 27, 29, 32, outline=T.AMBER, width=1.4)
            names = tk.Frame(head, bg=T.PANEL)
            names.pack(side="left", padx=(12, 0))
            tk.Label(names, text=c["name"], bg=T.PANEL, fg=T.TXT, font=T.font(11.5, "bold")).pack(anchor="w")
            tk.Label(names, text=c["brand"] + " · DLC Coaches", bg=T.PANEL, fg=T.DIM, font=T.font(7.5)).pack(anchor="w")
            tk.Label(body, text=c["desc"], bg=T.PANEL, fg=T.MUTED, font=T.font(8.5), wraplength=300,
                     justify="left").pack(anchor="w", pady=(12, 10))
            specs = tk.Frame(body, bg=T.PANEL)
            specs.pack(fill="x")
            rows = (("Lugares", str(c["seats"])), ("Bagageira", f'{c["luggage"]} m³'),
                    ("Consumo", f'{c["consumption"]} L/100'), ("Conforto", f'{c["comfort"]:.1f} / 5'),
                    ("Potência", f'{c["power"]} cv'), ("Preço", eur(c["price"])))
            for j, (k, v) in enumerate(rows):
                cell = tk.Frame(specs, bg=T.mix(T.PANEL, "#ffffff", 0.035), highlightthickness=1,
                                highlightbackground=T.LINE)
                cell.grid(row=j // 2, column=j % 2, sticky="nsew", padx=2, pady=2)
                specs.grid_columnconfigure(j % 2, weight=1)
                inner = tk.Frame(cell, bg=cell.cget("bg"))
                inner.pack(fill="x", padx=9, pady=5)
                tk.Label(inner, text=k.upper(), bg=inner.cget("bg"), fg=T.DIM, font=T.font(6.5, "bold")).pack(anchor="w")
                tk.Label(inner, text=v, bg=inner.cget("bg"), fg=T.TXT, font=T.mono_font(9, "bold")).pack(anchor="w")

        info_outer, info = self._panel(view)
        info_outer.pack(fill="x", pady=(14, 0))
        info.configure(padx=18, pady=14)
        tk.Label(info, text="Ajustes & ficheiros", bg=T.PANEL, fg=T.TXT, font=T.font(11, "bold")).pack(anchor="w")
        for k, v in (("Exportações", EXPORT_DIR), ("Configuração", SETTINGS_PATH),
                     ("Memória do jogo", r"Local\SCSTelemetry")):
            row = tk.Frame(info, bg=T.PANEL)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=k.upper(), bg=T.PANEL, fg=T.DIM, font=T.font(6.8, "bold"), width=16,
                     anchor="w").pack(side="left")
            tk.Label(row, text=v, bg=T.PANEL, fg=T.MUTED, font=T.mono_font(8)).pack(side="left")
        tk.Label(info, text="O Studio escreve a linha diretamente no save do DLC Coaches: escolhe o perfil e o save, a "
                            "rota entra como oferta do terminal e o jogo carrega-a como se fosse dele. Antes de escrever "
                            "guarda uma cópia em backups_busroute. O HUD acompanha a condução pela telemetria, "
                            "recalculando paragens e horários em tempo real.",
                 bg=T.PANEL, fg=T.DIM, font=T.font(8), wraplength=980, justify="left").pack(anchor="w", pady=(8, 0))

        keys_outer, keys = self._panel(view)
        keys_outer.pack(fill="x", pady=(14, 0))
        keys.configure(padx=18, pady=14)
        kh = tk.Frame(keys, bg=T.PANEL)
        kh.pack(fill="x")
        tk.Label(kh, text="Atalhos de teclado", bg=T.PANEL, fg=T.TXT, font=T.font(11, "bold")).pack(side="left")
        tk.Label(kh, text="funcionam em qualquer vista", bg=T.PANEL, fg=T.DIM,
                 font=T.font(7.5)).pack(side="right")
        grid = tk.Frame(keys, bg=T.PANEL)
        grid.pack(fill="x", pady=(10, 0))
        shortcuts = (("Ctrl", "G", "Gerar rota"), ("Ctrl", "R", "Rota surpresa"),
                     ("Ctrl", "H", "Ligar / desligar HUD"), ("Ctrl", "D", "Modo demo"),
                     ("Ctrl", "E", "Exportar rota (.txt)"), ("Ctrl", "Shift E", "Implantar no save"),
                     ("F11", None, "Ecrã inteiro"))
        colunas = 4
        for i, (mod, key, desc) in enumerate(shortcuts):
            coluna = i % colunas
            cell = tk.Frame(grid, bg=T.PANEL)
            cell.grid(row=i // colunas, column=coluna, sticky="w", pady=4, padx=(0, 14))
            grid.grid_columnconfigure(coluna, weight=1 if coluna == colunas - 1 else 0)
            texto = f"{mod} {key}" if key else mod
            fonte = T.mono_font(7.5, "bold")
            # a tecla mede-se a ela propria: "Ctrl Shift E" ja nao sai cortado ao meio
            largura = max(44, T.measure(fonte, texto) + 20)
            chip = tk.Canvas(cell, bg=T.PANEL, highlightthickness=0, bd=0,
                             width=largura, height=22)
            chip.pack(side="left")
            T.round_rect(chip, 0.5, 0.5, largura - 0.5, 21.5, 6,
                         fill=T.mix(T.PANEL, "#ffffff", 0.06), outline=T.LINE2)
            chip.create_text(largura / 2, 11, text=texto, fill=T.TXT, font=fonte)
            tk.Label(cell, text=desc, bg=T.PANEL, fg=T.MUTED,
                     font=T.font(8.5)).pack(side="left", padx=(8, 0))
        return view

    # ------------------------------------------------------------- acoes
    def _toggle_demo(self):
        self.demo = not self.demo
        self.demo_t0 = time.time()
        self.demo_btn.restyle(fill=T.mix(T.RAISE, T.AMBER, 0.2) if self.demo else T.RAISE,
                              fg=T.AMBER2 if self.demo else T.MUTED)
        self.demo_btn.set_text("Demo a correr" if self.demo else "Modo demo")
        self._toast("Simulação ligada — copiloto em marcha" if self.demo else "Simulação desligada", "info")

    def _toggle_hud(self):
        if self.hud and self.hud.winfo_exists():
            self.hud.close()
            return
        self.hud = HudWindow(self.root, on_close=self._hud_closed)
        if self.hud_click:
            self.hud.set_click_through(True)
        self.hud.update_live(self.live, self.route)
        self.hud_btn.set_text("HUD ativo · fechar")
        self.hud_btn.restyle(fill=T.mix(T.RAISE, T.GREEN, 0.22), fg=T.GREEN)
        self._hud_note("HUD fixado sobre o jogo (sempre no topo). Arraste para mover, ✕ para fechar.")
        self._toast("Rota adicionada ao jogo — HUD sempre no topo", "ok")

    def _hud_note(self, text):
        """A nota do HUD vive no painel de planeamento; noutras abas ja nao existe."""
        note = getattr(self, "hud_note", None)
        try:
            if note is not None and note.winfo_exists():
                note.configure(text=text)
        except tk.TclError:
            pass

    def _hud_closed(self):
        self.hud = None
        self.hud_btn.set_text("Adicionar ao jogo")
        self.hud_btn.restyle(fill=T.mix(T.PANEL, T.AMBER, 0.16), fg=T.AMBER2,
                             hover=T.mix(T.PANEL, T.AMBER, 0.26))
        self._hud_note("")

    def _open_save_dialog(self):
        """Abre a janela de implantacao da rota no save do jogo."""
        rota = []
        if self.route:
            rota = [p.get("name") or p.get("id") or "" for p in self.route.get("points", [])]
        dialog = getattr(self, "save_dialog", None)
        if dialog is not None:
            try:
                if dialog.winfo_exists():
                    dialog.lift()
                    dialog.focus_force()
                    return
            except tk.TclError:
                self.save_dialog = None
        self.save_dialog = SaveInjectionDialog(self.root, rota=rota,
                                               on_done=self._rota_implantada)

    def _rota_implantada(self, escrita):
        """Chamado quando a rota fica escrita no save do jogo."""
        self._toast("Rota implantada no save — abre o jogo no terminal certo", "ok")

    def _export(self):
        if not self.route:
            self._toast("Gere uma rota primeiro.", "err")
            return
        try:
            os.makedirs(EXPORT_DIR, exist_ok=True)
            r = self.route
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = os.path.join(EXPORT_DIR, f'{r["id"]}-{stamp}.txt')
            lines = [f"BUSBROUTE STUDIO | {r['title']}",
                     f"Serviço {r['id']} · {r['coach']['name']} · {fmt(r['total_km'], 1)} km",
                     f"Partida {r['depart']} · Chegada {r['arrive']}",
                     f"Condução {r['drive_human']} · {r['days']} dia(s) · {r['rest_stops']} descanso(s)",
                     "-" * 58]
            lines.append(f'{"HORA":<6}{"PARAGEM":<22}{"KM":>8}  {"PASSAGEIROS":>12}')
            for p in r["points"]:
                tag = {"origin": "EMBARQUE", "dest": "DESEMBARQUE"}.get(p["kind"], "paragem")
                pax = f'{p["pax_on"]}/{r["capacity"]}'
                lines.append(f'{p["arrive"]:<6}{p["name"][:21]:<22}{p["km_from_start"]:>8.0f}  {pax:>12}  {tag}')
            lines += ["-" * 58,
                      f'Receita {eur(r["revenue"])} · Custos {eur(r["costs_total"])} · Lucro {eur(r["profit"])}',
                      f'Passageiros {r["pax_total"]} · {r["capacity"]} lugares · XP {r["xp"]}']
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
            self._toast("Rota exportada para Documentos\\BusRoute Studio", "ok")
        except Exception as exc:
            self._toast(f"Não foi possível exportar: {exc}", "err")

    def _copy_route(self):
        """Copia um resumo legivel para colar no Discord ou num bloco de notas."""
        if not self.route:
            self._toast("Gere uma rota primeiro.", "err")
            return
        r = self.route
        lines = [f'{r["title"]}  ·  {r["id"]}',
                 f'{r["origin"]["name"]} -> {r["destination"]["name"]}',
                 f'{r["coach"]["name"]}  ·  {r["depart"]} -> {r["arrive"]}  ·  {fmt(r["total_km"], 1)} km',
                 f'{r["pax_total"]} passageiros  ·  {r["capacity"]} lugares  ·  {r["leg"]}']
        for p in r["points"]:
            lines.append(f'{p["arrive"]}  {p["name"]}  {p["km_from_start"]:.0f} km')
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append("\n".join(lines))
            self.root.update_idletasks()
            self._toast("Resumo da rota copiado", "ok")
        except tk.TclError as exc:
            self._toast(f"Não foi possível copiar: {exc}", "err")

    def _toggle_fullscreen(self):
        self._fullscreen = not self._fullscreen
        self.root.attributes("-fullscreen", self._fullscreen)

    def _toast(self, text, kind="ok"):
        Toast(self.root, text, kind)