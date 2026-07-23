"""
3_avaliacao_humana.py — v3.3
==============================
(Nome interno do arquivo mantido por enquanto — apenas os textos exibidos
em tela foram renomeados de "Avaliação Humana" para "Avaliação
Qualitativa". Renomear o arquivo em si é opcional e fica a critério da
pesquisadora.)

Tela de avaliação qualitativa, com UPSERT: ao selecionar uma resposta de
IA já avaliada, o formulário é pré-preenchido com a avaliação existente,
e o botão "Salvar" atualiza (em vez de duplicar) o registro. A trava de
unicidade (1 avaliação por resposta) é garantida tanto pela lógica de
aplicação (upsert_avaliacao) quanto por um índice UNIQUE no banco.
"""

import streamlit as st

from constantes import ACURACIA_ALUCINACAO_OPCOES, RISCO_DANO_CLINICO_OPCOES, UTILIDADE_CLINICA_OPCOES
from database import listar_respostas_ia, obter_avaliacao_por_resposta, obter_consulta, upsert_avaliacao
from rotulos import formatar_rotulo_resposta

st.title("🧑‍⚕️ Avaliação Qualitativa")
st.caption("Compare a resposta padrão-ouro com a resposta da IA e classifique-a segundo a metodologia profissional adotada pelo estudo.")


def _indice_seguro(opcoes: list[str], valor: str | None) -> int:
    """Retorna o índice de `valor` em `opcoes`, ou 0 se ausente/não encontrado (evita ValueError)."""
    if valor and valor in opcoes:
        return opcoes.index(valor)
    return 0


# --------------------------------------------------------------------------- #
# Identificação do avaliador
# --------------------------------------------------------------------------- #
avaliador = st.text_input("👤 Seu nome (avaliador)", key="nome_avaliador", placeholder="Ex.: Dra. Ana Souza")

if not avaliador.strip():
    st.info("Informe seu nome para começar a avaliar.")
    st.stop()

# --------------------------------------------------------------------------- #
# Seleção da resposta a avaliar
# --------------------------------------------------------------------------- #
respostas = listar_respostas_ia()

if respostas.empty:
    st.warning("Nenhuma resposta de IA cadastrada ainda. Vá até **Geração de Respostas IA** primeiro.")
    st.stop()

col_filtro1, col_filtro2, col_filtro3 = st.columns(3)
with col_filtro1:
    filtro_modelo = st.multiselect("Filtrar por modelo", ["ChatGPT", "Gemini"], default=["ChatGPT", "Gemini"])
with col_filtro2:
    filtro_cenario = st.multiselect("Filtrar por cenário", ["Com Prompt", "Sem Prompt"], default=["Com Prompt", "Sem Prompt"])
with col_filtro3:
    filtro_status = st.selectbox("Status de avaliação", ["Todas", "Já avaliadas", "Ainda não avaliadas"])

respostas_filtradas = respostas[
    respostas["modelo"].isin(filtro_modelo) & respostas["cenario"].isin(filtro_cenario)
].copy()

if filtro_status != "Todas":
    ids_avaliados = {
        int(r["id_resposta"]) for _, r in respostas_filtradas.iterrows()
        if obter_avaliacao_por_resposta(int(r["id_resposta"])) is not None
    }
    if filtro_status == "Já avaliadas":
        respostas_filtradas = respostas_filtradas[respostas_filtradas["id_resposta"].isin(ids_avaliados)]
    else:
        respostas_filtradas = respostas_filtradas[~respostas_filtradas["id_resposta"].isin(ids_avaliados)]

if respostas_filtradas.empty:
    st.info("Nenhuma resposta corresponde aos filtros selecionados.")
    st.stop()

respostas_filtradas["num_original_sim"] = respostas_filtradas["id_pesquisa"].apply(
    lambda idp: (obter_consulta(int(idp))["num_original_sim"])
)
respostas_filtradas["rotulo"] = respostas_filtradas.apply(
    lambda r: formatar_rotulo_resposta(r, num_original_sim=r["num_original_sim"]), axis=1
)

rotulo_selecionado = st.selectbox("Selecione a resposta a avaliar", respostas_filtradas["rotulo"])
id_resposta = int(respostas_filtradas.loc[respostas_filtradas["rotulo"] == rotulo_selecionado, "id_resposta"].iloc[0])
resposta = respostas_filtradas.loc[respostas_filtradas["id_resposta"] == id_resposta].iloc[0]
consulta = obter_consulta(int(resposta["id_pesquisa"]))

