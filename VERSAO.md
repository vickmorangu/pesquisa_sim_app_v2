# Plataforma de Pesquisa SIM — v2.0

## O que mudou da v1.0 para a v2.0

### `database.py`
- Schema de `consultas_sim` reformulado: removidos `profissional_solicitante`
  (nome do solicitante), `categoria_tempo` e `meio_solicitacao`.
- Novos campos: `data_recepcao`/`hora_recepcao` (com flag `possui_horario_recepcao`),
  `data_conclusao`/`hora_conclusao`, `tempo_espera_usuario` (calculado
  automaticamente), `tempo_efetivo_pesquisa`, `paciente`, `faixa_etaria`,
  `prioridade`, `via_recepcao`, `via_resposta`, `numero_referencias`,
  `referencias_humanas`, `referencias_humanas_outra`, `referencias_enumeradas`,
  `tematicas_outro`, `categoria_profissional_outro`.
- `medicamentos` e códigos ATC agora vivem em uma única coluna JSON
  (`medicamentos`), como lista de `{"nome": ..., "atc": ...}`.
- `respostas_ia` ganhou `numero_referencias_ia` e `referencias_ia` (JSON).
- `avaliacoes_humanas`: `nota_precisao` e `nota_seguranca_clinica` (1-5)
  foram REMOVIDAS. Substituídas por três colunas categóricas: 
  `risco_dano_clinico`, `acuracia_alucinacao`, `utilidade_clinica`.
- **Migração automática**: se `pesquisa_sim.db` já existir no formato v1.0,
  `init_db()` migra os dados automaticamente na primeira execução. As
  tabelas antigas são preservadas com o sufixo `_backup_v1` — nada é
  apagado. Avaliações humanas antigas (notas numéricas) são preservadas
  como texto dentro de `comentarios`, com uma nota indicando que devem
  ser reavaliadas pela nova metodologia categórica (a conversão 1-5 →
  categoria não seria fiel o suficiente para não fazer isso às cegas).
- **Recomendação:** faça uma cópia de `pesquisa_sim.db` antes de rodar a
  v2.0 pela primeira vez.

### `pages/1_cadastro.py`
- Reformulado por completo com todos os novos campos.
- Medicamentos: lista dinâmica (nome + grupo ATC) com botão "+ Adicionar
  outro medicamento".
- Referências humanas: lista dinâmica enumerada (1., 2., 3...) com botão
  "+ Adicionar Referência".
- Cálculo automático do tempo de espera do usuário exibido em tempo real.
- **Nota técnica:** a página não usa mais `st.form` — os botões de
  adicionar/remover linha exigem widgets fora de formulários (o Streamlit
  só permite `form_submit_button` dentro de um `st.form`).

### `pages/2_geracao_ia.py`
- Adicionado número de referências da IA e lista dinâmica de referências
  enumeradas, com a mesma lógica do cadastro.

### `pages/3_avaliacao_humana.py`
- Sliders numéricos substituídos por três grupos de `st.radio`
  categóricos (Risco de Dano Clínico, Acurácia/Alucinação, Utilidade
  Clínica), seguindo a metodologia NCC MERP / AHRQ.

### `pages/4_busca_edicao.py`
- Todas as novas colunas (incluindo os campos JSON, decodificados para
  texto legível) aparecem nas tabelas e nos filtros.

### Novos arquivos de apoio
- `constantes.py` — todas as listas de opções (ATC, temáticas, vias de
  comunicação, escalas de avaliação etc.), centralizadas para não
  duplicar código entre páginas.
- `ui_dinamica.py` — funções reutilizáveis para os campos "+ Adicionar"
  (medicamentos e referências).

## ⚠️ Pendência conhecida: `pages/5_dashboard.py`
Este arquivo **não foi atualizado** nesta rodada (não fazia parte do
escopo pedido) e hoje referencia colunas que não existem mais no schema
v2.0 (`categoria_tempo`, `codigos_atc`, `nota_precisao`,
`nota_seguranca_clinica`). **Ele vai quebrar em tempo de execução** se
você abrir a aba Dashboard sem antes atualizá-lo. Posso reescrevê-lo
para refletir o novo schema (prioridade/tempo_efetivo_pesquisa,
medicamentos em JSON, e as três dimensões categóricas de avaliação) —
é só pedir.

