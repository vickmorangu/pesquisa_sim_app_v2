"""
4_busca_edicao.py — v3.0
==========================
Visualizador e editor completo dos dados cadastrados.

NOVIDADES v3.0:
    - Edição TOTAL da consulta: todos os campos de consultas_sim ficam
      editáveis, incluindo listas dinâmicas (medicamentos/ATC, temáticas,
      referências).
    - Edição de respostas_ia (prompt, pergunta enviada, resposta gerada,
      referências auditadas).
    - REGRA CRUCIAL: se a resposta padrão-ouro (na edição da consulta) ou
      a resposta gerada (na edição da resposta de IA) for alterada, o
      score_sbert é recalculado automaticamente antes do UPDATE.
"""

import sys
from datetime import date, datetime, time
from pathlib import Path

import streamlit as st

from constantes import (
    ATC_CATEGORIAS, CATEGORIAS_PROFISSIONAL, FAIXAS_ETARIAS, MARCADOR_STATUS_REFERENCIA, PRIORIDADES,
    REFERENCIAS_HUMANAS_OPCOES, RISCO_DANO_CLINICO_OPCOES, ACURACIA_ALUCINACAO_OPCOES, UTILIDADE_CLINICA_OPCOES,
    STATUS_AUDITORIA_REFERENCIA_OPCOES, TEMATICAS_OPCOES, TEMPO_EFETIVO_OPCOES, TIPO_REFERENCIA_OPCOES,
    VIAS_COMUNICACAO,
)
from database import (
    atualizar_consulta, atualizar_resposta_ia, desserializar_lista, excluir_avaliacao,
    excluir_consulta, excluir_resposta_ia, listar_avaliacoes, listar_consultas, listar_respostas_ia,
    normalizar_referencias_ia, obter_avaliacao_por_resposta, obter_consulta, obter_resposta_ia,
    serializar_lista, upsert_avaliacao,
)
from rotulos import formatar_referencias_auditadas, formatar_rotulo_consulta, formatar_rotulo_resposta
from ui_dinamica import (
    carregar_lista_medicamentos, carregar_lista_referencias, carregar_lista_referencias_auditadas,
    gerenciar_lista_medicamentos, gerenciar_lista_referencias, gerenciar_lista_referencias_auditadas,
    limpar_estado_dinamico,
)

sys.path.insert(0, str(Path(__file__).parent.parent))
try:
    from avaliacao_similaridade import avaliar_similaridade
    MODULO_SIMILARIDADE_OK = True
except ImportError:
    MODULO_SIMILARIDADE_OK = False

st.title("🔍 Busca e Edição de Registros")
st.caption("Consulte, filtre e edite os dados cadastrados nas três tabelas da plataforma.")

if not MODULO_SIMILARIDADE_OK:
    st.warning(
        "⚠️ `avaliacao_similaridade.py` não encontrado — o recálculo automático do score SBERT "
        "após edições ficará desabilitado."
    )


# --------------------------------------------------------------------------- #
# Helpers de formatação e parsing
# --------------------------------------------------------------------------- #
def _formatar_medicamentos(valor_json: str) -> str:
    itens = desserializar_lista(valor_json)
    return "; ".join(f"{i.get('nome', '?')} ({i.get('atc', '?')})" for i in itens) if itens else "—"


def _formatar_lista_simples(valor_json: str) -> str:
    itens = desserializar_lista(valor_json)
    return ", ".join(itens) if itens else "—"


def _formatar_referencias_numeradas(valor_json: str) -> str:
    itens = desserializar_lista(valor_json)
    return " | ".join(f"{i+1}. {ref}" for i, ref in enumerate(itens)) if itens else "—"



def _parse_data(valor: str | None, padrao: date) -> date:
    if not valor:
        return padrao
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return padrao


def _parse_hora(valor: str | None, padrao: time) -> time:
    if not valor:
        return padrao
    try:
        return datetime.strptime(valor, "%H:%M").time()
    except (ValueError, TypeError):
        return padrao


def _indice_seguro(opcoes: list[str], valor: str | None) -> int:
    return opcoes.index(valor) if valor and valor in opcoes else 0


