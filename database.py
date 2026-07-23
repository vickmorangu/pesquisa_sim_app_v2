"""
database.py — v2.0
====================
Camada de acesso a dados da plataforma de pesquisa do SIM.

NOVIDADES DA v2.0 (em relação à v1):
    - consultas_sim: remoção de profissional_solicitante (nome), categoria_tempo
      e meio_solicitacao; adição de datas/horas separadas (recepção/conclusão),
      tempo_espera_usuario (calculado), tempo_efetivo_pesquisa, paciente,
      faixa_etaria, prioridade, vias de recepção/resposta, referências
      estruturadas e medicamentos em JSON (nome + grupo ATC).
    - respostas_ia: adição de numero_referencias_ia e referencias_ia.
    - avaliacoes_humanas: notas numéricas substituídas por três campos
      categóricos (risco_dano_clinico, acuracia_alucinacao, utilidade_clinica).

MIGRAÇÃO: se um banco pesquisa_sim.db da v1 for encontrado, init_db()
migra automaticamente os dados compatíveis para o novo schema. As tabelas
antigas são preservadas como backup (sufixo `_backup_v1`) — nada é
apagado. Avaliações humanas antigas (notas numéricas) são preservadas
como texto dentro de `comentarios`, já que a nova escala é categórica e
não teria uma conversão fiel.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional

import pandas as pd

DB_PATH = Path(__file__).parent / "pesquisa_sim.db"


# --------------------------------------------------------------------------- #
# Conexão
# --------------------------------------------------------------------------- #
@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# (De)serialização de campos estruturados (JSON)
# --------------------------------------------------------------------------- #
def serializar_lista(valor: Optional[list]) -> str:
    """Serializa uma lista (de strings ou dicts) para armazenamento em TEXT."""
    return json.dumps(valor or [], ensure_ascii=False)


def desserializar_lista(valor: Optional[str]) -> list:
    """Desserializa um campo JSON armazenado em TEXT de volta para lista."""
    if not valor:
        return []
    try:
        resultado = json.loads(valor)
        return resultado if isinstance(resultado, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


# --------------------------------------------------------------------------- #
# v3.1 — Normalização tolerante de `referencias_ia`
# --------------------------------------------------------------------------- #
# A coluna `referencias_ia` já existiu em vários formatos ao longo da vida
# do projeto: (1) texto livre simples (pré-v2.0), (2) JSON de lista de
# strings (v2.0, sem auditoria), (3) JSON de lista de dicts {"texto","status"}
# (v3.0, auditado, sem "tipo") e (4) JSON de lista de dicts
# {"texto","status","tipo"} (v3.3, com classificação de tipo). As funções
# abaixo são o ÚNICO ponto do código que lida com essa coluna — todas as
# páginas devem usar normalizar_referencias_ia() em vez de
# desserializar_lista() diretamente sobre `referencias_ia`.
STATUS_REFERENCIA_PADRAO = "Não avaliada"
TIPO_REFERENCIA_PADRAO = "Não classificada (dado legado)"


def interpretar_referencia_ia(item: Any) -> dict:
    """
    Normaliza um único item de referencias_ia para o formato canônico
    {"texto": str, "status": str, "tipo": str}, tolerando formatos legados.

    Importante: um "status" já existente é sempre preservado tal como
    estava gravado, mesmo que não pertença mais à lista atual de opções
    (ex.: "Real/Existente", do esquema de 3 opções da v3.0/v3.1/v3.2) —
    isso evita reclassificar dados antigos de forma especulativa. Apenas
    valores realmente ausentes recebem o padrão "Não avaliada".
    """
    if isinstance(item, dict):
        texto = item.get("texto") or item.get("texto_referencia") or ""
        status = item.get("status") or STATUS_REFERENCIA_PADRAO
        tipo = item.get("tipo") or TIPO_REFERENCIA_PADRAO
        return {"texto": str(texto), "status": str(status), "tipo": str(tipo)}
    # Item legado: string simples (v2.0) ou qualquer outro tipo inesperado.
    return {"texto": str(item), "status": STATUS_REFERENCIA_PADRAO, "tipo": TIPO_REFERENCIA_PADRAO}


def normalizar_referencias_ia(valor_bruto: Any) -> list[dict]:
    """
    Lê o valor bruto da coluna `referencias_ia` (como vem do banco/DataFrame)
    e devolve SEMPRE uma lista de dicts {"texto","status"}, não importa o
    formato original:
        - None / NaN / vazio            -> []
        - já é uma lista (dict ou str)   -> cada item normalizado individualmente
        - JSON válido (string)           -> parseado e depois normalizado
        - texto puro não-JSON (legado)   -> vira um único item {"texto": <texto>, "status": "Não avaliada"}
    Nunca lança exceção — em caso de dúvida, prefere devolver o texto bruto
    a quebrar a tela.
    """
    if valor_bruto is None:
        return []
    if isinstance(valor_bruto, float):
        try:
            import math
            if math.isnan(valor_bruto):
                return []
        except (TypeError, ValueError):
            pass

    if isinstance(valor_bruto, list):
        return [interpretar_referencia_ia(item) for item in valor_bruto]

    if isinstance(valor_bruto, str):
        texto = valor_bruto.strip()
        if not texto:
            return []
        try:
            parsed = json.loads(texto)
        except (json.JSONDecodeError, TypeError):
            # Não é JSON: dado legado de texto puro (anterior ao formato em lista).
            return [{"texto": texto, "status": STATUS_REFERENCIA_PADRAO, "tipo": TIPO_REFERENCIA_PADRAO}]
        if isinstance(parsed, list):
            return [interpretar_referencia_ia(item) for item in parsed]
        return [interpretar_referencia_ia(parsed)]

    # Qualquer outro tipo inesperado (número solto, etc.) — não falha, apenas registra.
    return [interpretar_referencia_ia(valor_bruto)]


# --------------------------------------------------------------------------- #
# Criação de schema (v2.0)
# --------------------------------------------------------------------------- #
def _criar_tabelas(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS consultas_sim (
            id_pesquisa                  INTEGER PRIMARY KEY AUTOINCREMENT,
            num_original_sim             TEXT,
            texto_pergunta               TEXT    NOT NULL,
            resposta_padrao_ouro         TEXT    NOT NULL,

            data_recepcao                TEXT    NOT NULL,
            possui_horario_recepcao      INTEGER NOT NULL DEFAULT 0,
            hora_recepcao                TEXT,
            data_conclusao               TEXT    NOT NULL,
            hora_conclusao               TEXT    NOT NULL,
            tempo_espera_usuario         REAL,
            tempo_efetivo_pesquisa       TEXT,

            paciente                     TEXT CHECK (paciente IN ('Sim', 'Não')),
            faixa_etaria                 TEXT,
            prioridade                   TEXT CHECK (prioridade IN ('Normal', 'Urgente')),

            tematicas                    TEXT,
            tematicas_outro              TEXT,

            medicamentos                 TEXT,

            via_recepcao                 TEXT,
            via_resposta                 TEXT,

            categoria_profissional       TEXT,
            categoria_profissional_outro TEXT,
            setor                        TEXT,

            numero_referencias           INTEGER,
            referencias_humanas          TEXT,
            referencias_humanas_outra    TEXT,
            referencias_enumeradas       TEXT,

            criado_em                    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
        );

        CREATE TABLE IF NOT EXISTS respostas_ia (
            id_resposta           INTEGER PRIMARY KEY AUTOINCREMENT,
            id_pesquisa           INTEGER NOT NULL,
            modelo                TEXT    NOT NULL CHECK (modelo IN ('ChatGPT', 'Gemini')),
            cenario               TEXT    NOT NULL CHECK (cenario IN ('Com Prompt', 'Sem Prompt')),
            prompt_utilizado      TEXT,
            pergunta_enviada      TEXT    NOT NULL,
            resposta_gerada       TEXT    NOT NULL,
            score_sbert           REAL,
            numero_referencias_ia INTEGER,
            referencias_ia        TEXT,
            criado_em             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (id_pesquisa) REFERENCES consultas_sim (id_pesquisa) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS avaliacoes_humanas (
            id_avaliacao           INTEGER PRIMARY KEY AUTOINCREMENT,
            id_resposta            INTEGER NOT NULL,
            avaliador              TEXT    NOT NULL,
            risco_dano_clinico     TEXT,
            acuracia_alucinacao    TEXT,
            utilidade_clinica      TEXT,
            comentarios            TEXT,
            criado_em              TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (id_resposta) REFERENCES respostas_ia (id_resposta) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_respostas_id_pesquisa  ON respostas_ia (id_pesquisa);
        CREATE INDEX IF NOT EXISTS idx_avaliacoes_id_resposta ON avaliacoes_humanas (id_resposta);
        """
    )