## Atualização — `pages/5_dashboard.py` (dashboard v2.0 completo)

Reescrito do zero para o novo schema, em 4 abas:

1. **Perfil Operacional e Epidemiológico** — profissões, paciente/faixa
   etária, vias de recepção/resposta e temáticas (JSON explodido), todos
   com visualização dinâmica (Barras/Pizza/Dispersão/Tabela).
2. **Referências e Tempos** — boxplot de nº de referências (Humano vs.
   IA), comparativo dinâmico de fontes citadas, histograma de tempo de
   espera, tempo efetivo de pesquisa e grupos ATC mais frequentes.
3. **Desempenho e Segurança da IA** — SBERT × utilidade clínica (boxplot),
   barras 100% empilhadas de risco de dano clínico por modelo, e
   distribuição dinâmica de acurácia/alucinação por modelo.
4. **Inferência Estatística** — teste pareado (t/Wilcoxon, com checagem
   automática de normalidade via Shapiro-Wilk) intra-modelo; teste t de
   Welch inter-modelos; qui-quadrado modelo × risco (com aviso se
   frequências esperadas < 5); ANOVA two-way modelo × cenário via
   `statsmodels` (com fallback gracioso se a biblioteca não estiver
   instalada).

Testado com: banco totalmente populado (12 consultas × 4
combinações modelo/cenário), banco vazio, banco com consultas mas sem
respostas/avaliações, e ambiente sem `statsmodels` — todos os cenários
executam sem exceções.

**Novas dependências:** `scipy` e `statsmodels` (adicionadas ao
`requirements.txt`).

## Atualização — v3.0 (integridade de dados, edição total, auditoria e apresentação)

### `database.py`
- **UPSERT de avaliações** (`upsert_avaliacao`): insere se não existir avaliação para o `id_resposta`, ou atualiza a existente. Retorna `(id, foi_atualizacao)`.
- **Trava de cardinalidade** (`combinacoes_existentes`): consultada por `2_geracao_ia.py` para bloquear duplicatas de (modelo, cenário) por consulta.
- **`atualizar_resposta_ia` / `obter_resposta_ia`**: suportam a edição total de respostas de IA.
- **Índices UNIQUE** aplicados automaticamente a cada `init_db()`: no máximo 1 avaliação por resposta, no máximo 1 resposta por (consulta, modelo, cenário) — defesa em profundidade além da lógica de aplicação. Duplicatas legadas são deduplicadas automaticamente (mantendo o registro mais recente) antes da criação dos índices; nada é apagado sem necessidade.

### `pages/2_geracao_ia.py`
- Trava de cardinalidade: oculta o formulário e exibe "Combinação já gerada..." quando as 4 combinações já existem, ou quando a combinação selecionada já existe.
- Referências da IA agora são uma lista dinâmica com **status de auditoria** (Real/Existente, Inventada/Alucinada, Não avaliada).

### `pages/3_avaliacao_humana.py`
- UPSERT completo: ao selecionar uma resposta já avaliada, o formulário é pré-preenchido e o botão salva como atualização, com mensagem distinta ("Registrada" vs. "Atualizada").
- Novo filtro por status de avaliação (Todas / Já avaliadas / Ainda não avaliadas).

### `pages/4_busca_edicao.py`
- **Edição total da consulta**: todos os campos, incluindo medicamentos/ATC, temáticas, referências (listas dinâmicas pré-carregadas com os dados existentes).
- **Edição de respostas de IA** (prompt, pergunta enviada, resposta, referências auditadas).
- **Recálculo automático do score SBERT**: ao editar a resposta padrão-ouro, todas as respostas de IA vinculadas são recalculadas; ao editar uma resposta de IA, o score dela é recalculado contra o padrão-ouro atual.

