# BusRoute Studio

Gerador de rotas para o **DLC Coaches do Euro Truck Simulator 2** — uma aplicação de
ambiente de trabalho nativa (Tkinter), sem navegador e sem instalação de dependências.

Planear um serviço de autocarro, ver o percurso num mapa, abrir as paragens e o HUD
por cima do jogo e acompanhar a viagem em tempo real com telemetria.

---

## Arrancar

| Como | Comando |
| --- | --- |
| Atalho no ambiente de trabalho | `BusRoute Studio` |
| Duplo clique | `dist\BusRoute Studio.exe` |
| Duplo clique | `BusRoute Studio.cmd` |
| Linha de comandos | `python main.py` |

O executável é um ficheiro único (~14 MB) que corre sozinho: não precisa de Python nem
de instalação, e pode ficar em qualquer pasta. Nesta máquina está instalado em
`%LOCALAPPDATA%\Programs\BusRoute Studio\BusRoute Studio.exe` (fora da pasta de
trabalho, para o projeto poder ser limpo sem levar o programa atrás), com o atalho
`BusRoute Studio` no ambiente de trabalho a apontar para lá. Para correr a partir do código-fonte basta
Windows 10/11 e Python 3.10 ou superior com Tkinter (vem com o Python oficial); não
é preciso `pip install` nada.

### Gerar o executável

```
pip install pyinstaller
python -m PyInstaller busroute.spec --noconfirm
```

