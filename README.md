# CAEST | Recálculo independente do Instagram

O pacote contém os nove CSVs analisados, o CAEST_Radar_V3_CSV_Originais.html, o código auditoria.py, as dependências e uma execução documentada em exemplo/. Abra relatorio.html dentro de exemplo/ para ver o resultado antes de instalar. A pasta resultados/ será criada na sua primeira execução. Os relatórios são locais.

## Instalação no MacBook Intel sem Homebrew

1. Extraia CAEST_Auditoria.zip no Finder. Abra o Terminal e entre na pasta descompactada. Se a pasta tiver outro nome, digite cd seguido de um espaço, arraste a pasta do Finder até a janela do Terminal e pressione Enter.

```bash
cd "$HOME/Downloads/CAEST_Auditoria"
uname -m
sw_vers -productVersion
ls
```

Confira se aparece x86_64 e se a pasta contém auditoria.py e dados. Para rodar a etapa de navegador, use preferencialmente macOS 14 ou posterior, conforme os requisitos atuais do Playwright. Em versões antigas, comece pela etapa de cálculo com pandas. A disponibilidade do navegador depende do macOS.

1. Confira se já tem o Python solicitado. No Mac com Anaconda, o segundo comando permite verificar a instalação que você já usou, caso o arquivo exista.

```bash
python3.13 --version
/usr/local/anaconda3/bin/python3 --version
```