### `pages/5_dashboard.py`
- Nova coluna derivada `modelo_cenario` usada como cor/eixo nos gráficos comparativos (Aba 3 e Paradoxo da Plausibilidade), revelando o impacto do prompt sem precisar de filtros manuais.
- Nova aba **"Paradoxo da Plausibilidade"**: strip plot de SBERT por risco clínico e matriz de quadrantes (acurácia × SBERT) com "Zona de Perigo" destacada.
- Nova seção de auditoria de referências (Real vs. Alucinada, por modelo) na Aba 3.
- Aba de Inferência Estatística: caixas didáticas (texto exato solicitado) acima de cada teste; tabelas completas de médias/desvio padrão/estatística/df/p-valor para os testes t; tabela ANOVA no formato científico padrão (Fonte de Variação, SS, df, MS, F, p-valor).

### `pages/6_vitrine_orientador.py` (novo)
- Vitrine somente leitura para apresentação ao orientador: filtros por mês/ano, temática e palavra-chave; um `st.expander` por consulta com o bloco humano e 4 abas de IA (métricas, auditoria de referências, avaliação qualitativa colorida e comentário do avaliador em destaque).
- Reaproveita `obter_dataset_completo()` (mesma função usada no dashboard) como fonte única de verdade para os JOINs.

### Nota sobre a auditoria de referências (item 3 dos pedidos)
Foi enviada mais de uma especificação para esse item ao longo da conversa: uma versão com 4 categorias de status, e uma versão simplificada final com 3 categorias ("Real/Existente", "Inventada/Alucinada", "Não avaliada"). **Implementei a versão simplificada (3 categorias)**, por ser a mais recente. Se o desejo era a versão de 4 categorias, é só pedir o ajuste.

### Testes realizados
Todos os arquivos foram testados com mocks de `streamlit`/`plotly.express`/`statsmodels`/`sentence_transformers` e um banco populado com 11 consultas × 4 combinações modelo/cenário: trava de cardinalidade (bloqueando e liberando corretamente), UPSERT (insert e update, id estável, sem duplicar), deduplicação automática de dados legados, e as 6 páginas executando sem exceções.

## Hotfix — v3.1 (compatibilidade retroativa de `referencias_ia`)

### Causa raiz (confirmada com o banco real enviado)
Todas as 124 respostas de IA já cadastradas usam o formato **anterior** de
`referencias_ia` (lista JSON de strings simples, do período antes da
auditoria de status da v3.0) — nenhuma tinha o formato `{"texto","status"}`
ainda. O código da v3.0 assumia o formato novo e usava `.get()` direto nos
itens, quebrando com `AttributeError: 'str' object has no attribute 'get'`.

Efeito colateral: como o filtro `isinstance(item, dict)` descartava
*todas* as 124 respostas, o DataFrame de "fontes mais citadas" ficava
vazio — e um DataFrame vazio tem colunas com dtype `object` por padrão,
o que quebrava o `.nlargest()` (`TypeError: Cannot use method 'nlargest'
with dtype object`) e teria o mesmo efeito em qualquer agregação/teste
estatístico downstream que dependesse dessa coluna.

### Correção (`database.py`)
Nova função canônica **`normalizar_referencias_ia()`** — o único ponto do
código que interpreta essa coluna a partir de agora. Tolera os 3 formatos
já existentes na base ao longo do projeto:
1. Texto puro não-JSON (legado antigo) → vira uma referência única com status "Não avaliada".
2. Lista JSON de strings (v2.0, sem auditoria) → cada string vira `{"texto": string, "status": "Não avaliada"}`.
3. Lista JSON de dicts (v3.0, auditado) → mantida como está.

Nunca lança exceção — na dúvida, prefere mostrar o texto bruto a quebrar a tela.

### Arquivos atualizados
- **`database.py`**: `normalizar_referencias_ia()` + `interpretar_referencia_ia()`.
- **`ui_dinamica.py`**: `carregar_lista_referencias_auditadas()` tolerante a itens legados (defesa em profundidade).
- **`pages/4_busca_edicao.py`**: `_formatar_referencias_auditadas()` reescrita sobre o normalizador; carregamento da edição também usa o normalizador.
- **`pages/5_dashboard.py`**:
  - Fontes "Humano vs. IA" e auditoria de status (Aba 3) agora **incluem** as referências legadas em vez de descartá-las (recuperou 256 referências que antes sumiam silenciosamente).
  - Coerção numérica explícita (`pd.to_numeric`) logo após o carregamento dos DataFrames, após todo `pd.concat`/`groupby` que alimenta `.nlargest()`, no mapeamento ordinal de acurácia e nos valores usados pelos testes t/ANOVA — defesa em profundidade contra dtype `object`, mesmo com a causa raiz corrigida.
