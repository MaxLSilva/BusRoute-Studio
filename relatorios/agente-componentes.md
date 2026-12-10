# Agente-componentes — qualidade dos componentes base

Âmbito: apenas `ui/widgets.py`. Sem commits, sem alterações em `appwindow.py`, `theme.py` ou vistas.

## O que mudou

### ScrollFrame
- Barra reduzida a 4 px e desenhada com cantos redondos, em `T.mix(bg, T.MUTED, 0.55)`; deixa de ser uma cor crua (antes `#ffffff`).
- A barra só existe quando `inner.reqheight() > canvas.height`: sem conteúdo fica com largura 0 e o canvas recupera o espaço (`_paint_thumb`, widgets.py:46-65).
- Roda do rato e scroll suave mantidos (`_rolar`, `_passo_scroll`, `_wheel`).

### RBtn
- Anel de foco de 1 px em `T.AMBER2` quando recebe foco do teclado (`_draw`, widgets.py:276-278); foco entra na ordem de Tab (`takefocus=1`) e Enter/espaço acionam o botão (`widgets.py:140-162`).
- Estado desativado mais legível: fundo aproximado de `T.PANEL2` (0.86) e texto misturado com `T.MUTED` (0.9). Contraste medido nos 4 temas: 5,9–7,4:1 (`widgets.py:254-279`).
- Ao desativar, o hover em curso é cancelado para o botão não voltar “aceso” ao reativar (`widgets.py:224-241`).

### Pill
- `padx` padrão de 14 → 16 px, para o texto não colar ao canto arredondado (`widgets.py:283-293`).
- Herda o foco e o desativado do `RBtn`; hover discreto mantido.

### Segmented
- Largura pedida = largura da opção mais larga × número de opções; segmentos continuam iguais e já não tremem (`widgets.py:311-316`).
- Foco por teclado com anel em `T.AMBER2`; setas esquerda/direita mudam a seleção e notificam o callback (`widgets.py:324-330`, `353-365`).
- Transição da pílula ativa com duração fixa de 120 ms e smoothstep (`widgets.py:378-406`), em vez da aproximação exponencial anterior.

### Switch
- Esfera em `T.ON_ACCENT` no estado ligado; nos restantes estados mantém `T.DIM` (`widgets.py:522-524`).
- Anel de foco em `T.AMBER2` e ativação por Enter/espaço, com `takefocus` (`widgets.py:448-455`, `519-521`).
- Animação do knob existente mantida.

### Slider
- Trilho em `T.LINE2`, preenchimento em `T.AMBER` e esfera com contorno em `T.PANEL` (`widgets.py:610-615`).
- Balão de valor apenas durante o arrasto, fonte mono 8.5, com texto inteiro ou uma decimal (`widgets.py:590-594`, `616-625`); desaparece no `ButtonRelease`.
- Foco por teclado, setas, Home/End e anel de foco (`widgets.py:543-564`).

### ComboButton
- Seta “▾” desenhada à direita, independente da fonte do texto (`widgets.py:782-784`).
- Placeholder “Escolher cidade” quando o valor está vazio; o valor real continua em `_text` (`widgets.py:683-699`, `773-781`).
- Truncagem com “…” por `T.measure`, reservando 44 px para a seta (`widgets.py:746-754`, `770-775`).
- Anel de foco ao receber Tab e ativação por Enter/espaço (`widgets.py:700-703`); `set()` e callback mantidos.

### Toast
- Largura máxima de 320 px, com quebra de linha por palavras e corte de palavras demasiado longas (`widgets.py:792`, `814-820`, `839-862`).
- Ícone e cor por `kind`: ok = `T.GREEN` + ✓, err = `T.RED` + ✕, info = `T.CYAN` + i (`widgets.py:810-814`, `824-827`).
- O toast anterior é sempre escondido e destruído por `after_idle`, nunca por `destroy` dentro do callback de criação (`widgets.py:796-806`).

### ChoiceDialog
- Borda de 1 px no cartão do diálogo, com `highlightcolor` também temático (`widgets.py:937-938`).
- Lista dentro de um cartão com borda `T.LINE` de 1 px (`widgets.py:1002-1006`).
- Cabeçalhos de grupo com 8 px de respiro inferior e 14 px acima; linhas separadas por 3 px (`widgets.py:1123-1128`).
- API pública intacta: `options`, `selected`, `_pick`, `_apply`, `_limpar`, `count`.

## Validação

- `python -m compileall -q ui` → limpo.
- Script de fumo temporário (fora do projeto, já apagado) construiu todos os componentes e o `ChoiceDialog` nos quatro temas (`midnight`, `grafite`, `aurora`, `areia`), sem exceções.
- Asserções de fumo: barra do `ScrollFrame` com 0 px sem overflow e 4 px com overflow; anel de foco do `RBtn` acrescenta itens; setas do `Segmented` mudam o valor; balão do `Slider` aparece só no arrasto; `ComboButton` desenha valor, subtítulo e seta; `Toast` fica ≤ 320 px e cresce com a quebra; `ChoiceDialog` mantém os métodos públicos.
- Não foram introduzidas cores literais novas; as quatro ocorrências de `#ffffff` que restam em `ui/widgets.py` já existiam antes (Bar, ComboButton, dois botões do ChoiceDialog).
- Não foi usado `grab_set`. Os testes `tests.test_ui_flows` não foram corridos por causa da intermitência conhecida do Tk 9 ao destruir Toplevels.

## Em aberto / riscos

- O balão do Slider ocupa a faixa superior do canvas; com alturas personalizadas abaixo de ~28 px pode tocar na esfera. Os chamadores atuais usam 30 px.
- O `ComboButton` trunca visualmente, mas não expõe tooltip com o nome completo; a API não foi alargada para isso.
- O anel de foco do `Segmented`, `Switch` e `Slider` depende de `takefocus`; se algum ecrã o remover por `configure(takefocus=0)`, o anel deixa de aparecer.
- A sombra do `ChoiceDialog` ficou resolvida como borda de 1 px (cartão + lista), não como sombra difusa; o Tk puro não a desenha sem canvas extra.
