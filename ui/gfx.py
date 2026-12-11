"""Motor grafico nativo (GDI+) para o BusRoute Studio.

O Tk 9.0 do Windows pinta o texto pelo backend GDI, que aplica antialiasing
sub-pixel: cada glifo ganha franjas azuis e laranja nas bordas, visiveis em
fundo escuro. As linhas e os icones saem ainda com 1 px duro, sem
antialiasing nenhum. Este modulo desenha por cima da janela com o GDI+
(System.Drawing, que faz parte do Windows), que suaviza texto e vetores em
tons de cinza.

Um processo PowerShell residente carrega o GDI+ uma vez e responde a
comandos por stdin/stdout:

    novo  <larg> <alt>                     cria a superficie ARGB do quadro
    txt   <b64> <px> <est> <rgb> <x> <y> <familia...>
    med   <b64> <px> <est> <familia...>     devolve a largura em pixeis
    forma <b64> <fill> <borda> <largura>      "M/L/C/A/Z" simplificado
    linha <x1> <y1> <x2> <y2> <rgb> <larg>
    circulo <cx> <cy> <raio> <fill> <borda> <larg>
    pin   <x> <y>                          posicao da superficie no quadro
    img                                    devolve o quadro em PNG

As superficies do Tk usam "alpha": a superficie compoe-se sobre o que a
janela já desenhou, por isso os cartoes e os fundos continuam a ser Tk.
Qualquer falha (sem PowerShell, sem GDI+, Tk sem imagens) desliga o modulo:
`DISPOE` fica False e a interface volta ao desenho normal do Tk, sem
mensagens de erro para o utilizador.
"""
from __future__ import annotations

import atexit
import base64
import os
import subprocess
import sys
import threading
import tkinter as _tk

DISPOE = False
_DEPURA = bool(os.environ.get("BRS_GFX_DEBUG"))


def _registo(msg):
    """Diagnostico opcional (BRS_GFX_DEBUG=1), para investigar o exe."""
    if not _DEPURA:
        return
    try:
        import tempfile
        with open(os.path.join(tempfile.gettempdir(), "brs_gfx_debug.txt"),
                  "a", encoding="utf-8") as ficheiro:
            ficheiro.write(msg + "\n")
    except Exception:
        pass
_lock = threading.RLock()
_proc = None
_raiz = None
_texto = {}
_icones = {}

