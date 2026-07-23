"""
ui_dinamica.py — v2.0
=======================
Helpers para campos dinâmicos "+ Adicionar" (medicamentos e referências
enumeradas), implementados com st.session_state.

IMPORTANTE: estes componentes usam st.button internamente, portanto NÃO
podem ser chamados dentro de um st.form (Streamlit só permite
form_submit_button dentro de formulários). As páginas que os utilizam
renderizam os campos fora de um st.form e fazem a gravação final através
de um botão comum.
"""

from __future__ import annotations

import streamlit as st


def _garantir_estado(chave_ids: str, chave_proximo_id: str) -> None:
    if chave_ids not in st.session_state:
        st.session_state[chave_ids] = [0]
    if chave_proximo_id not in st.session_state:
        st.session_state[chave_proximo_id] = 1


def gerenciar_lista_medicamentos(prefixo: str, opcoes_atc: list[str]) -> list[dict]:
    """
    Renderiza uma lista dinâmica de pares (Nome do medicamento, Código ATC)
    com botões para adicionar/remover linhas. Retorna a lista de
    medicamentos preenchidos (ignora linhas com nome vazio).
    """
    chave_ids = f"{prefixo}_ids"
    chave_proximo_id = f"{prefixo}_proximo_id"
    _garantir_estado(chave_ids, chave_proximo_id)

    for item_id in list(st.session_state[chave_ids]):
        col_nome, col_atc, col_remover = st.columns([3, 3, 1])
        with col_nome:
            st.text_input(
                "Nome do medicamento", key=f"{prefixo}_nome_{item_id}",
                placeholder="Ex.: Vancomicina",
            )
        with col_atc:
            st.selectbox("Código ATC (grupo anatômico)", opcoes_atc, key=f"{prefixo}_atc_{item_id}")
        with col_remover:
            st.write("")  # alinhamento vertical do botão com os campos
            pode_remover = len(st.session_state[chave_ids]) > 1
            if st.button("🗑️", key=f"{prefixo}_del_{item_id}", disabled=not pode_remover,
                         help="Remover este medicamento"):
                st.session_state[chave_ids].remove(item_id)
                st.session_state.pop(f"{prefixo}_nome_{item_id}", None)
                st.session_state.pop(f"{prefixo}_atc_{item_id}", None)
                st.rerun()

    if st.button("➕ Adicionar outro medicamento", key=f"{prefixo}_add"):
        novo_id = st.session_state[chave_proximo_id]
        st.session_state[chave_ids].append(novo_id)
        st.session_state[chave_proximo_id] += 1
        st.rerun()

    medicamentos = []
    for item_id in st.session_state[chave_ids]:
        nome = st.session_state.get(f"{prefixo}_nome_{item_id}", "").strip()
        atc = st.session_state.get(f"{prefixo}_atc_{item_id}", "")
        if nome:
            medicamentos.append({"nome": nome, "atc": atc})
    return medicamentos


def gerenciar_lista_referencias(prefixo: str, rotulo_campo: str = "Referência") -> list[str]:
    """
    Renderiza uma lista dinâmica de referências bibliográficas, numeradas
    automaticamente na tela (1., 2., 3...), com botão para adicionar e
    remover itens. Retorna a lista de referências preenchidas (ignora
    linhas vazias), na ordem exibida.
    """
    chave_ids = f"{prefixo}_ids"
    chave_proximo_id = f"{prefixo}_proximo_id"
    _garantir_estado(chave_ids, chave_proximo_id)

    for posicao, item_id in enumerate(list(st.session_state[chave_ids]), start=1):
        col_texto, col_remover = st.columns([6, 1])
        with col_texto:
            st.text_input(
                f"{posicao}. {rotulo_campo}", key=f"{prefixo}_texto_{item_id}",
                placeholder="Ex.: Sobrenome AB, et al. Título do artigo. Revista. Ano;Vol(N):páginas.",
            )
        with col_remover:
            st.write("")
            pode_remover = len(st.session_state[chave_ids]) > 1
            if st.button("🗑️", key=f"{prefixo}_del_{item_id}", disabled=not pode_remover,
                         help="Remover esta referência"):
                st.session_state[chave_ids].remove(item_id)
                st.session_state.pop(f"{prefixo}_texto_{item_id}", None)
                st.rerun()

    if st.button(f"➕ Adicionar {rotulo_campo.lower()}", key=f"{prefixo}_add"):
        novo_id = st.session_state[chave_proximo_id]
        st.session_state[chave_ids].append(novo_id)
        st.session_state[chave_proximo_id] += 1
        st.rerun()

    referencias = []
    for item_id in st.session_state[chave_ids]:
        texto = st.session_state.get(f"{prefixo}_texto_{item_id}", "").strip()
        if texto:
            referencias.append(texto)
    return referencias


