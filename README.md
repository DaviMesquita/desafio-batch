# Desafio Batch - Clubes de Futebol

Conversor de um arquivo JSON Lines de clubes de futebol em dois CSVs normalizados.

---

## 1. O que o programa faz

O script [gerar_csv.py](gerar_csv.py) lê um arquivo `.jsonl` em que **cada linha é um clube de futebol** (com uma lista de jogadores aninhada) e gera dois arquivos CSV:

- **clubs.csv** - uma linha por clube
- **players.csv** - uma linha por jogador, ligada ao clube pelo `Id do Clube`

Além da conversão, o programa:

- filtra apenas clubes da Série A e da Série B, tolerando variações de escrita do campo;
- padroniza todas as datas para o formato `yyyy-MM-dd`;
- normaliza campos nulos, ausentes ou fora do formato esperado;
- registra tudo que foi descartado, com o motivo, em um terceiro arquivo opcional (**skipped.csv**);
- imprime o progresso durante a execução e um resumo com contadores no final.

Duas características de projeto importantes:

- **Leitura em streaming.** O arquivo é percorrido com `for linha in arquivo`, uma linha por vez. Nada de carregar o arquivo inteiro na memória - o consumo de RAM não cresce com o tamanho da entrada.
- **Passagem única.** Os dois (ou três) CSVs são escritos simultaneamente, no mesmo laço. O arquivo de entrada nunca é lido mais de uma vez.

---

## 2. Requisitos

- **Python 3.7 ou superior.** Desenvolvido e testado no Python 3.14.6.
- **Nenhuma dependência externa.** Somente biblioteca padrão: `argparse`, `csv`, `json`, `math`, `os`, `re`, `sys`, `unicodedata` e `datetime`.

Não existe `requirements.txt`, `pip install` ou ambiente virtual a preparar. Basta ter o Python instalado.

---

## 3. Como rodar

O comando mais simples, que usa o arquivo de exemplo do repositório:

```bash
python gerar_csv.py
```

Com um arquivo de entrada diferente:

```bash
python gerar_csv.py --entrada meus_clubes.jsonl
```

Gerando também o relatório de descartes:

```bash
python gerar_csv.py --entrada meus_clubes.jsonl --skipped
```

### Argumentos

| Argumento | Obrigatório | Padrão | O que faz |
|---|---|---|---|
| `--entrada CAMINHO` | Não | `sample_clubes.jsonl`, no diretório do script | Define o arquivo `.jsonl` de entrada. Aceita caminho absoluto ou relativo (resolvido a partir do diretório atual, com fallback para o diretório do script). |
| `--skipped` | Não | desligado | Gera o arquivo `skipped.csv` com uma linha para cada registro descartado, informando a linha do JSONL, o motivo e o detalhe. Sem esse argumento os descartes continuam sendo **contados** no resumo final, só não são detalhados em arquivo. |
| `-h`, `--help` | Não | - | Mostra a ajuda e encerra. |

### Validações feitas antes de qualquer processamento

Na ordem:

1. **A entrada tem que ter extensão `.jsonl`** (comparação sem diferenciar maiúsculas). Qualquer outro formato é recusado com o mesmo comportamento de arquivo ausente. Vale tanto para o padrão quanto para o `--entrada`.
2. **A entrada tem que existir e ser legível.** Arquivo inexistente, sem permissão ou que seja um diretório encerra a execução.
3. **Os CSVs de saída não podem estar travados.** Se `clubs.csv`, `players.csv` (ou `skipped.csv`, quando pedido) já existirem e estiverem abertos em outro programa - tipicamente o Excel no Windows - o script avisa e encerra **antes** de truncar qualquer coisa.

Nos três casos a mensagem vai para o `stderr` e o programa encerra com código de saída 1, sem gravar nada.

### Códigos de saída

| Código | Significado |
|---|---|
| `0` | Execução concluída. Os arquivos de saída estão completos. |
| `1` | Falha. Ou uma das validações iniciais barrou a execução, ou ocorreu um erro de leitura/escrita no meio do processamento - nesse caso os CSVs estão **incompletos** e o programa avisa explicitamente. |
| `2` | Erro de uso na linha de comando, emitido pelo `argparse` (por exemplo, `--entrada` sem valor). |

