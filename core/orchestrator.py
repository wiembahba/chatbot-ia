from core.schema_loader import get_schema
from core.sql_engine import clean_sql, validate, execute
from core.llm_client import call_llm
from datetime import date


# ─────────────────────────────────────────────
# 1. FORMATAGE DES RÉSULTATS
# ─────────────────────────────────────────────
def format_results(results: list) -> str:
    statut_map   = {"termine": "✅ Terminée", "en_cours": "🔄 En cours", "a_faire": "⏳ À faire"}
    priorite_map = {"haute": "🔴 Haute", "moyenne": "🟡 Moyenne", "faible": "🟢 Faible"}

    today = date.today()
    terminees = en_cours = a_faire = 0
    lines = []

    for i, r in enumerate(results, 1):
        statut_raw   = r.get("statut", "")
        priorite_raw = r.get("priorite", "")
        statut       = statut_map.get(statut_raw, statut_raw)
        priorite     = priorite_map.get(priorite_raw, priorite_raw)
        progression  = r.get("progression", "")
        titre        = (r.get("titre") or r.get("nom_projet") or r.get("nom_complet") or str(r)).strip()
        date_echeance = r.get("date_echeance") or r.get("date_fin_prevue")
        date_fin      = r.get("date_fin")      or r.get("date_fin_reelle")

        if statut_raw == "termine":   terminees += 1
        elif statut_raw == "en_cours": en_cours += 1
        elif statut_raw == "a_faire":  a_faire  += 1

        retard = ""
        if date_echeance and statut_raw != "termine":
            if isinstance(date_echeance, str):
                from datetime import datetime
                date_echeance = datetime.strptime(date_echeance, "%Y-%m-%d").date()
            if date_echeance < today:
                jours  = (today - date_echeance).days
                retard = f"\n   ⚠️  En retard de {jours} jours !"

        line = f"{i}. 🎯 {titre}"
        if statut_raw:    line += f"\n   - Statut     : {statut}"
        if priorite_raw:  line += f"\n   - Priorité   : {priorite}"
        if progression != "": line += f"\n   - Progression: {progression}%"
        if date_echeance: line += f"\n   - Échéance   : {date_echeance}"
        if date_fin:      line += f"\n   - Terminée le: {date_fin}"
        line += retard
        lines.append(line)

    total = len(results)
    summary_parts = []
    if terminees: summary_parts.append(f"{terminees} terminée(s) ✅")
    if en_cours:  summary_parts.append(f"{en_cours} en cours 🔄")
    if a_faire:   summary_parts.append(f"{a_faire} à faire ⏳")

    summary = ""
    if summary_parts:
        summary = f"\n\n📊 Sur {total} tâche(s) : " + ", ".join(summary_parts)
        if terminees == total:
            summary += "\n✅ Toutes les tâches sont terminées !"
        elif terminees == 0:
            summary += "\n❌ Aucune tâche n'est encore terminée."
        else:
            summary += f"\n⚠️ {en_cours + a_faire} tâche(s) restent à compléter."

    return "\n\n".join(lines) + summary


# ─────────────────────────────────────────────
# 2. GÉNÉRATION SQL ROBUSTE
# ─────────────────────────────────────────────
SQL_RULES = """
RÈGLES CRITIQUES — respecte-les absolument :

[SELECT]
  - Question sur taches  → SELECT t.titre, t.statut, t.priorite, t.progression, t.date_echeance, t.date_fin
  - Question sur projets → SELECT p.nom_projet, p.statut, p.priorite, p.progression, p.date_fin_prevue, p.date_fin_reelle
  - Question sur users   → SELECT u.nom_complet, u.role, u.email
  - JAMAIS "SELECT id" seul, JAMAIS "SELECT *"

[LIKE — mots-clés courts]
  - Décompose TOUJOURS en mots séparés avec AND LIKE
  - "création chatbot"           → LOWER(t.titre) LIKE '%creation%' AND LOWER(t.titre) LIKE '%chatbot%'
  - "plateforme rendez vous"     → LOWER(p.nom_projet) LIKE '%plateforme%' AND LOWER(p.nom_projet) LIKE '%rendez%'
  - JAMAIS LIKE sur phrase complète

[ENUM — valeurs exactes, sans accent]
  statut taches   : 'a_faire' | 'en_cours' | 'termine'
  statut projets  : 'en_attente' | 'en_cours' | 'termine' | 'annule' | 'en_pause'
  priorite        : 'faible' | 'moyenne' | 'haute'
  ⚠️  JAMAIS 'terminé', 'completed', 'done'

[SOFT DELETE]
  Ajouter toujours : AND t.deleted_at IS NULL  /  AND p.deleted_at IS NULL

[FILTRE STATUT]
  Ne filtre par statut QUE si la question le demande explicitement.
"""

def build_sql(message: str, schema: str, hint: str = "") -> str:
    prompt = f"""Tu es un générateur SQL expert pour MySQL.

{schema}

{SQL_RULES}

{hint}
Question : "{message}"

Réponds UNIQUEMENT avec le SQL SELECT, rien d'autre :"""
    return call_llm(prompt, max_tokens=300, timeout=120).strip()


# ─────────────────────────────────────────────
# 3. POINT D'ENTRÉE PRINCIPAL
# ─────────────────────────────────────────────
def chat(message: str, user: str = "", history: str = "") -> str:
    schema = get_schema()
    print(f"[DEBUG] Question: {message}")

    # ── Étape 1 : intention (DB ou général ?) ──────────────────
    intent_prompt = f"""Réponds UNIQUEMENT par OUI ou NON.
Cette question nécessite-t-elle de consulter une base de données de gestion de projets ?
(projets, tâches, utilisateurs, événements, notifications)

OUI : demande de données, statut, progression, liste, assignation, avancement, retard
NON : bonjour, merci, question théorique, conseil général

Question : "{message}"
OUI ou NON :"""

    intent = call_llm(intent_prompt, max_tokens=10, timeout=30).strip().upper()
    print(f"[DEBUG] Intent: {intent}")

    if "NON" in intent:
        return call_llm(
            f'Tu es un assistant de gestion de projets. Réponds en français à : "{message}"',
            max_tokens=300, timeout=60
        ).strip()

 
    # ── Étape 2 : génération SQL ───────────────────────────────
    sql = clean_sql(build_sql(message, schema))
    print(f"[DEBUG] SQL généré: {sql}")

    if not validate(sql):
        return "⚠️ Je n'ai pas pu générer une requête valide pour cette question."

    # ── Étape 3 : exécution ────────────────────────────────────
    results = execute(sql)
    count   = len(results) if isinstance(results, list) else 0
    print(f"[DEBUG] {count} ligne(s).")

    # ── Étape 4 : fallback si 0 résultat ──────────────────────
    if not results:
        print("[DEBUG] Fallback: relance avec mots-clés réduits...")
        hint = "HINT: La requête précédente n'a rien retourné. Utilise seulement 1-2 mots-clés LIKE très courts."
        sql2 = clean_sql(build_sql(message, schema, hint=hint))
        print(f"[DEBUG] Fallback SQL: {sql2}")
        if validate(sql2):
            results = execute(sql2)
            print(f"[DEBUG] Fallback {len(results) if isinstance(results, list) else 0} ligne(s).")

    if not results:
        return "❌ Aucune donnée trouvée. Vérifiez le nom du projet ou de la tâche."

    if isinstance(results, str) and "ERREUR" in results:
        return f"Erreur : {results}"

    # ── Étape 5 : formatage ────────────────────────────────────
    return format_results(results)