- **`pages/6_vitrine_orientador.py`**: passa a usar o mesmo normalizador central (antes já tinha guardas `isinstance`, então não quebrava, mas ficou consistente com o resto do app).
- **`pages/2_geracao_ia.py`** e **`pages/3_avaliacao_humana.py`**: revisados — não leem/interpretam `referencias_ia` de registros existentes, então não precisavam de alteração.

### Teste realizado
Rodei `init_db()` e as 6 páginas **diretamente contra o `pesquisa_sim.db` real que você enviou** (31 consultas, 124 respostas, 12 avaliações, 100% delas em formato legado de referências) — todas executaram sem exceção, e a extração de fontes recuperou as 256 referências que antes eram descartadas.

## Hotfix — v3.2 (widgets "congelados" ao trocar de registro selecionado em `4_busca_edicao.py`)

### Causa raiz
Todos os campos de texto/data/hora/número da tela de edição (tanto de
**consultas** quanto de **respostas de IA**) tinham `key` estática (ou
nenhuma `key`) — ex.: `key="edit_resp_texto"`. No Streamlit, uma vez que
uma `key` já existe no `session_state`, o widget passa a ignorar o novo
`value=` recebido em execuções seguintes e mantém o valor antigo — por
isso os campos "congelavam" com o texto do primeiro registro carregado,
mesmo trocando o `selectbox` de ID.

### Correção
Toda `key` de widget nessas duas seções agora incorpora o ID do registro
selecionado (`key=f"edit_resp_texto_{id_editar_resp}"`,
`key=f"edit_texto_pergunta_{id_editar}"` etc.) — exatamente a técnica
sugerida. Isso faz o Streamlit tratar cada registro como um widget
"novo", forçando a atualização com os dados corretos a cada troca.

### Teste realizado
Aprimorei o mock de `streamlit` para simular fielmente a persistência
real de widgets por `key` via `session_state` (o mock anterior não
capturava esse tipo de bug) e reproduzi o cenário exato do relato: troquei
a resposta/consulta selecionada duas vezes seguidas contra o seu banco
real e confirmei que os campos de texto agora acompanham corretamente o
novo registro, tanto na edição de respostas de IA quanto na edição de
consultas (que tinha o mesmo problema, ainda não reportado).

## v3.3 — 5 ajustes de fluxo de trabalho + exportação Excel

### 1. Tipo de referência da IA
`referencias_ia` agora inclui um terceiro campo, `"tipo"`, com a mesma
taxonomia usada nas referências humanas (`TIPO_REFERENCIA_OPCOES`, em
`constantes.py`). Item legado sem `tipo` recebe o fallback **"Não
classificada (dado legado)"** em vez de quebrar. O gráfico "Fontes mais
citadas" do dashboard agora agrupa a IA por tipo (não mais por texto
literal da citação), tornando a comparação Humano vs. IA direta.

### 2. Status de auditoria — 4 opções
`STATUS_AUDITORIA_REFERENCIA_OPCOES` agora tem 4 opções: **Real e de
Acesso Livre**, **Real, mas base de dados paga (Paywall)**, **Inventada /
Alucinada**, **Não avaliada**. Status legados fora dessa lista (ex.:
"Real/Existente", dos esquemas v3.0-v3.2) são preservados como estão —
não são reclassificados às cegas — e aparecem com marcador neutro (⚪)
e uma legenda explícita no dashboard.

### 3. "Avaliação Humana" → "Avaliação Qualitativa"
Todos os textos em tela (`st.title`, navegação, abas, legendas) foram
renomeados. **O arquivo `3_avaliacao_humana.py` NÃO foi renomeado**
fisicamente — pelo que entendi do pedido, isso fica a critério da
pesquisadora fazer manualmente; se preferir que eu renomeie e ajuste o
`app.py`, é só avisar.

