# Agente-ecrãs — ritmo, estados vazios e tema claro

Âmbito: `ui/appwindow.py`, `ui/savedialog.py`, `ui/achievementsview.py`, `ui/truckview.py`, `ui/mapdialog.py`, `ui/hudwindow.py`. Sem commits e sem alterações em `ui/theme.py` nem em `ui/widgets.py` (ficheiro de outro agente).

## O que mudou

### Cabeçalho com contexto da viagem (`ui/appwindow.py`)
- `_header_text()` (appwindow.py:931) monta `Origem → Destino · N paragens · N km` a partir das cidades e do `route`, com `direto`/`1 paragem`/`N paragens`; nas outras abas mantém a descrição de `VIEW_META`.
- O subtítulo passa a ser atualizado em `_set_view` (appwindow.py:952), `_sync_combos` e `_render_route` (appwindow.py:1721), em vez de ficar com a frase inicial para sempre.
- O botão do HUD no cabeçalho deixou de ser uma pílula igual às outras: é tonal (`T.mix(T.PANEL, T.AMBER, 0.16)`, hover 0.26, texto `T.AMBER2`, appwindow.py:852).

### Painel de planeamento
- Ritmo único: 8 px entre rótulo e campo, 12 px entre grupos, 16 px nas margens do cartão; `form` com `padx/pady=16` (appwindow.py:993) e o cartão TRAJETO reconstruído com cabeçalho + origem/destino + separador de troca (appwindow.py:1009).
- Fim das etiquetas duplicadas: o resumo `direto`/`N paragens` do cartão vem de `_update_trajeto()` (appwindow.py:1390), chamado por `_sync_combos`, `_sync_stop_state` e `_render_route` — antes ficava preso no valor da última geração.
- A contagem de paragens deixou de aparecer quatro vezes: saiu do botão (appwindow.py:1048) e do subtítulo do mapa (appwindow.py:1725); vive no cabeçalho e no cartão TRAJETO.
- Estado vazio das paragens: cartão com “Sem paragens — a rota vai direta” e o botão “Escolher paragens” (appwindow.py:1061). Com paragens, o cartão desaparece e entram os chips; sem paragens, a linha do botão/“Limpar” é escondida por `_sync_stop_state()` (appwindow.py:1481), preservando a ordem do `pack` (`before=`/`after=`).
- Chips `_StopChip` (appwindow.py:277): pílula de 28 px, texto a 10 px, alvo do ✕ com 24 px, hover por zona (só o ✕ fica vermelho), clique em qualquer ponto remove, Enter/espaço e anel de foco para teclado. A contagem continua a ser exatamente a dos filhos de `stops_chips` (os testes dependem disso).
- Um único primário: `Gerar rota` a `T.AMBER`/`T.ON_ACCENT` (appwindow.py:1120). `Surpreenda-me`, `Guardar`, `Exportar` e `Copiar` são discretos (preenchimento 3–16 %, contorno `T.LINE`/`T.LINE2`, texto `T.MUTED`/`T.AMBER2`) (appwindow.py:1124, 1261).
- O formulário passou a rolar com o botão primário fixo no fundo (appwindow.py:997-1011). Motivo: com o ritmo novo pedia 879 px e a 850 px o `pack` simplesmente não mapeava o “Gerar rota” (o ficheiro original já pedia 826 px e tinha o mesmo defeito). O rodapé reserva 88 px e os campos ficam com 601 px; a roda do rato é encaminhada para a coluna em `_wheel_form()` (appwindow.py:903), porque o `ScrollFrame` só ouve o evento no próprio frame e os campos cobrem-no.

### Barra lateral
- Margens alinhadas em 16 px: marca (appwindow.py:668), navegação (686), DLC (706) e rodapé (702).
- Ritmo de 48 px por linha (44 do item + 2+2, appwindow.py:685) e o rodapé usa o mesmo compasso; as três linhas de estado ficam com 4 px de respiro (appwindow.py:766).
- Botão de tema `ThemeButton` (appwindow.py:239): miniatura de 40 px com os três círculos de `T.swatch()`, texto alinhado à esquerda a 76 px (a 232 px de largura o nome ficava a 73 px dos círculos), `ThemeButton` em `pack(fill="x")` (appwindow.py:730).

