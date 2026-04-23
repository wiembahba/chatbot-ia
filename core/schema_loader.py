from config.database import get_connection

_SCHEMA_CACHE = None
_SCHEMA_COMPACT = None

def get_schema() -> str:
    """Retourne le schéma compressé pour le LLM."""
    global _SCHEMA_CACHE, _SCHEMA_COMPACT
    if _SCHEMA_COMPACT:
        return _SCHEMA_COMPACT

    conn = get_connection()
    cur = conn.cursor()
    table_defs = []

    # 1. Toutes les tables
    cur.execute("SHOW TABLES")
    tables = [list(t.values())[0] for t in cur.fetchall()]

    for table in tables:
        # 2. Colonnes
        cur.execute(f"DESCRIBE `{table}`")
        columns = cur.fetchall()
        cols = [col["Field"] for col in columns]

        # 3. Clés étrangères
        cur.execute(f"""
            SELECT COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME = '{table}'
              AND REFERENCED_TABLE_NAME IS NOT NULL
        """)
        fks = {fk['COLUMN_NAME']: f"{fk['REFERENCED_TABLE_NAME']}.{fk['REFERENCED_COLUMN_NAME']}"
               for fk in cur.fetchall()}

        # Format compact : table(col1, col2→ref, col3)
        col_parts = []
        for col in cols:
            if col in fks:
                col_parts.append(f"{col}→{fks[col]}")
            else:
                col_parts.append(col)

        table_defs.append(f"{table}({', '.join(col_parts)})")

    conn.close()

    rules = """
RÈGLES SQL:
- Nom personne: LOWER(TRIM(u.nom_complet)) LIKE LOWER('%nom%')
- Nom projet: LOWER(TRIM(p.nom_projet)) LIKE LOWER('%nom%')
- Tâches personne: JOIN taches t ON t.assigne_a = u.id
- Projets chef: JOIN projets p ON p.chef_projet_id = u.id
- Supprimés: t.deleted_at IS NULL / p.deleted_at IS NULL / e.deleted_at IS NULL
- Questions "terminé?": SELECT toutes tâches SANS filtrer par statut
- Aliases: u=users t=taches p=projets c=commentaires e=events ep=event_participants
- JAMAIS de sous-requête pour chercher par nom
- TOUJOURS utiliser LIKE avec % des deux côtés
"""

    _SCHEMA_COMPACT = "TABLES:\n" + "\n".join(table_defs) + "\n" + rules
    return _SCHEMA_COMPACT