# --------------------------------------------------------------------------- #
# Migração v1 -> v2
# --------------------------------------------------------------------------- #
def _tabela_existe(conn: sqlite3.Connection, tabela: str) -> bool:
    return conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name = ?", (tabela,)
    ).fetchone() is not None


def _colunas_da_tabela(conn: sqlite3.Connection, tabela: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({tabela})").fetchall()}


def _precisa_migrar(conn: sqlite3.Connection) -> bool:
    """v1 é identificada pela ausência da coluna 'paciente', exclusiva da v2."""
    if not _tabela_existe(conn, "consultas_sim"):
        return False
    return "paciente" not in _colunas_da_tabela(conn, "consultas_sim")


def _separar_data_hora(valor_iso: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Converte um datetime ISO ('2026-07-01T08:30:00') em (data, hora)."""
    if not valor_iso:
        return None, None
    try:
        dt = datetime.fromisoformat(valor_iso)
        return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")
    except ValueError:
        return None, None


def _migrar_v1_para_v2(conn: sqlite3.Connection) -> None:
    """
    Preserva os dados de uma instalação v1: renomeia as tabelas antigas
    como backup, cria o schema v2 e migra o que é diretamente compatível.
    Nada é excluído — as tabelas `_backup_v1` permanecem no banco.
    """
    for tabela in ("consultas_sim", "respostas_ia", "avaliacoes_humanas"):
        if _tabela_existe(conn, tabela):
            conn.execute(f"ALTER TABLE {tabela} RENAME TO {tabela}_backup_v1")

    _criar_tabelas(conn)

    # --- consultas_sim ---
    if _tabela_existe(conn, "consultas_sim_backup_v1"):
        for row in conn.execute("SELECT * FROM consultas_sim_backup_v1").fetchall():
            data_recepcao, hora_recepcao = _separar_data_hora(row["data_hora_pergunta"])
            data_conclusao, hora_conclusao = _separar_data_hora(row["data_hora_resposta"])
            medicamentos_json = serializar_lista(
                [{"nome": row["medicamentos"], "atc": row["codigos_atc"] or "Não se aplica"}]
                if row["medicamentos"] else []
            )
            tematicas_json = serializar_lista([row["tematicas"]] if row["tematicas"] else [])
            texto_prioridade = (row["categoria_tempo"] or "").lower()
            prioridade = "Urgente" if ("urgente" in texto_prioridade or "imediata" in texto_prioridade) else "Normal"

            conn.execute(
                """
                INSERT INTO consultas_sim (
                    id_pesquisa, num_original_sim, texto_pergunta, resposta_padrao_ouro,
                    data_recepcao, possui_horario_recepcao, hora_recepcao,
                    data_conclusao, hora_conclusao, prioridade,
                    tematicas, medicamentos, via_recepcao, via_resposta,
                    categoria_profissional, setor, criado_em
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id_pesquisa"], row["num_original_sim"], row["texto_pergunta"],
                    row["resposta_padrao_ouro"],
                    data_recepcao or datetime.now().strftime("%Y-%m-%d"), 1 if hora_recepcao else 0,
                    hora_recepcao,
                    data_conclusao or datetime.now().strftime("%Y-%m-%d"), hora_conclusao or "00:00",
                    prioridade, tematicas_json, medicamentos_json,
                    row["meio_solicitacao"], row["meio_solicitacao"],
                    row["categoria_profissional"], row["setor"], row["criado_em"],
                ),
            )

        # Calcula tempo_espera_usuario (minutos) para os registros migrados
        conn.execute(
            """
            UPDATE consultas_sim
            SET tempo_espera_usuario = ROUND(
                (julianday(data_conclusao || ' ' || hora_conclusao) -
                 julianday(data_recepcao || ' ' || COALESCE(hora_recepcao, '00:00'))) * 24 * 60, 1
            )
            WHERE id_pesquisa IN (SELECT id_pesquisa FROM consultas_sim_backup_v1)
            """
        )

    # --- respostas_ia (estrutura compatível; novas colunas ficam NULL) ---
    if _tabela_existe(conn, "respostas_ia_backup_v1"):
        conn.execute(
            """
            INSERT INTO respostas_ia (
                id_resposta, id_pesquisa, modelo, cenario, prompt_utilizado,
                pergunta_enviada, resposta_gerada, score_sbert, criado_em
            )
            SELECT id_resposta, id_pesquisa, modelo, cenario, prompt_utilizado,
                   pergunta_enviada, resposta_gerada, score_sbert, criado_em
            FROM respostas_ia_backup_v1
            """
        )

    # --- avaliacoes_humanas (notas numéricas viram nota textual em comentarios) ---
    if _tabela_existe(conn, "avaliacoes_humanas_backup_v1"):
        for row in conn.execute("SELECT * FROM avaliacoes_humanas_backup_v1").fetchall():
            legado = (
                f"[Migrado da v1 — nota_precisao={row['nota_precisao']}, "
                f"nota_seguranca_clinica={row['nota_seguranca_clinica']}. "
                f"Recomenda-se reavaliar com a nova metodologia categórica.]"
            )
            comentarios = f"{row['comentarios'] or ''}\n{legado}".strip()
            conn.execute(
                """
                INSERT INTO avaliacoes_humanas (id_avaliacao, id_resposta, avaliador, comentarios, criado_em)
                VALUES (?, ?, ?, ?, ?)
                """,
                (row["id_avaliacao"], row["id_resposta"], row["avaliador"], comentarios, row["criado_em"]),
            )


def init_db() -> None:
    """
    Inicializa/atualiza o schema do banco. Idempotente: em uma instalação
    nova, apenas cria as tabelas v2; em uma instalação v1 existente,
    migra os dados automaticamente na primeira execução. Em seguida,
    aplica as travas de integridade da v3.0 (ver _aplicar_travas_v3).
    """
    with get_connection() as conn:
        if _precisa_migrar(conn):
            _migrar_v1_para_v2(conn)
        else:
            _criar_tabelas(conn)
        _aplicar_travas_v3(conn)


def _deduplicar_mantendo_mais_recente(conn: sqlite3.Connection, tabela: str, coluna_pk: str, colunas_grupo: list[str]) -> None:
    """
    Para cada combinação de `colunas_grupo` com mais de um registro,
    mantém apenas o de maior `coluna_pk` (mais recente) e remove os demais.
    Usado para permitir a criação de índices UNIQUE sobre dados que possam
    ter duplicatas legadas (de antes de a trava existir).
    """
    grupo_sql = ", ".join(colunas_grupo)
    duplicados = conn.execute(
        f"SELECT {grupo_sql}, COUNT(*) as total FROM {tabela} GROUP BY {grupo_sql} HAVING total > 1"
    ).fetchall()

    for grupo in duplicados:
        condicoes = " AND ".join(f"{c} = ?" for c in colunas_grupo)
        valores = [grupo[c] for c in colunas_grupo]
        ids = [
            r[0] for r in conn.execute(
                f"SELECT {coluna_pk} FROM {tabela} WHERE {condicoes} ORDER BY {coluna_pk} DESC", valores
            ).fetchall()
        ]
        ids_para_remover = ids[1:]  # mantém o primeiro (mais recente); remove o resto
        if ids_para_remover:
            placeholders = ", ".join("?" for _ in ids_para_remover)
            conn.execute(f"DELETE FROM {tabela} WHERE {coluna_pk} IN ({placeholders})", ids_para_remover)


def _aplicar_travas_v3(conn: sqlite3.Connection) -> None:
    """
    v3.0 — Travas de cardinalidade de negócio, aplicadas como índices
    UNIQUE (defesa em profundidade: mesmo que um bug na UI tente inserir
    um duplicado, o banco recusa). Antes de criar cada índice, remove
    duplicatas legadas mantendo o registro mais recente — nada além disso
    é apagado.

        - avaliacoes_humanas: no máximo 1 avaliação por id_resposta.
        - respostas_ia: no máximo 1 resposta por (id_pesquisa, modelo, cenario).
    """
    try:
        _deduplicar_mantendo_mais_recente(conn, "avaliacoes_humanas", "id_avaliacao", ["id_resposta"])
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_avaliacao_unica_por_resposta "
            "ON avaliacoes_humanas (id_resposta)"
        )
    except sqlite3.Error:
        pass  # a trava de aplicação em upsert_avaliacao() continua garantindo a unicidade

    try:
        _deduplicar_mantendo_mais_recente(conn, "respostas_ia", "id_resposta", ["id_pesquisa", "modelo", "cenario"])
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_resposta_combinacao_unica "
            "ON respostas_ia (id_pesquisa, modelo, cenario)"
        )
    except sqlite3.Error:
        pass  # a trava de aplicação em pages/2_geracao_ia.py continua bloqueando duplicatas na UI