Sai em `dist\BusRoute Studio.exe`; para atualizar a cópia instalada, copie esse
ficheiro para `%LOCALAPPDATA%\Programs\BusRoute Studio\` (o atalho continua a servir).
O ícone vive em `assets/busroute.ico` e o app
usa-o também na janela. Notas de quem já tropeçou nisto: não exclua o módulo `email`
no `.spec` (o `urllib.request`, dos tiles e do HaulMP, depende dele e o erro só
aparece dentro do .exe); e o leitor de conquistas corre num subprocesso que se
reentra no próprio .exe (`--busroute-read-goals`), porque `sys.executable` deixa de
ser o Python. Num .exe de ficheiro único, o processo que vê no gestor de tarefas com
poucos MB é só o despachante; a janela pertence ao processo filho.

---

## O que faz

- **Rotas com perfil** — origem, destino e estilo de serviço (Rápida, Cénica, Económica).
  Calcula quilómetros, combustível, portagens, custos, receita, lucro, XP e a
  dificuldade do serviço, com horários de partida e chegada coerentes.
- **Mapa da rota** — o percurso desenha-se dentro da aplicação. Origem, destino e
  paragens escolhem-se em listas pesquisáveis (sem mapas em popup duplicados); a rota
  passa pelas paragens pela ordem em que foram marcadas.
- **Itinerário detalhado** — por paragem: hora de chegada e partida, quilómetros
  acumulados, passageiros que embarcam e descem e se há descanso obrigatório.
- **Frota** — os três autocarros do DLC Coaches (Scania Touring, Volvo 9700 DD e
  MAN Lion's Coach) com lugares, bagageira, consumo, conforto, potência e preço.
- **Cargas & camiões** — trabalhos de camião completos: cinco tipos de trabalho (Quick,
  Freight, Cargo, Cargas Pesadas e Transporte Especial), 7 camiões com edições e acessórios
  da 1.62, 18 reboques, 72 cargas, paragens intermédias, combinação (simples/B-double/HCT),
  prazo com descansos legais, custos, lucro, carreira guardada e as conquistas de camião
  que cada trabalho serve.
- **HUD sobre o jogo** — janela sempre no topo, arrastável, com a próxima paragem,
  distância, ETA, progresso e velocidade.
- **Interface suavizada** — títulos, ícones e textos de destaque são desenhados por um
  motor GDI+ (PowerShell em segundo plano, com antialiasing) e entregues ao Tk como
  imagens; se esse motor não arrancar, a aplicação desenha tudo com o Tk normal.
- **Exportação** — gera um `.txt` do plano de viagem em `Documentos\BusRoute Studio`.
- **Implantar no save** — escolhes o perfil e o save do jogo (a lista mostra a data e a
  duração de cada save), montas a linha sobre as paragens que já existem e a rota fica
  escrita dentro do save, como uma linha das Coaches; o botão só fica ativo depois de
  escolheres o save e a rota, e antes de escrever é guardada uma cópia de segurança.
- **Conquistas** — as 114 conquistas do ETS2 (base e todos os DLCs) lidas do teu save e da
  Steam: o que já tens, o que falta, o progresso real (ex.: 20/28), o DLC de cada uma e um
  botão que prepara logo uma rota para a conquista.

DLCs: o seletor da barra lateral liga/desliga os DLCs de mapa (Going East!, Escandinávia,
Vive la France!, Itália, Beyond the Baltic Sea, Road to the Black Sea, Ibéria, West Balkans,
Grécia e Nordic Horizons) e filtra as cidades disponíveis.

---

## Cargas & camiões

A aba **Cargas & camiões** monta um trabalho de camião de ponta a ponta, do formulário ao
bilhete de trabalho, com o mesmo mapa de rota desenhado na aplicação (sem popups a duplicar
o mapa).

- **Tipo de trabalho** — os cinco mercados do jogo: Quick Job (camiao e reboque da empresa,
  sem combustível, portagens nem reparações, receita -22%), Freight Market, Cargo Market
  (reboque próprio), Cargas Pesadas (Heavy Cargo Pack) e Transporte Especial (com escolta).
  O tipo muda a economia, as cargas disponíveis e as conquistas do painel.
- **Camião** — 7 modelos do jogo base (Scania R 500, Volvo FH 500, DAF XG+ 530, MAN TGX 510,
  Mercedes-Benz Actros 1851, Renault T 520 e o Iveco S-Way 490 que chegou na 1.62), com
  potência, consumo e depósito. O camião escolhido muda o consumo e as paragens de combustível.
- **Edições e acessórios da 1.62** — o DAF XG/XG+ pode levar as edições Emerald, Sapphire e o
  pacote do 30.º aniversário checo (acréscimos de 7,5% e 9% no preço de concessionário) e há
  nove acessórios de concessionário (bull bar, estroboscópios, barras de luzes, saias laterais,
  cromagem, espelhos aquecidos, pirilampos de escolta, limitador de 90 km/h e frigorífico).
- **Reboque** — 18 reboques, com o preço de concessionário: do curtainsider (€33 700) ao
  Livestock (€75 570), passando pelos tanques ADR, pela cama baixa e pelo reboque especial.
- **Carga** — 72 cargas (44 do mercado, 11 de Cargas Pesadas e 17 de Transporte Especial),
  agrupadas pelas oito categorias das conquistas (maquinaria, ADR, contentores, refrigerados,
  líquidos, frágeis, construção e carga a granel). O peso é ajustável e limitado pela
  capacidade do conjunto.
- **Paragens intermédias** — lista com várias paragens (Ctrl/Cmd para escolher mais de uma);
  a rota passa por elas pela ordem marcada e o trabalho conta os quilómetros extra.
- **Combinação** — simples, B-double ou HCT. O gerador valida a legalidade país a país:
  B-double só em Dinamarca, Finlândia, Alemanha, Países Baixos, Noruega, Portugal, Espanha
  e Suécia; HCT só na Finlândia e na Suécia. Cargas pesadas e especiais não encadeiam.
- **Tempo real de operação** — 4h30 de condução entre pausas de 45 min, 9h de condução e
  11h de descanso por dia, abastecimento a cada ~620 km e 45 min de carga/descarga. Um
  trabalho de 2 800 km aparece com 3 dias e o itinerário diz onde pára e porquê.
- **Dinheiro** — receita (€/km do reboque, peso, urgência e ADR), combustível, AdBlue,
  portagens, motorista, manutenção e escolta, com lucro, lucro por km e margem. O bilhete
  separa a receita base do bónus de companhia.
- **Prazo** — o prazo do mercado já conta com os descansos legais, por isso a folga que
  sobra é a margem real. Trabalhos urgentes têm folga curta e pagam 15% mais.
- **Propostas** — o botão *3 propostas* sorteia três trabalhos do tipo actual, marca o melhor
  (lucro por km, avisos e urgência) e aceita o que escolheres no formulário. O *Sorteado*
  faz o mesmo com um só trabalho.
- **Conquistas de camião** — o painel da direita mostra as conquistas que este trabalho ajuda
  (com o progresso real lido do save, se disponível) e até dez que faltam, cada uma com um
  link **Gerar trabalho para esta conquista**, que prepara o tipo, a origem, o reboque e a
  carga certos. O botão do topo do painel abre a aba Conquistas.
- **Carreira na app** — o botão *Marcar como entregue* guarda o trabalho em
  `%LOCALAPPDATA%\BusRouteStudio\career.json`: trabalhos, quilómetros, lucro, companhias,
  cargas, marcas, reboques e tipos vistos, série de entregas seguidas e histórico dos últimos
  200. Cada entrega para uma companhia já conhecida vale 1,2% da receita por companhia
  conhecida (máximo 18), somado à receita do trabalho seguinte para essa companhia.
- **Exportação** — `.txt` do trabalho, *Copiar resumo* e *Copiar marcadores do mapa* (lat, lon)
  para colar no Trucky ou no Google Maps.

Avisos que o jogo também dá: carga acima da capacidade é cortada, carga ADR tem nota de
túnel, carga sobredimensionada pede escolta e as travessias de ferry (Sicília, Sardenha,
Islândia) são assinaladas.

**Nota honesta:** o jogo não cobra portagens nem valida horas de descanso. Custos,
consumo e prazos são estimativas do gerador — e o relatório exportado di-lo. Os preços
dos reboques e as regras de combinação são os do jogo. O trabalho pode ser exportado em
.txt para a pasta de exportações, com percurso, custos, avisos e conquistas.

---

## Conquistas (o que já tens e o que falta)

A aba **Conquistas** mostra as 114 conquistas do jogo com nome, descrição, progresso e DLC,
separadas por grupo (Jogo base, Expansão Coaches, Viva a França!, Grécia, …) e filtráveis
por *Todas*, *Faltam*, *Concluídas* e *Quase lá*.

O estado é **lido, nunca adivinhado**, de duas fontes:

| Fonte | O que dá |
| --- | --- |
| Steam | Quais estão desbloqueadas (com data) e o progresso que o jogo lá guarda |
| Save do jogo | Garagens, condutores, sede, camiões e viagem atual |

Cada conquista mostra de onde vem a informação: **Steam** (dado real), **a confirmar**
(existe mas sem valor registado) ou **Sem dados**. Uma conquista só aparece como concluída
se a Steam a marcou como desbloqueada ou se o progresso registado chegou ao máximo — nunca
por suposição.

O save é desencriptado pela própria aplicação (formato `ScsC` do jogo), sempre a partir da
pasta `Documentos\Euro Truck Simulator 2\profiles` — que é onde o ETS2 guarda os perfis
nesta máquina e no caso normal. A pasta Documentos é encontrada pelo registo do Windows
(inclui uma Documentos dentro do OneDrive), sem depender do nome da conta nem do idioma
do sistema; a nuvem da Steam (`Steam\userdata\<conta>\227300\remote`) só é usada como
último recurso, quando não existe nenhuma pasta em Documentos. Sem Steam ou sem save, a
aba explica o motivo em vez de inventar dados.

Em **Frota & ajustes** há uma barra com a **pasta de saves** que a aplicação está a ler:
o botão **Escolher pasta…** abre o Explorador de ficheiros nessa pasta (e grava a escolha
para as próximas sessões) e o botão **Sincronizar com o jogo** volta a ler o save e as
conquistas sem reiniciar a aplicação. O caminho em uso fica escrito ao lado dos botões.

Se o ETS2 estiver a guardar em formato binário (`uset g_save_format "0"` em
`config.cfg`, o que é o padrão do jogo), a aplicação avisa que esse save não pode ser
lido nem alterado: os saves binários não têm o texto das paragens. A lista marca esses
saves como `binário · não editável` e o botão **Saves em texto** resolve o problema
sozinho — muda `g_save_format` para `2` no `config.cfg` (com o ETS2 fechado, porque o
jogo reescreve o ficheiro ao sair), guarda uma cópia do original em `config.cfg.busroute.bak`
e avisa quando está feito. Depois basta abrir o jogo, guardar uma vez e carregar em
**Sincronizar com o jogo**: o save seguinte já sai em texto e a rota entra nele.


Se alguma coisa falhar, a aplicação não fecha em silêncio: o erro fica registado em
`%LOCALAPPDATA%\BusRoute Studio\erros.log`, com data, hora e o ponto do código onde
aconteceu — é esse ficheiro que deve ser enviado quando algo corre mal.

---

## Mapa HaulMP (multijogador)

A aba **Mapa HaulMP** já não desenha o mapa dentro da aplicação: o mapa nativo pesava
na interface e não ficava igual ao do site. Ficou um resumo leve — quantos jogadores o
servidor anuncia, o estado da ligação e o servidor ativo (Europe 1, Traffic 1, Events…)
— e o botão **Abrir no browser** leva ao mapa completo em `map.haulmp.com`.

O resumo é lido em segundo plano de 3 em 3 segundos e aparece também na barra lateral,
por isso a troca de aba nunca espera pela rede. Sem ligação, o cartão diz o estado e
continua a tentar.

### Transições entre abas

Cada aba é construída na primeira visita e a anterior é libertada, para a janela nunca
ter centenas de widgets vivos ao mesmo tempo. A troca faz-se em dois passos: a aba nova
entra no ecrã e a antiga é destruída no instante livre seguinte, para o Tk não repintar
a janela a meio (o conteúdo antigo desaparecia e só depois entrava o novo).

---

## Telemetria (acompanhar a viagem dentro do jogo)

1. Instale o plugin gratuito **SCS SDK plugin** (`scs-sdk-plugin`) em
   `...\Euro Truck Simulator 2\bin\win_x64\plugins`.
2. Abra o jogo e o BusRoute Studio — o painel *Telemetria* passa de *plugin ausente* para
   *ETS2 ligado* e o HUD acompanha a condução.

Sem o plugin a aplicação funciona na mesma: o **Modo demo** (ou `Ctrl+D`) simula a
viagem com velocidade, progresso e horários animados, para experimentar o copiloto.

### Limite honesto

O ETS2 não expõe nenhuma API para criar ou aceitar empregos a partir de uma aplicação
externa — os serviços do DLC Coaches só podem ser aceites dentro do jogo. Por isso o
Studio **planeia** a rota, **sobrepõe** o plano ao jogo (HUD) e **segue** a sua condução
pela telemetria, recalculando paragens e horários em tempo real. Não injeta empregos na
economia do jogo.

---

## Atalhos

| Teclas | Ação |
| --- | --- |
| `Ctrl+G` | Gerar rota |
| `Ctrl+R` | Rota surpresa |
| `Ctrl+H` | Ligar / desligar HUD |
| `Ctrl+D` | Modo demo |
| `Ctrl+E` | Exportar rota ou trabalho (.txt) |
| `Ctrl+Shift+E` | Implantar a rota diretamente no save do jogo |
| `F11` | Ecrã inteiro |

---

## Onde ficam os ficheiros

| O quê | Onde |
| --- | --- |
| Exportações | `Documentos\BusRoute Studio` |
| Configuração | `%LOCALAPPDATA%\BusRouteStudio\settings.json` |
| Carreira de camião | `%LOCALAPPDATA%\BusRouteStudio\career.json` |
| Telemetria do jogo | memória partilhada `Local\SCSTelemetry` |
| Registo de erros | `%LOCALAPPDATA%\BusRoute Studio\erros.log` |
| Pasta de saves escolhida | `%LOCALAPPDATA%\BusRoute Studio\pasta_saves.json` |

---

## Estrutura

```
main.py                 arranque
BusRoute Studio.cmd     atalho sem consola
busroute/data.py        cidades, DLCs, autocarros
busroute/router.py      cálculo de rotas, horários e custos
busroute/trucks.py      catálogo de camiões, reboques, cargas e regras de combinação
busroute/truckrouter.py trabalhos de camião: percurso, prazos, custos e conquistas
busroute/career.py      carreira na app: companhias, séries, bónus e histórico de trabalhos
busroute/telemetry.py   leitura da telemetria (ctypes, sem dependências)
busroute/achievements.py catálogo das 114 conquistas e dicas por conquista
busroute/goals.py       cruza o catálogo com a Steam e o save do jogo
busroute/ets2.py        encontra e desencripta os saves (ScsC) e lê as estatísticas
busroute/saveinject.py  lista perfis e saves, escreve a rota e guarda cópias de segurança
ui/savedialog.py        janela de escolha do save e da rota a implantar
busroute/haulmp.py      cliente do mapa ao vivo HaulMP
ui/appwindow.py         janela principal (planeamento, copiloto, frota)
ui/mapview.py           mapa da rota
ui/hudwindow.py         HUD sobre o jogo
busroute/gamemap.py     cache e descodificação dos tiles do mapa HaulMP (usado pelo mapa da rota)
ui/basemap.py           mapa Tk com os tiles do HaulMP (mapa da rota; a aba do site ficou sem mapa)
ui/gfx.py               motor GDI+ (antialiasing), com recurso ao Tk se não arrancar
ui/achievementsview.py  aba das conquistas
ui/truckview.py         aba Cargas & camiões (formulário, mapa, bilhete e exportação)
ui/truckach.py          painel de conquistas de camião dentro da aba Cargas
ui/theme.py, widgets.py tema escuro e componentes
ui/winutil.py           barra de título escura, janelas sem foco
tests/test_router.py    testes do cálculo de rotas (unittest)
tests/test_trucks.py    testes do catálogo e dos trabalhos de camião
tests/test_truck_jobs.py testes dos cinco tipos de trabalho (quick, freight, cargo, pesadas, especiais)
tests/test_career.py    testes da carreira guardada, edições/acessórios e dicas de conquistas
tests/test_settings.py  testes da leitura defensiva do settings.json
```

---

## Testes

    python -m unittest discover -s tests

Os 62 testes cobrem o cálculo de rotas (monotonia dos quilómetros, coerência dos horários e
descansos, custos/receita, paragens forçadas, DLCs desligados e perfis de serviço), os
trabalhos de camião (catálogo coerente, determinismo, capacidade, HCT legal/ilegal, prazos,
economia positiva em todos os reboques), os cinco tipos de trabalho (quick sem custos, carga
mais rentável que frete, pesadas com cama baixa, especiais com escolta e sem encadeamento,
paragens ordenadas, economia positiva em todos), e a carreira (persistência atómica,
ficheiro corrompido recuperado, bónus de companhias, edições só nos modelos da 1.62,
acessórios e dicas das conquistas apontarem para chaves reais do catálogo).

Valores estranhos no ficheiro de configuração (tipos errados, JSON meio escrito, pasta
apagada) são corrigidos ao carregar, em vez de rebentarem com a interface a meio.

Além dos testes, uma bateria de interfaces abre a aplicação num processo de teste, percorre
todas as abas, mexe em cada campo da aba Cargas (tipos, cargas, combinações, camiões,
edições, paragens, painéis de conquistas), copia e exporta, e fecha — sem exceções.

Na revisão de bugs de dezembro de 2026 passaram por lá, ainda:

- **cliques reais** (pressão e libertação) em cada controlo das seis abas, incluindo os
  diálogos de origem/destino/paragens/reboque que abrem e fecham em sequência;
- **fuzz de 350 e 700 passos** com sorteio entre 15 ações (gerar, sortear, exportar, copiar,
  trocar tipos, cargas, camiões, paragens, DLCs, abas, conquistas) — sem exceções;
- **600 ações em corrida** a trocar de aba entre pedidos de rota (o caso que rebentava com
  `TclError: invalid command name ...rbtn`): o botão «Gerar rota» só é tocado se existir;
- **entradas hostis** no formulário: horas inválidas (`99:99`, `abc`, vazio, `25:70`), pesos
  negativos ou absurdos (a carga fica sempre entre 0 e a capacidade do conjunto),
  origem igual ao destino e paragens repetidas;
- **auditoria de texto cortado** a 1180×720 e a 1680×1000 — o cabeçalho do mapa e as dicas
  das conquistas passaram a acompanhar a largura real da coluna;
- **fugas**: 120 trocas de aba não deixam temporizadores pendentes; exportar, copiar e
  registar a carreira continuam a funcionar e persistem depois de reabrir a aplicação.

---

## Pôr o planeador dentro do jogo (estudo)

A ideia é atraente: configurar rotas sem sair do ETS2. Fui ver o que o jogo permite e o que
não permite, com as fontes abaixo. Resumo honesto: **não existe** uma forma oficial de
abrir um menu do Studio dentro do jogo; o caminho realista é uma janela por cima do jogo
que lê o jogo em direto.

| Caminho | O jogo oferece? | Resultado |
| --- | --- | --- |
| Menu/aba própria dentro do ETS2 (UI do jogo) | Não | A SCS só expõe dados (Telemetry SDK), catálogos (`/def`, via *Game data*) e mapas; não há API de UI |
| Aceitar/criar empregos a partir de fora | Não | A economia e os jobs são só do jogo; nenhuma API os altera |
| Desenhar por cima do jogo (overlay) | Sim, indiretamente | O SDK só dá dados; desenhar exige hook da renderização (DirectX/OpenGL) ou janela transparente por cima |
| Saber onde estou, velocidade, próximo waypoint | Sim | É o que a Telemetria (`Local\SCSTelemetry`) já lê hoje |

### O que o SDK de plugins dá (e não dá)

- `scs-sdk-plugin` ([RenCloud](https://github.com/RenCloud/scs-sdk-plugin)): plugins nativos
  que recebem os *frames* e **eventos do jogo** (`FrameStart`, `FrameEnd`, `Paused`,
  `Configuration`, `Gameplay`) e canais de telemetria, escrevendo para memória partilhada.
  A aplicação já lê a telemetria através deste plugin (leitura de memória, sem hooks).
- SPF Framework ([TrackAndTruck](https://github.com/TrackAndTruckDevs/SPF-Framework)):
  middleware em C++ para plugins, com API C estável e hooks — **para C++, não para Python**.
- `hudhook` ([veeenu](https://github.com/veeenu/hudhook)): hook de DirectX 9/11/12 e OpenGL
  que pinta ImGui por cima do jogo. É assim que os HUDs da comunidade funcionam; o ETS2 usa
  `r_device` = `dx9`, `dx11` ou `gl` ([variáveis](https://modding.scssoft.com/wiki/Documentation/Engine/Configuration_variables)).

Ler a telemetria é suportado pelo jogo. Desenhar por cima **não** é: só com hook gráfico
(injeção no processo, arriscado e frágil entre atualizações) ou com uma janela por cima.

### Plano em três degraus

1. **Já existe:** o HUD flutuante em modo *sem bordas* — dá para arrastar e aponta a
   próxima paragem, ETA e progresso sem sair do jogo (`Ctrl+H`).
2. **Já existe:** o HUD flutuante pode ficar por cima do jogo; com o jogo em
   *fullscreen* exclusivo o Windows não deixa nenhuma janela aparecer, por isso use
   *borderless* (como os HUDs da comunidade também pedem).
3. **Só com C++ (opcional, futuro):** plugin com `hudhook` + ImGui, como os HUDs da
   comunidade, para realmente desenhar dentro do jogo. Precisa de compilador, atualizações
   a cada versão do jogo e não é algo que esta aplicação (Python puro) possa fazer.

> Nota: mods/plugins que tocam na memória do jogo violam os termos de serviço do ETS2 no
> multijogador (TruckersMP). Para uso solo tudo bem; com o jogo ligado à rede, não.

---

## Notas

- Tema escuro de baixo contraste, pensado para sessões longas.
- A interface adapta-se ao estado da telemetria: verde = jogo ligado, âmbar = à espera, cinza = ausente.
- Tudo local; a aplicação não abre portas de rede nem envia dados para fora (do feed
  HaulMP só se lê o resumo: contagem de jogadores e estado do servidor).
- O save e as conquistas são lidos num processo à parte, só quando os ficheiros mudam:
  decifrar ~1,4 MB nunca prende a janela.
- Muitos cartões (114 conquistas) desenham-se só quando entram na vista — rolar a lista
  continua fluido.
- A lista de DLC tem barra própria: numa janela baixa aparecem nove e as restantes
  chegam com a roda do rato, sem que a caixa do estado do ETS2 saia do fundo.