---

## 4. Arquivos de saída

Os três arquivos são **sempre gravados no diretório do script**, com nomes fixos, independente de onde o comando foi executado ou de onde está o arquivo de entrada. Cada execução sobrescreve os arquivos anteriores.

| Arquivo | Quando é gerado | Conteúdo |
|---|---|---|
| `clubs.csv` | sempre | Uma linha por clube aprovado. |
| `players.csv` | sempre | Uma linha por jogador dos clubes aprovados. |
| `skipped.csv` | somente com `--skipped` | Uma linha por registro descartado. |

### Formato dos CSVs

- Linha de cabeçalho na primeira linha.
- Separador vírgula.
- Encoding `utf-8-sig` (UTF-8 com BOM, para o Excel reconhecer os acentos automaticamente).
- Uma linha por registro, sem linhas em branco intercaladas.
- Escape no padrão **RFC 4180**: campos que contêm vírgula, aspas duplas ou quebra de linha são envolvidos em aspas duplas, e as aspas internas são duplicadas. Terminador de linha `CRLF`.

Exemplo de escape, um presidente cujo nome contém vírgula:

```csv
CRU,Cruzeiro Esporte Clube,SERIE A,1921-01-02,Belo Horizonte,MG,Brasil,Mineirão,"Pedro Lourenço, Filho",Raposa,azul|branco
```

### Colunas de clubs.csv

| Coluna | Campo no JSONL |
|---|---|
| Id do Clube | `club_id` |
| Nome | `name` |
| Campeonato | `championship` |
| Data de Fundação | `founding_date` |
| Cidade | `city` |
| Estado | `state` |
| País | `country` |
| Estádio | `stadium` |
| Presidente | `president` |
| Apelido | `nickname` |
| Cores | `colors` |

### Colunas de players.csv

| Coluna | Campo no JSONL |
|---|---|
| Id do Clube | `club_id` (herdado do clube) |
| Id do Jogador | `player_id` |
| Nome | `name` |
| Idade | `age` |
| Gols | `goals` |
| Data de Estreia | `debut_date` |
| Posição | `position` |
| Número da Camisa | `shirt_number` |

### Colunas de skipped.csv

| Coluna | Conteúdo |
|---|---|
| Linha do JSONL | Número da linha do arquivo de entrada, começando em 1. Em descartes de jogador, aponta para a linha do clube. |
| Motivo | Texto curto e fixo, usado para agrupar os contadores do resumo. |
| Detalhe | Informação variável do caso: mensagem do parser JSON, valor do campo rejeitado, ou `club_id=X`. |

A separação entre `Motivo` e `Detalhe` é intencional. Se a mensagem de erro do parser fosse concatenada ao motivo, cada linha corrompida geraria um motivo diferente - as mensagens do JSON incluem linha, coluna e posição do caractere - e o agrupamento do resumo perderia utilidade.

### Saída no terminal

Durante o processamento, uma linha de progresso a cada 10.000 linhas lidas:

```
... 10000 linhas lidas
... 20000 linhas lidas
```

No final, o resumo com os contadores. Exemplo real rodando com o `sample_clubes.jsonl` do repositório:

```
====================================================
Arquivo de entrada .: c:\codes\desafio-batch\sample_clubes.jsonl
Linhas percorridas .: 6
Clubes escritos ....: 5  (c:\codes\desafio-batch\clubs.csv)
Jogadores escritos .: 8  (c:\codes\desafio-batch\players.csv)
Registros ignorados : 1  (c:\codes\desafio-batch\skipped.csv)
    - championship inválido: 1
====================================================
```

Os motivos aparecem ordenados do mais frequente para o menos frequente. Quando existem descartes mas o `--skipped` não foi usado, o resumo lembra que o detalhamento está disponível:

```
Registros ignorados : 1
    - championship inválido: 1
    (use --skipped para gerar o detalhamento linha a linha)
```

Se a execução for interrompida por falha de leitura ou escrita, os contadores parciais ainda são impressos, seguidos de um aviso no `stderr`:

