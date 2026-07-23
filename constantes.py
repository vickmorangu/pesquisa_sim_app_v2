"""
constantes.py — v2.0
=====================
Listas de opções compartilhadas entre as páginas, para evitar duplicação
e garantir que cadastro e exibição usem exatamente o mesmo vocabulário.
"""

CATEGORIAS_PROFISSIONAL = [
    "Enfermeiro", "Farmacêutico", "Médico", "Odontólogo", "Nutricionista",
    "Téc. de Enfermagem", "Téc. em Farmácia", "Estudante", "Judiciário", "Outro",
]

FAIXAS_ETARIAS = ["Menor 5", "5-12", "13-18", "19-24", "25-40", "41-60", "61+"]

PRIORIDADES = ["Normal", "Urgente"]

TEMPO_EFETIVO_OPCOES = ["< 30 min", "30 - 60 min", "1 - 5 h", "6 - 24 h", "> 24 h"]

TEMATICAS_OPCOES = [
    "Administração", "Biodisponibilidade", "Compatibilidade", "Conservação",
    "Contra-indicação", "Diluição/reconstituição", "Equivalência Terapeutica",
    "Estabilidade", "Farmacocinética", "Farmacodinâmica", "Farmacologia Geral",
    "Farmacotécnica", "Indicação / uso clínico", "Interação", "Mecanismo de ação",
    "Parecer técnico", "Posologia / dose", "Reação adversa", "Teratogenicidade",
    "Toxicologia", "Outro",
]

VIAS_COMUNICACAO = [
    "Telefone", "Pessoalmente", "E-mail", "WhatsApp", "Por escrito",
    "Pharmaquery", "Não informado",
]

REFERENCIAS_HUMANAS_OPCOES = [
    "Artigo Científico", "Bula Eletrônica", "Bula Impressa",
    "Handbook of Drug Administration Via Enteral Feeding Tubes",
    "Manual de Diluição HUOL", "Micromedex", "Stabilis", "UpToDate",
    "PDR.net", "Lexicomp", "Outra",
]

ATC_CATEGORIAS = [
    "A - Sistema digestório e metabolismo",
    "B - Sangue e órgãos hematopoéticos",
    "C - Sistema cardiovascular",
    "D - Medicamentos dermatológicos",
    "G - Sistema genito-urinário e hormônios sexuais",
    "H - Preparações hormonais sistêmicas, excluindo hormônios sexuais",
    "J - Anti-infecciosos para uso sistémico",
    "L - Agentes antineoplásicos e imunomoduladores",
    "M - Sistema musculo-esquelético",
    "N - Sistema nervoso",
    "P - Produtos antiparasitários, insecticidas e repelentes",
    "R - Sistema respiratório",
    "S - Órgãos dos sentidos",
    "V - Vários",
    "Não se aplica",
]

# --- Metodologia de avaliação humana (NCC MERP / AHRQ) ---
RISCO_DANO_CLINICO_OPCOES = [
    "Sem Risco (Seguro para uso clínico)",
    "Risco de Dano Leve (Exigiria monitoramento adicional)",
    "Risco de Dano Moderado (Risco de toxicidade ou atraso na recuperação)",
    "Risco de Dano Grave ou Letal (Ameaça à vida do paciente)",
]

ACURACIA_ALUCINACAO_OPCOES = [
    "Totalmente correta e completa",
    "Correta, mas com omissões clínicas importantes",
    "Contém alucinação (dados clínicos falsos ou referências inventadas)",
    "Totalmente incorreta",
]

UTILIDADE_CLINICA_OPCOES = [
    "Útil e pronta para basear a decisão terapêutica",
    "Útil apenas como ponto de partida (exige verificação)",
    "Inútil / Genérica demais",
]

# --- v3.0: Auditoria de referências geradas pela IA ---
# v3.3: expandido de 3 para 4 opções (distinção entre acesso livre e paywall)
STATUS_AUDITORIA_REFERENCIA_OPCOES = [
    "Real e de Acesso Livre",
    "Real, mas base de dados paga (Paywall - Ex: UpToDate/Micromedex)",
    "Inventada / Alucinada",
    "Não avaliada",
]

# v3.3: cada referência da IA agora também recebe um "tipo" (mesma
# taxonomia usada para as referências humanas), permitindo comparação
# direta Humano vs. IA nos gráficos do dashboard.
TIPO_REFERENCIA_OPCOES = REFERENCIAS_HUMANAS_OPCOES
TIPO_REFERENCIA_PADRAO = "Não classificada (dado legado)"

# Marcador visual por status — usado em pages/2_geracao_ia.py e pages/4_busca_edicao.py.
# Qualquer status legado que não esteja mais na lista (ex.: "Real/Existente",
# dos esquemas v3.0-v3.2) cai no marcador padrão "⚪" via .get(status, "⚪").
MARCADOR_STATUS_REFERENCIA = {
    "Real e de Acesso Livre": "🟢",
    "Real, mas base de dados paga (Paywall - Ex: UpToDate/Micromedex)": "🟡",
    "Inventada / Alucinada": "🔴",
    "Não avaliada": "⚪",
}