_SCRIPT = r"""
param()
Add-Type -AssemblyName System.Drawing
[Console]::OutputEncoding = [Text.Encoding]::UTF8
[Console]::InputEncoding = [Text.Encoding]::UTF8
Add-Type -TypeDefinition @"
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;

public static class BrsGfx
{
    static Bitmap bmp;
    static Graphics g;
    static int larg, alt, offX, offY;

    public static void Novo(int w, int h)
    {
        if (bmp != null) { g.Dispose(); bmp.Dispose(); }
        bmp = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
        g = Graphics.FromImage(bmp);
        g.Clear(Color.Transparent);
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        larg = w; alt = h; offX = 0; offY = 0;
    }

    public static void Mesa(int x, int y) { offX = x; offY = y; }
    public static int Ox() { return offX; }
    public static int Oy() { return offY; }

    static FontStyle Estilo(int est)
    {
        if (est == 1) return FontStyle.Bold;
        if (est == 2) return FontStyle.Italic;
        if (est == 3) return FontStyle.Bold | FontStyle.Italic;
        return FontStyle.Regular;
    }

    static SolidBrush Cor(int rgb)
    {
        // alfa embutido em AARRGGBB (usado nos halos dos icones): valores
        // so-RGB (sem byte de alfa) continuam opacos, como sempre.
        int a = (rgb >> 24) & 255;
        if (a == 0) a = 255;
        return new SolidBrush(Color.FromArgb(a, (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255));
    }

    static float F(string t)
    {
        return float.Parse(t, System.Globalization.CultureInfo.InvariantCulture);
    }

    static void Caminho(GraphicsPath p, string d)
    {
        // Mini-SVG: M x y | L x y | C x1 y1 x2 y2 x y | A raio | Z  (coordenadas em px)
        p.Reset();
        string[] tk = d.Split(' ');
        int i = 0;
        float px = 0f, py = 0f, inicioX = 0f, inicioY = 0f;
        while (i < tk.Length)
        {
            string cmd = tk[i++];
            if (cmd == "M") { px = F(tk[i++]); py = F(tk[i++]); inicioX = px; inicioY = py; p.StartFigure(); }
            else if (cmd == "L") { float nx = F(tk[i++]); float ny = F(tk[i++]); p.AddLine(px, py, nx, ny); px = nx; py = ny; }
            else if (cmd == "C")
            {
                float x1 = F(tk[i++]), y1 = F(tk[i++]);
                float x2 = F(tk[i++]), y2 = F(tk[i++]);
                float x = F(tk[i++]), y = F(tk[i++]);
                p.AddBezier(px, py, x1, y1, x2, y2, x, y);
                px = x; py = y;
            }
            else if (cmd == "A")
            {
                float r = F(tk[i++]);
                p.StartFigure();          // circulo solto: não liga ao ponto anterior
                p.AddArc(px - r, py - r, r * 2f, r * 2f, 0f, 360f);
            }
            else if (cmd == "Z") { p.CloseFigure(); px = inicioX; py = inicioY; }
        }
    }

    public static int CorUnsigned(string hex)
    {
        if (string.IsNullOrEmpty(hex) || hex[0] == '-') return -1;   // "sem cor"
        int v = 0;
        int n = 0;
        for (int k = 0; k < hex.Length; k++)
        {
            char ch = hex[k];
            int digito = (ch >= '0' && ch <= '9') ? ch - '0' : (ch >= 'a' && ch <= 'f') ? ch - 'a' + 10 : (ch >= 'A' && ch <= 'F') ? ch - 'A' + 10 : -1;
            if (digito < 0) continue;
            v = v * 16 + digito; n++;
            if (n >= 6) break;
        }
        return v;
    }
    public static int Medir(string txt, string fam, float px, int est)
    {
        using (Font f = new Font(fam, px, Estilo(est), GraphicsUnit.Pixel))
        {
            string med = g.MeasureString(txt, f, PointF.Empty, StringFormat.GenericTypographic).ToString();
            float wd = g.MeasureString(txt, f, PointF.Empty, StringFormat.GenericTypographic).Width;
            return (int)Math.Ceiling(wd);
        }
    }

    public static void Texto(string txt, string fam, float px, int est, int rgb, float x, float y)
    {
        using (Font f = new Font(fam, px, Estilo(est), GraphicsUnit.Pixel))
        using (SolidBrush b = Cor(rgb))
        {
            StringFormat sf = (StringFormat)StringFormat.GenericTypographic.Clone();
            sf.FormatFlags |= StringFormatFlags.NoWrap | StringFormatFlags.NoClip | StringFormatFlags.MeasureTrailingSpaces;
            g.DrawString(txt, f, b, new PointF(x, y), sf);
        }
    }

    public static void Forma(string d, int fill, int borda, float largura)
    {
        using (GraphicsPath p = new GraphicsPath())
        {
            Caminho(p, d);
            p.FillMode = FillMode.Winding;
            if (fill >= 0) { using (SolidBrush b = Cor(fill)) g.FillPath(b, p); }
            if (borda >= 0 && largura > 0f)
            {
                using (Pen pen = new Pen(Cor(borda), largura))
                {
                    pen.StartCap = LineCap.Round; pen.EndCap = LineCap.Round;
                    pen.LineJoin = LineJoin.Round;
                    g.DrawPath(pen, p);
                }
            }
        }
    }

    public static void FormaEscalada(string d, float escala, float cx, float cy,
                                     int fill, int borda, float largura)
    {
        Matrix antes = g.Transform;
        try
        {
            using (Matrix m = new Matrix())
            {
                m.Translate(cx, cy, MatrixOrder.Append);
                m.Scale(escala, escala, MatrixOrder.Append);
                g.Transform = m;
                Forma(d, fill, borda, largura);
            }
        }
        finally
        {
            g.Transform = antes;
        }
    }

    public static void Linha(float x1, float y1, float x2, float y2, int rgb, float largura)
    {
        using (Pen pen = new Pen(Cor(rgb), largura))
        {
            pen.StartCap = LineCap.Round; pen.EndCap = LineCap.Round;
            g.DrawLine(pen, x1, y1, x2, y2);
        }
    }

    public static void Circulo(float cx, float cy, float r, int fill, int borda, float largura)
    {
        if (fill >= 0) { using (SolidBrush b = Cor(fill)) g.FillEllipse(b, cx - r, cy - r, r * 2, r * 2); }
        if (borda >= 0 && largura > 0f) { using (Pen pen = new Pen(Cor(borda), largura)) g.DrawEllipse(pen, cx - r, cy - r, r * 2, r * 2); }
    }

    public static byte[] Enviar()
    {
        if (bmp == null) return new byte[0];
        using (MemoryStream ms = new MemoryStream())
        {
            bmp.Save(ms, ImageFormat.Png);
            return ms.ToArray();
        }
    }
}
"@ -ReferencedAssemblies System.Drawing
while ($true)
{
    $l = [Console]::In.ReadLine()
    if ($null -eq $l -or $l -eq "exit") { break }
    try
    {
        $p = @($l.Trim() -split " ")
        $op = $p[0]
        if ($op -eq "dbg")
        {
            $t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1]))
            $r1 = [BrsGfx]::CorUnsigned($p[5])
            "dbg v=$r1 campos=" + $p.Length
        }
        if ($op -eq "novo") { [BrsGfx]::Novo([int]$p[1], [int]$p[2]); "ok" }
        elseif ($op -eq "pin") { [BrsGfx]::Mesa([int]$p[1], [int]$p[2]); "ok" }
        elseif ($op -eq "med")
        {
            $t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1]))
            "med " + [BrsGfx]::Medir($t, ([string]::Join(" ", $p[4..($p.Length-1)])), [float]$p[2], [int]$p[3])
        }
        elseif ($op -eq "txt")
        {
            $t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1]))
            # campos: txt <b64> <px> <est> <rgb> <x> <y> <familia...>
            $rgb = [BrsGfx]::CorUnsigned($p[4])
            [BrsGfx]::Texto($t, ([string]::Join(" ", $p[7..($p.Length-1)])), [float]$p[2], [int]$p[3], $rgb, [float]$p[5], [float]$p[6])
            "ok"
        }
        elseif ($op -eq "escala")
        {
            $d = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1]))
            $fill = [BrsGfx]::CorUnsigned($p[5])
            $borda = [BrsGfx]::CorUnsigned($p[6])
            [BrsGfx]::FormaEscalada($d, $p[2], $p[3], $p[4], $fill, $borda, $p[7])
            "ok"
        }
        elseif ($op -eq "forma")
        {
            $d = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1]))
            $fill = [BrsGfx]::CorUnsigned($p[2])
            $borda = [BrsGfx]::CorUnsigned($p[3])
            [BrsGfx]::Forma($d, $fill, $borda, [float]$p[4])
            "ok"
        }
        elseif ($op -eq "linha")
        {
            $c = [BrsGfx]::CorUnsigned($p[5])
            [BrsGfx]::Linha([float]$p[1], [float]$p[2], [float]$p[3], [float]$p[4], $c, [float]$p[6])
            "ok"
        }
        elseif ($op -eq "circulo")
        {
            $fill = [BrsGfx]::CorUnsigned($p[4])
            $borda = [BrsGfx]::CorUnsigned($p[5])
            [BrsGfx]::Circulo([float]$p[1], [float]$p[2], [float]$p[3], $fill, $borda, [float]$p[6])
            "ok"
        }
        elseif ($op -eq "img")
        {
            $b = [BrsGfx]::Enviar()
            "img " + $b.Length
            [Console]::Out.Flush()
            $o = [Console]::OpenStandardOutput()
            $o.Write($b, 0, $b.Length)
            $o.Flush()
        }
        else { "erro comando " + $op }
    }
    catch
    {
        "erro " + $_.Exception.Message
    }
}
"""