```
*** EXECUÇÃO INTERROMPIDA POR FALHA DE LEITURA/ESCRITA ***
[Errno 28] No space left on device
ATENÇÃO: os arquivos de saída estão INCOMPLETOS; os números acima
referem-se apenas ao que foi processado até a interrupção.
```

---

## 5. Regras de negócio

### 5.1 Filtro de campeonato: somente Série A e Série B

O campo `championship` chega escrito de formas inconsistentes, então é normalizado antes da comparação:

1. Remove os acentos (decomposição Unicode NFKD, descartando os caracteres combinantes).
2. Converte para caixa alta.
3. Remove tudo que não for alfanumérico: espaços, hifens, underscores, pontos.

O resultado é comparado com `SERIEA` e `SERIEB` usando `endswith`, para aceitar também prefixos descritivos.

| Valor no JSONL | Normalizado | Resultado |
|---|---|---|
| `SERIE A` | `SERIEA` | aceito |
| `Série A` | `SERIEA` | aceito |
| `serie_b` | `SERIEB` | aceito |
| `SERIE-A` | `SERIEA` | aceito |
| `Campeonato Brasileiro Série A` | `CAMPEONATOBRASILEIROSERIEA` | aceito, termina em `SERIEA` |
| `SÉRIE C` | `SERIEC` | descartado |
| `SEM CAMPEONATO` | `SEMCAMPEONATO` | descartado |
| `null` ou vazio | vazio | descartado |

Clube descartado aqui **não entra em clubs.csv nem gera jogadores em players.csv**, e é registrado com o motivo `championship inválido`.

Na coluna `Campeonato` do CSV é gravado o valor **padronizado**, sempre `SERIE A` ou `SERIE B`, e não o texto original da entrada.

### 5.2 club_id é obrigatório

O `club_id` é a chave que liga um jogador ao seu clube. Sem ele não existe registro possível, portanto o clube inteiro é descartado - junto com os seus jogadores - e registrado com o motivo `club_id ausente`.

Conta como ausência: a chave não existir na linha, o valor ser `null`, ou o valor ser uma string vazia. É o **único** campo que condena um clube.

### 5.3 player_id é obrigatório para o jogador

Mesma lógica, no nível do jogador: sem `player_id` o jogador não entra em players.csv, com o motivo `player_id ausente`. O clube continua sendo gravado normalmente em clubs.csv, e os demais jogadores da mesma lista também seguem normalmente.

### 5.4 Clubes sem jogadores

Um clube aprovado no filtro e com `club_id` válido **sempre entra em clubs.csv**, mesmo com `players` vazio, ausente ou `null`. Nesse caso ele simplesmente não gera nenhuma linha em players.csv.

### 5.5 Datas

Todas as datas saem no formato `yyyy-MM-dd` ou vazias. Nunca em outro formato.

O tratamento:

1. Se o valor tiver hora, separada por `T` ou por espaço, só a parte da data é considerada; hora e fuso são descartados.
2. Aceita `-` e `/` como separadores.
3. Desambiguação: **se o primeiro bloco tem 4 dígitos**, o formato é lido como `yyyy-mm-dd`. **Se o último bloco tem 4 dígitos**, é lido como `dd-mm-yyyy`, o padrão brasileiro.
4. Fallback: quando a leitura `dd-mm-yyyy` produz um mês maior que 12 e um dia que caberia como mês, o valor é reinterpretado como `mm-dd-yyyy`.
5. A data é validada no calendário. O que não formar uma data real fica vazio.

| Entrada | Saída | Observação |
|---|---|---|
| `1910-09-01` | `1910-09-01` | ISO |
| `01/09/1910` | `1910-09-01` | brasileiro |
| `1910/09/01` | `1910-09-01` | ISO com barra |
| `05-04-1999` | `1999-04-05` | ambíguo, lido como dd-mm-yyyy |
| `25/12/2020` | `2020-12-25` | dd/mm/yyyy |
| `12/25/2020` | `2020-12-25` | mês 25 não existe, fallback para mm/dd/yyyy |
| `2024-01-18T10:00:00-03:00` | `2024-01-18` | datahora com fuso |
| `2024-01-18 10:00:00` | `2024-01-18` | datahora sem fuso |
| `31/02/2020` | vazio | dia inexistente no calendário |
| `18/01/24` | vazio | ano de 2 dígitos não é aceito |
| `19100901` (número) | vazio | sem separadores |
| `ontem` | vazio | não é data |

