"""
1_cadastro.py — v2.0
======================
Formulário para cadastro de novas consultas clínicas do SIM.

NOTA TÉCNICA: esta página NÃO usa st.form. Os campos de medicamentos e
referências enumeradas são dinâmicos (botões "+ Adicionar"), e o
Streamlit não permite st.button dentro de um st.form (apenas
form_submit_button). Todos os campos são widgets soltos, e a gravação
final ocorre por um st.button comum, com validação manual.
"""

from datetime import date, datetime, time

import streamlit as st

from constantes import (
    ATC_CATEGORIAS, CATEGORIAS_PROFISSIONAL, FAIXAS_ETARIAS, PRIORIDADES,
    REFERENCIAS_HUMANAS_OPCOES, TEMATICAS_OPCOES, TEMPO_EFETIVO_OPCOES, VIAS_COMUNICACAO,
)
from database import inserir_consulta, serializar_lista
from ui_dinamica import gerenciar_lista_medicamentos, gerenciar_lista_referencias, limpar_estado_dinamico

st.title("📝 Cadastro de Consultas do SIM")
st.caption("Registre a pergunta clínica recebida e a resposta padrão-ouro fornecida pela equipe do SIM.")

# --------------------------------------------------------------------------- #
# Identificação e conteúdo clínico
# --------------------------------------------------------------------------- #
st.subheader("Identificação")
col1, col2 = st.columns(2)
with col1:
    num_original_sim = st.text_input("Número original no SIM")
with col2:
    setor = st.text_input("Setor / Unidade solicitante")

st.subheader("Pergunta clínica e resposta padrão-ouro")
texto_pergunta = st.text_area("Pergunta clínica *", height=140,
                               placeholder="Descreva a pergunta clínica exatamente como recebida...")
resposta_padrao_ouro = st.text_area("Resposta padrão-ouro (humana) *", height=220,
                                     placeholder="Resposta técnica de referência elaborada pela equipe do SIM...")

st.divider()

# --------------------------------------------------------------------------- #
# Datas, horários e tempos de resposta
# --------------------------------------------------------------------------- #
st.subheader("Datas e tempos de resposta")

col_r1, col_r2, col_r3 = st.columns(3)
with col_r1:
    data_recepcao = st.date_input("Data de recepção *", value=date.today())
    possui_horario_recepcao = st.checkbox("Possui horário exato de recepção?", value=True)
    hora_recepcao = st.time_input("Hora de recepção", value=time(8, 0), disabled=not possui_horario_recepcao)
with col_r2:
    data_conclusao = st.date_input("Data de conclusão *", value=date.today())
    hora_conclusao = st.time_input("Hora de conclusão *", value=time(8, 30))
with col_r3:
    tempo_efetivo_pesquisa = st.selectbox("Tempo efetivo de pesquisa", TEMPO_EFETIVO_OPCOES)
    prioridade = st.selectbox("Prioridade", PRIORIDADES)

# Cálculo automático do tempo de espera do usuário (recepção -> conclusão)
dt_conclusao = datetime.combine(data_conclusao, hora_conclusao)
if possui_horario_recepcao:
    dt_recepcao = datetime.combine(data_recepcao, hora_recepcao)
else:
    dt_recepcao = datetime.combine(data_recepcao, time(0, 0))

tempo_espera_usuario = max((dt_conclusao - dt_recepcao).total_seconds() / 60, 0)

st.metric(
    "⏱️ Tempo de espera do usuário (calculado automaticamente)",
    f"{tempo_espera_usuario:.0f} min" if tempo_espera_usuario < 1440 else f"{tempo_espera_usuario / 60:.1f} h",
)
if not possui_horario_recepcao:
    st.caption("⚠️ Sem horário exato de recepção — cálculo aproximado usando 00:00 como referência.")

st.divider()

# --------------------------------------------------------------------------- #
# Paciente e classificação profissional
# --------------------------------------------------------------------------- #
st.subheader("Paciente e solicitante")

col_p1, col_p2, col_p3 = st.columns(3)
with col_p1:
    paciente = st.radio("A pergunta está associada a um paciente identificado?", ["Sim", "Não"], horizontal=True)
    faixa_etaria = None
    if paciente == "Sim":
        faixa_etaria = st.selectbox("Faixa etária do paciente", FAIXAS_ETARIAS)
with col_p2:
    categoria_profissional = st.selectbox("Categoria profissional do solicitante", CATEGORIAS_PROFISSIONAL)
    categoria_profissional_outro = None
    if categoria_profissional == "Outro":
        categoria_profissional_outro = st.text_input("Especifique a categoria profissional")
with col_p3:
    via_recepcao = st.selectbox("Via de recepção", VIAS_COMUNICACAO)
    via_resposta = st.selectbox("Via de resposta", VIAS_COMUNICACAO)

st.divider()