def _arrancar():
    """Sobe o processo residente. Devolve True se o GDI+ responder."""
    global _proc, DISPOE
    if _proc is not None and _proc.poll() is None:
        return True
    flags = 0x08000000                                   # CREATE_NO_WINDOW
    try:
        _proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", _SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=flags)
    except Exception as exc:
        _proc = None
        DISPOE = False
        _registo("sem powershell: %r" % (exc,))
        return False
    try:
        _pedir("novo 4 4")
        _pedir("pin 0 0")
    except Exception:
        DISPOE = False
        return False
    DISPOE = True
    _registo("motor pronto")
    atexit.register(fechar)
    return True


def iniciar(raiz):
    """Liga o motor grafico a um Tk. Seguro: nunca lanca excecoes.

    O arranque do PowerShell carrega o GDI+ em ~1,5 s, por isso decorre num fio
    de fundo: a janela abre logo e o primeiro quadro chega quando estiver
    pronto (a interface desenha-se normalmente até la).
    """
    global _raiz
    if raiz is None:
        raiz = getattr(_tk, "_default_root", None)
    if raiz is not None:
        _raiz = raiz
    try:
        espera = getattr(raiz, "after", None)
        if espera is not None:
            espera(10, _arrancar_async)
            return True
        return _arrancar()
    except Exception:
        return False


