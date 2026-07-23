"""
app.py
======
Ponto de entrada da plataforma de pesquisa do SIM (Serviço de Informação
de Medicamentos). Inicializa o banco de dados e monta a navegação entre
os 5 módulos da aplicação.

Execução (WSL/Ubuntu):
    streamlit run app.py
"""

import streamlit as st

from database import DB_PATH, contar_registros, init_db

st.set_page_config(
    page_title="Plataforma de Pesquisa SIM",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inicializa o schema do banco a cada start-up (idempotente — não apaga dados).
init_db()

# --------------------------------------------------------------------------- #
# Navegação
# --------------------------------------------------------------------------- #
paginas = {
    "Coleta de Dados": [
        st.Page("pages/1_cadastro.py", title="Cadastro de Consultas", icon="📝", default=True),
        st.Page("pages/2_geracao_ia.py", title="Geração de Respostas IA", icon="🤖"),
        st.Page("pages/3_avaliacao_humana.py", title="Avaliação Qualitativa", icon="🧑‍⚕️"),
    ],
    "Análise": [
        st.Page("pages/4_busca_edicao.py", title="Busca e Edição", icon="🔍"),
        st.Page("pages/5_dashboard.py", title="Dashboard Bioestatístico", icon="📊"),
        st.Page("pages/6_vitrine_orientador.py", title="Vitrine Clínica", icon="🎓"),
    ],
}

pg = st.navigation(paginas)

# --------------------------------------------------------------------------- #
# Barra lateral — identidade do projeto e status do banco
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.title("💊 SIM · Plataforma de Pesquisa")
    st.caption("Avaliação de respostas de IA em farmacoterapia")
    st.divider()

    try:
        contagens = contar_registros()
        col1, col2, col3 = st.columns(3)
        col1.metric("Consultas", contagens["consultas"])
        col2.metric("Respostas IA", contagens["respostas_ia"])
        col3.metric("Avaliações", contagens["avaliacoes"])
    except Exception as e:
        st.error(f"Erro ao acessar o banco de dados: {e}")

    st.divider()
    st.caption(f"Banco de dados: `{DB_PATH.name}`")
    st.caption("Execução local — WSL/Ubuntu")

pg.run()
