"""
Módulo de Avaliação de Desempenho de IA — SIM (Serviço de Informação de Medicamentos)
========================================================================================

Compara respostas de modelos de IA (ChatGPT, Gemini) contra uma resposta
humana "padrão-ouro", usando similaridade semântica com mapeamento
parágrafo a parágrafo (chunk-to-chunk), evitando o truncamento de textos
longos e a diluição semântica de uma média global de embeddings.

Dependências:
    pip install sentence-transformers numpy
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer


MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

# Limite de segurança em palavras. O modelo trunca em 512 tokens (~400
# palavras em português). Usamos uma margem abaixo disso (350) porque
# termos clínicos/farmacológicos tendem a gerar mais tokens por palavra
# do que texto comum (ex.: dosagens, nomes de fármacos, siglas).
LIMITE_PALAVRAS_SEGURO = 350


# --------------------------------------------------------------------------- #
# Carregamento do modelo (cacheado para não recarregar a cada chamada)
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def carregar_modelo(nome_modelo: str = MODEL_NAME) -> SentenceTransformer:
    """
    Carrega e cacheia o modelo Bi-Encoder.

    O cache evita recarregar o modelo (custoso) a cada chamada da função de
    avaliação — importante em apps Streamlit, que reexecutam o script a
    cada interação. Em Streamlit, prefira decorar o ponto de chamada com
    @st.cache_resource (ver exemplo de integração no final do arquivo).
    """
    return SentenceTransformer(nome_modelo, device="cpu")  # força CPU para compatibilidade ampla


# --------------------------------------------------------------------------- #
# Divisão do texto em parágrafos (chunks)
# --------------------------------------------------------------------------- #
def dividir_em_paragrafos(texto: Optional[str]) -> list[str]:
    """
    Quebra um texto longo em uma lista de parágrafos não vazios.

    Usa a quebra de linha como separador, removendo espaços em branco e
    parágrafos vazios (resultantes de linhas em branco consecutivas).
    """
    if not texto or not isinstance(texto, str) or not texto.strip():
        return []

    paragrafos = [p.strip() for p in texto.split("\n")]
    return [p for p in paragrafos if p]


# Abreviações comuns em texto clínico/farmacêutico em português que NÃO
# devem ser tratadas como fim de sentença (evita cortar "Dr. Silva",
# "500 mg. " etc. no meio de uma frase).
_ABREVIACOES = {
    "dr", "dra", "sr", "sra", "prof", "profa", "ex", "etc", "cf", "art",
    "mg", "kg", "ml", "mcg", "ui", "vo", "iv", "im", "sc", "cp", "cpr",
    "nº", "pág", "p", "ª", "º",
}
_PADRAO_SENTENCA = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú0-9])")


def dividir_em_sentencas(texto: str) -> list[str]:
    """
    Divide um bloco de texto em sentenças, usado como fallback quando um
    parágrafo (delimitado por \\n) é grande demais para o modelo.

    Estratégia baseada em regex (sem dependência de nltk/punkt, o que
    evita downloads externos em ambientes sem internet, como o WSL do
    hospital): quebra após '.', '!' ou '?' seguido de espaço e uma letra
    maiúscula/dígito. Em seguida, um passo de correção reagrupa
    fragmentos que começaram por engano após uma abreviação conhecida
    (ex.: "Dr.", "mg.") — heurística, não 100% infalível, mas robusta o
    suficiente para textos clínicos em português.
    """
    if not texto or not texto.strip():
        return []

    candidatos = _PADRAO_SENTENCA.split(texto.strip())

    sentencas: list[str] = []
    for c in candidatos:
        c = c.strip()
        if not c:
            continue
        if sentencas:
            ultima_palavra = sentencas[-1].rstrip(".!?").split()[-1].lower() if sentencas[-1].rstrip(".!?").split() else ""
            if ultima_palavra in _ABREVIACOES:
                # Reagrupa: o corte anterior foi provocado por uma abreviação.
                sentencas[-1] = f"{sentencas[-1]} {c}"
                continue
        sentencas.append(c)

    return sentencas if sentencas else [texto.strip()]


def _contar_palavras(texto: str) -> int:
    return len(texto.split())


def preparar_blocos(texto: Optional[str], limite_palavras: int = LIMITE_PALAVRAS_SEGURO) -> list[str]:
    """
    Pipeline completo de segmentação de um texto em blocos seguros para o
    modelo:

        1. Divide por parágrafo (\\n), como antes.
        2. Qualquer parágrafo que ultrapasse `limite_palavras` é
           subdividido em sentenças (dividir_em_sentencas).
        3. Isso também cobre o caso-limite de um texto colado sem nenhuma
           quebra de linha: ele vira um único "parágrafo" gigante, que
           por exceder o limite acaba sendo dividido em sentenças mesmo
           assim.

    Parágrafos dentro do limite são preservados como estão (mantém a
    coerência clínica do bloco original, evitando fragmentação
    desnecessária).
    """
    paragrafos = dividir_em_paragrafos(texto)
    blocos: list[str] = []

    for paragrafo in paragrafos:
        if _contar_palavras(paragrafo) <= limite_palavras:
            blocos.append(paragrafo)
            continue

        sentencas = dividir_em_sentencas(paragrafo)

        # Caso raro: uma única "sentença" ainda maior que o limite (texto
        # corrido sem pontuação clara). Último recurso: quebra bruta por
        # contagem de palavras, para garantir que nenhum bloco truncará.
        blocos_finais = []
        for s in sentencas:
            if _contar_palavras(s) <= limite_palavras:
                blocos_finais.append(s)
            else:
                palavras = s.split()
                for i in range(0, len(palavras), limite_palavras):
                    blocos_finais.append(" ".join(palavras[i : i + limite_palavras]))
        blocos.extend(blocos_finais)

    return blocos


# --------------------------------------------------------------------------- #
# Estruturas de resultado
# --------------------------------------------------------------------------- #
@dataclass
class CorrespondenciaBloco:
    """
    Resultado do melhor pareamento de UM bloco do padrão-ouro.

    "Bloco" pode ser um parágrafo inteiro ou, quando o parágrafo original
    excede o limite seguro de palavras, uma sentença extraída dele — ver
    preparar_blocos().
    """
    indice_humano: int
    bloco_humano: str
    indice_ia_correspondente: Optional[int]
    bloco_ia_correspondente: Optional[str]
    similaridade_maxima: float


@dataclass
class RelatorioAvaliacao:
    """Relatório completo da avaliação de um par (texto_humano, texto_ia)."""
    score_final: float
    total_blocos_humano: int
    total_blocos_ia: int
    correspondencias: list[CorrespondenciaBloco] = field(default_factory=list)
    blocos_mal_cobertos: list[CorrespondenciaBloco] = field(default_factory=list)
    erro: Optional[str] = None


# --------------------------------------------------------------------------- #
# Função principal de avaliação
# --------------------------------------------------------------------------- #
def avaliar_similaridade(
    texto_humano: Optional[str],
    texto_ia: Optional[str],
    limiar_cobertura: float = 0.5,
    limite_palavras: int = LIMITE_PALAVRAS_SEGURO,
    nome_modelo: str = MODEL_NAME,
) -> RelatorioAvaliacao:
    """
    Calcula o score de similaridade semântica chunk-to-chunk entre a
    resposta padrão-ouro (texto_humano) e a resposta da IA (texto_ia).

    Lógica:
        1. Ambos os textos são divididos em blocos via preparar_blocos():
           primeiro por parágrafo (\\n); qualquer parágrafo que ultrapasse
           `limite_palavras` é subdividido em sentenças automaticamente,
           já que os parágrafos de origem não seguem um padrão de tamanho.
        2. Cada bloco é convertido em um embedding independente (sem
           truncamento, pois cada bloco individual respeita o limite de
           512 tokens do modelo).
        3. Calcula-se a matriz de similaridade de cosseno entre todos os
           blocos do humano vs. todos os blocos da IA.
        4. Para cada bloco do padrão-ouro, extrai-se a maior similaridade
           encontrada na resposta da IA (busca pelo melhor par).
        5. O score final é a média aritmética dessas similaridades máximas.
           Um bloco do padrão-ouro sem correspondência na IA reduz a
           média, penalizando omissões clínicas.

    Args:
        texto_humano: resposta padrão-ouro (referência).
        texto_ia: resposta gerada pela IA a ser avaliada.
        limiar_cobertura: abaixo deste valor de similaridade, o bloco é
            listado como "mal coberto" no relatório (não afeta o cálculo
            do score, é apenas informativo).
        limite_palavras: acima deste número de palavras, um parágrafo é
            subdividido em sentenças antes de gerar o embedding.
        nome_modelo: nome do modelo sentence-transformers a utilizar.

    Returns:
        RelatorioAvaliacao com score_final e detalhamento por bloco.
    """
    blocos_humano = preparar_blocos(texto_humano, limite_palavras)
    blocos_ia = preparar_blocos(texto_ia, limite_palavras)

    # --- Tratamento de casos degenerados (strings vazias/nulas) ---
    if not blocos_humano:
        return RelatorioAvaliacao(
            score_final=0.0,
            total_blocos_humano=0,
            total_blocos_ia=len(blocos_ia),
            erro="Texto humano (padrão-ouro) vazio ou nulo — impossível avaliar.",
        )

    if not blocos_ia:
        # IA não respondeu nada: cada bloco do padrão-ouro fica sem par,
        # o que corretamente resulta em score 0.0 (omissão total).
        correspondencias = [
            CorrespondenciaBloco(
                indice_humano=i,
                bloco_humano=b,
                indice_ia_correspondente=None,
                bloco_ia_correspondente=None,
                similaridade_maxima=0.0,
            )
            for i, b in enumerate(blocos_humano)
        ]
        return RelatorioAvaliacao(
            score_final=0.0,
            total_blocos_humano=len(blocos_humano),
            total_blocos_ia=0,
            correspondencias=correspondencias,
            blocos_mal_cobertos=correspondencias,
            erro="Texto da IA vazio ou nulo — nenhuma correspondência possível.",
        )

    # --- Geração dos embeddings (um vetor por bloco, sem truncar) ---
    modelo = carregar_modelo(nome_modelo)
    emb_humano = modelo.encode(blocos_humano, convert_to_tensor=True)
    emb_ia = modelo.encode(blocos_ia, convert_to_tensor=True)

    # --- Matriz de similaridade: linhas = blocos humano, colunas = IA ---
    matriz_similaridade = modelo.similarity(emb_humano, emb_ia).cpu().numpy()

    # --- Para cada bloco do padrão-ouro, pega o melhor par na IA ---
    indices_melhor_par = np.argmax(matriz_similaridade, axis=1)
    similaridades_maximas = np.max(matriz_similaridade, axis=1)

    correspondencias: list[CorrespondenciaBloco] = []
    for i, (idx_par, sim_max) in enumerate(zip(indices_melhor_par, similaridades_maximas)):
        correspondencias.append(
            CorrespondenciaBloco(
                indice_humano=i,
                bloco_humano=blocos_humano[i],
                indice_ia_correspondente=int(idx_par),
                bloco_ia_correspondente=blocos_ia[idx_par],
                similaridade_maxima=float(sim_max),
            )
        )

    score_final = float(np.mean(similaridades_maximas))
    mal_cobertos = [c for c in correspondencias if c.similaridade_maxima < limiar_cobertura]

    return RelatorioAvaliacao(
        score_final=score_final,
        total_blocos_humano=len(blocos_humano),
        total_blocos_ia=len(blocos_ia),
        correspondencias=correspondencias,
        blocos_mal_cobertos=mal_cobertos,
    )


# --------------------------------------------------------------------------- #
# Exemplo de uso
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    texto_padrao_ouro = """A administração de vancomicina requer monitoramento de função renal.
Recomenda-se dose inicial de 15-20 mg/kg a cada 8-12 horas.
É essencial o monitoramento de níveis séricos (vale) antes da quarta dose.
Ajuste de dose é necessário em pacientes com clearance de creatinina reduzido."""

    texto_gerado_ia = """A vancomicina deve ser administrada com monitoramento da função renal do paciente.