def _arrancar_async():
    def corre():
        try:
            _arrancar()
        except Exception as exc:                      # pragma: no cover
            global DISPOE
            DISPOE = False
            if _DEPURA:
                print("gfx: falha ao arrancar:", exc, file=sys.stderr)
    try:
        threading.Thread(target=corre, daemon=True).start()
    except Exception:
        pass


def pronto():
    return DISPOE


def _pedir(linha):
    """Envia um comando e devolve a primeira linha de resposta."""
    proc = _proc
    if proc is None or proc.poll() is not None:
        raise OSError("motor grafico parado")
    proc.stdin.write((linha + "\n").encode("utf-8"))
    proc.stdin.flush()
    resp = proc.stdout.readline().decode("utf-8", "replace").strip()
    if not resp:
        raise OSError("motor grafico sem resposta")
    if resp.startswith("erro"):
        raise OSError(resp)
    return resp


def _pedir_lote(linhas):
    """Envia N comandos de uma vez e le N respostas.

    A ida-e-volta por comando custava dezenas de ms no Windows (tubo + o
    PowerShell a acordar a cada readline): uma foto com 40 comandos levava
    0,3 a 1,8 s. Em lote, o custo e um unico ciclo de escrita+leitura.
    """
    proc = _proc
    if proc is None or proc.poll() is not None:
        raise OSError("motor grafico parado")
    proc.stdin.write(("\n".join(linhas) + "\n").encode("utf-8"))
    proc.stdin.flush()
    resps = []
    for _ in linhas:
        resp = proc.stdout.readline().decode("utf-8", "replace").strip()
        if not resp:
            raise OSError("motor grafico sem resposta")
        if resp.startswith("erro"):
            raise OSError(resp)
        resps.append(resp)
    return resps


def _quadro(png):
    """Data URL de um PNG (o Tk aceita isto em PhotoImage)."""
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def _b64(texto):
    return base64.b64encode(texto.encode("utf-8")).decode("ascii")


def medir(texto, familia, px, est=0):
    """Largura em pixeis de uma frase (cache: e chamado no layout).

    Devolve 0 quando o motor ainda não esta pronto; nesse caso quem chama usa
    a medida do Tk como aproximacao.
    """
    chave = (texto, familia, px, est)
    guardado = _texto.get(chave)
    if guardado is not None:
        return guardado
    if not DISPOE:
        return 0
    try:
        with _lock:
            resp = _pedir("med %s %d %d %s" % (_b64(texto), px, est, familia))
        larg = int(resp.split(" ")[1])
    except Exception as exc:
        _registo("med falhou: %r" % (exc,))
        return 0
    _texto[chave] = larg
    return larg


