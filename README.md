# ISF Analyzer

Aplicativo local em Python/Streamlit para análise de formas de onda Tektronix `.ISF`, com foco em pulsos, ringing, ringdown, ressonância e experimentos de eletroporação.

> Histórico de versões: [`governance/CHANGELOG.md`](./governance/CHANGELOG.md)
> Governança/auditoria: [`governance/GOVERNANCE.md`](./governance/GOVERNANCE.md) e [`governance/AUDIT_2026-06-29_CHANNEL_STATISTICS.md`](./governance/AUDIT_2026-06-29_CHANNEL_STATISTICS.md)
> Relatórios de validação: [`governance/VALIDATION_RINGDOWN.md`](./governance/VALIDATION_RINGDOWN.md)

---

## 🇧🇷 PT-BR

### Visão Geral

O **ISF Analyzer** lê arquivos binários `.ISF` exportados por osciloscópios Tektronix, converte os dados para unidades físicas e oferece uma interface Streamlit para inspeção, comparação e extração de métricas de sinais pulsados. O fluxo principal foi pensado para análise de ringing/ringdown em janelas configuráveis, com seleção visual de picos e diagnóstico por arquivo.

A versão `v0.5.4` mantém a arquitetura modular e ajusta a visualização da envoltória: a linha vermelha agora passa pelos máximos selecionados dos lóbulos ressonantes; as métricas exponenciais tau/R² continuam no resumo numérico. A versão `v0.5.0` reorganizou o projeto em uma arquitetura modular inspirada em DDD/Clean Architecture: `app.py` é apenas o ponto de entrada; a leitura de arquivos fica em `infrastructure/`; os cálculos científicos em `domain/` e `application/`; e a interface Streamlit em `presentation/`.

### Funcionalidades

- Upload local de um ou vários arquivos `.ISF` ou de um `.ZIP` com pastas preservadas.
- Parser Tektronix robusto para bloco binário `:CURV #`.
- Conversão para tempo e amplitude usando metadados do cabeçalho (`XINCR`, `XZERO`, `YMULT`, `YOFF`, `YZERO`).
- Correção de baseline e métricas de forma de onda.
- Operações de análise para **Sinais**, **Envelope**, **Comparação** e **Potência**, com seleção automática CH1/CH2.
- Detecção de picos de ringdown por arquivo antes da sobreposição visual.
- Limites do detector de cristas ajustáveis no Envelope. Em corrente, o piso vem do ruído e da resolução do arquivo, e não de um valor fixo em volts.
- Seleção automática ou manual de picos no Envelope, por padrão usando os **3 picos finais** do sinal e desenhando a envoltória ajustada no mesmo eixo do gráfico principal.
- Comparação normalizada entre curvas, incluindo Tensão×Corrente, Corrente×Corrente e Tensão×Tensão.
- Métricas de deslocamento de ressonância, similaridade e decaimento.
- Análise de potência para pares tensão/corrente com seletor restrito a CH1=tensão e CH2=corrente. Trocar a tensão traz a corrente do mesmo pulso e da mesma pasta; pares de pulsos ou pastas diferentes geram aviso, e só o intervalo de tempo comum aos dois canais entra na energia. É possível remover o offset de V e I e integrar só um trecho; a energia com e sem offset aparece sempre.
- Estatísticas de sequência para decaimento médio de tensão e acréscimo médio de corrente, calculadas por pasta.
- Padronização opcional de séries por pasta, mantendo os primeiros N `TXXXX` comuns quando uma pasta tem mais aquisições que outra; um aviso diz quantos arquivos ficaram de fora.
- Exportação e inspeção de metadados/cabeçalho bruto dos arquivos. Energia resistiva (V²/R) e campo elétrico ficam vazios nas tabelas de canais de corrente; na comparação de duas correntes, aparece a integral de i² (A²·s).
- Paleta fixa por ordem de curva para manter consistência visual entre abas.

### Estrutura

