"""
2_geracao_ia.py — v3.0
========================
Interface para registrar respostas geradas por IA (ChatGPT/Gemini) para
uma consulta já cadastrada, calculando automaticamente o score de
similaridade semântica (SBERT) contra a resposta padrão-ouro.

NOVIDADES v3.0:
    - Trava de cardinalidade: cada consulta admite estritamente até 4
      combinações (ChatGPT/Gemini) x (Com Prompt/Sem Prompt). Se a
      combinação selecionada já existir, o botão de salvar é ocultado.
    - Referências da IA agora incluem status de auditoria (Real/Existente,
      Inventada/Alucinada, Não avaliada) por referência.
"""

import sys
from pathlib import Path

import streamlit as st

from constantes import MARCADOR_STATUS_REFERENCIA, STATUS_AUDITORIA_REFERENCIA_OPCOES, TIPO_REFERENCIA_OPCOES
from database import combinacoes_existentes, inserir_resposta_ia, listar_consultas, obter_consulta, serializar_lista
from rotulos import formatar_rotulo_consulta
from ui_dinamica import gerenciar_lista_referencias_auditadas, limpar_estado_dinamico

sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from avaliacao_similaridade import avaliar_similaridade
    MODULO_SIMILARIDADE_OK = True
except ImportError:
    MODULO_SIMILARIDADE_OK = False

st.title("🤖 Geração e Avaliação de Respostas de IA")
st.caption("Registre a resposta de um modelo de IA e calcule automaticamente o score de similaridade semântica (SBERT) contra o padrão-ouro.")

if not MODULO_SIMILARIDADE_OK:
    st.error(
        "⚠️ O arquivo `avaliacao_similaridade.py` não foi encontrado na raiz do projeto. "
        "Coloque-o ao lado de `app.py` para habilitar o cálculo automático do score."
    )
    st.stop()

MODELOS_VALIDOS = ["ChatGPT", "Gemini"]
CENARIOS_VALIDOS = ["Sem Prompt", "Com Prompt"]

# --------------------------------------------------------------------------- #
# Seleção da consulta
# --------------------------------------------------------------------------- #
consultas = listar_consultas()

if consultas.empty:
    st.warning("Nenhuma consulta cadastrada ainda. Vá até **Cadastro de Consultas** primeiro.")
    st.stop()

consultas = consultas.copy()
consultas["rotulo"] = consultas.apply(formatar_rotulo_consulta, axis=1)

rotulo_selecionado = st.selectbox("Selecione a consulta", consultas["rotulo"])
id_pesquisa = int(consultas.loc[consultas["rotulo"] == rotulo_selecionado, "id_pesquisa"].iloc[0])
consulta = obter_consulta(id_pesquisa)

with st.expander("📄 Ver pergunta e resposta padrão-ouro", expanded=True):
    st.markdown("**Pergunta clínica:**")
    st.info(consulta["texto_pergunta"])
    st.markdown("**Resposta padrão-ouro:**")
    st.success(consulta["resposta_padrao_ouro"])

# --------------------------------------------------------------------------- #
# Trava de cardinalidade: até 4 combinações (modelo x cenário) por consulta
# --------------------------------------------------------------------------- #
combos_existentes = combinacoes_existentes(id_pesquisa)
combos_possiveis = {(m, c) for m in MODELOS_VALIDOS for c in CENARIOS_VALIDOS}
combos_disponiveis = combos_possiveis - combos_existentes

st.divider()
st.subheader("Nova resposta de IA")

if combos_existentes:
    with st.expander(f"✅ {len(combos_existentes)}/4 combinações já geradas para esta consulta"):
        for m, c in sorted(combos_existentes):
            st.markdown(f"- {m} — {c}")

if not combos_disponiveis:
    st.warning(
        "⚠️ **Combinação já gerada.** Esta consulta já possui as 4 combinações possíveis "
        "(ChatGPT/Gemini × Com Prompt/Sem Prompt). Use a aba de **Busca e Edição** para alterar "
        "uma resposta existente."
    )
    st.stop()

col1, col2 = st.columns(2)
with col1:
    modelo = st.selectbox("Modelo de IA", MODELOS_VALIDOS)
with col2:
    cenario = st.selectbox("Cenário", CENARIOS_VALIDOS)

combinacao_bloqueada = (modelo, cenario) in combos_existentes

if combinacao_bloqueada:
    st.warning(
        f"⚠️ **Combinação já gerada.** Já existe uma resposta de **{modelo}** ({cenario}) para esta "
        "consulta. Use a aba de **Busca e Edição** para alterar."
    )
    st.stop()

