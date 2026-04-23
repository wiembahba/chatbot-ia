import re
import unicodedata
from config.database import get_connection
from core.llm_client import call_llm


def clean_sql(raw: str) -> str:
    raw = re.sub(r"```(?:sql)?", "", raw, flags=re.IGNORECASE).replace("```", "")
    
    match = re.search(r"(SELECT\s+.+)", raw, re.IGNORECASE | re.DOTALL)
    if not match:
        return ""  # ← retourne string vide au lieu de None
    raw = match.group(1).strip()

    if ";" in raw:
        raw = raw[:raw.index(";")].strip()

    has_taches  = bool(re.search(r'\btaches\b\s+t\b', raw, re.IGNORECASE))
    has_projets = bool(re.search(r'\bprojets\b\s+p\b', raw, re.IGNORECASE))
    # 6. Ajouter % manquants dans tous les LIKE 'valeur' sans wildcards
    def fix_like_wildcards(m):
        val = m.group(1)
        if not val.startswith('%') and not val.endswith('%'):
            return f"LIKE '%{val}%'"
        return m.group(0)

    raw = re.sub(r"LIKE\s+'([^%'][^']*[^%']|[^%'])'", fix_like_wildcards, raw, flags=re.IGNORECASE)

    def fix_deleted(m):
        condition = "IS NULL" if "IS NULL" in m.group(0).upper() else "IS NOT NULL"
        parts = []
        if has_taches:  parts.append(f"t.deleted_at {condition}")
        if has_projets: parts.append(f"p.deleted_at {condition}")
        if not parts:   parts.append(f"u.deleted_at {condition}")
        return " AND ".join(parts)

    raw = re.sub(r'(?<!\w\.)deleted_at\s+IS\s+(?:NOT\s+)?NULL', fix_deleted, raw, flags=re.IGNORECASE)

    def normalize_like(m):
        col = m.group(1)
        val = m.group(2).strip().strip('%').lower()
        return f"LOWER(TRIM({col})) LIKE LOWER('%{val}%')"

    raw = re.sub(r"(\w+\.nom_complet)\s*=\s*'([^']+)'", normalize_like, raw)
    raw = re.sub(r"(\w+\.nom_complet)\s+LIKE\s+(?:LOWER\()?'([^']+)'(?:\))?", normalize_like, raw, flags=re.IGNORECASE)

    return raw

def normalize_like(m):
    col = m.group(1)
    val = m.group(2).strip().strip('%').strip()
    # Garder la valeur telle quelle, juste mettre en minuscule
    val_clean = val.lower()
    return f"LOWER(TRIM({col})) LIKE LOWER('%{val_clean}%')"


def generate_sql(question: str, schema: str) -> str:
    prompt = f"""You are a SQL expert. Generate ONLY a valid MySQL SELECT statement.
Do NOT explain. Do NOT add comments. Output SQL only.

Schema:
{schema}

Rules:
- For person names: LOWER(TRIM(u.nom_complet)) LIKE LOWER('%name%')
- For tasks of a person: JOIN taches t ON t.assigne_a = u.id
- Always add: t.deleted_at IS NULL

Question: {question}

SQL SELECT (one line, no explanation):"""
    
    raw = call_llm(prompt, max_tokens=200, timeout=100)
    print(f"[DEBUG] LLM raw response: {raw}")  # ← باش تشوف شنو يرجع
    return clean_sql(raw)


def validate(sql: str) -> bool:
    if not sql or "ERREUR" in sql:
        return False
    bad_patterns = [r'\bINSERT\b', r'\bUPDATE\b', r'\bDELETE\b', r'\bDROP\b', r'\bALTER\b', r'\bCREATE\b']
    sql_upper = sql.upper()
    for pattern in bad_patterns:
        if re.search(pattern, sql_upper):
            return False
    return sql_upper.strip().startswith("SELECT")


def execute(sql: str):
    try:
        conn = get_connection()
        cur = conn.cursor()
        print(f"[DEBUG] Exécution SQL:\n{sql}")
        cur.execute(sql)
        rows = cur.fetchall()
        conn.close()
        if not rows:
            print("[DEBUG] Aucune ligne retournée.")
            return []
        print(f"[DEBUG] {len(rows)} ligne(s) retournée(s).")
        return list(rows)
    except Exception as e:
        print(f"[DEBUG] Erreur SQL: {e}")
        return f"ERREUR SQL: {str(e)}"