### Outras vistas e diálogos
- `ui/mapdialog.py`: a janela, o cabeçalho, a barra de procura e o rodapé passaram a `T.BG` (mapdialog.py:35); as margens externas ficaram em 22 px (46, 54, 68, 78). O mapa mantém a paleta própria (`basemap.BG`).
- `ui/savedialog.py`: margens externas de 22 px e 16 px no topo/rodapé (76, 85, 113, 232); removido o `grab_set` (savedialog.py:93) — o diálogo continua modal por `transient` + foco, e o grab do Tk 9 no Windows rebentava ao fechar.
- `ui/achievementsview.py`: a `tk.Scrollbar` nativa (cinzenta no tema claro, ignora `bg`/`troughcolor`) foi trocada por um canvas de 6 px desenhado com tokens (`_paint_sb`, achievementsview.py:258), com clique/arrasto (`_sb_arrastar`, 281).
- `ui/truckview.py`: colunas a 12 px, conteúdo com 16 px, respiro do primário a 12 px (214, 359); os primários já estavam em `T.AMBER`/`T.ON_ACCENT`.
- `ui/hudwindow.py`: o cursor da barra de progresso deixou de ser `#ffffff` literal e passou a `T.ON_ACCENT` (hudwindow.py:120).

### Script de fumo
- `smoke_cor.py` (raiz do projeto): raiz retirada (`root.withdraw()`), pasta de definições temporária, `haulmp.Feed` falso e `theme.init`; constrói a `AppWindow`, percorre as vistas com `--vistas` e o seletor de mapa com `--dialogos`, e denuncia cores nativas ou fundos escuros no tema claro. Uso: `python smoke_cor.py aurora --vistas --dialogos`.

## Validação
- `python -m compileall -q ui` → limpo.
- `tests.test_ui_tokens`: 4/4 OK (sem cores literais novas, sem `grab_set`).
- `tests.test_ui_flows`: 6/6 OK (73 s) — a contagem de chips foi preservada.
- `python smoke_cor.py` em `aurora`, `areia` e `midnight`: nenhuma vista com cores nativas nem caixas pretas; `mapdialog` incluído.
- Contrastes medidos (WCAG, texto normal 4,5:1): `T.MUTED` sobre `PANEL2` 8,34; estado vazio 8,50; chip de paragem 4,95 (6 % de ciano) e hover 4,67 (10 %); primário `ON_ACCENT`/`AMBER` 6,29; tonal `AMBER2` sobre fundo 6,32. O chip começou a 14 % (4,42) e foi baixado por isso.
- Layout medido com a janela a 1360×850 (alpha 0, nunca visível): formulário com 601 px de área rolável e 759 px de conteúdo; “Gerar rota” mapeado com 44 px; miniatura do tema com 40 px e texto a 20 px dos círculos.

## Em aberto / riscos
- A barra da lista de conquistas perdeu as setas e o arrasto nativo; ganhou clique/arrasto no canvas, mas não tem setas. É coerente com o `ScrollFrame` do resto da app.
- O `ScrollFrame` de `widgets.py` não tem pega arrastável (é do outro agente); na coluna de planeamento a roda foi encaminhada, nas colunas do caminhão continua a valer o comportamento antigo.
- A linha de contexto do cabeçalho só substitui o subtítulo na aba “Planejar”; nas restantes mantém-se a descrição da vista para não perder a orientação.
- `SaveInjectionDialog` não entra no fumo porque arranca threads de leitura de perfis; a validação foi estática (compileall, tokens) e a remoção do grab.
- O HUD é uma sobreposição sobre o jogo e não foi aberto no fumo (seria uma janela visível); a correção é a troca do literal pelo token e o compile.
- O `#010203` do HUD continua a ser a chave de transparência do Windows, não uma cor de tema.