| Arquivo | Descrição |
|---|---|
| `app.py` | Ponto de entrada mínimo que chama a interface Streamlit |
| `ensaisf/domain/` | Regras científicas e métricas independentes da interface |
| `ensaisf/application/` | Casos de uso de análise, tabelas de métricas e potência |
| `ensaisf/infrastructure/` | Leitura de uploads, ZIPs, `.ISF` e exportação CSV |
| `ensaisf/presentation/` | Interface Streamlit, páginas, gráficos, estado visual e tema |
| `ensaisf/isf_parser.py` | Parser de arquivos Tektronix `.ISF` |
| `ensaisf/analysis.py` | Núcleo legado validado de métricas, picos, comparação e potência |
| `ensaisf/channels.py` | Classificação automática CH1=tensão e CH2=corrente |
| `requirements.txt` | Dependências Python |
| `run_windows.bat` | Atalho de execução no Windows |
| `run_linux_mac.sh` | Atalho de execução no Linux/macOS |
| `governance/CHANGELOG.md` | Histórico de versões |
| `governance/GOVERNANCE.md` | Regras de governança, auditoria e não redundância |
| `governance/VALIDATION_RINGDOWN.md` | Registro da validação do detector de ringdown |
| `governance/AUDIT_REPORT.md` | Auditoria técnica do fluxo validado anterior |
| `governance/AUDIT_2026-06-29_CHANNEL_STATISTICS.md` | Auditoria da atualização CH1/CH2 e estatísticas |

### Instalação

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

No Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Execução

```powershell
streamlit run app.py
```

No Windows, também é possível usar:

```bat
run_windows.bat
```

No Linux/macOS:

```bash
./run_linux_mac.sh
```

### Fluxo de Envelope

1. Carregue arquivos `.ISF` diretamente ou qualquer `.ZIP` contendo arquivos `.ISF`. O app não depende de um ZIP específico; ele preserva o nome do ZIP e o caminho interno para evitar colisões de nomes iguais.
2. Se houver pastas/grupos com quantidades diferentes de aquisições, mantenha **Padronizar quantidade por pasta/grupo** ativo para usar os primeiros N `TXXXX` comuns em cada grupo. Esse N é calculado dinamicamente para cada carga.
3. Ajuste a janela de ringing, o limiar de pico e a distância mínima entre picos. A janela padrão (−100 a 500 µs) inclui a subida do sinal: para as métricas de ringing da Comparação e da Exportação medirem só o decaimento, marque **Começar no maior pico de cada arquivo**.
4. Use a seleção automática para iniciar com os **3 picos finais** por curva. Esse é o padrão recomendado para o ringdown final.
5. Clique em um pico selecionado para removê-lo ou em um candidato para adicioná-lo.
6. O gráfico do item 2 mostra a onda completa, os picos selecionados e, quando houver ajuste válido, a envoltória em vermelho. Essa linha agora é ajustada usando as coordenadas dos picos selecionados, não a proeminência pico-vale; o item 3 continua separado para resumo e comparação numérica.

### Validação

```powershell
python -m py_compile app.py ensaisf\*.py ensaisf\**\*.py ensaisf\**\*.py
```

```powershell
pip install pytest
pytest
```

Os testes em `tests/` usam só sinais sintéticos.

O detector validado em `v0.3.24` processa cada forma de onda individualmente, identifica a maior crista de ressonância forçada e acompanha as cristas naturais seguintes usando o período estimado. Consulte [`governance/VALIDATION_RINGDOWN.md`](./governance/VALIDATION_RINGDOWN.md) para detalhes.

### Observações Técnicas

- A aplicação é local; os arquivos enviados pelo usuário são processados no ambiente Streamlit em execução.
- A seleção por clique no Envelope depende de `streamlit-image-coordinates`. Sem esse pacote, o app continua abrindo, mas a seleção por clique fica indisponível.
- O início dos dados em `:CURVE #<n><tamanho>` é calculado pelo número de dígitos do tamanho. Antes, quando os primeiros bytes da onda coincidiam com dígitos ASCII (0x30 a 0x39), amostras eram perdidas ou a onda inteira saía errada, sem aviso.
- Arquivos `.ISF` com cabeçalhos incompletos ou formatos binários não previstos podem gerar erro de parsing. Arquivos com menos amostras do que o cabeçalho declara são lidos com aviso.
- Sinal que passa do limite da escala do osciloscópio é cortado na origem: o programa avisa quais arquivos têm amostras no limite, mas não recupera o pico.
- O decremento logarítmico padrão só conta os pares de picos em queda e, com ruído, vê decaimento até onde não há. A opção **Decremento com todos os pares de picos** conta todos, um por ciclo, do maior até o nível do ruído (8 vezes o desvio do trecho antes do disparo), e muda também o amortecimento e o Q. A exportação traz sempre os dois: `log_decrement_so_quedas` e `log_decrement_todos_os_pares`.
- Com ruído, as últimas cristas de tensão podem medir o próprio ruído e aumentar τ. Veja a opção **Ignorar, também em tensão, as cristas no nível do ruído** em **Limites do detector de cristas**.
- Cristas em zero ou abaixo dele ficam fora do ajuste da envoltória, com aviso.
- A Comparação usa todas as amostras. Antes, registros com mais de 50.000 pontos eram reduzidos por salto, e a correlação, o NRMSE e o atraso deles mudam em relação às versões anteriores.
- As duas opções que mudam resultados ficam registradas na tela e na última coluna dos CSVs: `opcao_offset` (`mantido` ou `removido`) no V-I-P e `opcao_inicio_ringing` (`inicio_da_janela` ou `maior_pico`) nas métricas de ringing e na comparação entre sinais do mesmo tipo.
- Para manter reprodutibilidade, registre a versão do app, os parâmetros da janela de análise e os arquivos usados na validação.