def _recalcular_scores_da_consulta(id_pesquisa: int, novo_padrao_ouro: str) -> int:
    """Recalcula e atualiza o score_sbert de todas as respostas de IA vinculadas a uma consulta."""
    respostas = listar_respostas_ia(id_pesquisa)
    for _, r in respostas.iterrows():
        try:
            relatorio = avaliar_similaridade(novo_padrao_ouro, r["resposta_gerada"])
            atualizar_resposta_ia(int(r["id_resposta"]), {"score_sbert": relatorio.score_final})
        except Exception as e:
            st.warning(f"Não foi possível recalcular o score da resposta #{r['id_resposta']}: {e}")
    return len(respostas)


aba_consultas, aba_respostas, aba_avaliacoes = st.tabs(
    ["📋 Consultas do SIM", "🤖 Respostas de IA", "🧑‍⚕️ Avaliações Qualitativas"]
)

# =========================================================================== #
# ABA 1 — Consultas (edição TOTAL)
# =========================================================================== #
with aba_consultas:
    df_consultas = listar_consultas()

    if df_consultas.empty:
        st.info("Nenhuma consulta cadastrada ainda.")
    else:
        col_f1, col_f2, col_f3 = st.columns(3)
        with col_f1:
            busca_texto = st.text_input("Buscar por texto (pergunta)", key="busca_consulta")
        with col_f2:
            prioridades_disp = ["Todas"] + sorted(df_consultas["prioridade"].dropna().unique().tolist())
            filtro_prioridade = st.selectbox("Prioridade", prioridades_disp)
        with col_f3:
            profissionais_disp = ["Todas"] + sorted(df_consultas["categoria_profissional"].dropna().unique().tolist())
            filtro_profissional = st.selectbox("Categoria profissional", profissionais_disp)

        df_filtrado = df_consultas.copy()
        if busca_texto:
            df_filtrado = df_filtrado[df_filtrado["texto_pergunta"].str.contains(busca_texto, case=False, na=False)]
        if filtro_prioridade != "Todas":
            df_filtrado = df_filtrado[df_filtrado["prioridade"] == filtro_prioridade]
        if filtro_profissional != "Todas":
            df_filtrado = df_filtrado[df_filtrado["categoria_profissional"] == filtro_profissional]

        df_exibicao = df_filtrado.copy()
        df_exibicao["medicamentos"] = df_exibicao["medicamentos"].apply(_formatar_medicamentos)
        df_exibicao["tematicas"] = df_exibicao["tematicas"].apply(_formatar_lista_simples)
        df_exibicao["referencias_humanas"] = df_exibicao["referencias_humanas"].apply(_formatar_lista_simples)
        df_exibicao["referencias_enumeradas"] = df_exibicao["referencias_enumeradas"].apply(_formatar_referencias_numeradas)

        colunas_exibicao = [
            "id_pesquisa", "num_original_sim", "texto_pergunta", "prioridade", "paciente",
            "faixa_etaria", "categoria_profissional", "setor", "data_recepcao", "hora_recepcao",
            "data_conclusao", "hora_conclusao", "tempo_espera_usuario", "tempo_efetivo_pesquisa",
            "via_recepcao", "via_resposta", "tematicas", "medicamentos", "numero_referencias",
            "referencias_humanas", "referencias_enumeradas",
        ]
        st.dataframe(df_exibicao[colunas_exibicao], use_container_width=True, hide_index=True, height=350)
        st.caption(f"{len(df_filtrado)} de {len(df_consultas)} consultas exibidas.")

        st.divider()
        st.subheader("✏️ Edição completa da consulta")
        if df_filtrado.empty:
            id_editar = None
        else:
            df_filtrado_rotulado = df_filtrado.copy()
            df_filtrado_rotulado["rotulo_edicao"] = df_filtrado_rotulado.apply(formatar_rotulo_consulta, axis=1)
            rotulo_edicao_sel = st.selectbox(
                "Selecione a consulta", df_filtrado_rotulado["rotulo_edicao"], key="select_id_editar_consulta",
            )
            id_editar = int(df_filtrado_rotulado.loc[df_filtrado_rotulado["rotulo_edicao"] == rotulo_edicao_sel, "id_pesquisa"].iloc[0])

        if id_editar:
            consulta = obter_consulta(int(id_editar))

            medicamentos_atuais = desserializar_lista(consulta["medicamentos"])
            referencias_enum_atuais = desserializar_lista(consulta["referencias_enumeradas"])
            carregar_lista_medicamentos("edit_med", medicamentos_atuais, id_editar)
            carregar_lista_referencias("edit_ref", referencias_enum_atuais, id_editar)

            st.markdown("##### Identificação e conteúdo clínico")
            col_e1, col_e2 = st.columns(2)
            with col_e1:
                num_original_edit = st.text_input("Número original no SIM", value=consulta["num_original_sim"] or "",
                                                    key=f"edit_num_original_{id_editar}")
            with col_e2:
                setor_edit = st.text_input("Setor / Unidade solicitante", value=consulta["setor"] or "",
                                            key=f"edit_setor_{id_editar}")

            texto_pergunta_edit = st.text_area("Pergunta clínica *", value=consulta["texto_pergunta"], height=120,
                                                key=f"edit_texto_pergunta_{id_editar}")
            resposta_padrao_edit = st.text_area("Resposta padrão-ouro *", value=consulta["resposta_padrao_ouro"], height=200,
                                                 key=f"edit_resposta_padrao_{id_editar}")

            st.markdown("##### Datas e tempos de resposta")
            col_e3, col_e4, col_e5 = st.columns(3)
            with col_e3:
                data_recepcao_edit = st.date_input("Data de recepção", value=_parse_data(consulta["data_recepcao"], date.today()),
                                                     key=f"edit_data_recepcao_{id_editar}")
                possui_horario_edit = st.checkbox("Possui horário exato de recepção?", value=bool(consulta["possui_horario_recepcao"]),
                                                    key=f"edit_possui_horario_{id_editar}")
                hora_recepcao_edit = st.time_input("Hora de recepção", value=_parse_hora(consulta["hora_recepcao"], time(8, 0)),
                                                    disabled=not possui_horario_edit, key=f"edit_hora_recepcao_{id_editar}")
            with col_e4:
                data_conclusao_edit = st.date_input("Data de conclusão", value=_parse_data(consulta["data_conclusao"], date.today()),
                                                      key=f"edit_data_conclusao_{id_editar}")
                hora_conclusao_edit = st.time_input("Hora de conclusão", value=_parse_hora(consulta["hora_conclusao"], time(8, 30)),
                                                     key=f"edit_hora_conclusao_{id_editar}")
            with col_e5:
                tempo_efetivo_edit = st.selectbox("Tempo efetivo de pesquisa", TEMPO_EFETIVO_OPCOES,
                                                   index=_indice_seguro(TEMPO_EFETIVO_OPCOES, consulta["tempo_efetivo_pesquisa"]),
                                                   key=f"edit_tempo_efetivo_{id_editar}")
                prioridade_edit = st.selectbox("Prioridade", PRIORIDADES, index=_indice_seguro(PRIORIDADES, consulta["prioridade"]),
                                                key=f"edit_prioridade_{id_editar}")

            dt_conclusao_edit = datetime.combine(data_conclusao_edit, hora_conclusao_edit)
            dt_recepcao_edit = datetime.combine(data_recepcao_edit, hora_recepcao_edit if possui_horario_edit else time(0, 0))
            tempo_espera_edit = max((dt_conclusao_edit - dt_recepcao_edit).total_seconds() / 60, 0)
            st.metric("⏱️ Tempo de espera recalculado", f"{tempo_espera_edit:.0f} min")

            st.markdown("##### Paciente e solicitante")
            col_e6, col_e7, col_e8 = st.columns(3)
            with col_e6:
                paciente_edit = st.radio("Paciente identificado?", ["Sim", "Não"],
                                          index=_indice_seguro(["Sim", "Não"], consulta["paciente"]), horizontal=True,
                                          key=f"edit_paciente_{id_editar}")
                faixa_etaria_edit = None
                if paciente_edit == "Sim":
                    faixa_etaria_edit = st.selectbox("Faixa etária", FAIXAS_ETARIAS,
                                                      index=_indice_seguro(FAIXAS_ETARIAS, consulta["faixa_etaria"]),
                                                      key=f"edit_faixa_etaria_{id_editar}")
            with col_e7:
                categoria_profissional_edit = st.selectbox(
                    "Categoria profissional", CATEGORIAS_PROFISSIONAL,
                    index=_indice_seguro(CATEGORIAS_PROFISSIONAL, consulta["categoria_profissional"]),
                    key=f"edit_categoria_profissional_{id_editar}",
                )
                categoria_profissional_outro_edit = None
                if categoria_profissional_edit == "Outro":
                    categoria_profissional_outro_edit = st.text_input(
                        "Especifique", value=consulta["categoria_profissional_outro"] or "",
                        key=f"edit_prof_outro_{id_editar}")
            with col_e8:
                via_recepcao_edit = st.selectbox("Via de recepção", VIAS_COMUNICACAO,
                                                  index=_indice_seguro(VIAS_COMUNICACAO, consulta["via_recepcao"]),
                                                  key=f"edit_via_recepcao_{id_editar}")
                via_resposta_edit = st.selectbox("Via de resposta", VIAS_COMUNICACAO,
                                                  index=_indice_seguro(VIAS_COMUNICACAO, consulta["via_resposta"]),
                                                  key=f"edit_via_resposta_{id_editar}")

            st.markdown("##### Temáticas")
            tematicas_atuais = desserializar_lista(consulta["tematicas"])
            tematicas_edit = st.multiselect("Temáticas envolvidas", TEMATICAS_OPCOES,
                                             default=[t for t in tematicas_atuais if t in TEMATICAS_OPCOES],
                                             key=f"edit_tematicas_{id_editar}")
            tematicas_outro_edit = None
            if "Outro" in tematicas_edit:
                tematicas_outro_edit = st.text_input("Especifique a(s) temática(s) 'Outro'", value=consulta["tematicas_outro"] or "",
                                                       key=f"edit_tematicas_outro_{id_editar}")

            st.markdown("##### Medicamentos envolvidos")
            medicamentos_edit = gerenciar_lista_medicamentos("edit_med", ATC_CATEGORIAS)

            st.markdown("##### Referências")
            referencias_humanas_atuais = desserializar_lista(consulta["referencias_humanas"])
            col_e9, col_e10 = st.columns(2)
            with col_e9:
                referencias_humanas_edit = st.multiselect(
                    "Tipos de referência consultados", REFERENCIAS_HUMANAS_OPCOES,
                    default=[r for r in referencias_humanas_atuais if r in REFERENCIAS_HUMANAS_OPCOES],
                    key=f"edit_referencias_humanas_{id_editar}",
                )
                referencias_humanas_outra_edit = None
                if "Outra" in referencias_humanas_edit:
                    referencias_humanas_outra_edit = st.text_input(
                        "Especifique a referência 'Outra'", value=consulta["referencias_humanas_outra"] or "",
                        key=f"edit_referencias_humanas_outra_{id_editar}")
            with col_e10:
                numero_referencias_edit = st.number_input(
                    "Número total de referências", min_value=0, step=1,
                    value=int(consulta["numero_referencias"] or 0),
                    key=f"edit_numero_referencias_{id_editar}",
                )

            st.markdown("**Referências enumeradas**")
            referencias_enumeradas_edit = gerenciar_lista_referencias("edit_ref", rotulo_campo="Referência")

            st.divider()
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                salvar_consulta = st.button("💾 Salvar todas as alterações", type="primary",
                                             use_container_width=True, key="btn_salvar_consulta")
            with col_btn2:
                excluir_consulta_btn = st.button("🗑️ Excluir consulta", use_container_width=True, key="btn_excluir_consulta")

            if salvar_consulta:
                if not texto_pergunta_edit.strip() or not resposta_padrao_edit.strip():
                    st.error("Pergunta clínica e resposta padrão-ouro são obrigatórias.")
                elif not medicamentos_edit:
                    st.error("Adicione ao menos um medicamento com nome preenchido.")
                else:
                    padrao_ouro_mudou = resposta_padrao_edit.strip() != (consulta["resposta_padrao_ouro"] or "")
                    try:
                        atualizar_consulta(int(id_editar), {
                            "num_original_sim": num_original_edit.strip() or None,
                            "texto_pergunta": texto_pergunta_edit.strip(),
                            "resposta_padrao_ouro": resposta_padrao_edit.strip(),
                            "data_recepcao": data_recepcao_edit.isoformat(),
                            "possui_horario_recepcao": 1 if possui_horario_edit else 0,
                            "hora_recepcao": hora_recepcao_edit.strftime("%H:%M") if possui_horario_edit else None,
                            "data_conclusao": data_conclusao_edit.isoformat(),
                            "hora_conclusao": hora_conclusao_edit.strftime("%H:%M"),
                            "tempo_espera_usuario": round(tempo_espera_edit, 1),
                            "tempo_efetivo_pesquisa": tempo_efetivo_edit,
                            "paciente": paciente_edit,
                            "faixa_etaria": faixa_etaria_edit,
                            "prioridade": prioridade_edit,
                            "tematicas": serializar_lista(tematicas_edit),
                            "tematicas_outro": (tematicas_outro_edit or "").strip() or None,
                            "medicamentos": serializar_lista(medicamentos_edit),
                            "via_recepcao": via_recepcao_edit,
                            "via_resposta": via_resposta_edit,
                            "categoria_profissional": categoria_profissional_edit,
                            "categoria_profissional_outro": (categoria_profissional_outro_edit or "").strip() or None,
                            "setor": setor_edit.strip() or None,
                            "numero_referencias": int(numero_referencias_edit),
                            "referencias_humanas": serializar_lista(referencias_humanas_edit),
                            "referencias_humanas_outra": (referencias_humanas_outra_edit or "").strip() or None,
                            "referencias_enumeradas": serializar_lista(referencias_enumeradas_edit),
                        })

                        if padrao_ouro_mudou and MODULO_SIMILARIDADE_OK:
                            with st.spinner("Resposta padrão-ouro alterada — recalculando score SBERT das respostas de IA vinculadas..."):
                                total = _recalcular_scores_da_consulta(int(id_editar), resposta_padrao_edit.strip())
                            if total:
                                st.info(f"🔄 Score SBERT recalculado para {total} resposta(s) de IA vinculada(s).")

                        st.success("✅ Consulta atualizada com sucesso!")
                        limpar_estado_dinamico("edit_med")
                        limpar_estado_dinamico("edit_ref")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro ao salvar no banco de dados: {e}")

            if excluir_consulta_btn:
                excluir_consulta(int(id_editar))
                limpar_estado_dinamico("edit_med")
                limpar_estado_dinamico("edit_ref")
                st.warning("Consulta excluída (junto com respostas de IA e avaliações vinculadas).")
                st.rerun()