A dose recomendada é de 15 a 20 mg/kg, aplicada a cada 8 a 12 horas.
Pacientes com função renal comprometida podem necessitar de ajuste posológico."""

    relatorio = avaliar_similaridade(texto_padrao_ouro, texto_gerado_ia)

    print(f"Score final: {relatorio.score_final:.2%}")
    print(f"Blocos (padrão-ouro / IA): {relatorio.total_blocos_humano} / {relatorio.total_blocos_ia}")
    print("\nDetalhamento:")
    for c in relatorio.correspondencias:
        print(f"  [{c.similaridade_maxima:.2%}] '{c.bloco_humano[:50]}...' -> "
              f"'{(c.bloco_ia_correspondente or 'SEM CORRESPONDÊNCIA')[:50]}...'")

    if relatorio.blocos_mal_cobertos:
        print(f"\n⚠️  {len(relatorio.blocos_mal_cobertos)} bloco(s) com cobertura abaixo do limiar "
              f"(possível omissão clínica).")

    # --- Teste do fallback: parágrafo único, longo, sem quebras de linha ---
    print("\n" + "=" * 70)
    print("Teste do fallback de sentenças (texto sem '\\n', parágrafo grande):")
    texto_corrido = " ".join([
        "A vancomicina é um antibiótico glicopeptídico utilizado no tratamento de infecções por bactérias Gram-positivas resistentes."
    ] * 40)  # força ultrapassar LIMITE_PALAVRAS_SEGURO
    blocos_teste = preparar_blocos(texto_corrido)
    print(f"Total de palavras no texto: {_contar_palavras(texto_corrido)}")
    print(f"Total de blocos gerados após fallback: {len(blocos_teste)}")
    print(f"Palavras no maior bloco: {max(_contar_palavras(b) for b in blocos_teste)}")


# --------------------------------------------------------------------------- #
# Exemplo de integração com Streamlit (referência, não executado neste arquivo)
# --------------------------------------------------------------------------- #
"""
import streamlit as st
from avaliacao_similaridade import avaliar_similaridade, carregar_modelo, MODEL_NAME

@st.cache_resource
def get_model():
    return carregar_modelo(MODEL_NAME)

texto_humano = st.text_area("Resposta Padrão-Ouro (SIM)")
texto_ia = st.text_area("Resposta da IA")

if st.button("Avaliar"):
    relatorio = avaliar_similaridade(texto_humano, texto_ia)
    st.metric("Score de Similaridade", f"{relatorio.score_final:.1%}")
    st.dataframe([vars(c) for c in relatorio.correspondencias])
    if relatorio.blocos_mal_cobertos:
        st.warning(f"{len(relatorio.blocos_mal_cobertos)} bloco(s) com baixa cobertura — possível omissão clínica.")
"""