### Licença

Distribuído sob **MIT**. Veja [`LICENSE`](./LICENSE).

---

## 🇺🇸 English

### Overview

**ISF Analyzer** reads Tektronix `.ISF` binary waveform files, converts them to physical units, and provides a Streamlit interface for signal inspection, comparison, and metric extraction. The main workflow targets pulse, ringing and ringdown analysis with configurable windows, visual peak selection, and per-file diagnostics.

Version `v0.5.4` keeps the modular architecture and adjusts the envelope display: the red line now passes through the selected maxima of the resonant lobes; the exponential tau/R² metrics remain in the numerical summary. Version `v0.5.0` reorganized the project into a DDD/Clean Architecture-inspired modular layout: `app.py` is only the entry point; file loading lives in `infrastructure/`; scientific calculations live in `domain/` and `application/`; and the Streamlit UI lives in `presentation/`.

### Features

- Local upload of one or multiple `.ISF` files or a `.ZIP` with preserved folders.
- Robust Tektronix parser for binary `:CURV #` blocks.
- Time and amplitude conversion from header metadata (`XINCR`, `XZERO`, `YMULT`, `YOFF`, `YZERO`).
- Baseline correction and waveform metrics.
- Analysis operations for **Signals**, **Envelope**, **Comparison**, and **Power**, with automatic CH1/CH2 selection.
- Per-file ringdown peak detection before visual overlay.
- Adjustable limits for the Envelope crest detector. For current, the floor comes from the noise and resolution of the file, not from a fixed value in volts.
- Automatic or manual peak selection in the Envelope workflow, using the **final three peaks** by default and overlaying the fitted envelope on the main selection graph.
- Normalized curve comparison, including Voltage×Current, Current×Current, and Voltage×Voltage.
- Resonance shift, similarity, and decay metrics.
- Power analysis for voltage/current pairs with selectors restricted to CH1=voltage and CH2=current. Changing the voltage brings the current of the same pulse and folder; pairs from different pulses or folders raise a warning, and only the time interval shared by both channels counts toward energy. The V and I offset can be removed and a single stretch integrated; the energy with and without offset is always shown.
- Pulse-sequence statistics for mean voltage-amplitude decay and mean current-amplitude increase, computed per folder.
- Optional per-folder sequence standardization, keeping the first common `TXXXX` acquisitions when one folder has more captures than another; a warning tells how many files were left out.
- Export plus metadata/raw-header inspection. Resistive energy (V²/R) and electric field are left empty in the tables for current channels; the comparison of two currents shows the integral of i² (A²·s).
- Fixed curve color order across tabs for visual consistency.

### Structure