# --------------------------------------------------------------------------- #
# Temáticas
# --------------------------------------------------------------------------- #
st.subheader("Temáticas")
tematicas_selecionadas = st.multiselect("Temáticas envolvidas", TEMATICAS_OPCOES)
tematicas_outro = None
if "Outro" in tematicas_selecionadas:
    tematicas_outro = st.text_input("Especifique a(s) temática(s) 'Outro'")

st.divider()

# --------------------------------------------------------------------------- #
# Medicamentos e códigos ATC (lista dinâmica)
# --------------------------------------------------------------------------- #
st.subheader("Medicamentos envolvidos")
st.caption("Adicione um ou mais medicamentos e o grupo ATC correspondente (nível anatômico principal).")
medicamentos = gerenciar_lista_medicamentos("cad_med", ATC_CATEGORIAS)

st.divider()

# --------------------------------------------------------------------------- #
# Referências humanas
# --------------------------------------------------------------------------- #
st.subheader("Referências utilizadas na resposta padrão-ouro")

col_ref1, col_ref2 = st.columns(2)
with col_ref1:
    referencias_humanas_tipos = st.multiselect("Tipos de referência consultados", REFERENCIAS_HUMANAS_OPCOES)
    referencias_humanas_outra = None
    if "Outra" in referencias_humanas_tipos:
        referencias_humanas_outra = st.text_input("Especifique a referência 'Outra'")
with col_ref2:
    numero_referencias = st.number_input("Número total de referências", min_value=0, step=1, value=0)

st.markdown("**Referências enumeradas** — adicione uma por vez; a numeração é gerada automaticamente.")
referencias_enumeradas = gerenciar_lista_referencias("cad_ref", rotulo_campo="Referência")

if referencias_enumeradas:
    with st.expander("Pré-visualizar referências numeradas"):
        for i, ref in enumerate(referencias_enumeradas, start=1):
            st.markdown(f"{i}. {ref}")

st.divider()

# --------------------------------------------------------------------------- #
# Salvar
# --------------------------------------------------------------------------- #
salvar = st.button("💾 Salvar Consulta", type="primary", use_container_width=True)

if salvar:
    erros = []
    if not texto_pergunta.strip():
        erros.append("O campo **Pergunta clínica** é obrigatório.")
    if not resposta_padrao_ouro.strip():
        erros.append("O campo **Resposta padrão-ouro** é obrigatório.")
    if dt_conclusao < dt_recepcao:
        erros.append("A data/hora de **conclusão** não pode ser anterior à de **recepção**.")
    if categoria_profissional == "Outro" and not (categoria_profissional_outro or "").strip():
        erros.append("Especifique a categoria profissional em **'Outro'**.")
    if "Outro" in tematicas_selecionadas and not (tematicas_outro or "").strip():
        erros.append("Especifique a(s) temática(s) em **'Outro'**.")
    if "Outra" in referencias_humanas_tipos and not (referencias_humanas_outra or "").strip():
        erros.append("Especifique a referência em **'Outra'**.")
    if not medicamentos:
        erros.append("Adicione ao menos um **medicamento** com nome preenchido.")

    if erros:
        for e in erros:
            st.error(e)
    else:
        try:
            dados = {
                "num_original_sim": num_original_sim.strip() or None,
                "texto_pergunta": texto_pergunta.strip(),
                "resposta_padrao_ouro": resposta_padrao_ouro.strip(),
                "data_recepcao": data_recepcao.isoformat(),
                "possui_horario_recepcao": 1 if possui_horario_recepcao else 0,
                "hora_recepcao": hora_recepcao.strftime("%H:%M") if possui_horario_recepcao else None,
                "data_conclusao": data_conclusao.isoformat(),
                "hora_conclusao": hora_conclusao.strftime("%H:%M"),
                "tempo_espera_usuario": round(tempo_espera_usuario, 1),
                "tempo_efetivo_pesquisa": tempo_efetivo_pesquisa,
                "paciente": paciente,
                "faixa_etaria": faixa_etaria,
                "prioridade": prioridade,
                "tematicas": serializar_lista(tematicas_selecionadas),
                "tematicas_outro": (tematicas_outro or "").strip() or None,
                "medicamentos": serializar_lista(medicamentos),
                "via_recepcao": via_recepcao,
                "via_resposta": via_resposta,
                "categoria_profissional": categoria_profissional,
                "categoria_profissional_outro": (categoria_profissional_outro or "").strip() or None,
                "setor": setor.strip() or None,
                "numero_referencias": int(numero_referencias),
                "referencias_humanas": serializar_lista(referencias_humanas_tipos),
                "referencias_humanas_outra": (referencias_humanas_outra or "").strip() or None,
                "referencias_enumeradas": serializar_lista(referencias_enumeradas),
            }
            novo_id = inserir_consulta(dados)
            st.success(f"✅ Consulta cadastrada com sucesso! ID de pesquisa: **{novo_id}**")
            limpar_estado_dinamico("cad_med")
            limpar_estado_dinamico("cad_ref")
            st.balloons()
        except Exception as e:
            st.error(f"Erro ao salvar no banco de dados: {e}")