def gerenciar_lista_referencias_auditadas(prefixo: str, opcoes_status: list[str], opcoes_tipo: list[str]) -> list[dict]:
    """
    Igual a gerenciar_lista_referencias, mas cada referência da IA recebe
    também um "Tipo" (mesma taxonomia das referências humanas) e um
    "Status de auditoria" (Real/Acesso Livre, Real/Paywall, Inventada,
    Não avaliada). Retorna lista de dicts {"texto", "tipo", "status"}.
    """
    chave_ids = f"{prefixo}_ids"
    chave_proximo_id = f"{prefixo}_proximo_id"
    _garantir_estado(chave_ids, chave_proximo_id)

    for posicao, item_id in enumerate(list(st.session_state[chave_ids]), start=1):
        col_texto, col_tipo, col_status, col_remover = st.columns([4, 2, 3, 1])
        with col_texto:
            st.text_input(
                f"{posicao}. Texto da referência", key=f"{prefixo}_texto_{item_id}",
                placeholder="Ex.: Smith AB, et al. Título. Revista. Ano;Vol(N):páginas.",
            )
        with col_tipo:
            st.selectbox("Tipo", opcoes_tipo, key=f"{prefixo}_tipo_{item_id}")
        with col_status:
            st.selectbox("Status de auditoria", opcoes_status, key=f"{prefixo}_status_{item_id}")
        with col_remover:
            st.write("")
            pode_remover = len(st.session_state[chave_ids]) > 1
            if st.button("🗑️", key=f"{prefixo}_del_{item_id}", disabled=not pode_remover,
                         help="Remover esta referência"):
                st.session_state[chave_ids].remove(item_id)
                st.session_state.pop(f"{prefixo}_texto_{item_id}", None)
                st.session_state.pop(f"{prefixo}_tipo_{item_id}", None)
                st.session_state.pop(f"{prefixo}_status_{item_id}", None)
                st.rerun()

    if st.button("➕ Adicionar referência da IA", key=f"{prefixo}_add"):
        novo_id = st.session_state[chave_proximo_id]
        st.session_state[chave_ids].append(novo_id)
        st.session_state[chave_proximo_id] += 1
        st.rerun()

    referencias = []
    for item_id in st.session_state[chave_ids]:
        texto = st.session_state.get(f"{prefixo}_texto_{item_id}", "").strip()
        tipo = st.session_state.get(f"{prefixo}_tipo_{item_id}", opcoes_tipo[0] if opcoes_tipo else "")
        status = st.session_state.get(f"{prefixo}_status_{item_id}", opcoes_status[0] if opcoes_status else "")
        if texto:
            referencias.append({"texto": texto, "tipo": tipo, "status": status})
    return referencias


def limpar_estado_dinamico(prefixo: str) -> None:
    """
    Remove do session_state todas as chaves associadas a uma lista dinâmica
    (ids, próximo id e os widgets de cada item), reiniciando o componente
    com uma única linha vazia. Chamar após salvar com sucesso, para não
    deixar dados da consulta anterior no formulário.
    """
    chave_ids = f"{prefixo}_ids"
    for item_id in st.session_state.get(chave_ids, []):
        for sufixo in ("nome", "atc", "texto", "status", "tipo"):
            st.session_state.pop(f"{prefixo}_{sufixo}_{item_id}", None)
    st.session_state[chave_ids] = [0]
    st.session_state[f"{prefixo}_proximo_id"] = 1
    st.session_state.pop(f"{prefixo}_carregado_para", None)