# Icones do GDI+ em mini-SVG: grelha de 20 px com o centro em 0,0. "M x y"
# move, "L x y" linha, "C x1 y1 x2 y2 x y" curva e "A raio" um circulo cheio
# (contorno) centrado no ponto actual. Tudo o resto e ignorado pelo motor.
_ICONES = {
    # autocarro: caixa com cantos suaves, linha do para-brisas, porta central
    # e rodas a meio sair da caixa (le-se como vista frontal do coach)
    "bus": ("M -5.6 -7.2 L 5.6 -7.2 C 7.2 -7.2 8 -6.4 8 -4.8 L 8 2.2 "
            "C 8 3.9 7.2 4.6 5.6 4.6 L -5.6 4.6 C -7.2 4.6 -8 3.9 -8 2.2 "
            "L -8 -4.8 C -8 -6.4 -7.2 -7.2 -5.6 -7.2 Z "
            "M -7.2 -1.6 L 7.2 -1.6 M 0 -1.6 L 0 4.6 "
            "M -4.6 4.6 A 1.7 M 4.6 4.6 A 1.7"),
    # camiao: caixa arredondada atras, cabine com inclinacao do para-brisas
    "truck": ("M -1.4 -6.6 L -7.2 -6.6 C -8.3 -6.6 -9 -5.9 -9 -4.8 L -9 1 "
              "C -9 2 -8.5 2.8 -7.5 2.8 L -1.4 2.8 Z "
              "M 1 -3 L 5.8 -3 C 7.2 -3 8.4 -2.2 9 -0.9 L 9.6 0.8 L 9.6 1.6 "
              "C 9.6 2.3 9.1 2.8 8.4 2.8 L 1 2.8 Z "
              "M -5.4 2.8 A 1.7 M 5.4 2.8 A 1.7"),
    # globo: circulo, equador, elipse vertical e meridiano central
    "globe": ("M 0 0 A 7.2 M -7.2 0 L 7.2 0 M 0 -7.2 L 0 7.2 "
              "M 0 -7.2 C -5 -7.2 -5 7.2 0 7.2 M 0 -7.2 C 5 -7.2 5 7.2 0 7.2"),
    # radio: ponto central com dois arcos de sinal de cada lado
    "radio": ("M 0 0 A 1.9 "
              "M -3.4 -3.6 C -6.4 -1.4 -6.4 1.4 -3.4 3.6 "
              "M 3.4 -3.6 C 6.4 -1.4 6.4 1.4 3.4 3.6 "
              "M -6 -6.2 C -10.6 -2.4 -10.6 2.4 -6 6.2 "
              "M 6 -6.2 C 10.6 -2.4 10.6 2.4 6 6.2"),
    # trofeu: taça arredondada, asas, pé e base
    "trophy": ("M -5.4 -7.4 L 5.4 -7.4 "
               "M -5.4 -7.4 L -5.4 -3.2 C -5.4 -0.2 -3 2.2 0 2.2 "
               "C 3 2.2 5.4 -0.2 5.4 -3.2 L 5.4 -7.4 "
               "M -5.4 -5.6 C -8.8 -5.6 -8.8 -1.2 -5.2 -1.2 "
               "M 5.4 -5.6 C 8.8 -5.6 8.8 -1.2 5.2 -1.2 "
               "M 0 2.2 L 0 4.6 M -4.4 7 L 4.4 7"),
    # carro: silhueta lateral com teto curvo, janela e rodas
    "car": ("M -7.6 -1.6 C -7.6 -2.5 -7 -3 -6.1 -3 L -5.2 -3 "
            "C -4.6 -4.9 -3.4 -5.8 -1.6 -5.8 L 1.8 -5.8 "
            "C 3.4 -5.8 4.6 -5 5.3 -3.4 L 5.9 -3 C 6.9 -3 7.6 -2.4 7.6 -1.5 "
            "L 7.6 1.2 C 7.6 2 7.2 2.4 6.4 2.4 L -6.4 2.4 "
            "C -7.2 2.4 -7.6 2 -7.6 1.2 Z "
            "M -4.4 -3 L 4.6 -3 M -4.4 2.4 A 1.6 M 4.4 2.4 A 1.6"),
    # pino de mapa: cabeca com furo e pua
    "pin": "M 0 -6.6 A 3.3 M 0 -6.6 A 1.2 M 0 -3.3 L 0 4.6",
    "check": "M -6.6 0.3 L -2.2 4.7 L 6.6 -4.6",
    "clock": ("M 0 0 A 7 M 0 -3.6 L 0 0.4 L 3.2 2.6"),
    "swap": ("M -2.4 -6.4 L -2.4 6.4 M 2.4 -6.4 L 2.4 6.4 M -6.2 -2.4 L -2.4 -6.4 L 1.6 -2.4 "
             "M 6.2 2.4 L 2.4 6.4 L -1.6 2.4"),
    # "Frota & ajustes": engrenagem de verdade - aro, eixo e 8 dentes radiais
    "gear": ("M 0 0 A 6.6 M 0 0 A 2.6 "
             "M 6.6 0 L 9.2 0 M -6.6 0 L -9.2 0 M 0 6.6 L 0 9.2 M 0 -6.6 L 0 -9.2 "
             "M 4.67 4.67 L 6.51 6.51 M -4.67 4.67 L -6.51 6.51 "
             "M 4.67 -4.67 L 6.51 -6.51 M -4.67 -4.67 L -6.51 -6.51"),
}
_icones_cache = {}