# =========================================================================== #
# ABA 2 — Respostas de IA (edição com recálculo de SBERT)
# =========================================================================== #
with aba_respostas:
    df_respostas = listar_respostas_ia()

    if df_respostas.empty:
        st.info("Nenhuma resposta de IA cadastrada ainda.")
    else:
        col_f4, col_f5 = st.columns(2)
        with col_f4:
            filtro_modelo = st.multiselect("Modelo", ["ChatGPT", "Gemini"], default=["ChatGPT", "Gemini"], key="fm_resp")
        with col_f5:
            filtro_cenario = st.multiselect("Cenário", ["Com Prompt", "Sem Prompt"], default=["Com Prompt", "Sem Prompt"], key="fc_resp")

        df_resp_filtrado = df_respostas[
            df_respostas["modelo"].isin(filtro_modelo) & df_respostas["cenario"].isin(filtro_cenario)
        ].copy()

        # JOIN com consultas_sim para trazer num_original_sim — rastreabilidade
        # com o chamado original do SIM diretamente na tabela.
        df_consultas_num = listar_consultas()[["id_pesquisa", "num_original_sim"]]
        df_resp_exibicao = df_resp_filtrado.merge(df_consultas_num, on="id_pesquisa", how="left")
        df_resp_exibicao["referencias_ia"] = df_resp_exibicao["referencias_ia"].apply(formatar_referencias_auditadas)

        colunas_resp = [
            "id_resposta", "id_pesquisa", "num_original_sim", "modelo", "cenario", "score_sbert",
            "numero_referencias_ia", "referencias_ia", "criado_em",
        ]
        st.dataframe(df_resp_exibicao[colunas_resp], use_container_width=True, hide_index=True, height=300)
        st.caption(f"{len(df_resp_filtrado)} de {len(df_respostas)} respostas exibidas.")

        st.divider()
        st.subheader("✏️ Edição de resposta de IA")
        if df_resp_filtrado.empty:
            id_editar_resp = None
        else:
            df_resp_rotulado = df_resp_filtrado.copy()
            df_resp_rotulado["num_original_sim"] = df_resp_rotulado["id_pesquisa"].apply(
                lambda idp: (obter_consulta(int(idp))["num_original_sim"])
            )
            df_resp_rotulado["rotulo_edicao"] = df_resp_rotulado.apply(
                lambda r: formatar_rotulo_resposta(r, num_original_sim=r["num_original_sim"]), axis=1
            )
            rotulo_resp_sel = st.selectbox(
                "Selecione a resposta", df_resp_rotulado["rotulo_edicao"], key="select_id_editar_resp",
            )
            id_editar_resp = int(df_resp_rotulado.loc[df_resp_rotulado["rotulo_edicao"] == rotulo_resp_sel, "id_resposta"].iloc[0])

        if id_editar_resp:
            resposta_edit_row = obter_resposta_ia(int(id_editar_resp))
            consulta_pai = obter_consulta(int(resposta_edit_row["id_pesquisa"]))

            st.caption(f"Modelo: **{resposta_edit_row['modelo']}** · Cenário: **{resposta_edit_row['cenario']}** "
                       "(não editáveis — trocar exigiria excluir e recriar, para preservar a trava de cardinalidade)")

            with st.expander("Ver resposta padrão-ouro desta consulta"):
                st.success(consulta_pai["resposta_padrao_ouro"])

            if resposta_edit_row["cenario"] == "Com Prompt":
                prompt_edit = st.text_area("Prompt utilizado", value=resposta_edit_row["prompt_utilizado"] or "",
                                            height=100, key=f"edit_resp_prompt_{id_editar_resp}")
            else:
                prompt_edit = None

            pergunta_enviada_edit = st.text_area("Pergunta enviada à IA", value=resposta_edit_row["pergunta_enviada"],
                                                  height=80, key=f"edit_resp_pergunta_{id_editar_resp}")
            resposta_gerada_edit = st.text_area("Resposta gerada pela IA", value=resposta_edit_row["resposta_gerada"],
                                                 height=220, key=f"edit_resp_texto_{id_editar_resp}")

            numero_referencias_ia_edit = st.number_input(
                "Número de referências da IA", min_value=0, step=1,
                value=int(resposta_edit_row["numero_referencias_ia"] or 0), key=f"edit_resp_num_ref_{id_editar_resp}",
            )

            referencias_ia_atuais = normalizar_referencias_ia(resposta_edit_row["referencias_ia"])
            carregar_lista_referencias_auditadas("edit_ia_ref", referencias_ia_atuais, id_editar_resp)
            st.markdown("**Referências da IA (com auditoria)**")
            referencias_ia_edit = gerenciar_lista_referencias_auditadas("edit_ia_ref", STATUS_AUDITORIA_REFERENCIA_OPCOES, TIPO_REFERENCIA_OPCOES)

            col_br1, col_br2 = st.columns(2)
            with col_br1:
                salvar_resposta = st.button("💾 Salvar alterações da resposta", type="primary",
                                             use_container_width=True, key="btn_salvar_resposta")
            with col_br2:
                excluir_resposta_btn = st.button("🗑️ Excluir resposta de IA", use_container_width=True, key="btn_excluir_resposta")

            if salvar_resposta:
                if not pergunta_enviada_edit.strip() or not resposta_gerada_edit.strip():
                    st.error("Pergunta enviada e resposta gerada são obrigatórias.")
                else:
                    resposta_mudou = resposta_gerada_edit.strip() != (resposta_edit_row["resposta_gerada"] or "")
                    dados_update = {
                        "prompt_utilizado": (prompt_edit or "").strip() or None,
                        "pergunta_enviada": pergunta_enviada_edit.strip(),
                        "resposta_gerada": resposta_gerada_edit.strip(),
                        "numero_referencias_ia": int(numero_referencias_ia_edit),
                        "referencias_ia": serializar_lista(referencias_ia_edit),
                    }
                    try:
                        if resposta_mudou and MODULO_SIMILARIDADE_OK:
                            with st.spinner("Resposta da IA alterada — recalculando score SBERT..."):
                                relatorio = avaliar_similaridade(consulta_pai["resposta_padrao_ouro"], resposta_gerada_edit.strip())
                            dados_update["score_sbert"] = relatorio.score_final
                            st.info(f"🔄 Score SBERT recalculado: **{relatorio.score_final:.1%}**")

                        atualizar_resposta_ia(int(id_editar_resp), dados_update)
                        st.success("✅ Resposta de IA atualizada com sucesso!")
                        limpar_estado_dinamico("edit_ia_ref")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro ao salvar no banco de dados: {e}")

            if excluir_resposta_btn:
                excluir_resposta_ia(int(id_editar_resp))
                limpar_estado_dinamico("edit_ia_ref")
                st.warning("Resposta de IA excluída (junto com avaliações vinculadas).")
                st.rerun()