| File | Description |
|---|---|
| `app.py` | Minimal entry point that calls the Streamlit interface |
| `ensaisf/domain/` | Scientific rules and metrics independent from the UI |
| `ensaisf/application/` | Analysis use cases, metric tables, and power workflow |
| `ensaisf/infrastructure/` | Upload, ZIP, `.ISF`, and CSV export adapters |
| `ensaisf/presentation/` | Streamlit UI, pages, plots, visual state, and theme |
| `ensaisf/isf_parser.py` | Tektronix `.ISF` parser |
| `ensaisf/analysis.py` | Validated legacy core for metrics, peaks, comparison and power |
| `ensaisf/channels.py` | Automatic CH1=voltage and CH2=current classification |
| `requirements.txt` | Python dependencies |
| `run_windows.bat` | Windows launcher |
| `run_linux_mac.sh` | Linux/macOS launcher |
| `governance/CHANGELOG.md` | Release history |
| `governance/GOVERNANCE.md` | Governance, audit, and non-redundancy rules |
| `governance/VALIDATION_RINGDOWN.md` | Ringdown detector validation notes |
| `governance/AUDIT_REPORT.md` | Previous technical audit of the validated workflow |
| `governance/AUDIT_2026-06-29_CHANNEL_STATISTICS.md` | Audit of the CH1/CH2 and statistics update |

### Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run

```powershell
streamlit run app.py
```

On Windows, you can also use:

```bat
run_windows.bat
```

On Linux/macOS:

```bash
./run_linux_mac.sh
```

### Envelope Workflow

1. Upload `.ISF` files directly or a `.ZIP` containing folders, for example `1 Pulse/T0000CH1.ISF` and `8 Pulse/T0000CH1.ISF`.
2. If folders have different acquisition counts, keep **Padronizar quantidade por pasta** enabled to use the first common N `TXXXX` acquisitions per folder.
3. Adjust the ringing window, peak threshold, and minimum peak distance. The default window (−100 to 500 µs) includes the signal rise: for the ringing metrics in Comparison and Export to measure only the decay, check **Começar no maior pico de cada arquivo** (start at the largest peak of each file).
4. Use automatic selection to start with the **final three peaks** per curve. This is the recommended default for the final ringdown.
5. Click a selected peak to remove it, or a candidate peak to add it.
6. The item-2 graph shows the full waveform, selected peaks, and the fitted envelope in red when available. The red curve is now fitted from the selected peak coordinates, not from peak-to-valley prominence; item 3 remains separated for summary and numerical comparison.

### Validation

```powershell
python -m py_compile app.py ensaisf\*.py ensaisf\**\*.py ensaisf\**\*.py
```

```powershell
pip install pytest
pytest
```

The tests in `tests/` use synthetic signals only.

The detector validated in `v0.3.24` processes each waveform independently, identifies the largest forced-resonance crest, and tracks the following natural crests using the estimated period. See [`governance/VALIDATION_RINGDOWN.md`](./governance/VALIDATION_RINGDOWN.md) for details.

### Technical Notes

- The application is local; uploaded files are processed by the running Streamlit environment.
- Click-based Envelope selection depends on `streamlit-image-coordinates`. Without it, the app still runs, but click selection is unavailable.
- The data start in `:CURVE #<n><length>` is computed from the number of length digits. Previously, when the first waveform bytes matched ASCII digits (0x30 to 0x39), samples were lost or the whole waveform came out wrong, with no warning.
- `.ISF` files with incomplete headers or unsupported binary formats may raise parsing errors. Files with fewer samples than the header declares are read with a warning.
- A signal beyond the oscilloscope scale is clipped at the source: the program tells which files have samples at the limit, but cannot recover the peak.
- The default logarithmic decrement counts only decreasing peak pairs and, with noise, sees decay even where there is none. The option **Decremento com todos os pares de picos** (decrement from all peak pairs) counts every pair, one peak per cycle, from the largest down to the noise level (8 times the deviation of the stretch before the trigger), and also changes damping and Q. The export always carries both: `log_decrement_so_quedas` and `log_decrement_todos_os_pares`.
- With noise, the last voltage crests may measure the noise itself and increase τ. See the option **Ignorar, também em tensão, as cristas no nível do ruído** (ignore noise-level crests in voltage too) under **Limites do detector de cristas**.
- Crests at or below zero are left out of the envelope fit, with a warning.
- Comparison uses every sample. Records with more than 50,000 points used to be reduced to one sample in N, so their correlation, NRMSE and delay differ from earlier versions.
- The two options that change results are recorded on screen and in the last column of the CSV files: `opcao_offset` (`mantido`, kept, or `removido`, removed) in V-I-P, and `opcao_inicio_ringing` (`inicio_da_janela`, window start, or `maior_pico`, largest peak) in the ringing metrics and in the comparison between signals of the same type.
- For reproducibility, record the app version, analysis-window parameters, and files used for validation.

### License

Distributed under **MIT**. See [`LICENSE`](./LICENSE).