def foto_icone(nome, cor, tamanho=18, halo=None, halo_larg=0.0):
    """Fotograma do icone (traco suavizado) ou None se ainda não ha motor.

    ``halo`` e uma cor AARRGGBB por baixo do traco, com o traco mais largo:
    e o brilho dos icones ativos (o chamador anima a intensidade variando
    o alfa e a largura).
    """
    chave = (nome, _hex(cor), tamanho, _hex(halo) if halo else None, halo_larg)
    guardado = _icones_cache.get(chave)
    if guardado is not None:
        return guardado
    if not DISPOE:
        return None
    largura = 1.6
    if isinstance(nome, (list, tuple)):
        # (desenho, largura_do_traco) - icones proprios de outros modulos
        desenho, largura = nome
    else:
        desenho = _ICONES.get(nome)
    if desenho is None:
        return None
    margem = 2 + (int(halo_larg) if halo else 0)
    lado = int(tamanho) + margem * 2
    escala = tamanho / 20.0
    itens = []
    if halo:
        itens.append(("escala", desenho, escala, lado / 2.0, lado / 2.0,
                      None, _hex(halo), largura + halo_larg))
    itens.append(("escala", desenho, escala, lado / 2.0, lado / 2.0,
                  None, _hex(cor), largura))
    foto = gerar_quadro(itens, lado, lado)
    if foto is not None:
        _icones_cache[chave] = foto
    return foto


_fotos = {}


def foto_texto(texto, familia, px, est, cor):
    """Fotograma de uma linha de texto (alinhado a esquerda), com cache."""
    chave = (texto, familia, px, est, _hex(cor))
    guardado = _fotos.get(chave)
    if guardado is not None:
        return guardado
    if not DISPOE:
        return None
    foto = quadro_texto(texto, familia, px, est, cor)
    if foto is None:
        return None
    _fotos[chave] = foto[0]
    return foto[0]


def quadro_texto(texto, familia, px, est, rgb, desfase_y=0, margem=6):
    """Superficie só com uma linha de texto antialiased.

    Devolve (foto, largura, altura) com a linha de base já alinhada ao Tk:
    x = 0, y = 0 e o canto superior esquerdo do glifo.
    """
    if not DISPOE:
        return None
    desfase_y = int(desfase_y)
    larg = medir(texto, familia, px, est) or (len(texto) * px)
    larg = int(larg + margem * 2)
    alt = int(round(px * 1.62)) + margem * 2
    itens = [("txt", texto, familia, px, est, _hex(rgb), margem, margem + desfase_y)]
    foto = gerar_quadro(itens, larg, alt)
    if foto is None:
        return None
    return foto, larg, alt