prompt_utilizado = ""
if cenario == "Com Prompt":
    prompt_utilizado = st.text_area(
        "Prompt utilizado *", height=120,
        placeholder="Ex.: 'Você é um farmacêutico clínico especialista em Informação de Medicamentos...'",
    )

pergunta_enviada = st.text_area(
    "Pergunta efetivamente enviada à IA *", value=consulta["texto_pergunta"], height=100,
    help="Pré-preenchida com a pergunta cadastrada. Edite se o texto enviado à IA foi diferente.",
)

resposta_gerada = st.text_area(
    "Resposta gerada pela IA *", height=260,
    placeholder="Cole aqui a resposta completa gerada pelo modelo...",
)

st.markdown("**Número de referências citadas pela IA**")
numero_referencias_ia = st.number_input("Número de referências da IA", min_value=0, step=1, value=0,
                                         label_visibility="collapsed")

st.markdown("**Referências da IA — com auditoria de status** — adicione uma por vez.")
referencias_ia = gerenciar_lista_referencias_auditadas("ia_ref", STATUS_AUDITORIA_REFERENCIA_OPCOES, TIPO_REFERENCIA_OPCOES)

if referencias_ia:
    with st.expander("Pré-visualizar referências auditadas"):
        for i, ref in enumerate(referencias_ia, start=1):
            emoji = MARCADOR_STATUS_REFERENCIA.get(ref["status"], "⚪")
            st.markdown(f"{i}. {emoji} *{ref['status']}* ({ref['tipo']}) — {ref['texto']}")

st.divider()
calcular = st.button("🧮 Calcular Similaridade e Salvar", type="primary", use_container_width=True)

if calcular:
    erros = []
    if cenario == "Com Prompt" and not prompt_utilizado.strip():
        erros.append("Informe o **prompt utilizado**, já que o cenário selecionado é 'Com Prompt'.")
    if not pergunta_enviada.strip():
        erros.append("O campo **pergunta enviada** é obrigatório.")
    if not resposta_gerada.strip():
        erros.append("O campo **resposta gerada** é obrigatório.")

    # Revalidação de última hora contra corrida (outra aba/usuário pode ter salvado nesse meio-tempo)
    if (modelo, cenario) in combinacoes_existentes(id_pesquisa):
        erros.append("Esta combinação foi salva por outra sessão enquanto você preenchia o formulário. Recarregue a página.")

    if erros:
        for e in erros:
            st.error(e)
    else:
        with st.spinner("Calculando similaridade semântica (SBERT)... isso pode levar alguns segundos na primeira execução."):
            try:
                relatorio = avaliar_similaridade(consulta["resposta_padrao_ouro"], resposta_gerada)
            except Exception as e:
                st.error(f"Erro ao calcular a similaridade: {e}")
                st.stop()

        if relatorio.erro:
            st.warning(f"⚠️ {relatorio.erro}")

        st.subheader("Resultado da avaliação semântica")
        m1, m2, m3 = st.columns(3)
        m1.metric("Score SBERT", f"{relatorio.score_final:.1%}")
        m2.metric("Blocos (padrão-ouro)", relatorio.total_blocos_humano)
        m3.metric("Blocos mal cobertos", len(relatorio.blocos_mal_cobertos))

        with st.expander("Ver correspondências bloco a bloco"):
            for c in relatorio.correspondencias:
                cor = "🟢" if c.similaridade_maxima >= 0.7 else ("🟡" if c.similaridade_maxima >= 0.5 else "🔴")
                st.markdown(f"{cor} **{c.similaridade_maxima:.1%}** — *{c.bloco_humano[:120]}*")
                st.caption(f"↳ Melhor par na IA: {c.bloco_ia_correspondente[:120] if c.bloco_ia_correspondente else '— sem correspondência —'}")

        try:
            novo_id = inserir_resposta_ia({
                "id_pesquisa": id_pesquisa,
                "modelo": modelo,
                "cenario": cenario,
                "prompt_utilizado": prompt_utilizado.strip() or None,
                "pergunta_enviada": pergunta_enviada.strip(),
                "resposta_gerada": resposta_gerada.strip(),
                "score_sbert": relatorio.score_final,
                "numero_referencias_ia": int(numero_referencias_ia),
                "referencias_ia": serializar_lista(referencias_ia),
            })
            st.success(f"✅ Resposta de IA salva com sucesso! ID: **{novo_id}** — Score: **{relatorio.score_final:.1%}**")
            limpar_estado_dinamico("ia_ref")
            st.rerun()
        except Exception as e:
            st.error(f"Erro ao salvar no banco de dados: {e}")