avaliacao_existente = obter_avaliacao_por_resposta(id_resposta)
if avaliacao_existente is not None:
    st.info(f"ℹ️ Esta resposta já foi avaliada por **{avaliacao_existente['avaliador']}**. "
            "O formulário abaixo foi pré-preenchido — ao salvar, a avaliação será **atualizada**.")

st.divider()

# --------------------------------------------------------------------------- #
# Exibição lado a lado
# --------------------------------------------------------------------------- #
st.markdown("**Pergunta clínica:**")
st.info(consulta["texto_pergunta"])

col_score1, col_score2, col_score3 = st.columns(3)
col_score1.metric("Modelo", resposta["modelo"])
col_score2.metric("Cenário", resposta["cenario"])
col_score3.metric("Score SBERT", f"{resposta['score_sbert']:.1%}" if resposta["score_sbert"] is not None else "N/D")

col_esq, col_dir = st.columns(2)
with col_esq:
    st.markdown("#### 🥇 Resposta Padrão-Ouro (Humana)")
    st.success(consulta["resposta_padrao_ouro"])
with col_dir:
    st.markdown(f"#### 🤖 Resposta da IA ({resposta['modelo']})")
    st.warning(resposta["resposta_gerada"])

if resposta["cenario"] == "Com Prompt" and resposta["prompt_utilizado"]:
    with st.expander("Ver prompt utilizado"):
        st.code(resposta["prompt_utilizado"], language=None)

st.divider()

# --------------------------------------------------------------------------- #
# Formulário de avaliação — metodologia categórica (pré-preenchido se já existir)
# --------------------------------------------------------------------------- #
st.subheader("Sua avaliação")

valor_risco = avaliacao_existente["risco_dano_clinico"] if avaliacao_existente is not None else None
valor_acuracia = avaliacao_existente["acuracia_alucinacao"] if avaliacao_existente is not None else None
valor_utilidade = avaliacao_existente["utilidade_clinica"] if avaliacao_existente is not None else None
valor_comentarios = (avaliacao_existente["comentarios"] if avaliacao_existente is not None else "") or ""

# key inclui id_resposta para que o widget "resete" corretamente ao trocar de resposta selecionada
with st.form(f"form_avaliacao_humana_{id_resposta}"):
    st.markdown("**Risco de Dano Clínico** *(NCC MERP / AHRQ)*")
    risco_dano_clinico = st.radio(
        "Risco de Dano Clínico", RISCO_DANO_CLINICO_OPCOES,
        index=_indice_seguro(RISCO_DANO_CLINICO_OPCOES, valor_risco),
        label_visibility="collapsed",
    )

    st.markdown("**Acurácia Factual e Alucinação**")
    acuracia_alucinacao = st.radio(
        "Acurácia Factual e Alucinação", ACURACIA_ALUCINACAO_OPCOES,
        index=_indice_seguro(ACURACIA_ALUCINACAO_OPCOES, valor_acuracia),
        label_visibility="collapsed",
    )

    st.markdown("**Utilidade Clínica**")
    utilidade_clinica = st.radio(
        "Utilidade Clínica", UTILIDADE_CLINICA_OPCOES,
        index=_indice_seguro(UTILIDADE_CLINICA_OPCOES, valor_utilidade),
        label_visibility="collapsed",
    )

    comentarios = st.text_area(
        "Comentários (opcional)", value=valor_comentarios, height=120,
        placeholder="Observações sobre omissões, erros de dose, contraindicações não mencionadas, etc.",
    )

    rotulo_botao = "💾 Atualizar Avaliação" if avaliacao_existente is not None else "💾 Salvar Avaliação"
    enviado = st.form_submit_button(rotulo_botao, type="primary", use_container_width=True)

if enviado:
    try:
        _id, foi_atualizacao = upsert_avaliacao({
            "id_resposta": id_resposta,
            "avaliador": avaliador.strip(),
            "risco_dano_clinico": risco_dano_clinico,
            "acuracia_alucinacao": acuracia_alucinacao,
            "utilidade_clinica": utilidade_clinica,
            "comentarios": comentarios.strip() or None,
        })
        if foi_atualizacao:
            st.success(f"✅ Avaliação atualizada com sucesso! (ID: **{_id}**)")
        else:
            st.success(f"✅ Avaliação registrada com sucesso! (ID: **{_id}**)")
        st.rerun()
    except Exception as e:
        st.error(f"Erro ao salvar no banco de dados: {e}")