def gerar_quadro(itens, larg, alt):
    """Desenha uma lista de itens numa superficie e devolve o PNG.

    Item: ("txt", texto, familia, px, est, rgb, x, y)
          ("linha", x1, y1, x2, y2, rgb, largura)
          ("circulo", cx, cy, r, rgb_fill, rgb_borda, largura)
          ("forma", desenho, rgb_fill, rgb_borda, largura)
    Cores em "#rrggbb" (ou -1 para "sem cor").
    """
    if not DISPOE:
        return None
    with _lock:
        try:
            linhas = ["novo %d %d" % (int(larg), int(alt))]
            for it in itens:
                tipo = it[0]
                if tipo == "txt":
                    _, texto, familia, px, est, rgb, x, y = it
                    linhas.append("txt %s %d %d %s %d %d %s" % (
                        _b64(texto), px, est, _hex(rgb), int(x), int(y), familia))
                elif tipo == "linha":
                    _, x1, y1, x2, y2, rgb, largura = it
                    linhas.append("linha %d %d %d %d %s %d" % (
                        int(x1), int(y1), int(x2), int(y2), _hex(rgb), _larg(largura)))
                elif tipo == "circulo":
                    _, cx, cy, r, cheio, borda, largura = it
                    linhas.append("circulo %d %d %d %s %s %d" % (
                        int(cx), int(cy), int(r), _hex(cheio), _hex(borda), _larg(largura)))
                elif tipo == "escala":
                    _, desenho, escala, cx, cy, cheio, borda, largura = it
                    linhas.append("escala %s %.5f %d %d %s %s %d" % (
                        _b64(desenho), float(escala), int(cx), int(cy),
                        _hex(cheio), _hex(borda), _larg(largura)))
                elif tipo == "forma":
                    _, desenho, cheio, borda, largura = it
                    linhas.append("forma %s %s %s %d" % (
                        _b64(desenho), _hex(cheio), _hex(borda), _larg(largura)))
            linhas.append("img")
            resps = _pedir_lote(linhas)
            resp = resps[-1]
            tamanho = int(resp.split(" ")[1])
            dados = _ler(tamanho)
        except Exception:
            return None
    try:
        return _foto(dados)
    except Exception:
        return None


def _foto(png):
    """PhotoImage a partir dos bytes PNG (o Tk aceita base64 simples).

    A raiz passa a ser o interprete que usa o motor; como só ha um Tk por
    processo, uma imagem criada antes de "iniciar" continua valida.
    """
    raiz = _raiz or getattr(_tk, "_default_root", None)
    if raiz is None:
        return None
    _raiz_ref = raiz if _raiz is None else _raiz
    foto = _tk.PhotoImage(master=raiz, data=base64.b64encode(png).decode("ascii"))
    return foto


def _ler(n):
    partes = []
    falta = n
    while falta > 0:
        pedaco = _proc.stdout.read(min(falta, 65536))
        if not pedaco:
            raise OSError("motor grafico terminou a meio")
        partes.append(pedaco)
        falta -= len(pedaco)
    return b"".join(partes)


def _hex(cor):
    if cor is None or cor == "" or cor is False:
        return "-1"
    if isinstance(cor, int):
        return "%08x" % (cor & 0xFFFFFFFF) if cor > 0xFFFFFF else "%06x" % (cor & 0xFFFFFF)
    s = str(cor).lstrip("#").lower()
    return s[:8] if len(s) >= 8 else s


def _larg(v):
    return max(1, int(round(v)))


def fechar():
    global _proc
    proc, _proc = _proc, None
    if proc is None:
        return
    try:
        proc.stdin.write(b"exit\n")
        proc.stdin.flush()
    except Exception:
        pass
    try:
        proc.wait(timeout=2)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