Se um dos executáveis mostrar Python 3.13.5, use esse caminho na próxima etapa. Se precisar instalar, abra a [página oficial do Python 3.13.5](https://www.python.org/downloads/release/python-3135/) e escolha **macOS 64-bit universal2 installer**. Execute o pacote .pkg com a instalação padrão do CPython. Conclua a configuração abrindo **Install Certificates.command** na pasta Aplicativos → Python 3.13. A edição padrão é a usada nos testes. O instalador universal2 atende à arquitetura Intel. A versão foi fixada por reprodutibilidade do TCC.

1. Crie um ambiente isolado. Execute apenas uma das alternativas para criar o mesmo ambiente. Com o instalador oficial, use

```bash
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 --version
/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 -m venv .venv-caest
```

Se a instalação do Anaconda já for 3.13.5, o comando equivalente é

```bash
/usr/local/anaconda3/bin/python3 -m venv .venv-caest
```

Todos os comandos seguintes chamam o Python do ambiente explicitamente. Isso permite usar o Terminal mesmo quando aparece (base) no prompt. Os pacotes globais do Anaconda ficam isolados. Não é necessário instalar Homebrew, executar sudo ou compilar o pandas.

1. Instale as bibliotecas de cálculo. Esses comandos requerem internet durante a instalação.

```bash
.venv-caest/bin/python -m pip install --only-binary=:all: -r requirements.txt
.venv-caest/bin/python -c 'import sys, platform, pandas, numpy; print(sys.version, platform.machine(), pandas.__version__, numpy.__version__)'
.venv-caest/bin/python auditoria.py --so-python
```

Espere Python 3.13.5, x86_64, pandas 2.2.3 e NumPy 2.2.6. O modo --so-python permite inspecionar dados, tabelas e cálculos sem abrir o navegador. A coluna de comparação ficará PENDENTE e os testes ainda estarão por executar. A versão do Python e a do pandas são verificadas pelo script.

1. Para completar o percurso da Figura 1, instale a automação e o Chromium.

```bash
.venv-caest/bin/python -m pip install --only-binary=:all: -r requirements-painel.txt
.venv-caest/bin/python -m pip check
.venv-caest/bin/python -m playwright install chromium --only-shell
.venv-caest/bin/python auditoria.py
open resultados
```

Abra a pasta mais recente e clique em **relatorio.html**. A execução usa o navegador em segundo plano, com uma sessão temporária e requisições externas da página bloqueadas. Após instalar, o processamento pode ser feito localmente. Para repetir, entre na mesma pasta e execute apenas `.venv-caest/bin/python auditoria.py`.

Se o download do Chromium estiver indisponível e o Google Chrome já estiver instalado e for compatível com o macOS, depois de instalar requirements-painel.txt use

```bash
.venv-caest/bin/python auditoria.py --chrome
```

## Repetir com novos arquivos e filtros

Guarde entre aspas os caminhos que contêm espaços. O padrão usa a conta caest.unemat.aia.roo e todas as datas disponíveis. Datas são inclusivas, no formato AAAA-MM-DD.

```bash
.venv-caest/bin/python auditoria.py --inicio 2026-06-01 --fim 2026-06-30
.venv-caest/bin/python auditoria.py --conta todas
.venv-caest/bin/python auditoria.py --conta bibliotecaunematroo
.venv-caest/bin/python auditoria.py --dados "$HOME/Downloads/Nova exportacao" --saida resultados_novos
.venv-caest/bin/python auditoria.py --painel "$HOME/Downloads/CAEST_Radar_V3_Corrigido.html"
```

Em --dados informe uma pasta com um único lote de nove CSVs originais em inglês, sem abrir e salvar previamente no Excel. O arquivo de posts pode mudar de nome. Mantenha os títulos internos e as colunas. A pasta de saída deve ficar fora da pasta de dados. O programa rejeita relatórios desconhecidos, repetidos, ausentes e cabeçalhos incompatíveis. As versões Radar Pizza e V3 Corrigido foram verificadas. Outros painéis podem exigir ajustes nos seletores e nomes dos cartões em CARDS, extract, filters e upload. Use somente um HTML local que você conhece.

| Arquivo ou cabeçalho                                      | Conteúdo                                                       |
| --------------------------------------------------------- | -------------------------------------------------------------- |
| Views, Reach, Interactions, Visits, Link clicks e Follows | Seis séries Date e Primary, identificadas pelo título interno  |
| CSV com Post ID e Publish time                            | Publicações acumuladas Lifetime, com métricas por post e conta |
| Audience.csv                                              | Seguidores, idade, gênero, cidades e países                    |
| Top content formats.csv                                   | Quantidades agregadas de Stories e Posts                       |

Os oito relatórios resumidos deste lote estão em UTF-16 com indicação sep=, e o CSV de posts usa UTF-8 com BOM. O código lê aspas, vírgulas e quebras de linha nas legendas. Os IDs longos permanecem em texto. No Excel, importe publicacoes.csv por Dados → De Texto/CSV, defina Post ID como texto e use ponto e vírgula como separador.

## O que a conferência mede

A Figura 1 informa os totais de indicadores e testes. A seleção abaixo operacionaliza esses totais para os nove CSVs. A execução de referência usa o CAEST Radar com gráficos de pizza. Os números são reproduzidos em pandas antes de o navegador receber os arquivos. O Playwright lê os cartões exibidos no HTML por seção e rótulo, sem consultar variáveis ou chamar fórmulas internas para obter os resultados esperados.

| Nº  | Indicador                    | Operação                                                       | Resultado de referência |
| --- | ---------------------------- | -------------------------------------------------------------- | ----------------------: |
| 1   | Publicações                  | Contagem após deduplicação e filtros                           |                      22 |
| 2   | Visualizações dos posts      | Soma de Views                                                  |                  25.416 |
| 3   | Alcance dos posts            | Soma de Reach presente                                         |                  16.469 |
| 4   | Interações dos posts         | Soma das quatro ações em registros completos                   |                     731 |
| 5   | Engajamento ponderado        | 100 × soma de interações elegíveis ÷ soma de alcance elegível  |                    4,4% |
| 6   | Compartilhamentos            | Soma de Shares                                                 |                     265 |
| 7   | Salvamentos                  | Soma de Saves                                                  |                      16 |
| 8   | Maior intervalo              | Máximo da diferença em dias entre datas distintas consecutivas |                 72 dias |
| 9   | Visualizações diárias        | Soma de Primary em Views                                       |                  83.723 |
| 10  | Alcance diário somado        | Soma de Primary em Reach                                       |                  25.830 |
| 11  | Interações diárias           | Soma de Primary em Interactions                                |                   4.404 |
| 12  | Visitas ao perfil            | Soma de Primary em Visits                                      |                     847 |
| 13  | Cliques                      | Soma de Primary em Link clicks                                 |                      37 |
| 14  | Novos seguidores registrados | Soma de Primary em Follows                                     |                     282 |
| 15  | Seguidores no retrato        | Valor informado em Audience                                    |                     254 |

### Reprodução do indicador 5

Para cada post, some Likes, Shares, Comments e Saves quando os quatro componentes estiverem presentes. Zeros observados são válidos. Para a taxa, use somente os posts com essas quatro ações válidas e alcance estritamente positivo. Aplique essa seleção às duas somas. Sem denominador válido, o resultado é ausente.

No lote de referência, as 22 publicações da conta são elegíveis. As 400 curtidas, 265 compartilhamentos, 50 comentários e 16 salvamentos somam 731. A taxa é 100 × 731 ÷ 16.469 = 4,438642…%, exibida com uma casa decimal como 4,4%. Os totais diários de 4.404 e 25.830 têm outro escopo. O cartão de interações do conjunto de todas as contas inclui posts com as quatro ações, mesmo quando o alcance está ausente. Na taxa, entram somente os elegíveis.

Contagens são comparadas exatamente. Para a taxa, usa-se arredondamento decimal à casa exibida, com metade para cima. A coluna diferenca_painel_menos_bruto traz a diferença em pontos percentuais antes de arredondar, cerca de −0,038642 no exemplo. AMBOS SEM VALOR significa indisponibilidade concordante e fica fora do total de concordâncias numéricas. PENDENTE indica ausência de leitura, DIVERGE indica resultados distintos e ILEGÍVEL indica uma representação desconhecida.

## Critérios de auditoria

- As seis séries têm uma chave por dia. O código remove pares inválidos e mantém o último valor válido de cada data. O calendário vai da menor à maior data válida das séries. Um dia sem registro fica vazio. Somar um grupo sem qualquer valor válido produz ausência.
- Follows contém 122 valores entre 06/03 e 09/11/2026, com 127 lacunas internas. No calendário de 01/03 a 09/11 há 254 dias e 132 datas sem valor, incluindo os cinco primeiros dias de março. As outras cinco séries têm 254 valores. Os 282 novos seguidores registrados e os 254 seguidores no retrato descrevem medidas distintas.
- Nos posts, Publish time segue mês/dia/ano e a coluna Date identifica Lifetime. A data de publicação seleciona os posts. O alcance e as interações representam o acumulado disponível na exportação. Dias sem registros de posts não comprovam inatividade. O código preserva o dia local impresso no arquivo.
- A última ocorrência de um Post ID prevalece. Na falta dele, usa-se o link e, em último caso, uma chave da linha. Datas iguais podem corresponder a publicações diferentes. Posts sem data continuam na contagem integral e saem dos recortes com limites temporais e das séries mensais.
- Campos numéricos negativos, não finitos, contagens fracionárias ou percentuais fora de 0 a 100 geram ocorrências e são tratados como ausentes. Em contagens, um ponto ou vírgula seguido de grupos de três dígitos é tratado como separador de milhar. Confira ocorrencias.csv antes de interpretar a concordância.
- No lote original há 47 posts de seis contas. Nos 25 registros de outras contas, Reach e Follows estão vazios. Há também nove nomes de conta vazios, três legendas ausentes e 47 vazios em Data comment. Os nomes de usuário estão preenchidos. As nove fontes não apresentaram chaves duplicadas, linhas idênticas, datas inválidas ou métricas negativas.
- O filtro de conta só afeta posts. As séries diárias não identificam a conta em uma coluna. Audience e Top content formats são retratos sem filtro, com 254 seguidores, 500 Stories e 47 posts. Somar alcances entre dias ou publicações pode repetir pessoas. O período é extraído dos campos e pode diferir do nome do arquivo.
- O resumo por formato traz 20 Reels, uma imagem e um carrossel no recorte padrão. Para a proposta editorial, os dois últimos são casos individuais. Consulte os links em publicacoes.csv e os picos em picos.csv antes de atribuir resultados a temas ou campanhas.

## Casos funcionais

| Caso | Verificação                                                                  |
| ---- | ---------------------------------------------------------------------------- |
| 01   | Importação do lote, Stories, Posts e percentuais de gênero somados por faixa |
| 02   | Comparação dos 15 cartões sob os filtros da linha de comando                 |
| 03   | Todos os perfis no período integral                                          |
| 04   | Datas inicial e final iguais no dia com mais posts do perfil                 |
| 05   | Dia posterior à última observação, com recorte vazio                         |
| 06   | Até dez maiores contagens de compartilhamentos, por data e valor             |
| 07   | Quantidade de datas com Follows sobre a união de datas observadas            |
| 08   | Reimportação de Views, comparando os cartões sob os mesmos filtros           |
| 09   | Alcance zero e ausente, com taxa esperada de 10,0%                           |
| 10   | Interação incompleta, com exclusão das duas somas da taxa                    |
| 11   | Data repetida, negativo e 30 de fevereiro em uma série de controle           |
| 12   | Limpeza da sessão, nova carga dos nove originais e restauração do recorte    |

Os casos 09 a 11 usam CSVs sintéticos em memória e verificam também os cálculos em Python. Os demais utilizam os arquivos originais. Os testes de interação podem alterar temporariamente os filtros da sessão de teste. No caso 08, o Radar pode selecionar novamente o CAEST ao reimportar com todos os perfis. O teste registra a troca e reaplica o filtro inicial para conferir se houve acúmulo indevido. O conteúdo da pasta dados permanece disponível para nova execução.

## Arquivos de saída

Cada execução recebe um diretório de data e hora UTC. Os arquivos CSV usam UTF-8 com BOM, separador ponto e vírgula e campos em branco para ausências. Em comparacao.csv, a coluna python conserva o número bruto em texto com ponto decimal. A coluna python_exibido usa o padrão brasileiro.

| Saída                                             | O que conferir                                                                                                                                    |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| relatorio.html                                    | Visão local com os 15 indicadores, os totais mensais e os testes                                                                                  |
| execucao.json                                     | Ambiente, filtros, versão do navegador, hashes do código e do painel, estado e dados da taxa                                                      |
| inventario.csv                                    | Nomes, bytes, datas de modificação das cópias, cabeçalhos, períodos e SHA-256 dos nove arquivos                                                   |
| estrutura.csv e ocorrencias.csv                   | Campos, ausências, inválidos, negativos e repetições antes da limpeza. O registro é ordinal dentro da seção, excluindo cabeçalhos e linhas vazias |
| cobertura.csv e lacunas.csv                       | Cobertura integral das seis fontes e datas sem valor por métrica                                                                                  |
| serie_diaria.csv, mensal.csv e picos.csv          | Recorte diário, cobertura mensal, contagens de posts e picos incluindo empates                                                                    |
| publicacoes.csv e por_formato.csv                 | Memória por post, elegibilidade, contribuição às duas somas, medianas e taxas                                                                     |
| idades.csv, cidades.csv, paises.csv e formats.csv | Blocos agregados dos dois relatórios sem data                                                                                                     |
| captura_painel.json e comparacao.csv              | Rótulos e textos realmente exibidos pelo painel, valores calculados, diferenças e situação                                                        |
| testes.csv e evidencias_testes.json               | Resultado por caso, recortes adicionais, dados de controle e conferências detalhadas                                                              |

O código de saída 0 indica execução concluída no modo escolhido, 1 indica divergência ou falha em teste e 2 indica execução incompleta. Se faltar um arquivo, consulte inventario.csv e o campo erro em execucao.json. Se o navegador falhar, os cálculos já gravados permanecem disponíveis. Uma execução só com pandas fica marcada como SOMENTE PYTHON.

## Diagnóstico no Mac

- **Versão inesperada ou ambiente antigo**. Use o caminho completo do Python 3.13.5 e crie um ambiente com outro nome, como .venv-caest-3135. Substitua .venv-caest por esse nome nos comandos.
- **No matching distribution found**. Confira se o interpretador é CPython 3.13.5 padrão e x86_64. Atualize o pip dentro do ambiente com `.venv-caest/bin/python -m pip install --upgrade pip`. Se a falha for só na etapa do navegador, preserve o recálculo com --so-python.
- **CERTIFICATE_VERIFY_FAILED**. Para a distribuição oficial, conclua a instalação dos certificados pelo comando indicado na etapa 2. Em rede institucional, confirme o certificado da rede com o suporte de TI.
- **Executable doesn't exist**. Repita a instalação do Chromium com o mesmo executável do ambiente. Se preferir o Google Chrome instalado, use --chrome.
- **Painel incompatível ou demora na importação**. Use o HTML que acompanha o pacote. Confira o cabeçalho das fontes e o erro em execucao.json. A versão do código HTML exibida inicialmente na conversa tem outros cartões e outra estrutura de página.

## Registro do ambiente verificado

A referência foi executada em Linux x86-64 com CPython 3.13.5, pandas 2.2.3, NumPy 2.2.6, Playwright 1.55.0 e Chromium 140.0.7339.16. A resolução de pacotes binários para macOS Intel foi conferida separadamente. A execução em um Mac físico ainda precisa ser verificada no equipamento de destino. Preserve a pasta da execução feita no Mac para documentar a plataforma usada no TCC.

Fontes de instalação e compatibilidade

- [Python 3.13.5 para macOS](https://www.python.org/downloads/release/python-3135/)
- [Instalação e certificados no macOS](https://docs.python.org/3.13/using/mac.html)
- [pandas 2.2.3](https://pypi.org/project/pandas/2.2.3/#files) e [NumPy 2.2.6](https://pypi.org/project/numpy/2.2.6/#files)
- [Playwright 1.55.0](https://pypi.org/project/playwright/1.55.0/#files), [requisitos de sistema](https://playwright.dev/python/docs/intro) e [instalação de navegadores](https://playwright.dev/python/docs/browsers)
