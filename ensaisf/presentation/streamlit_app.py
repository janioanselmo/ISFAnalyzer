from __future__ import annotations

import streamlit as st

from ensaisf.channels import classify_signal_name
from ensaisf.infrastructure.upload_loader import (
    expand_uploaded_files,
    parse_uploaded_file,
    standardize_waveforms_by_group,
)
from ensaisf.presentation.pages.analysis_page import render_analysis_page
from ensaisf.presentation.pages.export_page import render_export_page
from ensaisf.presentation.pages.header_page import render_header_page
from ensaisf.presentation.state import synchronize_file_dependent_state
from ensaisf.presentation.theme import APP_VERSION, SERIES_COLORS_HEX, SERIES_COLORS_RGB


def run_app() -> None:
    """Run the Streamlit user interface."""
    st.set_page_config(
        page_title="ISF Analyzer",
        page_icon="⚡",
        layout="wide",
    )

    st.title("⚡ ISF Analyzer")
    st.caption(
        f"Analisador local para Tektronix .ISF | versão {APP_VERSION} | foco: pulso, ringing, ressonância e eletroporação"
    )

    with st.sidebar:
        st.header("Configuração da análise")

        uploaded_files = st.file_uploader(
            "Carregue arquivos Tektronix .ISF ou um .ZIP com pastas",
            type=["isf", "ISF", "zip", "ZIP"],
            accept_multiple_files=True,
            help=(
                "Você pode carregar qualquer ZIP com arquivos .ISF em qualquer estrutura de pastas. "
                "O app preserva o nome do ZIP e o caminho interno, evitando colisões de nomes iguais."
            ),
        )

        standardize_groups = st.checkbox(
            "Padronizar quantidade por pasta/grupo",
            value=True,
            help=(
                "Funciona para qualquer ZIP ou conjunto de arquivos. Quando grupos têm quantidades "
                "diferentes de aquisições TXXXX, o app calcula automaticamente o menor N comum e "
                "mantém os primeiros N TXXXX de cada grupo. Não há valor fixo no código."
            ),
        )

        gap_mm = st.number_input(
            "Distância entre eletrodos / gap (mm)",
            min_value=0.001,
            value=15.0,
            step=0.5,
            format="%.3f",
        )

        resistance_ohm = st.number_input(
            "Carga equivalente para energia resistiva (Ω)",
            min_value=0.001,
            value=50.0,
            step=1.0,
            format="%.3f",
        )

        threshold_fraction = st.slider(
            "Limiar para largura de pulso (% do pico)",
            min_value=1,
            max_value=80,
            value=10,
            step=1,
        ) / 100.0

        baseline_mode_label = st.selectbox(
            "Linha de base",
            ["t<0", "primeiros 10%"],
            index=0,
        )
        baseline_mode = "t<0" if baseline_mode_label == "t<0" else "first"

        max_plot_points = st.slider(
            "Máximo de pontos por curva no gráfico",
            min_value=5_000,
            max_value=120_000,
            value=30_000,
            step=5_000,
        )

        st.divider()
        st.subheader("Janela de ringing")
        ring_start_us = st.number_input(
            "Início da janela de ringing (µs)",
            value=-100.0,
            step=1.0,
            format="%.3f",
            key="sidebar_ring_start_us_v039",
            help="Ajuste para pegar os picos finais da oscilação natural, após o disparo principal.",
        )
        ring_end_us = st.number_input(
            "Fim da janela de ringing (µs)",
            value=500.0,
            step=1.0,
            format="%.3f",
            key="sidebar_ring_end_us_v039",
        )
        start_after_peak = st.checkbox(
            "Começar no maior pico de cada arquivo",
            value=False,
            key="sidebar_ring_start_after_peak",
            help=(
                "Vale para as métricas de ringing da Comparação e da Exportação: deixa a subida fora da medida "
                "do decaimento. O maior pico é procurado dentro da janela acima."
            ),
        )
        peak_threshold_fraction = st.slider(
            "Limiar dos picos de ringing (% do maior pico na janela)",
            min_value=1,
            max_value=50,
            value=5,
            step=1,
        ) / 100.0
        min_peak_distance_us = st.number_input(
            "Distância mínima entre picos (µs)",
            min_value=0.001,
            value=5.0,
            step=0.5,
            format="%.3f",
        )

        unbiased_decrement = st.checkbox(
            "Decremento com todos os pares de picos",
            value=False,
            key="sidebar_ring_unbiased_decrement",
            help=(
                "O cálculo padrão só conta os pares de picos em queda e, com ruído, vê decaimento até onde não há. "
                "Esta opção conta todos os pares, um pico por ciclo, do maior até 8 vezes o ruído, e muda também "
                "o amortecimento e o Q. Fica vazio quando menos de dois picos superam o ruído. "
                "Os dois valores saem sempre na exportação."
            ),
        )

    if not uploaded_files:
        st.info(
            "Carregue um ou mais arquivos `.ISF` ou qualquer `.ZIP` contendo arquivos `.ISF` na barra lateral. "
            "O `.PNG` do osciloscópio é útil para conferência visual, mas o `.ISF` contém a forma de onda real."
        )
        st.stop()

    waveforms: list[dict] = []
    errors: list[str] = []
    upload_entries, upload_expand_errors = expand_uploaded_files(uploaded_files)
    errors.extend(upload_expand_errors)

    for idx, (entry_name, entry_data) in enumerate(upload_entries):
        try:
            item = parse_uploaded_file(entry_name, entry_data)
            item.update(classify_signal_name(entry_name).as_dict())
            item["series_color_rgb"] = SERIES_COLORS_RGB[idx % len(SERIES_COLORS_RGB)]
            item["series_color_hex"] = SERIES_COLORS_HEX[idx % len(SERIES_COLORS_HEX)]
            waveforms.append(item)
        except Exception as exc:
            errors.append(f"{entry_name}: {exc}")

    waveforms_raw_count = len(waveforms)
    waveforms, group_summary_df, common_group_count = standardize_waveforms_by_group(
        waveforms,
        enabled=standardize_groups,
    )

    # Re-assign colors after optional standardization so legends stay compact.
    for idx, item in enumerate(waveforms):
        item["series_color_rgb"] = SERIES_COLORS_RGB[idx % len(SERIES_COLORS_RGB)]
        item["series_color_hex"] = SERIES_COLORS_HEX[idx % len(SERIES_COLORS_HEX)]

    if errors:
        st.error("Alguns arquivos não puderam ser lidos:\n\n" + "\n".join(errors))

    if not waveforms:
        st.stop()

    truncated = [item for item in waveforms if item["metadata"].get("truncated")]
    if truncated:
        st.warning(
            "Arquivos incompletos: têm menos amostras do que o cabeçalho declara, e só o trecho "
            "existente é analisado. Copie de novo do osciloscópio.\n\n"
            + "\n".join(
                f"- {item['name']}: {item['metadata']['points']} de "
                f"{item['metadata']['points_declared']} amostras"
                for item in truncated
            )
        )

    clipped = [item for item in waveforms if item["metadata"].get("clipped_points")]
    if clipped:
        st.warning(
            f"Sinal cortado em {len(clipped)} de {len(waveforms)} arquivos: passou do limite da escala do "
            "osciloscópio. O pico real é maior, e pico, energia e resistência podem sair errados. "
            "Meça de novo com mais unidades por divisão."
        )
        with st.expander("Ver os arquivos com sinal cortado"):
            st.markdown(
                "\n".join(
                    f"- {item['name']}: {item['metadata']['clipped_points']} amostras no limite" for item in clipped
                )
            )

    if len(waveforms) < waveforms_raw_count:
        st.warning(
            f"Padronização por pasta: {waveforms_raw_count - len(waveforms)} de {waveforms_raw_count} arquivos "
            f"ficaram fora da análise. Só entram os primeiros {common_group_count} TXXXX de cada pasta, a quantidade "
            "da menor delas. Para usar todos, desmarque **Padronizar quantidade por pasta/grupo** na lateral."
        )

    if not group_summary_df.empty:
        with st.sidebar.expander("Resumo das pastas carregadas", expanded=False):
            st.dataframe(group_summary_df, width="stretch", height=180)
            if standardize_groups and common_group_count is not None:
                st.caption(
                    f"Padronização ativa: usando os primeiros {common_group_count} TXXXX de cada pasta/grupo detectado. "
                    f"Arquivos ISF usados: {len(waveforms)} de {waveforms_raw_count}."
                )
            elif common_group_count is not None:
                st.caption(
                    f"Padronização desativada. Menor série detectada: {common_group_count} TXXXX."
                )

    synchronize_file_dependent_state([item["name"] for item in waveforms])

    tab_signal, tab_export, tab_header = st.tabs(
        [
            "Análise de sinais",
            "Exportação",
            "Cabeçalho",
        ]
    )

    with tab_signal:
        render_analysis_page(
            waveforms=waveforms,
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
            max_plot_points=max_plot_points,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
            start_after_peak=start_after_peak,
            unbiased_decrement=unbiased_decrement,
        )

    with tab_export:
        render_export_page(
            waveforms=waveforms,
            gap_mm=gap_mm,
            resistance_ohm=resistance_ohm,
            threshold_fraction=threshold_fraction,
            baseline_mode=baseline_mode,
            ring_start_us=ring_start_us,
            ring_end_us=ring_end_us,
            peak_threshold_fraction=peak_threshold_fraction,
            min_peak_distance_us=min_peak_distance_us,
            start_after_peak=start_after_peak,
            unbiased_decrement=unbiased_decrement,
        )

    with tab_header:
        render_header_page(waveforms=waveforms)