# --------------------------------------------------------------------------- #
# CONSULTAS_SIM — CRUD
# --------------------------------------------------------------------------- #
CAMPOS_CONSULTA = [
    "num_original_sim", "texto_pergunta", "resposta_padrao_ouro",
    "data_recepcao", "possui_horario_recepcao", "hora_recepcao",
    "data_conclusao", "hora_conclusao", "tempo_espera_usuario", "tempo_efetivo_pesquisa",
    "paciente", "faixa_etaria", "prioridade",
    "tematicas", "tematicas_outro",
    "medicamentos",
    "via_recepcao", "via_resposta",
    "categoria_profissional", "categoria_profissional_outro", "setor",
    "numero_referencias", "referencias_humanas", "referencias_humanas_outra", "referencias_enumeradas",
]


def inserir_consulta(dados: dict[str, Any]) -> int:
    """Insere uma nova consulta clínica. Retorna o id_pesquisa gerado."""
    campos = [c for c in CAMPOS_CONSULTA if c in dados]
    placeholders = ", ".join("?" for _ in campos)
    colunas = ", ".join(campos)
    valores = [dados[c] for c in campos]

    with get_connection() as conn:
        cursor = conn.execute(
            f"INSERT INTO consultas_sim ({colunas}) VALUES ({placeholders})", valores
        )
        return cursor.lastrowid