# =========================================================================== #
# ABA 3 — Avaliações Qualitativas (visualização, exclusão e EDIÇÃO)
# =========================================================================== #
with aba_avaliacoes:
    df_avaliacoes = listar_avaliacoes()

    if df_avaliacoes.empty:
        st.info("Nenhuma avaliação qualitativa registrada ainda.")
    else:
        avaliadores = ["Todos"] + sorted(df_avaliacoes["avaliador"].dropna().unique().tolist())
        filtro_avaliador = st.selectbox("Avaliador", avaliadores)

        df_aval_filtrado = df_avaliacoes.copy()
        if filtro_avaliador != "Todos":
            df_aval_filtrado = df_aval_filtrado[df_aval_filtrado["avaliador"] == filtro_avaliador]

        # JOIN duplo: avaliacoes_humanas -> respostas_ia (id_pesquisa) -> consultas_sim (num_original_sim),
        # para que a rastreabilidade com o chamado original do SIM fique evidente na tabela.
        df_resp_ids = listar_respostas_ia()[["id_resposta", "id_pesquisa"]]
        df_consultas_num = listar_consultas()[["id_pesquisa", "num_original_sim"]]
        df_aval_exibicao = (
            df_aval_filtrado
            .merge(df_resp_ids, on="id_resposta", how="left")
            .merge(df_consultas_num, on="id_pesquisa", how="left")
        )

        colunas_aval = [
            "id_avaliacao", "id_resposta", "id_pesquisa", "num_original_sim", "avaliador",
            "risco_dano_clinico", "acuracia_alucinacao", "utilidade_clinica", "comentarios", "criado_em",
        ]
        st.dataframe(df_aval_exibicao[colunas_aval], use_container_width=True, hide_index=True, height=380)
        st.caption(f"{len(df_aval_filtrado)} de {len(df_avaliacoes)} avaliações exibidas.")

        st.divider()

        # --- v3.3: Edição de Avaliação Qualitativa (item 5) --- #
        with st.expander("✏️ Edição de Avaliação Qualitativa", expanded=False):
            if df_aval_filtrado.empty:
                st.info("Nenhuma avaliação disponível para edição com o filtro atual.")
            else:
                df_aval_rotulado = df_aval_filtrado.copy()
                df_aval_rotulado["num_original_sim"] = df_aval_rotulado["id_resposta"].apply(
                    lambda idr: (lambda r: obter_consulta(int(r["id_pesquisa"]))["num_original_sim"])(obter_resposta_ia(int(idr)))
                )
                df_aval_rotulado["rotulo_edicao"] = df_aval_rotulado.apply(
                    lambda r: f"ID BD: {r['id_avaliacao']} | SIM Original: {r['num_original_sim'] or 's/ nº'} | "
                              f"Avaliador: {r['avaliador']} | Resposta #{r['id_resposta']}",
                    axis=1,
                )
                rotulo_aval_sel = st.selectbox("Selecione a avaliação para editar", df_aval_rotulado["rotulo_edicao"], key="select_id_editar_avaliacao")
                id_editar_aval = int(df_aval_rotulado.loc[df_aval_rotulado["rotulo_edicao"] == rotulo_aval_sel, "id_avaliacao"].iloc[0])
                avaliacao_edit = df_aval_rotulado.loc[df_aval_rotulado["id_avaliacao"] == id_editar_aval].iloc[0]
                id_resposta_da_avaliacao = int(avaliacao_edit["id_resposta"])

                st.caption(f"Editando avaliação de **{avaliacao_edit['avaliador']}** para a resposta #{id_resposta_da_avaliacao}.")

                # Todas as keys incluem id_editar_aval, para evitar o bug de "congelamento"
                # de tela ao trocar de avaliação selecionada (mesmo padrão do v3.2).
                risco_edit = st.radio(
                    "Risco de Dano Clínico", RISCO_DANO_CLINICO_OPCOES,
                    index=_indice_seguro(RISCO_DANO_CLINICO_OPCOES, avaliacao_edit["risco_dano_clinico"]),
                    key=f"edit_aval_risco_{id_editar_aval}",
                )
                acuracia_edit = st.radio(
                    "Acurácia Factual e Alucinação", ACURACIA_ALUCINACAO_OPCOES,
                    index=_indice_seguro(ACURACIA_ALUCINACAO_OPCOES, avaliacao_edit["acuracia_alucinacao"]),
                    key=f"edit_aval_acuracia_{id_editar_aval}",
                )
                utilidade_edit = st.radio(
                    "Utilidade Clínica", UTILIDADE_CLINICA_OPCOES,
                    index=_indice_seguro(UTILIDADE_CLINICA_OPCOES, avaliacao_edit["utilidade_clinica"]),
                    key=f"edit_aval_utilidade_{id_editar_aval}",
                )
                comentarios_edit = st.text_area(
                    "Comentários", value=avaliacao_edit["comentarios"] or "", height=100,
                    key=f"edit_aval_comentarios_{id_editar_aval}",
                )

                if st.button("💾 Salvar alterações da avaliação", type="primary", key=f"btn_salvar_aval_{id_editar_aval}"):
                    try:
                        # upsert_avaliacao já faz UPDATE quando id_resposta já possui avaliação
                        # (é exatamente o caso aqui — estamos editando uma avaliação existente).
                        _id, _foi_atualizacao = upsert_avaliacao({
                            "id_resposta": id_resposta_da_avaliacao,
                            "avaliador": avaliacao_edit["avaliador"],
                            "risco_dano_clinico": risco_edit,
                            "acuracia_alucinacao": acuracia_edit,
                            "utilidade_clinica": utilidade_edit,
                            "comentarios": comentarios_edit.strip() or None,
                        })
                        st.success("✅ Avaliação qualitativa atualizada com sucesso!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro ao salvar no banco de dados: {e}")

        st.divider()
        id_excluir_aval = st.selectbox(
            "Selecione o ID para excluir", df_aval_filtrado["id_avaliacao"] if not df_aval_filtrado.empty else [],
            key="excluir_aval",
        )
        if id_excluir_aval and st.button("🗑️ Excluir avaliação selecionada"):
            excluir_avaliacao(int(id_excluir_aval))
            st.warning("Avaliação excluída.")
            st.rerun()
