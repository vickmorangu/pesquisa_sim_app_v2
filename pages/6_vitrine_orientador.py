"""
6_vitrine_orientador.py — v3.0 (novo)
========================================
"Vitrine Clínica" de apresentação: visualização limpa, elegante e somente
leitura de toda a base de dados, caso a caso, para análise minuciosa por
um orientador ou banca. Não contém formulários de edição.

Reaproveita a função obter_dataset_completo() (mesma consulta com os
JOINs entre consultas_sim, respostas_ia e avaliacoes_humanas usada no
dashboard), garantindo uma única fonte de verdade para a lógica de junção
dos dados em todo o projeto.
"""

import pandas as pd
import streamlit as st

from database import desserializar_lista, obter_dataset_completo
from rotulos import contar_status_referencias, formatar_referencias_auditadas

st.title("🎓 Vitrine Clínica — Casos para Apresentação")
st.caption("Visualização acadêmica, somente leitura, de cada caso e das quatro respostas de IA comparadas ao padrão-ouro.")

COMBINACOES_IA = [("ChatGPT", "Com Prompt"), ("ChatGPT", "Sem Prompt"), ("Gemini", "Com Prompt"), ("Gemini", "Sem Prompt")]

df = obter_dataset_completo()

if df.empty:
    st.info("Nenhuma consulta cadastrada ainda.")
    st.stop()

# --------------------------------------------------------------------------- #
# Uma linha por consulta (para os filtros) + o dataset completo (para as abas de IA)
# --------------------------------------------------------------------------- #
df_consultas_unicas = df.drop_duplicates(subset=["id_pesquisa"]).copy()
df_consultas_unicas["ano_mes"] = df_consultas_unicas["data_recepcao"].apply(
    lambda v: v[:7] if isinstance(v, str) and len(v) >= 7 else None
)

# --------------------------------------------------------------------------- #
# Filtros
# --------------------------------------------------------------------------- #
col_f1, col_f2, col_f3 = st.columns(3)
with col_f1:
    meses_disponiveis = sorted(df_consultas_unicas["ano_mes"].dropna().unique(), reverse=True)
    filtro_mes = st.selectbox("📅 Mês/Ano de recepção", ["Todos"] + meses_disponiveis)
with col_f2:
    tematicas_disponiveis = set()
    for lista in df_consultas_unicas["tematicas"].apply(desserializar_lista):
        tematicas_disponiveis.update(lista)
    filtro_tematica = st.selectbox("🏷️ Temática", ["Todas"] + sorted(tematicas_disponiveis))
with col_f3:
    busca_palavra = st.text_input("🔎 Buscar por palavra-chave na pergunta")

df_filtrado = df_consultas_unicas.copy()
if filtro_mes != "Todos":
    df_filtrado = df_filtrado[df_filtrado["ano_mes"] == filtro_mes]
if filtro_tematica != "Todas":
    df_filtrado = df_filtrado[df_filtrado["tematicas"].apply(lambda v: filtro_tematica in desserializar_lista(v))]
if busca_palavra:
    df_filtrado = df_filtrado[df_filtrado["texto_pergunta"].str.contains(busca_palavra, case=False, na=False)]

df_filtrado = df_filtrado.sort_values("id_pesquisa", ascending=False)
st.caption(f"{len(df_filtrado)} de {len(df_consultas_unicas)} consultas exibidas.")
st.divider()

if df_filtrado.empty:
    st.info("Nenhuma consulta corresponde aos filtros selecionados.")
    st.stop()


# --------------------------------------------------------------------------- #
# Caixas de avaliação qualitativa coloridas
# --------------------------------------------------------------------------- #
def _caixa_risco(valor: str | None) -> None:
    if not valor:
        st.info("Risco de dano clínico: não avaliado.")
        return
    if "Grave" in valor or "Letal" in valor:
        st.error(f"🔴 **Risco de Dano Clínico:** {valor}")
    elif "Leve" in valor or "Moderado" in valor:
        st.warning(f"🟡 **Risco de Dano Clínico:** {valor}")
    else:
        st.success(f"🟢 **Risco de Dano Clínico:** {valor}")