### 5.6 Cores

A coluna `Cores` traz as cores separadas por `|`, sem espaços: `preto|branco|vermelho`.

O campo `colors` **tem que ser uma lista**. Qualquer outro formato - string única, número, objeto - resulta em campo vazio. Itens vazios dentro da lista são descartados.

| Entrada | Saída |
|---|---|
| `["preto","branco"]` | `preto\|branco` |
| `["azul","branco",""]` | `azul\|branco` |
| `[]` | vazio |
| `"rosa"` | vazio, não é lista |
| `"preto, branco"` | vazio, não é lista |
| `null` | vazio |

### 5.7 Jogadores fora do formato de lista

O campo `players` normalmente é uma lista de objetos, mas o script tolera variações:

| Entrada | Comportamento |
|---|---|
| lista de objetos | processada normalmente |
| **um objeto único**, sem lista | tratado como um único jogador, e gravado |
| `null`, ausente ou `""` | clube sem jogadores, nenhuma linha em players.csv |
| outro tipo, como número ou string | clube é gravado, jogadores ignorados, motivo `players em formato inesperado` |
| lista com item que não é objeto | os demais itens seguem; o item inválido gera o motivo `jogador em formato inesperado` |

### 5.8 Campos vazios

Qualquer campo ausente, `null` ou `""` vira **campo vazio** no CSV. Não existe valor de preenchimento, nem `N/A`, nem `0`.

Regras de conversão aplicadas na escrita:

- Textos têm os espaços das pontas removidos.
- Números de ponto flutuante com valor inteiro perdem a parte decimal: `26.0` grava `26`.
- Booleanos gravam `true` ou `false`.
- `NaN`, `Infinity` e `-Infinity` - que o parser do Python aceita, apesar de não serem JSON válido - gravam campo vazio. O mesmo vale para valores que estouram para infinito, como `1e400`.
- Listas e objetos em campos que deveriam ser simples são gravados como JSON compacto, em vez de derrubar o registro.

### 5.9 Duplicidade

O script **não** verifica duplicidade de `club_id` nem de `player_id`. Registros repetidos passam para os CSVs como vieram.

Foi uma decisão consciente: manter essa checagem exigiria acumular todos os ids vistos em memória, o que quebraria a garantia de consumo constante de RAM em arquivos grandes. A unicidade é responsabilidade do destino, onde uma constraint resolve o problema sem custo de memória.

### 5.10 Campos ignorados

Campos presentes no JSONL que não estão nas colunas pedidas - como `titles`, `nationality` e `market_value` - são simplesmente ignorados. Sua presença ou ausência não afeta o processamento.

---

## 6. Robustez

A premissa do projeto é que os arquivos processados podem ser enormes e mal formados, e que **nenhuma irregularidade de dado pode interromper a execução**. Ao mesmo tempo, uma falha de infraestrutura **não pode passar em silêncio**, porque um CSV truncado com código de saída 0 é pior do que uma falha explícita.

A distinção central do tratamento de erros é essa:

- **Problema no dado** - o registro é descartado, contabilizado, e a execução continua.
- **Problema de ambiente**, como leitura, escrita, disco ou permissão - a execução para, avisa e encerra com código 1.

### 6.1 Problemas de dado: descartar e continuar

São tratados por três redes de proteção aninhadas: uma no parse do JSON, uma no processamento do clube e uma no processamento de cada jogador. Um erro em um jogador não derruba o clube; um erro em um clube não derruba o arquivo.

