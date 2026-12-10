# Esquadra de interface — BusRoute Studio

Guia de trabalho para os agentes que mexem na interface gráfica. O objetivo é
simples: qualquer agente que abra este ficheiro produz o mesmo tipo de ecrã, com
os mesmos tokens, os mesmos estados e o mesmo cuidado. Sem isto, cada agente
inventa um cinzento diferente.

## 1. Regras que não se negociam

1. **Zero cores escritas à mão.** Tudo vem de `ui/theme.py` (`T.BG`, `T.PANEL`,
   `T.LINE`, `T.TXT`, `T.MUTED`, `T.AMBER`, `T.ON_ACCENT`, ...). A única exceção
   é `ui/basemap.py` e as cores do mapa, que são um mundo à parte.
2. **Paridade claro/escuro.** O tema é trocado em execução e a janela é
   reconstruída. Se um widget só fica bem no escuro, está mal. Para "levantar"
   uma cor usa `T.mix(cor, "#ffffff", t)` — em tema claro o `mix` inverte para
   preto sozinho — ou `T.lighten`/`T.darken`.
3. **Texto sobre acento é sempre `T.ON_ACCENT`**, nunca `#12151b`.
4. **Nada de valores por omissão que leiam `T.*` na assinatura da função**
   (`def f(cor=T.AMBER)` congela a cor do tema ao importar). Usa `cor=None` e
   resolve dentro: `cor = cor or T.AMBER`.
5. **Não bloquear a thread do Tk.** I/O, rede e ficheiros grandes vão para fios;
   a UI atualiza com `after`. Nada de `time.sleep` ou `readline` à espera.
6. **Sem `grab_set` nos diálogos** — neste Tk 9/Windows rebenta o processo ao
   destruir a janela. Modalidade = `transient` + foco + fechar com Esc.
7. **Não partir APIs.** `AppWindow`, `ChoiceDialog`, `RBtn`, `Pill`, `ComboButton`
   são usados por vários ficheiros; mudanças de assinatura exigem atualizar todos
   os chamadores no mesmo commit.
8. **Sem dependências novas.** Tkinter e a biblioteca padrão, só.

## 2. Tokens do sistema

| Grupo | Tokens | Uso |
| --- | --- | --- |
| Fundos | `BG`, `PANEL`, `PANEL2`, `SIDEBAR`, `RAISE` | fundo da janela, cartões, superfícies suaves, barra lateral, hover |
| Linhas | `LINE`, `LINE2` | bordas de 1 px e separadores |
| Texto | `TXT`, `MUTED`, `DIM` | principal, secundário, terciário/legenda |
| Acento | `AMBER`, `AMBER2`, `ON_ACCENT` | ação primária, hover do acento, texto sobre acento |
| Semânticas | `CYAN`, `GREEN`, `ORANGE`, `VIOLET`, `RED` | info, sucesso, aviso, destaque, erro |

Tipografia: `Segoe UI` para texto, `Cascadia Mono` para números/valores
(`T.font` / `T.mono_font`). Escala usada na app: 7.2 legenda de secção, 8–8.6
auxiliar, 9.5–10.5 corpo, 12 subtítulo, 16–20 título. Peso `bold` só em títulos,
valores e ações.

Espaçamento: múltiplos de 2 (2, 4, 6, 8, 12, 16, 22, 26). Cantos: 6 (chips), 8–10
(botões/campos), 12–16 (cartões e janelas).

## 3. Estados obrigatórios

Todo o controlo tem de responder a: **repouso, hover, pressionado, foco,
desativado**. Toda a lista/ecrã tem de ter: **vazio** (texto + ação), **a
carregar** (texto curto, nunca spinner que trava) e **erro** (o que falhou e o
que fazer). Se um destes estados não existe, o componente ainda não está pronto.

## 4. Movimento

Transições entre 120 e 180 ms, uma propriedade de cada vez (cor ou posição).
Nada de animações em cadeia, nada acima de 250 ms. O hover de um botão sente-se;
não se espera por ele.

## 5. Acessibilidade e teclado

- Contraste mínimo 4.5:1 para texto normal; usa `T.TXT`/`T.MUTED`, evita `T.DIM`
  para texto importante.
- Setas para navegar listas, `Enter` para escolher, `Esc` para fechar, `Tab` para
  percorrer campos. Nenhuma ação essencial depende do rato.
- Alvos de clique com pelo menos 30 px de altura em botões e 44 px em linhas de lista.
- Texto de ajuda em vez de ícones crípticos: "Trocar origem e destino" > "⇅".

## 6. Papéis e ficheiros

| Agente | É dono de | Nunca toca em |
| --- | --- | --- |
| `agente-tokens` | `ui/theme.py` | widgets e ecrãs |
| `agente-componentes` | `ui/widgets.py` | `appwindow.py`, vistas |
| `agente-ecras` | `ui/appwindow.py`, `ui/savedialog.py`, `ui/achievementsview.py`, `ui/truckview.py`, `ui/mapdialog.py`, `ui/hudwindow.py` | `ui/widgets.py`, `theme.py` |
| `agente-revisao` | nada (só lê) | qualquer escrita |
| `agente-qualidade` | `tests/`, scripts de fumo | código de produto |

Um ficheiro tem um dono de cada vez. Se dois agentes precisam do mesmo ficheiro,
o segundo espera e recebe o trabalho do primeiro como base.

## 7. Briefing de um agente (modelo)

```
Papel: agente-componentes
Objetivo: (uma frase, verificável)
Ficheiros: (lista fechada)
Contexto: lê docs/agentes-ui.md e ui/theme.py antes de editar.
Restrições: tokens só; paridade claro/escuro; APIs estáveis; sem dependências.
Feito quando: (checklist)
Relatório: escreve relatorios/<agente>-<tema>.md com o que mudou e o que ficou por fazer.
```

## 8. Definição de pronto

- [ ] `python -m compileall -q ui` sem erros.
- [ ] Nenhuma cor literal nova em `ui/` (fora de `basemap.py`/mapa).
- [ ] O ecrã abre nos quatro temas: `midnight`, `grafite`, `aurora`, `areia`.
- [ ] Hover, foco, desativado e vazio existem e são visíveis.
- [ ] Teclado: setas + Enter + Esc onde há lista; Tab onde há formulário.
- [ ] Nada bloqueia a thread do Tk (sem `sleep`, sem I/O síncrono novo).
- [ ] Relatório curto no fim, com o que mudou e o que ficou em aberto.

## 9. Anti-padrões (o que deu mau resultado antes)

- Reescrever o ficheiro inteiro quando bastava um bloco — perde-se o contexto e
  aparecem regressões invisíveis.
- Inventar cores "quase iguais" em vez de usar `T.mix`.
- Emojis como ícones de interface; a app usa glifos simples (`⌕`, `✕`, `⇅`, `◐`).
- Animação em tudo: o resultado parece lento, não moderno.
- Deixar o tema claro com caixas pretas por causa de um `bg=T.PANEL` congelado.
- Correr a app completa para "ver" a interface: usa o script de fumo que imprime
  cores e geometria (`smoke_cor.py`), e só depois olha com os olhos.

## 10. Problemas conhecidos (não gastar tempo a "corrigir" à toa)

- Tk 9/Windows: destruir um `Toplevel` dentro de um callback pode dar *access
  violation*. A app contorna com `withdraw` + `after_idle`; os testes de UI ainda
  falham de forma intermitente por isto.
- O mapa (`basemap.py`) mantém a paleta escura em todos os temas: é um mapa, não
  um painel da aplicação.
- Permission denied ou "sandbox": não há aqui; o ambiente tem acesso total.