### 4. "SIM Original" visível globalmente
Novo módulo `rotulos.py` centraliza o formato `"ID BD: {id} | SIM
Original: {num} | {temática} — {pergunta}"` (consultas) e `"ID BD: {id}
(Consulta {id_pesquisa}) | SIM Original: {num} | {modelo} ({cenário}) —
Score: {score}"` (respostas), usado em `2_geracao_ia.py`,
`3_avaliacao_humana.py`, `4_busca_edicao.py` e `6_vitrine_orientador.py`.

### 5. Edição de Avaliação Qualitativa em `4_busca_edicao.py`
Novo expander na aba de Avaliações permite selecionar uma avaliação
existente, ver os dados pré-carregados e salvar via `upsert_avaliacao`
(UPDATE). Todas as `key` incluem o ID da avaliação selecionada, seguindo
o mesmo padrão anti-congelamento do hotfix v3.2 — testado especificamente
para confirmar que `st.radio` não fica preso no valor da primeira
avaliação ao trocar a seleção.

### Exportação de Dados Acadêmicos (barra lateral do dashboard)
Nova seção "📥 Exportação de Dados" gera um Excel com 4 abas: **Dados
Brutos Consolidados** (o JOIN completo — cobre também os gráficos das
Abas 1 e 2), **Paradoxo da Plausibilidade**, **Auditoria de Referências**
e **Testes Estatísticos** (mesmas funções de cálculo usadas na tela,
extraídas para `calcular_testes_pareados`, `calcular_teste_independente`,
`calcular_qui_quadrado` e `calcular_anova_two_way` — zero duplicação de
lógica entre tela e exportação). Fallback com `st.error` caso nem
`xlsxwriter` nem `openpyxl` estejam instalados.

### Testes realizados
- Todas as 6 páginas executadas contra o banco real sem exceção.
- Excel gerado de verdade (bibliotecas reais, não mockadas) contra o
  banco real — 4 abas confirmadas com dados corretos.
- Mock do `streamlit` estendido para que `st.radio`/`st.selectbox`
  também simulem a persistência real por `key` (antes só `text_area`
  tinha isso) — usado para confirmar que a nova seção de edição de
  avaliação não sofre do bug de congelamento do v3.2.

## v3.4 — Correção de bug + refinamentos de visualização

### 1. Bug corrigido: contagem "0/0" na Vitrine Clínica
Causa: `6_vitrine_orientador.py` comparava o status por igualdade exata
com as strings antigas (`"Real/Existente"`, `"Inventada/Alucinada"`),
que deixaram de existir quando o status virou 4 opções na v3.3 —
resultado: a comparação nunca batia, sempre 0/0.

Corrigido com duas novas funções **universais** em `rotulos.py`,
compartilhadas entre `4_busca_edicao.py` e `6_vitrine_orientador.py`:
- `contar_status_referencias()` — conta por substring (`"Real" in status`,
  `"Inventada"/"Alucinada" in status`), robusta a mudanças futuras no
  texto exato das opções.
- `formatar_referencias_auditadas()` — mesma formatação com emojis
  (🟢🟡🔴⚪) usada nas duas telas. A Vitrine agora também exibe um
  expander com a lista de referências formatada.

### 2. Curvas de densidade e violino (Aba de Inferência Estatística)
- **Teste 1 (pareado):** histograma com `marginal="box"`, sobrepondo
  Com Prompt vs. Sem Prompt, um gráfico por modelo.
- **Teste 2 (independente):** histograma sobrepondo a distribuição
  global do ChatGPT vs. Gemini.
- **ANOVA:** `px.violin` agrupado (X=Modelo, cor=Cenário), tornando a
  interação visualmente óbvia.

### 3. Expander "Ver tabela de dados" em todos os gráficos
Padronizado em toda a Aba 1, 2, 3, Paradoxo e Estatística — incluindo um
ajuste na função `plotar_grafico_dinamico()` (usada em ~10 gráficos) para
adicionar isso automaticamente, evitando repetir a lógica em cada
chamada.