| Situação | Tratamento | Motivo registrado |
|---|---|---|
| JSON malformado na linha | linha descartada, mensagem do parser no detalhe | `json inválido` |
| Linha válida que não é um objeto: array, string, número | linha descartada | `linha não é um objeto json` |
| Campeonato fora de Série A/B | clube e jogadores descartados | `championship inválido` |
| `club_id` ausente, `null` ou vazio | clube e jogadores descartados | `club_id ausente` |
| `player_id` ausente, `null` ou vazio | jogador descartado, clube mantido | `player_id ausente` |
| `players` em formato inesperado | clube mantido, jogadores ignorados | `players em formato inesperado` |
| Item da lista de jogadores que não é objeto | item descartado, restantes mantidos | `jogador em formato inesperado` |
| Qualquer exceção não prevista no clube | clube descartado, mensagem no detalhe | `erro inesperado no clube` |
| Qualquer exceção não prevista no jogador | jogador descartado, mensagem no detalhe | `erro inesperado no jogador` |
| Linha em branco | ignorada silenciosamente, sem registro e sem contador | - |
| Data inválida, campo nulo, tipo inesperado em campo simples | campo vira vazio, registro mantido | - |

Todos os motivos aparecem agrupados e contados no resumo final, mesmo sem o `--skipped`.

### 6.2 Encoding

- A entrada é lida com `encoding="utf-8-sig"` e `errors="replace"`: o BOM é consumido de forma transparente quando existe, e bytes inválidos não levantam exceção - viram o caractere de substituição.
- A saída também usa `errors="replace"`. Isso resolve um caso real: sequências de escape JSON podem produzir *surrogates* isolados, como `"\ud800"`, que não são codificáveis em UTF-8 e levantariam `UnicodeEncodeError` no meio da escrita. Sem esse tratamento, um caractere desses fazia o registro inteiro ser descartado como erro inesperado - e, quando o caractere estava em um campo que ia para o `skipped.csv`, a própria linha de descarte falhava, deixando o contador inconsistente com o arquivo.

### 6.3 Volume: arquivos grandes

- **Leitura em streaming.** `for linha in arquivo` processa uma linha por vez.
- **Passagem única.** Os dois ou três CSVs são escritos no mesmo laço. Dobrar a quantidade de arquivos de saída não dobra o tempo de leitura.
- **Memória constante.** Nenhuma estrutura acumula dados entre linhas. O único estado que cresce é o dicionário de contadores, limitado ao número de motivos distintos.
- **Progresso visível.** Uma linha a cada 10.000 registros lidos, com `flush` imediato, para acompanhar o andamento em execuções longas.

### 6.4 Problemas de ambiente: parar e avisar

| Situação | Tratamento |
|---|---|
| Arquivo de entrada inexistente, sem permissão ou que é um diretório | mensagem no `stderr`, encerra com código 1, sem gravar nada |
| Arquivo de entrada com extensão diferente de `.jsonl` | mesmo comportamento. Como efeito colateral, também impede apontar o `--entrada` para um dos CSVs de saída, o que destruiria o arquivo silenciosamente |
| CSV de saída aberto no Excel ou em outro programa | detectado **antes** do processamento, com mensagem pedindo que o arquivo seja fechado. Os CSVs anteriores ficam intactos |
| Diretório de saída sem permissão de escrita | erro na criação dos arquivos, mensagem no `stderr`, código 1 |
| Disco cheio durante a escrita | a execução para imediatamente. Sem esse tratamento, o erro seria capturado pela rede de proteção do clube e todo o resto do arquivo viraria descarte, terminando com código 0 e um CSV truncado com aparência de sucesso |
| Erro de leitura no meio do arquivo, como rede caindo ou disco com defeito | mesmo tratamento: o laço de leitura também está protegido, então a falha não passa batido |
| Falha no fechamento dos arquivos | o `close()` executa o *flush* final, e é nele que o disco cheio costuma aparecer. Todos os arquivos são fechados mesmo que um deles falhe, e o erro é reportado |

Nos três últimos casos o resumo com os contadores parciais é impresso, seguido do aviso `EXECUÇÃO INTERROMPIDA POR FALHA DE LEITURA/ESCRITA` e do alerta de que os arquivos estão incompletos. O código de saída é 1, o que permite que um agendador detecte a falha.

