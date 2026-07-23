"""
5_dashboard.py — v3.0
=======================
Painel bioestatístico completo, em 5 abas:
    1. Perfil Operacional e Epidemiológico
    2. Análise de Referências e Tempos
    3. Desempenho e Segurança da IA
    4. Paradoxo da Plausibilidade (Ilusão Semântica)
    5. Inferência Estatística (scipy.stats / statsmodels)

NOVIDADES v3.0:
    - Coluna derivada `modelo_cenario` (ex.: "ChatGPT - Com Prompt"), usada
      como cor/eixo nos gráficos comparativos das Abas 3 e 4, para que o
      impacto do prompt fique visível sem precisar de filtros manuais.
    - Nova Aba "Paradoxo da Plausibilidade": investiga se um alto score
      SBERT pode mascarar erros clínicos graves.
    - Aba de Inferência Estatística: caixas didáticas explicando cada
      teste + tabelas completas (médias, desvio padrão, estatística, df,
      p-valor; tabela ANOVA no formato científico padrão).
    - Auditoria de referências da IA (Real/Acesso Livre, Real/Paywall,
      Inventada/Alucinada, Não avaliada), agrupada por tipo de fonte
      e comparável com as referências humanas.
      cruzada por modelo.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from scipy import stats as scipy_stats

try:
    from statsmodels.formula.api import ols
    from statsmodels.stats.anova import anova_lm
    STATSMODELS_OK = True
except ImportError:
    STATSMODELS_OK = False

from constantes import (
    ACURACIA_ALUCINACAO_OPCOES, FAIXAS_ETARIAS, MARCADOR_STATUS_REFERENCIA, RISCO_DANO_CLINICO_OPCOES,
    STATUS_AUDITORIA_REFERENCIA_OPCOES, TEMPO_EFETIVO_OPCOES, TIPO_REFERENCIA_PADRAO, UTILIDADE_CLINICA_OPCOES,
)
from database import desserializar_lista, listar_consultas, listar_respostas_ia, normalizar_referencias_ia, obter_dataset_completo

st.title("📊 Dashboard Bioestatístico")
st.caption("Indicadores operacionais, epidemiológicos e de desempenho da IA frente ao padrão-ouro humano.")

# --------------------------------------------------------------------------- #
# v3.5 — Paleta de cores global, aplicada a TODOS os gráficos do dashboard
# --------------------------------------------------------------------------- #
PALETAS_CORES = {
    "Padrão": px.colors.qualitative.Plotly,
    "Tons Pastéis": px.colors.qualitative.Pastel,
    "Vibrante": px.colors.qualitative.Vivid,
    "Monocromático Azul": px.colors.sequential.Blues[2:],
    "Escala de Cinza": px.colors.sequential.Greys[2:],
}

with st.sidebar:
    st.markdown("### 🎨 Personalização Visual")
    _paleta_selecionada = st.selectbox("Paleta de Cores", list(PALETAS_CORES.keys()), key="paleta_cores_dashboard")

PALETA_ATIVA = PALETAS_CORES[_paleta_selecionada]

ALPHA = 0.05
MODELO_CENARIO_ORDEM = [
    "ChatGPT - Sem Prompt", "ChatGPT - Com Prompt", "Gemini - Sem Prompt", "Gemini - Com Prompt",
]
MAPA_ACURACIA_ORDINAL = {
    ACURACIA_ALUCINACAO_OPCOES[0]: 4,  # Totalmente correta e completa
    ACURACIA_ALUCINACAO_OPCOES[1]: 3,  # Correta, mas com omissões clínicas importantes
    ACURACIA_ALUCINACAO_OPCOES[2]: 2,  # Contém alucinação
    ACURACIA_ALUCINACAO_OPCOES[3]: 1,  # Totalmente incorreta
}
NOMES_FONTES_ANOVA = {
    "C(modelo)": "Modelo",
    "C(cenario)": "Cenário",
    "C(modelo):C(cenario)": "Interação (Modelo × Cenário)",
    "Residual": "Resíduo",
}

# --------------------------------------------------------------------------- #
# Carregamento dos dados
# --------------------------------------------------------------------------- #
df_consultas = listar_consultas()
df_respostas = listar_respostas_ia()
df_completo = obter_dataset_completo()

if df_consultas.empty:
    st.info("Ainda não há consultas cadastradas. Cadastre consultas e respostas para gerar o dashboard.")
    st.stop()


def _adicionar_modelo_cenario(df: pd.DataFrame) -> pd.DataFrame:
    """Cria a coluna derivada 'modelo_cenario' (ex.: 'ChatGPT - Com Prompt')."""
    if df is None or df.empty or "modelo" not in df.columns or "cenario" not in df.columns:
        return df
    df = df.copy()
    df["modelo_cenario"] = None
    mascara = df["modelo"].notna() & df["cenario"].notna()
    df.loc[mascara, "modelo_cenario"] = df.loc[mascara, "modelo"] + " - " + df.loc[mascara, "cenario"]
    return df


if not df_respostas.empty:
    df_respostas["score_sbert"] = pd.to_numeric(df_respostas["score_sbert"], errors="coerce")
    if "numero_referencias_ia" in df_respostas.columns:
        df_respostas["numero_referencias_ia"] = pd.to_numeric(df_respostas["numero_referencias_ia"], errors="coerce")
    df_respostas = _adicionar_modelo_cenario(df_respostas)
if not df_completo.empty:
    df_completo["score_sbert"] = pd.to_numeric(df_completo["score_sbert"], errors="coerce")
    df_completo = _adicionar_modelo_cenario(df_completo)

# --- v3.1: coerção numérica global (defesa em profundidade) ---
# Colunas de contagem/tempo às vezes chegam como dtype 'object' quando
# combinadas via pd.concat/groupby com DataFrames vazios (dtype 'object'
# por padrão). Forçamos a tipagem numérica logo na carga, antes de
# QUALQUER agregação, agrupamento ou teste estatístico.
if "numero_referencias" in df_consultas.columns:
    df_consultas["numero_referencias"] = pd.to_numeric(df_consultas["numero_referencias"], errors="coerce")
if "tempo_espera_usuario" in df_consultas.columns:
    df_consultas["tempo_espera_usuario"] = pd.to_numeric(df_consultas["tempo_espera_usuario"], errors="coerce")


# --------------------------------------------------------------------------- #
# Helpers de preparação de dados
# --------------------------------------------------------------------------- #
def _explodir_coluna_json(df: pd.DataFrame, coluna: str) -> list:
    if df is None or df.empty or coluna not in df.columns:
        return []
    registros: list = []
    for valor in df[coluna].dropna():
        registros.extend(desserializar_lista(valor))
    return registros


def _contar_categoria(df: pd.DataFrame, coluna: str, rotulo_categoria: str, rotulo_valor: str = "quantidade") -> pd.DataFrame:
    if df is None or df.empty or coluna not in df.columns:
        return pd.DataFrame({rotulo_categoria: pd.Series(dtype="object"), rotulo_valor: pd.Series(dtype="int64")})
    contagem = df[coluna].dropna().value_counts().reset_index()
    contagem.columns = [rotulo_categoria, rotulo_valor]
    contagem[rotulo_valor] = pd.to_numeric(contagem[rotulo_valor], errors="coerce").fillna(0)
    return contagem


def _contar_lista_json(registros: list, rotulo_categoria: str, rotulo_valor: str = "quantidade") -> pd.DataFrame:
    if not registros:
        return pd.DataFrame({rotulo_categoria: pd.Series(dtype="object"), rotulo_valor: pd.Series(dtype="int64")})
    contagem = pd.Series(registros, dtype=str).value_counts().reset_index()
    contagem.columns = [rotulo_categoria, rotulo_valor]
    contagem[rotulo_valor] = pd.to_numeric(contagem[rotulo_valor], errors="coerce").fillna(0)
    return contagem


def _interpretar_p(p: float, alpha: float = ALPHA) -> tuple[str, str]:
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "Indisponível", "⚪"
    return ("Estatisticamente significativo", "🟢") if p < alpha else ("Não significativo", "⚪")


def _graus_liberdade_welch(a: np.ndarray, b: np.ndarray) -> float:
    """Graus de liberdade de Welch-Satterthwaite para o teste t independente com variâncias desiguais."""
    var_a, var_b = np.var(a, ddof=1), np.var(b, ddof=1)
    n_a, n_b = len(a), len(b)
    numerador = (var_a / n_a + var_b / n_b) ** 2
    denominador = ((var_a / n_a) ** 2) / (n_a - 1) + ((var_b / n_b) ** 2) / (n_b - 1)
    return float(numerador / denominador) if denominador > 0 else float("nan")


def _tabela_estatisticas_grupo(grupos: dict[str, np.ndarray]) -> pd.DataFrame:
    """Tabela com N, Média e Desvio Padrão de cada grupo — pronta para transcrição."""
    linhas = []
    for nome, valores in grupos.items():
        valores = np.asarray(valores, dtype=float)
        linhas.append({
            "Grupo": nome,
            "N": len(valores),
            "Média": round(float(np.mean(valores)), 4) if len(valores) else np.nan,
            "Desvio Padrão": round(float(np.std(valores, ddof=1)), 4) if len(valores) > 1 else np.nan,
        })
    return pd.DataFrame(linhas)


def _tabela_resultado_teste(nome_teste: str, estatistica: float, graus_liberdade, p_valor: float) -> pd.DataFrame:
    return pd.DataFrame([{
        "Teste": nome_teste,
        "Estatística": round(float(estatistica), 4) if estatistica is not None else None,
        "Graus de Liberdade (df)": graus_liberdade,
        "p-valor": round(float(p_valor), 4) if p_valor is not None else None,
    }])


def _formatar_tabela_anova(tabela_anova: pd.DataFrame) -> pd.DataFrame:
    """Reformata a saída de anova_lm no padrão científico: Fonte de Variação | SS | df | MS | F | PR(>F)."""
    tabela = tabela_anova.copy()
    tabela["Quadrado Médio (MS)"] = tabela["sum_sq"] / tabela["df"]
    tabela = tabela.rename(columns={
        "sum_sq": "Soma dos Quadrados (SS)", "df": "Graus de Liberdade (df)",
        "F": "Estatística F", "PR(>F)": "p-valor",
    })
    tabela.index = [NOMES_FONTES_ANOVA.get(i, i) for i in tabela.index]
    tabela.index.name = "Fonte de Variação"
    ordem = ["Soma dos Quadrados (SS)", "Graus de Liberdade (df)", "Quadrado Médio (MS)", "Estatística F", "p-valor"]
    return tabela[ordem].reset_index()


# --------------------------------------------------------------------------- #
# v3.3 — Cálculos estatísticos extraídos em funções reutilizáveis: a MESMA
# lógica alimenta tanto a Aba 5 (tela) quanto a exportação em Excel da
# barra lateral, evitando duas implementações que possam divergir.
# --------------------------------------------------------------------------- #
def calcular_testes_pareados(df_resp_validas: pd.DataFrame) -> list[dict]:
    """Para cada modelo, executa o teste pareado Com Prompt vs. Sem Prompt."""
    resultados = []
    if df_resp_validas.empty:
        return resultados

    for modelo_nome in sorted(df_resp_validas["modelo"].dropna().unique()):
        sub = df_resp_validas[df_resp_validas["modelo"] == modelo_nome]
        pivot = sub.pivot_table(index="id_pesquisa", columns="cenario", values="score_sbert", aggfunc="mean")

        if "Com Prompt" not in pivot.columns or "Sem Prompt" not in pivot.columns:
            resultados.append({"modelo": modelo_nome, "mensagem":
                               f"{modelo_nome}: ainda não há dados nos dois cenários para permitir o pareamento."})
            continue

        pares = pivot.dropna(subset=["Com Prompt", "Sem Prompt"]).copy()
        if len(pares) < 2:
            resultados.append({"modelo": modelo_nome, "mensagem":
                               f"{modelo_nome}: apenas {len(pares)} consulta(s) com os dois cenários — mínimo de 2 necessário."})
            continue

        pares["Com Prompt"] = pd.to_numeric(pares["Com Prompt"], errors="coerce")
        pares["Sem Prompt"] = pd.to_numeric(pares["Sem Prompt"], errors="coerce")
        pares = pares.dropna(subset=["Com Prompt", "Sem Prompt"])

        diferencas = pares["Com Prompt"] - pares["Sem Prompt"]
        usar_wilcoxon = False
        if 3 <= len(pares) < 30:
            try:
                _, p_normalidade = scipy_stats.shapiro(diferencas)
                usar_wilcoxon = p_normalidade < ALPHA
            except Exception:
                usar_wilcoxon = False

        try:
            if usar_wilcoxon:
                estatistica, p_valor = scipy_stats.wilcoxon(pares["Com Prompt"], pares["Sem Prompt"])
                nome_teste, df_graus = "Wilcoxon (pareado)", "N/A"
            else:
                estatistica, p_valor = scipy_stats.ttest_rel(pares["Com Prompt"], pares["Sem Prompt"])
                nome_teste, df_graus = "Teste t pareado", len(pares) - 1
        except Exception as e:
            resultados.append({"modelo": modelo_nome, "mensagem": f"{modelo_nome}: não foi possível calcular o teste ({e})."})
            continue

        rotulo_p, emoji_p = _interpretar_p(p_valor)
        resultados.append({
            "modelo": modelo_nome,
            "mensagem": None,
            "tabela_grupos": _tabela_estatisticas_grupo({
                f"{modelo_nome} — Com Prompt": pares["Com Prompt"].values,
                f"{modelo_nome} — Sem Prompt": pares["Sem Prompt"].values,
            }),
            "tabela_teste": _tabela_resultado_teste(nome_teste, estatistica, df_graus, p_valor),
            "rotulo_p": rotulo_p, "emoji_p": emoji_p,
        })
    return resultados


def calcular_teste_independente(df_resp_validas: pd.DataFrame) -> dict:
    """Teste t de Welch comparando o score SBERT global de ChatGPT vs. Gemini."""
    grupos_score = (
        {m: pd.to_numeric(g["score_sbert"], errors="coerce").dropna().to_numpy(dtype="float64")
         for m, g in df_resp_validas.groupby("modelo")}
        if not df_resp_validas.empty else {}
    )
    if "ChatGPT" not in grupos_score or "Gemini" not in grupos_score \
            or len(grupos_score["ChatGPT"]) < 2 or len(grupos_score["Gemini"]) < 2:
        return {"mensagem": "Dados insuficientes de ambos os modelos (mínimo de 2 respostas cada) para o teste t independente.",
                "tabela_grupos": None, "tabela_teste": None}

    estat_ind, p_independente = scipy_stats.ttest_ind(grupos_score["ChatGPT"], grupos_score["Gemini"], equal_var=False)
    df_welch = _graus_liberdade_welch(grupos_score["ChatGPT"], grupos_score["Gemini"])
    rotulo_ind, emoji_ind = _interpretar_p(p_independente)
    return {
        "mensagem": None,
        "tabela_grupos": _tabela_estatisticas_grupo(grupos_score),
        "tabela_teste": _tabela_resultado_teste("Teste t de Welch (independente)", estat_ind, round(df_welch, 2), p_independente),
        "rotulo_p": rotulo_ind, "emoji_p": emoji_ind,
    }


def calcular_qui_quadrado(df_completo: pd.DataFrame) -> dict:
    """
    Qui-quadrado cruzando Modelo × Risco de Dano Clínico.

    Fallback dinâmico: se alguma frequência esperada for menor que 5
    (violando a premissa do qui-quadrado — comum quando as categorias de
    risco mais grave têm poucos casos), as categorias são agrupadas em
    uma tabela 2x2 ("Sem Risco" vs. "Com Risco" = Leve+Moderado+Grave) e
    o Teste Exato de Fisher é usado em vez do qui-quadrado, já que ele
    não depende dessa premissa de frequência mínima.
    """
    df_risco_qui = df_completo.dropna(subset=["modelo", "risco_dano_clinico"]) if not df_completo.empty else pd.DataFrame()
    if df_risco_qui.empty or df_risco_qui["modelo"].nunique() < 2:
        return {"mensagem": "Dados insuficientes — é necessário ao menos dois modelos com avaliações de risco preenchidas.",
                "tabela_contingencia": None, "tabela_teste": None, "aviso_esperado": False,
                "usou_fisher": False, "tabela_contingencia_agrupada": None, "mensagem_fallback": None}

    tabela_contingencia = pd.crosstab(df_risco_qui["modelo"], df_risco_qui["risco_dano_clinico"])

    try:
        chi2, p_chi2, graus_liberdade, esperado = scipy_stats.chi2_contingency(tabela_contingencia)
        aviso_esperado = bool((esperado < 5).any())

        if not aviso_esperado:
            rotulo_chi, emoji_chi = _interpretar_p(p_chi2)
            return {
                "mensagem": None, "tabela_contingencia": tabela_contingencia,
                "tabela_teste": _tabela_resultado_teste("Qui-quadrado (χ²)", chi2, graus_liberdade, p_chi2),
                "rotulo_p": rotulo_chi, "emoji_p": emoji_chi,
                "aviso_esperado": False, "usou_fisher": False,
                "tabela_contingencia_agrupada": None, "mensagem_fallback": None,
            }

        # --- Fallback: agrupa em 2x2 (Sem Risco vs. Com Risco) ---
        df_agrupado = df_risco_qui.copy()
        df_agrupado["risco_binario"] = df_agrupado["risco_dano_clinico"].apply(
            lambda v: "Sem Risco" if "Sem Risco" in str(v) else "Com Risco"
        )
        tabela_2x2 = pd.crosstab(df_agrupado["modelo"], df_agrupado["risco_binario"])
        for coluna in ("Sem Risco", "Com Risco"):
            if coluna not in tabela_2x2.columns:
                tabela_2x2[coluna] = 0
        tabela_2x2 = tabela_2x2[["Sem Risco", "Com Risco"]]

        mensagem_fallback = (
            "Devido a frequências esperadas menores que 5, as categorias de risco foram agrupadas "
            "(Sem Risco vs. Com Risco) e o Teste Exato de Fisher foi aplicado para garantir a validade estatística."
        )

        if tabela_2x2.shape[0] != 2:
            # Fisher exato clássico exige uma tabela 2x2 (2 modelos x 2 categorias).
            # Com mais de 2 modelos, recalcula o qui-quadrado sobre a tabela já agrupada.
            chi2_agr, p_agr, dof_agr, _ = scipy_stats.chi2_contingency(tabela_2x2)
            rotulo_p, emoji_p = _interpretar_p(p_agr)
            return {
                "mensagem": None, "tabela_contingencia": tabela_contingencia,
                "tabela_contingencia_agrupada": tabela_2x2,
                "tabela_teste": _tabela_resultado_teste("Qui-quadrado (categorias agrupadas)", chi2_agr, dof_agr, p_agr),
                "rotulo_p": rotulo_p, "emoji_p": emoji_p,
                "aviso_esperado": True, "usou_fisher": False,
                "mensagem_fallback": mensagem_fallback + " (Como há mais de 2 modelos, o Fisher exato clássico — "
                                      "que exige tabela 2×2 — não pôde ser usado; o qui-quadrado foi recalculado "
                                      "sobre a tabela agrupada.)",
            }

        odds_ratio, p_fisher = scipy_stats.fisher_exact(tabela_2x2.values)
        rotulo_p, emoji_p = _interpretar_p(p_fisher)
        return {
            "mensagem": None, "tabela_contingencia": tabela_contingencia,
            "tabela_contingencia_agrupada": tabela_2x2,
            "tabela_teste": _tabela_resultado_teste("Teste Exato de Fisher (Odds Ratio)", odds_ratio, "N/A", p_fisher),
            "rotulo_p": rotulo_p, "emoji_p": emoji_p,
            "aviso_esperado": True, "usou_fisher": True,
            "mensagem_fallback": mensagem_fallback,
        }
    except Exception as e:
        return {"mensagem": f"Não foi possível calcular o qui-quadrado: {e}",
                "tabela_contingencia": None, "tabela_teste": None, "aviso_esperado": False,
                "usou_fisher": False, "tabela_contingencia_agrupada": None, "mensagem_fallback": None}


def calcular_anova_two_way(df_respostas: pd.DataFrame) -> dict:
    """ANOVA Two-Way: Modelo × Cenário sobre o score SBERT."""
    if not STATSMODELS_OK:
        return {"mensagem": "Biblioteca `statsmodels` não instalada.", "tabela_anova": None}

    df_anova = df_respostas.dropna(subset=["score_sbert", "modelo", "cenario"]).copy() if not df_respostas.empty else pd.DataFrame()
    if not df_anova.empty:
        df_anova["score_sbert"] = pd.to_numeric(df_anova["score_sbert"], errors="coerce")
        df_anova = df_anova.dropna(subset=["score_sbert"])

    celulas_ok = False
    if not df_anova.empty and df_anova["modelo"].nunique() >= 2 and df_anova["cenario"].nunique() >= 2:
        contagem_celulas = df_anova.groupby(["modelo", "cenario"]).size()
        celulas_ok = bool((contagem_celulas >= 2).all())

    if not celulas_ok:
        return {"mensagem": "Dados insuficientes — são necessárias ao menos 2 observações em cada combinação "
                            "de modelo × cenário (mínimo de 8 respostas no total).", "tabela_anova": None}

    try:
        modelo_ols = ols("score_sbert ~ C(modelo) * C(cenario)", data=df_anova).fit()
        tabela_anova = anova_lm(modelo_ols, typ=2)
        return {"mensagem": None, "tabela_anova": _formatar_tabela_anova(tabela_anova)}
    except Exception as e:
        return {"mensagem": f"Não foi possível calcular a ANOVA two-way: {e}", "tabela_anova": None}


# --------------------------------------------------------------------------- #
# Componente reutilizável: gráfico dinâmico (Barras / Pizza / Dispersão / Tabela)
# --------------------------------------------------------------------------- #
def plotar_grafico_dinamico(
    df: pd.DataFrame, x: str, y: str, titulo: str, key: str,
    cor: str | None = None, rotulo_x: str | None = None, rotulo_y: str | None = None,
    ordem_categorias: list | None = None,
) -> None:
    st.markdown(f"**{titulo}**")
    if df is None or df.empty:
        st.info("Sem dados suficientes para este gráfico.")
        return

    tipo = st.radio(
        "Tipo de visualização", ["Gráfico de Barras", "Gráfico de Pizza", "Dispersão", "Tabela de Dados"],
        key=key, horizontal=True, label_visibility="collapsed",
    )
    labels = {x: rotulo_x or x.replace("_", " ").capitalize(), y: rotulo_y or y.replace("_", " ").capitalize()}
    category_orders = {x: ordem_categorias} if ordem_categorias else None

    try:
        if tipo == "Gráfico de Barras":
            fig = px.bar(df, x=x, y=y, color=cor, barmode="group" if cor else None,
                         labels=labels, text=y, category_orders=category_orders,
                         color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        elif tipo == "Gráfico de Pizza":
            if cor:
                st.caption("ℹ️ Gráfico de pizza não permite comparação por grupo — exibindo total agregado.")
                df_pizza = df.groupby(x, as_index=False)[y].sum()
            else:
                df_pizza = df
            fig = px.pie(df_pizza, names=x, values=y, labels=labels, color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        elif tipo == "Dispersão":
            fig = px.scatter(df, x=x, y=y, color=cor, size=y, labels=labels, category_orders=category_orders,
                              color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        else:
            if cor:
                tabela = df.pivot_table(index=x, columns=cor, values=y, aggfunc="sum", fill_value=0)
                st.dataframe(tabela, use_container_width=True)
            else:
                st.dataframe(df, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Não foi possível gerar o gráfico: {e}")

    # v3.4: expander universal com a tabela de dados bruta — dispensável
    # quando o modo de visualização já escolhido é a própria "Tabela de Dados".
    if tipo != "Tabela de Dados":
        with st.expander("Ver tabela de dados"):
            st.dataframe(df, use_container_width=True, hide_index=True)


def plotar_grafico_continuo(df: pd.DataFrame, coluna: str, titulo: str, key: str, rotulo: str | None = None) -> None:
    """
    Componente dinâmico para uma variável NUMÉRICA CONTÍNUA (ex.: tempo
    de espera em minutos) — análogo a plotar_grafico_dinamico, mas com
    opções de visualização coerentes para dados contínuos: Histograma,
    Boxplot, Gráfico de Área (valores ordenados) e Tabela de Dados.
    """
    st.markdown(f"**{titulo}**")
    if df is None or df.empty or coluna not in df.columns:
        st.info("Sem dados suficientes para este gráfico.")
        return

    tipo = st.radio(
        "Tipo de visualização", ["Histograma", "Boxplot", "Gráfico de Área", "Tabela de Dados"],
        key=key, horizontal=True, label_visibility="collapsed",
    )
    rotulo_eixo = rotulo or coluna.replace("_", " ").capitalize()

    try:
        if tipo == "Histograma":
            fig = px.histogram(df, x=coluna, nbins=20, labels={coluna: rotulo_eixo},
                                color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        elif tipo == "Boxplot":
            fig = px.box(df, y=coluna, points="all", labels={coluna: rotulo_eixo},
                         color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        elif tipo == "Gráfico de Área":
            df_ordenado = df.sort_values(coluna).reset_index(drop=True)
            df_ordenado["posição (ordenada)"] = range(1, len(df_ordenado) + 1)
            fig = px.area(df_ordenado, x="posição (ordenada)", y=coluna,
                          labels={coluna: rotulo_eixo}, color_discrete_sequence=PALETA_ATIVA)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"Não foi possível gerar o gráfico: {e}")

    if tipo != "Tabela de Dados":
        with st.expander("Ver tabela de dados"):
            st.dataframe(df, use_container_width=True, hide_index=True)


# --------------------------------------------------------------------------- #
# Abas
# --------------------------------------------------------------------------- #
aba1, aba2, aba3, aba_paradoxo, aba4 = st.tabs([
    "👥 Perfil Operacional e Epidemiológico",
    "📚 Referências e Tempos",
    "🤖 Desempenho e Segurança da IA",
    "🎭 Paradoxo da Plausibilidade",
    "📐 Inferência Estatística",
])

# =========================================================================== #
# ABA 1 — Perfil Operacional e Epidemiológico
# =========================================================================== #
with aba1:
    st.subheader("Visão geral")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total de Consultas", len(df_consultas))
    k2.metric("Profissões Diferentes", int(df_consultas["categoria_profissional"].nunique()))
    k3.metric("Respostas de IA", len(df_respostas))
    sbert_medio = df_respostas["score_sbert"].mean() if not df_respostas.empty else np.nan
    k4.metric("SBERT Médio", f"{sbert_medio:.1%}" if pd.notna(sbert_medio) else "N/D")

    st.divider()
    col_a, col_b = st.columns(2)
    with col_a:
        df_prof = _contar_categoria(df_consultas, "categoria_profissional", "categoria_profissional")
        plotar_grafico_dinamico(df_prof, "categoria_profissional", "quantidade",
                                 "Distribuição por categoria profissional", key="aba1_prof",
                                 rotulo_x="Categoria profissional", rotulo_y="Quantidade")
    with col_b:
        df_paciente = _contar_categoria(df_consultas, "paciente", "paciente")
        plotar_grafico_dinamico(df_paciente, "paciente", "quantidade",
                                 "Consultas associadas a paciente identificado", key="aba1_paciente",
                                 rotulo_x="Paciente identificado", rotulo_y="Quantidade")

    st.markdown("**Faixa etária** — apenas consultas com paciente identificado")
    df_com_paciente = df_consultas[df_consultas["paciente"] == "Sim"] if "paciente" in df_consultas.columns else pd.DataFrame()
    df_faixa = _contar_categoria(df_com_paciente, "faixa_etaria", "faixa_etaria")
    plotar_grafico_dinamico(df_faixa, "faixa_etaria", "quantidade", "Distribuição por faixa etária",
                             key="aba1_faixa", rotulo_x="Faixa etária", rotulo_y="Quantidade",
                             ordem_categorias=FAIXAS_ETARIAS)

    st.divider()
    col_c, col_d = st.columns(2)
    with col_c:
        df_via_rec = _contar_categoria(df_consultas, "via_recepcao", "via_recepcao")
        plotar_grafico_dinamico(df_via_rec, "via_recepcao", "quantidade", "Vias de recepção",
                                 key="aba1_via_rec", rotulo_x="Via de recepção", rotulo_y="Quantidade")
    with col_d:
        df_via_resp = _contar_categoria(df_consultas, "via_resposta", "via_resposta")
        plotar_grafico_dinamico(df_via_resp, "via_resposta", "quantidade", "Vias de resposta",
                                 key="aba1_via_resp", rotulo_x="Via de resposta", rotulo_y="Quantidade")

    st.divider()
    tematicas_flat = _explodir_coluna_json(df_consultas, "tematicas")
    df_tematicas = _contar_lista_json(tematicas_flat, "tematica")
    plotar_grafico_dinamico(df_tematicas, "tematica", "quantidade", "Temáticas mais frequentes",
                             key="aba1_tematicas", rotulo_x="Temática", rotulo_y="Quantidade")

# =========================================================================== #
# ABA 2 — Análise de Referências e Tempos
# =========================================================================== #
with aba2:
    st.subheader("Quantidade de referências: Padrão-Ouro (Humano) vs. IA")

    partes_ref = []
    if "numero_referencias" in df_consultas.columns:
        s_humano = df_consultas["numero_referencias"].dropna()
        if not s_humano.empty:
            partes_ref.append(pd.DataFrame({"quantidade_referencias": s_humano.values, "origem": "Padrão-Ouro (Humano)"}))
    if not df_respostas.empty and "numero_referencias_ia" in df_respostas.columns:
        s_ia = df_respostas["numero_referencias_ia"].dropna()
        if not s_ia.empty:
            partes_ref.append(pd.DataFrame({"quantidade_referencias": s_ia.values, "origem": "IA"}))

    if not partes_ref:
        st.info("Sem dados de número de referências cadastrados ainda.")
    else:
        df_ref_box = pd.concat(partes_ref, ignore_index=True)
        fig_ref = px.box(
            df_ref_box, x="origem", y="quantidade_referencias", color="origem", points="all",
            labels={"quantidade_referencias": "Nº de referências", "origem": "Origem"},
            color_discrete_sequence=PALETA_ATIVA,
        )
        st.plotly_chart(fig_ref, use_container_width=True)
        with st.expander("Ver tabela de dados"):
            st.dataframe(df_ref_box, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Fontes mais citadas: Humano vs. IA (por tipo de fonte)")
    st.caption(
        "Ambos os lados agora usam a mesma taxonomia de tipo de fonte (ex.: Micromedex, "
        "Artigo Científico, UpToDate), permitindo comparação direta. Referências da IA cadastradas "
        "antes da v3.3 (sem campo 'tipo') aparecem como "
        f"'{TIPO_REFERENCIA_PADRAO}'."
    )
    fontes_humanas = _explodir_coluna_json(df_consultas, "referencias_humanas")
    tipos_ia = []
    if not df_respostas.empty and "referencias_ia" in df_respostas.columns:
        for valor_bruto in df_respostas["referencias_ia"]:
            for item in normalizar_referencias_ia(valor_bruto):
                if item["texto"]:
                    tipos_ia.append(item["tipo"])

    df_fh = _contar_lista_json(fontes_humanas, "fonte")
    if not df_fh.empty:
        df_fh["origem"] = "Humano (Padrão-Ouro)"
    df_fi = _contar_lista_json(tipos_ia, "fonte")
    if not df_fi.empty:
        df_fi["origem"] = "IA"

    df_fontes = pd.concat([df_fh, df_fi], ignore_index=True) if (not df_fh.empty or not df_fi.empty) else pd.DataFrame()
    if not df_fontes.empty:
        # Coerção numérica explícita: um pd.concat envolvendo um DataFrame
        # vazio (dtype 'object' por padrão) pode fazer a coluna resultante
        # virar 'object', quebrando .nlargest() logo abaixo.
        df_fontes["quantidade"] = pd.to_numeric(df_fontes["quantidade"], errors="coerce").fillna(0)

    plotar_grafico_dinamico(df_fontes, "fonte", "quantidade", "Fontes por tipo — Humano vs. IA",
                             key="aba2_fontes", cor="origem", rotulo_x="Tipo de fonte", rotulo_y="Quantidade")

    st.divider()
    st.subheader("Tempos de resposta")
    col_t1, col_t2 = st.columns(2)
    with col_t1:
        df_tempo_espera = df_consultas.dropna(subset=["tempo_espera_usuario"])
        plotar_grafico_continuo(
            df_tempo_espera[["id_pesquisa", "num_original_sim", "tempo_espera_usuario"]],
            "tempo_espera_usuario", "Tempo de espera do usuário", key="aba2_tempo_espera",
            rotulo="Tempo de espera (min)",
        )
    with col_t2:
        df_tef = _contar_categoria(df_consultas, "tempo_efetivo_pesquisa", "tempo_efetivo_pesquisa")
        plotar_grafico_dinamico(df_tef, "tempo_efetivo_pesquisa", "quantidade", "Tempo efetivo de pesquisa",
                                 key="aba2_tempo_efetivo", ordem_categorias=TEMPO_EFETIVO_OPCOES,
                                 rotulo_x="Tempo efetivo", rotulo_y="Quantidade")

    st.divider()
    st.subheader("Taxonomia clínica: grupos ATC mais frequentes")
    medicamentos_lista = _explodir_coluna_json(df_consultas, "medicamentos")
    codigos_atc = [item.get("atc") for item in medicamentos_lista if isinstance(item, dict) and item.get("atc")]
    df_atc = _contar_lista_json(codigos_atc, "codigo_atc")
    plotar_grafico_dinamico(df_atc, "codigo_atc", "quantidade", "Grupos ATC mais frequentes",
                             key="aba2_atc", rotulo_x="Grupo ATC", rotulo_y="Quantidade")

# =========================================================================== #
# ABA 3 — Desempenho e Segurança da IA
# =========================================================================== #
with aba3:
    df_aval = df_completo.dropna(subset=["id_avaliacao"]).copy() if not df_completo.empty else pd.DataFrame()

    if df_aval.empty:
        st.info("Ainda não há avaliações humanas suficientes para esta análise.")
    else:
        st.subheader("Score SBERT vs. Utilidade Clínica, por modelo e cenário")
        df_su = df_aval.dropna(subset=["score_sbert", "utilidade_clinica"])
        if df_su.empty:
            st.info("Dados insuficientes (score SBERT e/ou utilidade clínica ausentes).")
        else:
            fig_su = px.box(
                df_su, x="utilidade_clinica", y="score_sbert", color="modelo_cenario", points="outliers",
                category_orders={"utilidade_clinica": UTILIDADE_CLINICA_OPCOES, "modelo_cenario": MODELO_CENARIO_ORDEM},
                labels={"utilidade_clinica": "Utilidade clínica", "score_sbert": "Score SBERT", "modelo_cenario": "Modelo / Cenário"},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_su.update_layout(yaxis_tickformat=".0%")
            st.plotly_chart(fig_su, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(df_su[["id_pesquisa", "id_resposta", "modelo_cenario", "utilidade_clinica", "score_sbert"]],
                             use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Segurança do paciente: risco de dano clínico por modelo e cenário")
        df_risco = df_aval.dropna(subset=["risco_dano_clinico", "modelo_cenario"])
        if df_risco.empty:
            st.info("Dados insuficientes de classificação de risco clínico.")
        else:
            tab_risco = pd.crosstab(df_risco["modelo_cenario"], df_risco["risco_dano_clinico"], normalize="index") * 100
            colunas_presentes = [c for c in RISCO_DANO_CLINICO_OPCOES if c in tab_risco.columns]
            tab_risco = tab_risco.reindex(index=[m for m in MODELO_CENARIO_ORDEM if m in tab_risco.index], columns=colunas_presentes)
            df_risco_long = tab_risco.reset_index().melt(id_vars="modelo_cenario", var_name="risco_dano_clinico", value_name="percentual")
            fig_risco = px.bar(
                df_risco_long, x="modelo_cenario", y="percentual", color="risco_dano_clinico", barmode="stack",
                category_orders={"risco_dano_clinico": RISCO_DANO_CLINICO_OPCOES, "modelo_cenario": MODELO_CENARIO_ORDEM},
                labels={"percentual": "% das avaliações", "modelo_cenario": "Modelo / Cenário"},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_risco.update_layout(yaxis_ticksuffix="%")
            st.plotly_chart(fig_risco, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(tab_risco.reset_index(), use_container_width=True, hide_index=True)

        st.divider()
        df_acc = df_aval.dropna(subset=["acuracia_alucinacao", "modelo_cenario"])
        df_acc_contagem = (
            df_acc.groupby(["acuracia_alucinacao", "modelo_cenario"]).size().reset_index(name="quantidade")
            if not df_acc.empty else pd.DataFrame(columns=["acuracia_alucinacao", "modelo_cenario", "quantidade"])
        )
        plotar_grafico_dinamico(
            df_acc_contagem, "acuracia_alucinacao", "quantidade",
            "Acurácia factual e alucinação, por modelo e cenário", key="aba3_acuracia", cor="modelo_cenario",
            ordem_categorias=ACURACIA_ALUCINACAO_OPCOES, rotulo_x="Classificação", rotulo_y="Quantidade",
        )

    st.divider()
    st.subheader("Auditoria de referências da IA: Status de acesso, por modelo")
    st.caption("Categorias: Real e de Acesso Livre · Real/Paywall · Inventada/Alucinada · Não avaliada.")
    registros_status = []
    if not df_respostas.empty:
        for _, linha in df_respostas.iterrows():
            for item in normalizar_referencias_ia(linha["referencias_ia"]):
                registros_status.append({"modelo": linha["modelo"], "status": item["status"]})
    df_status = pd.DataFrame(registros_status)

    if df_status.empty:
        st.info("Ainda não há referências da IA auditadas.")
    else:
        tab_status = pd.crosstab(df_status["modelo"], df_status["status"], normalize="index") * 100
        colunas_status_presentes = [c for c in STATUS_AUDITORIA_REFERENCIA_OPCOES if c in tab_status.columns]
        colunas_extras = [c for c in tab_status.columns if c not in STATUS_AUDITORIA_REFERENCIA_OPCOES]
        tab_status = tab_status.reindex(columns=colunas_status_presentes + colunas_extras)
        df_status_long = tab_status.reset_index().melt(id_vars="modelo", var_name="status", value_name="percentual")
        fig_status = px.bar(
            df_status_long, x="modelo", y="percentual", color="status", barmode="stack",
            category_orders={"status": STATUS_AUDITORIA_REFERENCIA_OPCOES},
            labels={"percentual": "% das referências", "modelo": "Modelo"},
            color_discrete_sequence=PALETA_ATIVA,
        )
        fig_status.update_layout(yaxis_ticksuffix="%")
        st.plotly_chart(fig_status, use_container_width=True)
        if colunas_extras:
            st.caption(f"ℹ️ Status legado(s) fora do padrão atual (mantidos para não perder dados antigos): {', '.join(colunas_extras)}")
        with st.expander("Ver contagem absoluta"):
            st.dataframe(pd.crosstab(df_status["modelo"], df_status["status"]), use_container_width=True)

# =========================================================================== #
# ABA "PARADOXO DA PLAUSIBILIDADE" — Ilusão Semântica
# =========================================================================== #
with aba_paradoxo:
    st.warning(
        "Atenção: Altos scores de similaridade semântica (SBERT) em respostas com erros clínicos graves "
        "indicam uma **Alucinação Altamente Plausível**. A IA mimetiza o jargão técnico (enganando o "
        "avaliador pela coesão textual), mas falha no rigor factual."
    )

    df_aval_p = df_completo.dropna(subset=["id_avaliacao"]).copy() if not df_completo.empty else pd.DataFrame()

    if df_aval_p.empty:
        st.info("Ainda não há avaliações humanas suficientes para investigar este fenômeno.")
    else:
        st.subheader("Dispersão do Score SBERT por categoria de risco clínico")
        df_strip = df_aval_p.dropna(subset=["score_sbert", "risco_dano_clinico", "modelo_cenario"])
        if df_strip.empty:
            st.info("Dados insuficientes.")
        else:
            fig_strip = px.strip(
                df_strip, x="risco_dano_clinico", y="score_sbert", color="modelo_cenario",
                category_orders={"risco_dano_clinico": RISCO_DANO_CLINICO_OPCOES, "modelo_cenario": MODELO_CENARIO_ORDEM},
                labels={"risco_dano_clinico": "Risco de dano clínico", "score_sbert": "Score SBERT", "modelo_cenario": "Modelo / Cenário"},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_strip.update_layout(yaxis_tickformat=".0%")
            fig_strip.add_hline(y=0.70, line_dash="dash", line_color="red",
                                 annotation_text="SBERT = 70%", annotation_position="top left")
            st.plotly_chart(fig_strip, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(df_strip[["id_pesquisa", "id_resposta", "modelo_cenario", "risco_dano_clinico", "score_sbert"]],
                             use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Matriz de Quadrantes: Acurácia × Score SBERT")
        df_quad = df_aval_p.dropna(subset=["score_sbert", "acuracia_alucinacao", "modelo_cenario"]).copy()
        if df_quad.empty:
            st.info("Dados insuficientes.")
        else:
            df_quad["acuracia_ordinal"] = df_quad["acuracia_alucinacao"].map(MAPA_ACURACIA_ORDINAL)
            df_quad["acuracia_ordinal"] = pd.to_numeric(df_quad["acuracia_ordinal"], errors="coerce")
            df_quad = df_quad.dropna(subset=["acuracia_ordinal"])

            fig_quad = px.scatter(
                df_quad, x="acuracia_ordinal", y="score_sbert", color="modelo_cenario",
                category_orders={"modelo_cenario": MODELO_CENARIO_ORDEM},
                labels={"acuracia_ordinal": "Acurácia factual (ordinal)", "score_sbert": "Score SBERT", "modelo_cenario": "Modelo / Cenário"},
                hover_data={"acuracia_alucinacao": True, "acuracia_ordinal": False},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_quad.update_xaxes(
                tickmode="array", tickvals=[1, 2, 3, 4],
                ticktext=["Incorreta", "Alucinação", "Omissões", "Correta"],
            )
            fig_quad.update_layout(yaxis_tickformat=".0%")

            y_min = float(min(df_quad["score_sbert"].min(), 0.70) - 0.05)
            y_max = float(max(df_quad["score_sbert"].max(), 0.70) + 0.05)

            fig_quad.add_vline(x=2.5, line_dash="dash", line_color="gray")
            fig_quad.add_hline(y=0.70, line_dash="dash", line_color="gray")

            # Zona de Perigo: alta similaridade (y > 0.70) + baixa acurácia (x < 2.5)
            fig_quad.add_shape(
                type="rect", x0=0.5, x1=2.5, y0=0.70, y1=y_max,
                fillcolor="red", opacity=0.15, line_width=0, layer="below",
            )
            fig_quad.add_annotation(
                x=1.5, y=y_max, text="Zona de Perigo<br>(Plausibilidade Enganosa)",
                showarrow=False, font=dict(color="darkred", size=11), yanchor="top",
            )
            fig_quad.update_yaxes(range=[y_min, y_max])
            fig_quad.update_xaxes(range=[0.5, 4.5])

            st.plotly_chart(fig_quad, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(
                    df_quad[["id_pesquisa", "id_resposta", "modelo_cenario", "acuracia_alucinacao", "acuracia_ordinal", "score_sbert"]],
                    use_container_width=True, hide_index=True,
                )

            n_zona_perigo = len(df_quad[(df_quad["acuracia_ordinal"] < 2.5) & (df_quad["score_sbert"] > 0.70)])
            st.metric("🚨 Respostas na Zona de Perigo", n_zona_perigo,
                      help="Score SBERT > 70% combinado com alucinação ou incorreção factual.")

# =========================================================================== #
# ABA 5 — Inferência Estatística
# =========================================================================== #
with aba4:
    st.caption(f"Nível de significância adotado: α = {ALPHA}")

    if not STATSMODELS_OK:
        st.warning(
            "A biblioteca `statsmodels` não está instalada — a ANOVA Two-Way (item 4) não pode ser "
            "calculada. Instale com `pip install statsmodels` para habilitá-la."
        )

    df_resp_validas = df_respostas.dropna(subset=["score_sbert"]) if not df_respostas.empty else pd.DataFrame()

    # --- 1. Teste pareado intra-modelo --- #
    st.subheader("1. Comparação intra-modelo: Com Prompt vs. Sem Prompt (pareado)")
    st.info(
        "**O que este teste avalia?** Compara o desempenho da mesma IA com ela mesma (Com Prompt vs. "
        "Sem Prompt). Um p-valor significativo (p < 0.05) prova matematicamente que o uso do nosso "
        "prompt estruturado gera uma melhora real na qualidade da resposta, não sendo fruto do acaso."
    )
    resultados_pareados = calcular_testes_pareados(df_resp_validas)
    if not resultados_pareados:
        st.info("Sem dados suficientes de score SBERT.")
    else:
        for r in resultados_pareados:
            if r.get("mensagem") and r.get("tabela_teste") is None:
                st.info(r["mensagem"])
                continue
            st.markdown(f"**{r['modelo']}**")
            st.dataframe(r["tabela_grupos"], use_container_width=True, hide_index=True)
            st.dataframe(r["tabela_teste"], use_container_width=True, hide_index=True)
            st.caption(f"{r['emoji_p']} **{r['rotulo_p']}**")

            sub_modelo = df_resp_validas[df_resp_validas["modelo"] == r["modelo"]]
            fig_dist = px.histogram(
                sub_modelo, x="score_sbert", color="cenario", marginal="box", barmode="overlay", opacity=0.6,
                category_orders={"cenario": ["Sem Prompt", "Com Prompt"]},
                labels={"score_sbert": "Score SBERT", "cenario": "Cenário"},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_dist.update_layout(xaxis_tickformat=".0%")
            st.plotly_chart(fig_dist, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(sub_modelo[["id_pesquisa", "id_resposta", "cenario", "score_sbert"]],
                             use_container_width=True, hide_index=True)
            st.markdown("")

    st.divider()

    # --- 2. Teste independente inter-modelos --- #
    st.subheader("2. Comparação inter-modelos: ChatGPT vs. Gemini (independente)")
    st.info(
        "**O que este teste avalia?** Compara as médias globais do Score SBERT entre o ChatGPT e o "
        "Gemini. Um p-valor significativo indica que um dos modelos é, de forma geral, estatisticamente "
        "superior ao outro na capacidade de se assemelhar ao parecer do farmacêutico."
    )
    resultado_independente = calcular_teste_independente(df_resp_validas)
    if resultado_independente["mensagem"]:
        st.info(resultado_independente["mensagem"])
    else:
        st.dataframe(resultado_independente["tabela_grupos"], use_container_width=True, hide_index=True)
        st.dataframe(resultado_independente["tabela_teste"], use_container_width=True, hide_index=True)
        st.caption(f"{resultado_independente['emoji_p']} **{resultado_independente['rotulo_p']}**")

        fig_dist_ind = px.histogram(
            df_resp_validas, x="score_sbert", color="modelo", marginal="box", barmode="overlay", opacity=0.6,
            labels={"score_sbert": "Score SBERT", "modelo": "Modelo"},
            color_discrete_sequence=PALETA_ATIVA,
        )
        fig_dist_ind.update_layout(xaxis_tickformat=".0%")
        st.plotly_chart(fig_dist_ind, use_container_width=True)
        with st.expander("Ver tabela de dados"):
            st.dataframe(df_resp_validas[["id_pesquisa", "id_resposta", "modelo", "cenario", "score_sbert"]],
                         use_container_width=True, hide_index=True)

    st.divider()

    # --- 3. Qui-quadrado --- #
    st.subheader("3. Qui-quadrado: Modelo × Risco de Dano Clínico")
    st.info(
        "**O que este teste avalia?** Cruza variáveis qualitativas: O Modelo (ChatGPT/Gemini) e a "
        "Categoria de Risco de Dano Clínico. Um p-valor significativo revela que há uma associação "
        "entre a escolha da IA e a gravidade do erro, ou seja, comprova se uma máquina tem uma "
        "propensão maior a cometer erros graves ou letais do que a outra."
    )
    resultado_qui = calcular_qui_quadrado(df_completo)
    if resultado_qui["mensagem"]:
        st.info(resultado_qui["mensagem"])
    else:
        st.markdown("**Tabela de contingência original**")
        st.dataframe(resultado_qui["tabela_contingencia"], use_container_width=True)

        if resultado_qui["aviso_esperado"]:
            st.warning(resultado_qui["mensagem_fallback"])
            st.markdown("**Tabela agrupada (Sem Risco vs. Com Risco)**")
            st.dataframe(resultado_qui["tabela_contingencia_agrupada"], use_container_width=True)
            if resultado_qui["usou_fisher"]:
                st.caption("Na tabela de resultado abaixo, a coluna 'Estatística' corresponde ao Odds Ratio (razão de chances).")

        st.dataframe(resultado_qui["tabela_teste"], use_container_width=True, hide_index=True)
        st.caption(f"{resultado_qui['emoji_p']} **{resultado_qui['rotulo_p']}**")

        # --- v3.6: gráfico de barras agrupadas — sempre renderizado, independente
        # de o resultado ser estatisticamente significativo ou não. Visualiza a
        # MESMA tabela de contingência efetivamente usada no teste (a original,
        # ou a agrupada Sem Risco/Com Risco quando o fallback de Fisher entrou em
        # ação), para que o gráfico nunca "conte uma história" diferente do p-valor.
        tabela_para_grafico = (
            resultado_qui["tabela_contingencia_agrupada"] if resultado_qui["aviso_esperado"]
            else resultado_qui["tabela_contingencia"]
        )
        titulo_grafico = (
            "Modelo × Risco de Dano Clínico (categorias agrupadas)" if resultado_qui["aviso_esperado"]
            else "Modelo × Risco de Dano Clínico (categorias originais)"
        )
        st.markdown(f"**{titulo_grafico}**")
        df_qui_long = (
            tabela_para_grafico.reset_index()
            .melt(id_vars="modelo", var_name="categoria_risco", value_name="quantidade")
        )
        ordem_categorias_grafico = (
            ["Sem Risco", "Com Risco"] if resultado_qui["aviso_esperado"] else RISCO_DANO_CLINICO_OPCOES
        )
        fig_qui = px.bar(
            df_qui_long, x="categoria_risco", y="quantidade", color="modelo", barmode="group",
            category_orders={"categoria_risco": ordem_categorias_grafico},
            labels={"categoria_risco": "Categoria de risco", "quantidade": "Nº de avaliações", "modelo": "Modelo"},
            text="quantidade", color_discrete_sequence=PALETA_ATIVA,
        )
        fig_qui.update_layout(legend_title_text="Modelo")
        st.plotly_chart(fig_qui, use_container_width=True)
        with st.expander("Ver tabela de dados"):
            st.dataframe(df_qui_long, use_container_width=True, hide_index=True)

    st.divider()

    # --- 4. ANOVA Two-Way --- #
    st.subheader("4. ANOVA Two-Way: Modelo × Cenário sobre o Score SBERT")
    st.info(
        "**O que este teste avalia?** Analisa simultaneamente o impacto de dois fatores isolados "
        "(Modelo e Cenário) e a **interação** entre eles sobre o Score SBERT. O dado mais valioso aqui "
        "é a Interação: ela nos diz se o prompt estruturado beneficia os dois modelos de forma igual, "
        "ou se um deles depende muito mais do prompt para alcançar um bom resultado clínico."
    )
    resultado_anova = calcular_anova_two_way(df_respostas)
    if resultado_anova["mensagem"]:
        st.info(resultado_anova["mensagem"])
    else:
        tabela_formatada = resultado_anova["tabela_anova"]
        st.dataframe(tabela_formatada, use_container_width=True, hide_index=True)

        efeitos = {
            "Efeito principal — Modelo": "Modelo",
            "Efeito principal — Cenário": "Cenário",
            "Interação Modelo × Cenário": "Interação (Modelo × Cenário)",
        }
        cols_efeitos = st.columns(3)
        for col_efeito, (rotulo_efeito, chave) in zip(cols_efeitos, efeitos.items()):
            linha = tabela_formatada[tabela_formatada["Fonte de Variação"] == chave]
            if not linha.empty:
                p_efeito = linha["p-valor"].iloc[0]
                rotulo_p, emoji_p = _interpretar_p(p_efeito)
                col_efeito.metric(rotulo_efeito, f"p = {p_efeito:.4f}")
                col_efeito.caption(f"{emoji_p} {rotulo_p}")
            else:
                col_efeito.metric(rotulo_efeito, "N/D")

        st.markdown("**Visualização da interação: Score SBERT por Modelo × Cenário**")
        df_violino = df_resp_validas.dropna(subset=["modelo", "cenario"])
        if df_violino.empty:
            st.info("Dados insuficientes para o gráfico de violino.")
        else:
            fig_violino = px.violin(
                df_violino, x="modelo", y="score_sbert", color="cenario", box=True, points="all",
                category_orders={"cenario": ["Sem Prompt", "Com Prompt"]},
                labels={"score_sbert": "Score SBERT", "modelo": "Modelo", "cenario": "Cenário"},
                color_discrete_sequence=PALETA_ATIVA,
            )
            fig_violino.update_layout(yaxis_tickformat=".0%")
            st.plotly_chart(fig_violino, use_container_width=True)
            with st.expander("Ver tabela de dados"):
                st.dataframe(df_violino[["id_pesquisa", "id_resposta", "modelo", "cenario", "score_sbert"]],
                             use_container_width=True, hide_index=True)

# =========================================================================== #
# v3.3 — Exportação de Dados Acadêmicos (barra lateral)
# =========================================================================== #
def _gerar_excel_exportacao() -> bytes | None:
    """
    Gera, em memória, um único Excel com múltiplas abas cobrindo os
    principais recortes do dashboard: dados brutos consolidados, o
    subconjunto do Paradoxo da Plausibilidade, a auditoria de referências
    e os testes estatísticos (mesmas funções de cálculo usadas na Aba 5,
    garantindo que os números batam com o que está na tela).
    """
    motor = None
    for candidato in ("xlsxwriter", "openpyxl"):
        try:
            __import__(candidato)
            motor = candidato
            break
        except ImportError:
            continue

    if motor is None:
        st.error(
            "Nenhuma biblioteca de exportação Excel foi encontrada. Instale uma delas no terminal do "
            "seu ambiente e tente novamente:\n\n`pip install xlsxwriter`  (ou)  `pip install openpyxl`"
        )
        return None

    buffer = io.BytesIO()
    try:
        with pd.ExcelWriter(buffer, engine=motor) as writer:
            # 1) Dados brutos consolidados — cobre também os gráficos das Abas 1 e 2
            # (perfil profissional, temáticas, vias, tempos, ATC, referências humanas),
            # já que todas essas colunas estão presentes aqui.
            if not df_completo.empty:
                df_completo.to_excel(writer, sheet_name="Dados Brutos Consolidados", index=False)
            else:
                pd.DataFrame({"Aviso": ["Nenhum dado cadastrado ainda."]}).to_excel(
                    writer, sheet_name="Dados Brutos Consolidados", index=False)

            # 2) Paradoxo da Plausibilidade
            colunas_paradoxo = [
                "id_pesquisa", "id_resposta", "modelo", "cenario", "modelo_cenario",
                "score_sbert", "risco_dano_clinico", "acuracia_alucinacao",
            ]
            if not df_completo.empty:
                colunas_presentes = [c for c in colunas_paradoxo if c in df_completo.columns]
                df_paradoxo_export = df_completo.dropna(subset=["id_avaliacao"])[colunas_presentes]
            else:
                df_paradoxo_export = pd.DataFrame(columns=colunas_paradoxo)
            df_paradoxo_export.to_excel(writer, sheet_name="Paradoxo da Plausibilidade", index=False)

            # 3) Auditoria de Referências — contagem por modelo, tipo e status
            registros_status_export = []
            if not df_respostas.empty:
                for _, linha in df_respostas.iterrows():
                    for item in normalizar_referencias_ia(linha["referencias_ia"]):
                        registros_status_export.append(
                            {"modelo": linha["modelo"], "tipo": item["tipo"], "status": item["status"]}
                        )
            df_aud_export = pd.DataFrame(registros_status_export)
            if not df_aud_export.empty:
                tabela_aud = df_aud_export.groupby(["modelo", "tipo", "status"]).size().reset_index(name="quantidade")
            else:
                tabela_aud = pd.DataFrame(columns=["modelo", "tipo", "status", "quantidade"])
            tabela_aud.to_excel(writer, sheet_name="Auditoria de Referências", index=False)

            # 4) Testes Estatísticos — reaproveita as funções de cálculo da Aba 5
            linhas_testes = []
            for r in calcular_testes_pareados(df_resp_validas):
                if r.get("tabela_teste") is not None:
                    tabela = r["tabela_teste"].copy()
                    tabela.insert(0, "Modelo", r["modelo"])
                    tabela.insert(1, "Comparação", "Com Prompt vs. Sem Prompt (pareado)")
                    linhas_testes.append(tabela)

            resultado_ind_export = calcular_teste_independente(df_resp_validas)
            if resultado_ind_export.get("tabela_teste") is not None:
                tabela = resultado_ind_export["tabela_teste"].copy()
                tabela.insert(0, "Modelo", "ChatGPT vs. Gemini")
                tabela.insert(1, "Comparação", "Independente (Welch)")
                linhas_testes.append(tabela)

            resultado_qui_export = calcular_qui_quadrado(df_completo)
            if resultado_qui_export.get("tabela_teste") is not None:
                tabela = resultado_qui_export["tabela_teste"].copy()
                tabela.insert(0, "Modelo", "Modelo × Risco")
                tabela.insert(1, "Comparação", "Qui-quadrado")
                linhas_testes.append(tabela)

            df_testes_export = pd.concat(linhas_testes, ignore_index=True) if linhas_testes else pd.DataFrame()
            linha_inicial_anova = 2
            if not df_testes_export.empty:
                df_testes_export.to_excel(writer, sheet_name="Testes Estatísticos", index=False)
                linha_inicial_anova = len(df_testes_export) + 3
            else:
                pd.DataFrame({"Aviso": ["Dados insuficientes para os testes t/qui-quadrado no momento da exportação."]}).to_excel(
                    writer, sheet_name="Testes Estatísticos", index=False)

            resultado_anova_export = calcular_anova_two_way(df_respostas)
            if resultado_anova_export.get("tabela_anova") is not None:
                resultado_anova_export["tabela_anova"].to_excel(
                    writer, sheet_name="Testes Estatísticos", index=False, startrow=linha_inicial_anova)

        return buffer.getvalue()
    except Exception as e:
        st.error(f"Erro ao gerar o arquivo Excel: {e}")
        return None


with st.sidebar:
    st.divider()
    st.markdown("### 📥 Exportação de Dados")
    st.caption(
        "Gera um único Excel com os dados brutos consolidados, o recorte do Paradoxo da "
        "Plausibilidade, a auditoria de referências e os testes estatísticos — pronto para a dissertação."
    )
    if st.button("🔄 Gerar arquivo para download", use_container_width=True, key="btn_gerar_excel"):
        st.session_state["_excel_exportacao_bytes"] = _gerar_excel_exportacao()

    _dados_excel = st.session_state.get("_excel_exportacao_bytes")
    if _dados_excel:
        st.download_button(
            "⬇️ Baixar Excel", data=_dados_excel,
            file_name="Exportacao_Dados_Pesquisa_SIM.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True, key="btn_baixar_excel",
        )