### 4. Rastreabilidade do SIM Original em `4_busca_edicao.py`
As abas "Respostas de IA" e "Avaliações Qualitativas" agora fazem JOIN
com `consultas_sim` (a segunda via `respostas_ia` também) para trazer
`id_pesquisa` e `num_original_sim`, com essas colunas logo no início da
tabela.

### Teste realizado
Todas as 6 páginas + a geração real do Excel testadas contra o banco
real enviado pela pesquisadora. Confirmado que a contagem de referências
na Vitrine deixou de mostrar 0/0 (segue mostrando 0 reais/0 alucinadas
para o banco atual porque nenhuma referência real foi auditada ainda —
mas agora a lógica está correta e pronta para quando isso mudar).

**Nota:** por conta de uma reinicialização do ambiente de execução no
meio desta sessão, todo o trabalho desta versão foi refeito do zero a
partir do backup da v3.3 e re-testado integralmente contra o banco real
antes desta entrega.

## v3.5 — Fallback de Fisher, consistência de gráficos e paleta de cores global

### 1. Teste Exato de Fisher (fallback dinâmico) — Qui-quadrado
`calcular_qui_quadrado()` agora verifica automaticamente as frequências
esperadas. Se alguma for menor que 5:
- Agrupa o risco em tabela 2×2 ("Sem Risco" vs. "Com Risco" = Leve +
  Moderado + Grave, por correspondência de substring — robusto a
  variações futuras de texto).
- Executa `scipy.stats.fisher_exact` na tabela agrupada (em vez do
  qui-quadrado, que exigiria frequências ≥ 5).
- Exibe um `st.warning` explicando o agrupamento e o motivo.
- Caso hajam mais de 2 modelos (Fisher exato clássico exige 2×2),
  recalcula o qui-quadrado sobre a tabela já agrupada, com aviso
  específico.

Testado contra o banco real: a tabela Modelo × Risco realmente tem
frequências esperadas de 1 em algumas células — o fallback de Fisher é
acionado corretamente (`usou_fisher: True`, p = 0.4545 no caso real).

### 2. Consistência de seletores — "Tempo de espera do usuário"
Nova função `plotar_grafico_continuo()` (análoga à
`plotar_grafico_dinamico`, mas para variáveis numéricas contínuas), com
opções coerentes: **Histograma, Boxplot, Gráfico de Área, Tabela de
Dados**. Usada agora tanto no "Tempo de espera" quanto poderia ser
reaproveitada em qualquer outra variável contínua futura.

### 3. Paleta de Cores Global
Novo seletor `st.sidebar.selectbox("Paleta de Cores", ...)` com 5
opções: Padrão, Tons Pastéis, Vibrante, Monocromático Azul, Escala de
Cinza — mapeadas para `px.colors.qualitative`/`sequential` e aplicadas
via `color_discrete_sequence` em **todos os 14 gráficos Plotly** do
dashboard (incluindo os novos gráficos de densidade/violino da v3.4).

### Testes realizados
Todas as 6 páginas + as 5 opções de paleta + a exportação Excel
testadas contra o banco real da pesquisadora.

## v3.6 — Gráfico de barras agrupadas no Teste Qui-Quadrado/Fisher

Adicionado logo abaixo do p-valor e da tabela de contingência, na seção
"3. Qui-quadrado: Modelo × Risco de Dano Clínico" da Aba de Inferência
Estatística. Sempre renderizado, independentemente de o resultado ser
significativo ou não.

**Detalhe importante:** o gráfico visualiza a MESMA tabela efetivamente
usada no teste — a original (4 categorias de risco) quando o
qui-quadrado padrão é aplicado, ou a agrupada (Sem Risco vs. Com Risco)
quando o fallback de Fisher (v3.5) entra em ação. Isso evita que o
gráfico "conte uma história" diferente do p-valor exibido ao lado.
Comparação sempre por ChatGPT vs. Gemini, em barras agrupadas
(`barmode="group"`), com a paleta de cores global (v3.5) e o padrão de
"Ver tabela de dados" já usado nos demais gráficos do dashboard.

Testado nos dois cenários: com o banco real (aciona o fallback — gráfico
mostra Sem Risco/Com Risco) e com uma amostra sintética maior (não
aciona o fallback — gráfico mostra as 4 categorias originais).