# --------------------------------------------------------------------------- #
# v3.0 — Pré-carregamento de listas dinâmicas em modo de EDIÇÃO
# --------------------------------------------------------------------------- #
# Estes helpers preenchem o session_state com dados já existentes no banco,
# mas SOMENTE na primeira vez que um determinado registro é aberto para
# edição (controlado por um marcador `{prefixo}_carregado_para`). Isso evita
# que o formulário sobrescreva, a cada rerun do Streamlit, as edições que o
# pesquisador já está fazendo na tela.

def carregar_lista_medicamentos(prefixo: str, medicamentos: list[dict], id_registro) -> None:
    """Preenche a lista dinâmica de medicamentos com dados existentes de um registro."""
    marcador = f"{prefixo}_carregado_para"
    if st.session_state.get(marcador) == id_registro:
        return
    limpar_estado_dinamico(prefixo)
    if medicamentos:
        for i, item in enumerate(medicamentos):
            st.session_state[f"{prefixo}_nome_{i}"] = item.get("nome", "")
            st.session_state[f"{prefixo}_atc_{i}"] = item.get("atc", "")
        st.session_state[f"{prefixo}_ids"] = list(range(len(medicamentos)))
        st.session_state[f"{prefixo}_proximo_id"] = len(medicamentos)
    st.session_state[marcador] = id_registro


def carregar_lista_referencias(prefixo: str, referencias: list[str], id_registro) -> None:
    """Preenche a lista dinâmica de referências simples (texto) com dados existentes."""
    marcador = f"{prefixo}_carregado_para"
    if st.session_state.get(marcador) == id_registro:
        return
    limpar_estado_dinamico(prefixo)
    if referencias:
        for i, texto in enumerate(referencias):
            st.session_state[f"{prefixo}_texto_{i}"] = texto
        st.session_state[f"{prefixo}_ids"] = list(range(len(referencias)))
        st.session_state[f"{prefixo}_proximo_id"] = len(referencias)
    st.session_state[marcador] = id_registro


def carregar_lista_referencias_auditadas(prefixo: str, referencias: list, id_registro) -> None:
    """
    Preenche a lista dinâmica de referências da IA (texto + tipo + status)
    com dados existentes. Tolerante a formatos legados: aceita tanto
    {"texto","status","tipo"} (v3.3), {"texto","status"} (v3.0-v3.2)
    quanto strings simples (v2.0 ou anterior) — nesses casos, os campos
    ausentes recebem os padrões "Não avaliada" / "Não classificada (dado legado)".
    """
    marcador = f"{prefixo}_carregado_para"
    if st.session_state.get(marcador) == id_registro:
        return
    limpar_estado_dinamico(prefixo)
    if referencias:
        for i, item in enumerate(referencias):
            if isinstance(item, dict):
                st.session_state[f"{prefixo}_texto_{i}"] = item.get("texto", "") or ""
                st.session_state[f"{prefixo}_status_{i}"] = item.get("status", "") or "Não avaliada"
                st.session_state[f"{prefixo}_tipo_{i}"] = item.get("tipo", "") or "Não classificada (dado legado)"
            else:
                # Dado legado: item era uma string simples (formato pré-auditoria).
                st.session_state[f"{prefixo}_texto_{i}"] = str(item)
                st.session_state[f"{prefixo}_status_{i}"] = "Não avaliada"
                st.session_state[f"{prefixo}_tipo_{i}"] = "Não classificada (dado legado)"
        st.session_state[f"{prefixo}_ids"] = list(range(len(referencias)))
        st.session_state[f"{prefixo}_proximo_id"] = len(referencias)
    st.session_state[marcador] = id_registro