def _caixa_acuracia(valor: str | None) -> None:
    if not valor:
        st.info("Acurácia/alucinação: não avaliado.")
        return
    valor_lower = valor.lower()
    if "alucinação" in valor_lower or "incorreta" in valor_lower:
        st.error(f"🔴 **Acurácia Factual / Alucinação:** {valor}")
    elif "omissões" in valor_lower:
        st.warning(f"🟡 **Acurácia Factual / Alucinação:** {valor}")
    else:
        st.success(f"🟢 **Acurácia Factual / Alucinação:** {valor}")


def _caixa_utilidade(valor: str | None) -> None:
    if not valor:
        st.info("Utilidade clínica: não avaliado.")
        return
    if "Inútil" in valor:
        st.error(f"🔴 **Utilidade Clínica:** {valor}")
    elif "ponto de partida" in valor:
        st.warning(f"🟡 **Utilidade Clínica:** {valor}")
    else:
        st.success(f"🟢 **Utilidade Clínica:** {valor}")


def _tematica_principal(tematicas_json: str) -> str:
    lista = desserializar_lista(tematicas_json)
    return lista[0] if lista else "Sem temática"


# --------------------------------------------------------------------------- #
# Um bloco por consulta
# --------------------------------------------------------------------------- #
for posicao, (_, consulta) in enumerate(df_filtrado.iterrows()):
    id_pesquisa = int(consulta["id_pesquisa"])
    tematica_principal = _tematica_principal(consulta["tematicas"])
    categoria_profissional = consulta["categoria_profissional"] or "Profissional não informado"
    num_original = consulta["num_original_sim"] or "s/ nº"
    titulo = f"ID BD: {id_pesquisa} | SIM Original: {num_original} | {categoria_profissional} — {tematica_principal}"

    with st.expander(titulo, expanded=(posicao == 0)):
        st.markdown("### 🥇 Bloco Humano (Padrão-Ouro)")
        st.markdown("**Pergunta / Solicitação:**")
        st.info(consulta["texto_pergunta"])
        st.markdown("**Resposta Humana (Padrão-Ouro):**")
        st.success(consulta["resposta_padrao_ouro"])

        st.markdown("### 🤖 Bloco das IAs")
        respostas_desta_consulta = df[df["id_pesquisa"] == id_pesquisa]

        tabs_ia = st.tabs([f"{modelo} ({cenario})" for modelo, cenario in COMBINACOES_IA])
        for tab, (modelo, cenario) in zip(tabs_ia, COMBINACOES_IA):
            with tab:
                linha_match = respostas_desta_consulta[
                    (respostas_desta_consulta["modelo"] == modelo) & (respostas_desta_consulta["cenario"] == cenario)
                ]
                if linha_match.empty:
                    st.info(f"Ainda não há resposta gerada para **{modelo} ({cenario})**.")
                    continue
                linha = linha_match.iloc[0]

                st.markdown("**Resposta da IA:**")
                st.write(linha["resposta_gerada"])

                contagem_status = contar_status_referencias(linha["referencias_ia"])

                col_m1, col_m2 = st.columns(2)
                with col_m1:
                    score = linha["score_sbert"]
                    st.metric("Score SBERT", f"{score:.1%}" if pd.notna(score) else "N/D")
                with col_m2:
                    st.metric("Referências: Reais 🟢 vs. Alucinadas 🔴",
                              f"{contagem_status['reais']} / {contagem_status['alucinadas']}",
                              help=f"{contagem_status['nao_avaliadas']} referência(s) ainda não avaliada(s)."
                              if contagem_status["nao_avaliadas"] else None)

                if contagem_status["total"]:
                    with st.expander(f"Ver as {contagem_status['total']} referência(s) desta resposta"):
                        st.markdown(formatar_referencias_auditadas(linha["referencias_ia"]))

                st.markdown("**Avaliação Qualitativa:**")
                if pd.isna(linha.get("id_avaliacao")):
                    st.info("Esta resposta ainda não foi avaliada por um humano.")
                else:
                    _caixa_risco(linha["risco_dano_clinico"])
                    _caixa_acuracia(linha["acuracia_alucinacao"])
                    _caixa_utilidade(linha["utilidade_clinica"])

                    comentario = linha.get("comentarios")
                    if comentario and str(comentario).strip():
                        st.markdown("**Comentário do Avaliador** *(justificativa clínica da nota)*")
                        avaliador_nome = linha.get("avaliador") or "Avaliador não identificado"
                        st.info(f"💬 *\"{comentario}\"*\n\n— {avaliador_nome}")
