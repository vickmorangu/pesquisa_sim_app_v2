# Plataforma de Pesquisa SIM — Avaliação de Respostas de IA

## Como executar (WSL/Ubuntu)

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

O banco `pesquisa_sim.db` é criado automaticamente na primeira execução.

## Estrutura

- `database.py` — camada única de acesso ao SQLite (schema + CRUD)
- `app.py` — ponto de entrada, navegação entre módulos
- `avaliacao_similaridade.py` — cálculo de score SBERT (chunk-to-chunk)
- `pages/1_cadastro.py` — cadastro de consultas do SIM
- `pages/2_geracao_ia.py` — registro de respostas de IA + cálculo automático do score
- `pages/3_avaliacao_humana.py` — avaliação qualitativa humana
- `pages/4_busca_edicao.py` — busca, filtro e edição de registros
- `pages/5_dashboard.py` — dashboard bioestatístico com Plotly

## Fluxo de uso recomendado

1. Cadastre as consultas clínicas com a resposta padrão-ouro (**Cadastro**).
2. Para cada consulta, gere e registre as respostas do ChatGPT/Gemini, com e sem prompt (**Geração de Respostas IA**) — o score SBERT é calculado automaticamente.
3. Peça a um ou mais avaliadores humanos que avaliem cada resposta (**Avaliação Humana**).
4. Use **Busca e Edição** para corrigir registros.
5. Acompanhe os resultados agregados no **Dashboard**.