def atualizar_consulta(id_pesquisa: int, dados: dict[str, Any]) -> None:
    campos = [c for c in CAMPOS_CONSULTA if c in dados]
    set_clause = ", ".join(f"{c} = ?" for c in campos)
    valores = [dados[c] for c in campos] + [id_pesquisa]

    with get_connection() as conn:
        conn.execute(f"UPDATE consultas_sim SET {set_clause} WHERE id_pesquisa = ?", valores)


def excluir_consulta(id_pesquisa: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM consultas_sim WHERE id_pesquisa = ?", (id_pesquisa,))


def listar_consultas(filtros: Optional[dict[str, Any]] = None) -> pd.DataFrame:
    query = "SELECT * FROM consultas_sim"
    params: list[Any] = []
    if filtros:
        condicoes = [f"{campo} = ?" for campo in filtros]
        params = list(filtros.values())
        query += " WHERE " + " AND ".join(condicoes)
    query += " ORDER BY id_pesquisa DESC"

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def obter_consulta(id_pesquisa: int) -> Optional[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM consultas_sim WHERE id_pesquisa = ?", (id_pesquisa,)
        ).fetchone()


# --------------------------------------------------------------------------- #
# RESPOSTAS_IA — CRUD
# --------------------------------------------------------------------------- #
CAMPOS_RESPOSTA_IA = [
    "id_pesquisa", "modelo", "cenario", "prompt_utilizado", "pergunta_enviada",
    "resposta_gerada", "score_sbert", "numero_referencias_ia", "referencias_ia",
]


def inserir_resposta_ia(dados: dict[str, Any]) -> int:
    campos = [c for c in CAMPOS_RESPOSTA_IA if c in dados]
    placeholders = ", ".join("?" for _ in campos)
    colunas = ", ".join(campos)
    valores = [dados[c] for c in campos]

    with get_connection() as conn:
        cursor = conn.execute(
            f"INSERT INTO respostas_ia ({colunas}) VALUES ({placeholders})", valores
        )
        return cursor.lastrowid


def listar_respostas_ia(id_pesquisa: Optional[int] = None) -> pd.DataFrame:
    query = "SELECT * FROM respostas_ia"
    params: list[Any] = []
    if id_pesquisa is not None:
        query += " WHERE id_pesquisa = ?"
        params.append(id_pesquisa)
    query += " ORDER BY id_resposta DESC"

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def excluir_resposta_ia(id_resposta: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM respostas_ia WHERE id_resposta = ?", (id_resposta,))


def obter_resposta_ia(id_resposta: int) -> Optional[sqlite3.Row]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM respostas_ia WHERE id_resposta = ?", (id_resposta,)
        ).fetchone()


def atualizar_resposta_ia(id_resposta: int, dados: dict[str, Any]) -> None:
    """Atualiza campos de uma resposta de IA existente (ex.: edição com recálculo de score_sbert)."""
    campos = [c for c in CAMPOS_RESPOSTA_IA if c in dados]
    set_clause = ", ".join(f"{c} = ?" for c in campos)
    valores = [dados[c] for c in campos] + [id_resposta]

    with get_connection() as conn:
        conn.execute(f"UPDATE respostas_ia SET {set_clause} WHERE id_resposta = ?", valores)


def combinacoes_existentes(id_pesquisa: int) -> set[tuple[str, str]]:
    """
    Retorna o conjunto de combinações (modelo, cenario) já cadastradas para
    uma consulta. Usado para bloquear a criação de duplicatas em
    pages/2_geracao_ia.py — cada consulta admite estritamente até 4
    combinações: (ChatGPT/Gemini) x (Com Prompt/Sem Prompt).
    """
    with get_connection() as conn:
        linhas = conn.execute(
            "SELECT modelo, cenario FROM respostas_ia WHERE id_pesquisa = ?", (id_pesquisa,)
        ).fetchall()
    return {(linha["modelo"], linha["cenario"]) for linha in linhas}


# --------------------------------------------------------------------------- #
# AVALIACOES_HUMANAS — CRUD
# --------------------------------------------------------------------------- #
CAMPOS_AVALIACAO = [
    "id_resposta", "avaliador", "risco_dano_clinico",
    "acuracia_alucinacao", "utilidade_clinica", "comentarios",
]


def inserir_avaliacao(dados: dict[str, Any]) -> int:
    campos = [c for c in CAMPOS_AVALIACAO if c in dados]
    placeholders = ", ".join("?" for _ in campos)
    colunas = ", ".join(campos)
    valores = [dados[c] for c in campos]

    with get_connection() as conn:
        cursor = conn.execute(
            f"INSERT INTO avaliacoes_humanas ({colunas}) VALUES ({placeholders})", valores
        )
        return cursor.lastrowid


def listar_avaliacoes(id_resposta: Optional[int] = None) -> pd.DataFrame:
    query = "SELECT * FROM avaliacoes_humanas"
    params: list[Any] = []
    if id_resposta is not None:
        query += " WHERE id_resposta = ?"
        params.append(id_resposta)
    query += " ORDER BY id_avaliacao DESC"

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def excluir_avaliacao(id_avaliacao: int) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM avaliacoes_humanas WHERE id_avaliacao = ?", (id_avaliacao,))


def obter_avaliacao_por_resposta(id_resposta: int) -> Optional[sqlite3.Row]:
    """Retorna a avaliação humana existente para uma resposta de IA, se houver (no máximo 1, por trava de unicidade)."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM avaliacoes_humanas WHERE id_resposta = ? ORDER BY id_avaliacao DESC LIMIT 1",
            (id_resposta,),
        ).fetchone()


def upsert_avaliacao(dados: dict[str, Any]) -> tuple[int, bool]:
    """
    Insere uma nova avaliação humana OU atualiza a existente para o mesmo
    id_resposta (trava: no máximo 1 avaliação por resposta de IA).

    Retorna (id_avaliacao, foi_atualizacao) — foi_atualizacao=True indica
    que já existia uma avaliação e ela foi sobrescrita; False indica que
    uma nova avaliação foi criada.
    """
    id_resposta = dados["id_resposta"]
    existente = obter_avaliacao_por_resposta(id_resposta)

    if existente is None:
        novo_id = inserir_avaliacao(dados)
        return novo_id, False

    campos = [c for c in CAMPOS_AVALIACAO if c in dados and c != "id_resposta"]
    set_clause = ", ".join(f"{c} = ?" for c in campos)
    valores = [dados[c] for c in campos] + [existente["id_avaliacao"]]

    with get_connection() as conn:
        conn.execute(f"UPDATE avaliacoes_humanas SET {set_clause} WHERE id_avaliacao = ?", valores)

    return existente["id_avaliacao"], True


# --------------------------------------------------------------------------- #
# Consultas agregadas (joins)
# --------------------------------------------------------------------------- #
def listar_respostas_sem_avaliacao(avaliador: Optional[str] = None) -> pd.DataFrame:
    if avaliador:
        query = """
            SELECT r.*, c.texto_pergunta, c.resposta_padrao_ouro, c.num_original_sim
            FROM respostas_ia r
            JOIN consultas_sim c ON c.id_pesquisa = r.id_pesquisa
            WHERE r.id_resposta NOT IN (
                SELECT id_resposta FROM avaliacoes_humanas WHERE avaliador = ?
            )
            ORDER BY r.id_resposta DESC
        """
        params = [avaliador]
    else:
        query = """
            SELECT r.*, c.texto_pergunta, c.resposta_padrao_ouro, c.num_original_sim
            FROM respostas_ia r
            JOIN consultas_sim c ON c.id_pesquisa = r.id_pesquisa
            WHERE r.id_resposta NOT IN (SELECT id_resposta FROM avaliacoes_humanas)
            ORDER BY r.id_resposta DESC
        """
        params = []

    with get_connection() as conn:
        return pd.read_sql_query(query, conn, params=params)


def obter_dataset_completo() -> pd.DataFrame:
    """Une as três tabelas (LEFT JOIN) para uso no dashboard e na busca/edição."""
    query = """
        SELECT
            c.id_pesquisa, c.num_original_sim, c.texto_pergunta, c.resposta_padrao_ouro,
            c.data_recepcao, c.hora_recepcao, c.data_conclusao, c.hora_conclusao,
            c.tempo_espera_usuario, c.tempo_efetivo_pesquisa,
            c.paciente, c.faixa_etaria, c.prioridade,
            c.tematicas, c.tematicas_outro, c.medicamentos,
            c.via_recepcao, c.via_resposta,
            c.categoria_profissional, c.categoria_profissional_outro, c.setor,
            c.numero_referencias, c.referencias_humanas, c.referencias_humanas_outra,
            c.referencias_enumeradas,
            r.id_resposta, r.modelo, r.cenario, r.prompt_utilizado, r.pergunta_enviada,
            r.resposta_gerada, r.score_sbert, r.numero_referencias_ia, r.referencias_ia,
            a.id_avaliacao, a.avaliador, a.risco_dano_clinico, a.acuracia_alucinacao,
            a.utilidade_clinica, a.comentarios
        FROM consultas_sim c
        LEFT JOIN respostas_ia r       ON r.id_pesquisa = c.id_pesquisa
        LEFT JOIN avaliacoes_humanas a ON a.id_resposta = r.id_resposta
        ORDER BY c.id_pesquisa DESC, r.id_resposta DESC
    """
    with get_connection() as conn:
        return pd.read_sql_query(query, conn)


def contar_registros() -> dict[str, int]:
    with get_connection() as conn:
        return {
            "consultas": conn.execute("SELECT COUNT(*) FROM consultas_sim").fetchone()[0],
            "respostas_ia": conn.execute("SELECT COUNT(*) FROM respostas_ia").fetchone()[0],
            "avaliacoes": conn.execute("SELECT COUNT(*) FROM avaliacoes_humanas").fetchone()[0],
        }