### 6.5 Limitações conhecidas

Situações identificadas e deliberadamente não tratadas:

- **Linha única gigantesca.** Se o arquivo não tiver quebras de linha - por exemplo um `.json` com um array inteiro em uma linha só, renomeado para `.jsonl` - a leitura de uma única linha pode esgotar a memória. A validação de extensão reduz o risco, mas não elimina.
- **Interrupção pelo teclado.** `Ctrl+C` encerra sem imprimir o resumo parcial.
- **Saída redirecionada.** Um `| head` no comando pode fazer o `print` de progresso falhar. Quando a saída é redirecionada, o Python usa o encoding da região (cp1252 no Windows pt-BR), que cobre toda a acentuação do português; o risco fica restrito a caminhos de arquivo com caracteres fora dessa tabela.
- **Código de saída quando tudo é descartado.** Um arquivo no formato errado, cujas linhas sejam todas inválidas, gera CSVs apenas com cabeçalho e ainda assim encerra com código 0.
- **Injeção de fórmula no Excel.** Um valor de texto começando com `=`, `+`, `-` ou `@` é interpretado como fórmula ao abrir o CSV no Excel. Os valores são gravados literalmente, sem prefixo de proteção.

---

## 7. Estrutura dos arquivos

```
desafio-batch/
|-- gerar_csv.py          script único, sem dependências externas
|-- sample_clubes.jsonl   arquivo de exemplo, entrada padrão
|-- README.md             este arquivo
|-- .gitignore            ignora os CSVs gerados e artefatos do Python
|-- clubs.csv             gerado pela execução
|-- players.csv           gerado pela execução
`-- skipped.csv           gerado pela execução, somente com --skipped
```

Os três CSVs estão no `.gitignore`: são produto da execução, não código-fonte.

### Organização interna do gerar_csv.py

O script tem 455 linhas, divididas em três blocos.

**Configuração** - constantes no topo do arquivo, que concentram tudo que pode mudar sem alterar lógica: caminhos e nomes de arquivo, extensão exigida, campeonatos aceitos, intervalo de progresso e o mapeamento das colunas.

O mapeamento é uma lista de pares `(cabeçalho do CSV, chave no JSONL)`:

```python
COLUNAS_CLUBS = [
    ("Id do Clube", "club_id"),
    ("Nome", "name"),
    ...
]
```

Incluir, remover ou renomear uma coluna é editar essa lista. O cabeçalho e as linhas de dados vêm os dois da mesma fonte, então não existe risco de ficarem dessincronizados.

**Normalização** - funções puras, sem efeito colateral, cada uma com uma responsabilidade:

| Função | Responsabilidade |
|---|---|
| `texto` | converte qualquer valor JSON em texto pronto para o CSV |
| `constante_json_para_nulo` | transforma `NaN` e `Infinity` em nulo durante o parse |
| `normalizar_campeonato` | remove acentos, sobe para caixa alta, tira não alfanuméricos |
| `classificar_campeonato` | decide se é Série A, Série B ou descarte |
| `normalizar_data` | converte os formatos aceitos para `yyyy-MM-dd` |
| `normalizar_cores` | monta a string separada por `\|` |
| `como_lista_de_jogadores` | resolve lista, objeto único ou ausência |
| `valor_da_coluna` | lê uma chave do objeto aplicando a normalização correta |

**Execução** - o fluxo do programa:

| Função | Responsabilidade |
|---|---|
| `resolver_entrada` | monta o caminho do arquivo de entrada |
| `validar_extensao` | exige `.jsonl` |
| `abrir_entrada` | primeira validação, abre a entrada ou encerra |
| `verificar_saidas_gravaveis` | detecta CSV travado antes de processar |
| `fechar_arquivos` | fecha tudo e reporta falha de *flush* |
| `novo_writer` | cria um CSV no padrão RFC 4180 e escreve o cabeçalho |
| `processar` | laço único de leitura e escrita, com as redes de proteção e os contadores |
| `imprimir_resumo` | contadores finais e aviso de execução incompleta |
| `main` | ordem das validações, ciclo de vida dos arquivos e código de saída |
