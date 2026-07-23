"""
rotulos.py — v3.3 (novo)
==========================
Formatação centralizada dos rótulos exibidos em selectboxes e cabeçalhos
de expansores em todo o sistema. Centralizar aqui evita que cada página
implemente o formato de forma ligeiramente diferente.

Padrão adotado (pedido explícito da pesquisadora, para identificar de
imediato a qual pergunta cada item se refere):

    "ID BD: {id} | SIM Original: {num_original_sim} | {contexto}"
"""

from __future__ import annotations

from database import desserializar_lista, normalizar_referencias_ia
from constantes import MARCADOR_STATUS_REFERENCIA


def _tematica_principal(tematicas_json: str | None) -> str:
    lista = desserializar_lista(tematicas_json) if tematicas_json else []
    return lista[0] if lista else "Sem temática"


def formatar_rotulo_consulta(consulta, incluir_pergunta: bool = True, tamanho_pergunta: int = 50) -> str:
    """
    Rótulo padrão para selectboxes/expanders de CONSULTAS.
    `consulta` pode ser um sqlite3.Row ou uma linha de DataFrame (algo com
    acesso por chave `consulta["campo"]`).
    """
    id_pesquisa = consulta["id_pesquisa"]
    num_original = consulta["num_original_sim"] or "s/ nº"
    try:
        tematica = _tematica_principal(consulta["tematicas"])
    except (KeyError, IndexError):
        tematica = "Sem temática"

    rotulo = f"ID BD: {id_pesquisa} | SIM Original: {num_original} | {tematica}"

    if incluir_pergunta:
        texto_pergunta = consulta["texto_pergunta"] or ""
        trecho = texto_pergunta[:tamanho_pergunta]
        if len(texto_pergunta) > tamanho_pergunta:
            trecho += "..."
        rotulo += f" — {trecho}"

    return rotulo


def formatar_rotulo_resposta(resposta, num_original_sim: str | None = None, incluir_score: bool = True) -> str:
    """
    Rótulo padrão para selectboxes de RESPOSTAS DE IA (inclui modelo,
    cenário e, opcionalmente, o score SBERT).
    """
    id_resposta = resposta["id_resposta"]
    id_pesquisa = resposta["id_pesquisa"]
    modelo = resposta["modelo"]
    cenario = resposta["cenario"]
    num_original = num_original_sim or "s/ nº"

    rotulo = f"ID BD: {id_resposta} (Consulta {id_pesquisa}) | SIM Original: {num_original} | {modelo} ({cenario})"

    if incluir_score:
        score = resposta["score_sbert"]
        try:
            rotulo += f" — Score: {score:.1%}" if (score is not None and score == score) else " — Score: N/D"
        except (TypeError, ValueError):
            rotulo += " — Score: N/D"

    return rotulo


def formatar_referencias_auditadas(valor_bruto) -> str:
    """
    Função UNIVERSAL de formatação de referencias_ia para exibição em
    texto — usada tanto em pages/4_busca_edicao.py quanto em
    pages/6_vitrine_orientador.py, para que nunca divirjam.

    Tolera todos os formatos já existentes na base (texto puro legado,
    lista de strings v2.0, lista de dicts v3.0-v3.2 sem tipo, lista de
    dicts v3.3 com tipo). Nunca lança exceção.
    """
    itens = normalizar_referencias_ia(valor_bruto)
    if not itens:
        return "—"
    return " | ".join(
        f"{i+1}. {MARCADOR_STATUS_REFERENCIA.get(item['status'], '⚪')} [{item['tipo']}] {item['texto']}"
        for i, item in enumerate(itens)
    )


def contar_status_referencias(valor_bruto) -> dict:
    """
    Função UNIVERSAL de contagem de status das referências da IA — usada
    tanto na Vitrine Clínica quanto em qualquer outro lugar que precise
    de "quantas reais vs. alucinadas". Faz correspondência por
    substring ("Real" / "Inventada" ou "Alucinada"), então continua
    funcionando mesmo que o texto exato das opções mude no futuro.

    Retorna {"reais": int, "alucinadas": int, "nao_avaliadas": int, "total": int}.
    """
    try:
        itens = normalizar_referencias_ia(valor_bruto)
    except Exception:
        itens = []

    reais = alucinadas = nao_avaliadas = 0
    for item in itens:
        status = str(item.get("status", "") or "")
        if "Real" in status:
            reais += 1
        elif "Inventada" in status or "Alucinada" in status:
            alucinadas += 1
        else:
            nao_avaliadas += 1

    return {"reais": reais, "alucinadas": alucinadas, "nao_avaliadas": nao_avaliadas, "total": len(itens)}
