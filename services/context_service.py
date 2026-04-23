"""
services/context_service.py
============================
Construit le contexte de données à injecter dans le prompt du LLM.

Le principe est simple :
1. On reçoit l'intention détectée + les filtres de rôle
2. On exécute la ou les requêtes SQL adaptées
3. On formate le résultat en texte structuré lisible par le LLM

Le LLM ne se connecte JAMAIS à la base directement.
Il reçoit des données déjà récupérées sous forme de texte.
Cela garantit la sécurité et évite les injections SQL.
"""

from datetime import date
from config.database import get_connection
from services.role_filter import get_sql_filters


def build_context(
    intent: str,
    user_id: int,
    role: str,
    project_name: str | None = None,
    user_name: str | None = None,
) -> str:
    """
    Construit le contexte textuel à injecter dans le prompt LLM.

    Retourne une chaîne formatée décrivant les données pertinentes.
    Si une erreur survient, retourne un message d'erreur clair.
    """
    filters = get_sql_filters(user_id, role)

    try:
        if intent == "liste_projets":
            return _get_projets_list(filters)

        elif intent == "avancement_projet":
            return _get_avancement(filters, project_name)

        elif intent == "taches_retard":
            return _get_taches_retard(filters)

        elif intent == "liste_taches":
            return _get_taches_list(filters, user_id)

        elif intent == "charge_employe":
            return _get_charge_employe(filters, user_name)

        elif intent == "deadline_tache":
            return _get_deadlines(filters)

        elif intent == "risques":
            return _get_risques(filters)

        elif intent == "statistiques":
            return _get_statistiques(filters, project_name)

        elif intent == "notifications":
            return _get_notifications(user_id)

        else:
            # Pour les questions générales, on donne un résumé global
            return _get_resume_global(filters, user_id)

    except Exception as e:
        return f"[ERREUR_BD] Impossible de récupérer les données : {str(e)}"


# ================================================================
#  Fonctions privées — chacune correspond à un intent
# ================================================================

def _get_projets_list(filters: dict) -> str:
    """Liste tous les projets accessibles."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    p.id,
                    p.nom_projet,
                    p.statut,
                    p.priorite,
                    p.progression,
                    p.date_debut,
                    p.date_fin_prevue,
                    CONCAT(u.nom_complet, ' ', COALESCE(u.prenom, '')) AS chef_nom,
                    COUNT(t.id) AS nb_taches
                FROM projets p
                LEFT JOIN users u ON u.id = p.chef_projet_id
                LEFT JOIN taches t ON t.projet_id = p.id AND t.deleted_at IS NULL
                WHERE {filters['projet_where']}
                GROUP BY p.id
                ORDER BY p.priorite DESC, p.date_fin_prevue ASC
            """)
            projets = cur.fetchall()
    finally:
        conn.close()

    if not projets:
        return "Aucun projet trouvé pour cet utilisateur."

    lines = [f"LISTE DES PROJETS ({len(projets)} projets) :"]
    for p in projets:
        lines.append(
            f"- [{p['statut'].upper()}] {p['nom_projet']} | "
            f"Avancement : {p['progression']}% | "
            f"Priorité : {p['priorite']} | "
            f"Échéance : {p['date_fin_prevue']} | "
            f"Chef : {p['chef_nom'].strip() or 'Non assigné'} | "
            f"{p['nb_taches']} tâche(s)"
        )
    return "\n".join(lines)


def _get_avancement(filters: dict, project_name: str | None) -> str:
    """Avancement d'un ou plusieurs projets."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            extra = ""
            if project_name:
                extra = f"AND LOWER(p.nom_projet) LIKE '%{project_name.lower()}%'"

            cur.execute(f"""
                SELECT
                    p.nom_projet,
                    p.progression,
                    p.statut,
                    p.date_fin_prevue,
                    COUNT(t.id) AS nb_total,
                    SUM(CASE WHEN t.statut = 'termine' THEN 1 ELSE 0 END) AS nb_termine,
                    SUM(CASE WHEN t.statut = 'en_cours' THEN 1 ELSE 0 END) AS nb_en_cours,
                    SUM(CASE WHEN t.statut = 'a_faire' THEN 1 ELSE 0 END) AS nb_a_faire
                FROM projets p
                LEFT JOIN taches t ON t.projet_id = p.id AND t.deleted_at IS NULL
                WHERE {filters['projet_where']} {extra}
                GROUP BY p.id
                ORDER BY p.date_fin_prevue ASC
            """)
            projets = cur.fetchall()
    finally:
        conn.close()

    if not projets:
        msg = f"Aucun projet trouvé"
        if project_name:
            msg += f" correspondant à '{project_name}'"
        return msg

    lines = ["AVANCEMENT DES PROJETS :"]
    today = date.today()
    for p in projets:
        jours_restants = (p['date_fin_prevue'] - today).days if p['date_fin_prevue'] else "?"
        statut_delai = "EN RETARD" if isinstance(jours_restants, int) and jours_restants < 0 else f"{jours_restants}j restants"
        lines.append(
            f"\nProjet : {p['nom_projet']}\n"
            f"  Avancement global : {p['progression']}%\n"
            f"  Statut : {p['statut']} | Délai : {statut_delai}\n"
            f"  Tâches — Total: {p['nb_total']} | Terminées: {p['nb_termine']} | "
            f"En cours: {p['nb_en_cours']} | À faire: {p['nb_a_faire']}"
        )
    return "\n".join(lines)


def _get_taches_retard(filters: dict) -> str:
    """Tâches en retard ou à risque."""
    conn = get_connection()
    today = date.today()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    t.titre AS tache,
                    p.nom_projet AS projet,
                    t.date_echeance,
                    t.progression,
                    t.statut,
                    t.priorite,
                    CONCAT(u.nom_complet, ' ', COALESCE(u.prenom, '')) AS assigne_a,
                    DATEDIFF(CURDATE(), t.date_echeance) AS jours_retard
                FROM taches t
                JOIN projets p ON p.id = t.projet_id
                LEFT JOIN users u ON u.id = t.assigne_a
                WHERE {filters['tache_where']}
                  AND t.statut != 'termine'
                  AND t.date_echeance < CURDATE()
                ORDER BY jours_retard DESC
            """)
            retards = cur.fetchall()

            # Tâches à risque (deadline dans moins de 7 jours et avancement < 70%)
            cur.execute(f"""
                SELECT
                    t.titre AS tache,
                    p.nom_projet AS projet,
                    t.date_echeance,
                    t.progression,
                    DATEDIFF(t.date_echeance, CURDATE()) AS jours_restants,
                    CONCAT(u.nom_complet, ' ', COALESCE(u.prenom, '')) AS assigne_a
                FROM taches t
                JOIN projets p ON p.id = t.projet_id
                LEFT JOIN users u ON u.id = t.assigne_a
                WHERE {filters['tache_where']}
                  AND t.statut != 'termine'
                  AND t.date_echeance BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL 7 DAY)
                  AND t.progression < 70
                ORDER BY jours_restants ASC
            """)
            risques = cur.fetchall()
    finally:
        conn.close()

    lines = []

    if retards:
        lines.append(f"TÂCHES EN RETARD ({len(retards)}) :")
        for t in retards:
            lines.append(
                f"- {t['tache']} (projet: {t['projet']}) | "
                f"Retard: {t['jours_retard']} jours | "
                f"Avancement: {t['progression']}% | "
                f"Assigné à: {t['assigne_a'].strip() or 'Non assigné'} | "
                f"Priorité: {t['priorite']}"
            )
    else:
        lines.append("Aucune tâche en retard.")

    if risques:
        lines.append(f"\nTÂCHES À RISQUE (deadline dans 7 jours, avancement < 70%) ({len(risques)}) :")
        for t in risques:
            lines.append(
                f"- {t['tache']} (projet: {t['projet']}) | "
                f"Deadline dans: {t['jours_restants']} jours | "
                f"Avancement: {t['progression']}% | "
                f"Assigné à: {t['assigne_a'].strip() or 'Non assigné'}"
            )

    return "\n".join(lines) if lines else "Aucune tâche en retard ou à risque."


def _get_taches_list(filters: dict, user_id: int) -> str:
    """Liste des tâches de l'utilisateur."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    t.titre,
                    t.statut,
                    t.priorite,
                    t.progression,
                    t.date_echeance,
                    p.nom_projet,
                    DATEDIFF(t.date_echeance, CURDATE()) AS jours_restants
                FROM taches t
                JOIN projets p ON p.id = t.projet_id
                WHERE {filters['tache_where']}
                ORDER BY
                    FIELD(t.statut, 'en_cours', 'a_faire', 'termine'),
                    t.date_echeance ASC
            """)
            taches = cur.fetchall()
    finally:
        conn.close()

    if not taches:
        return "Aucune tâche trouvée."

    lines = [f"LISTE DES TÂCHES ({len(taches)} tâches) :"]
    for t in taches:
        jr = t['jours_restants']
        delai = f"En retard de {abs(jr)}j" if jr < 0 else f"Dans {jr}j"
        lines.append(
            f"- [{t['statut'].upper()}] {t['titre']} | "
            f"Projet: {t['nom_projet']} | "
            f"Avancement: {t['progression']}% | "
            f"Priorité: {t['priorite']} | "
            f"Deadline: {t['date_echeance']} ({delai})"
        )
    return "\n".join(lines)


def _get_charge_employe(filters: dict, user_name: str | None) -> str:
    """Charge de travail d'un ou tous les employés."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            extra = ""
            if user_name:
                extra = f"AND LOWER(CONCAT(u.nom_complet, ' ', COALESCE(u.prenom, ''))) LIKE '%{user_name.lower()}%'"

            cur.execute(f"""
                SELECT
                    CONCAT(u.nom_complet, ' ', COALESCE(u.prenom, '')) AS employe,
                    u.poste,
                    COUNT(t.id) AS nb_taches_total,
                    SUM(CASE WHEN t.statut = 'en_cours' THEN 1 ELSE 0 END) AS nb_en_cours,
                    SUM(CASE WHEN t.statut = 'a_faire'  THEN 1 ELSE 0 END) AS nb_a_faire,
                    SUM(CASE WHEN t.statut = 'termine'  THEN 1 ELSE 0 END) AS nb_termine,
                    AVG(t.progression) AS avancement_moyen
                FROM users u
                LEFT JOIN taches t ON t.assigne_a = u.id AND t.deleted_at IS NULL AND t.statut != 'termine'
                WHERE {filters['user_where']} {extra}
                GROUP BY u.id
                ORDER BY nb_en_cours DESC
            """)
            charges = cur.fetchall()
    finally:
        conn.close()

    if not charges:
        return "Aucun employé trouvé."

    lines = ["CHARGE DE TRAVAIL DES EMPLOYÉS :"]
    for c in charges:
        avancement = round(c['avancement_moyen'] or 0)
        lines.append(
            f"\n{c['employe'].strip()} ({c['poste'] or 'poste non défini'}) :\n"
            f"  Tâches actives: {int(c['nb_en_cours'])} en cours + {int(c['nb_a_faire'])} à faire\n"
            f"  Terminées: {int(c['nb_termine'])} | Avancement moyen: {avancement}%"
        )
    return "\n".join(lines)


def _get_deadlines(filters: dict) -> str:
    """Deadlines des tâches à venir."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"""
                SELECT
                    t.titre,
                    p.nom_projet,
                    t.date_echeance,
                    t.statut,
                    t.progression,
                    DATEDIFF(t.date_echeance, CURDATE()) AS jours_restants,
                    CONCAT(u.nom_complet, ' ', COALESCE(u.prenom,'')) AS assigne_a
                FROM taches t
                JOIN projets p ON p.id = t.projet_id
                LEFT JOIN users u ON u.id = t.assigne_a
                WHERE {filters['tache_where']}
                  AND t.statut != 'termine'
                ORDER BY t.date_echeance ASC
                LIMIT 20
            """)
            deadlines = cur.fetchall()
    finally:
        conn.close()

    if not deadlines:
        return "Aucune deadline à venir."

    lines = ["DEADLINES À VENIR :"]
    for d in deadlines:
        jr = d['jours_restants']
        if jr < 0:
            delai = f"⚠️ EN RETARD de {abs(jr)} jours"
        elif jr == 0:
            delai = "⚠️ AUJOURD'HUI"
        elif jr <= 3:
            delai = f"🔴 Dans {jr} jours"
        elif jr <= 7:
            delai = f"🟡 Dans {jr} jours"
        else:
            delai = f"✅ Dans {jr} jours"

        lines.append(
            f"- {d['titre']} ({d['nom_projet']}) | "
            f"{d['date_echeance']} — {delai} | "
            f"Avancement: {d['progression']}% | "
            f"Assigné: {d['assigne_a'].strip() or 'Non assigné'}"
        )
    return "\n".join(lines)


def _get_risques(filters: dict) -> str:
    """Résumé des risques et alertes."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            # Projets critiques
            cur.execute(f"""
                SELECT nom_projet, progression, statut, date_fin_prevue,
                       DATEDIFF(CURDATE(), date_fin_prevue) AS jours_depasse
                FROM projets p
                WHERE {filters['projet_where']}
                  AND (
                      (statut != 'termine' AND date_fin_prevue < CURDATE())
                      OR priorite = 'critique'
                  )
                ORDER BY jours_depasse DESC
            """)
            projets_risque = cur.fetchall()

            # Tâches bloquantes
            cur.execute(f"""
                SELECT t.titre, p.nom_projet, t.progression,
                       DATEDIFF(CURDATE(), t.date_echeance) AS jours_retard,
                       CONCAT(u.nom_complet, ' ', COALESCE(u.prenom,'')) AS assigne_a
                FROM taches t
                JOIN projets p ON p.id = t.projet_id
                LEFT JOIN users u ON u.id = t.assigne_a
                WHERE {filters['tache_where']}
                  AND t.statut != 'termine'
                  AND (
                      t.date_echeance < CURDATE()
                      OR (t.progression < 30 AND DATEDIFF(t.date_echeance, CURDATE()) < 5)
                  )
                ORDER BY jours_retard DESC
                LIMIT 10
            """)
            taches_risque = cur.fetchall()
    finally:
        conn.close()

    lines = []
    if projets_risque:
        lines.append(f"PROJETS EN RISQUE ({len(projets_risque)}) :")
        for p in projets_risque:
            jr = p['jours_depasse']
            lines.append(
                f"- {p['nom_projet']} | Statut: {p['statut']} | "
                f"Progression: {p['progression']}% | "
                f"{'Dépassé de ' + str(jr) + ' jours' if jr > 0 else 'Deadline proche'}"
            )

    if taches_risque:
        lines.append(f"\nTÂCHES À RISQUE ÉLEVÉ ({len(taches_risque)}) :")
        for t in taches_risque:
            jr = t['jours_retard']
            lines.append(
                f"- {t['titre']} ({t['nom_projet']}) | "
                f"Retard: {jr}j | Avancement: {t['progression']}% | "
                f"Assigné: {t['assigne_a'].strip() or 'Non assigné'}"
            )

    return "\n".join(lines) if lines else "Aucun risque majeur détecté."


def _get_statistiques(filters: dict, project_name: str | None) -> str:
    """Statistiques globales ou par projet."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            extra = ""
            if project_name:
                extra = f"AND LOWER(p.nom_projet) LIKE '%{project_name.lower()}%'"

            cur.execute(f"""
                SELECT
                    COUNT(DISTINCT p.id) AS nb_projets,
                    COUNT(t.id) AS nb_taches,
                    SUM(CASE WHEN t.statut = 'termine' THEN 1 ELSE 0 END) AS taches_terminees,
                    SUM(CASE WHEN t.statut = 'en_cours' THEN 1 ELSE 0 END) AS taches_en_cours,
                    SUM(CASE WHEN t.statut = 'a_faire'  THEN 1 ELSE 0 END) AS taches_a_faire,
                    SUM(CASE WHEN t.statut != 'termine' AND t.date_echeance < CURDATE() THEN 1 ELSE 0 END) AS taches_retard,
                    AVG(p.progression) AS avancement_moyen_projets
                FROM projets p
                LEFT JOIN taches t ON t.projet_id = p.id AND t.deleted_at IS NULL
                WHERE {filters['projet_where']} {extra}
            """)
            stats = cur.fetchone()
    finally:
        conn.close()

    if not stats:
        return "Impossible de calculer les statistiques."

    av = round(stats['avancement_moyen_projets'] or 0)
    return (
        f"STATISTIQUES GLOBALES :\n"
        f"  Projets : {stats['nb_projets']}\n"
        f"  Tâches totales : {stats['nb_taches']}\n"
        f"    ✅ Terminées  : {int(stats['taches_terminees'] or 0)}\n"
        f"    🔄 En cours   : {int(stats['taches_en_cours'] or 0)}\n"
        f"    📋 À faire    : {int(stats['taches_a_faire'] or 0)}\n"
        f"    ⚠️ En retard  : {int(stats['taches_retard'] or 0)}\n"
        f"  Avancement moyen des projets : {av}%"
    )


def _get_notifications(user_id: int) -> str:
    """Dernières notifications de l'utilisateur."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT titre, message, type, created_at, est_lue
                FROM notifications
                WHERE user_id = %s
                ORDER BY created_at DESC
                LIMIT 10
            """, (user_id,))
            notifs = cur.fetchall()
    finally:
        conn.close()

    if not notifs:
        return "Aucune notification."

    lines = [f"DERNIÈRES NOTIFICATIONS ({len(notifs)}) :"]
    for n in notifs:
        lue = "✓ lue" if n['est_lue'] else "● non lue"
        lines.append(f"- [{lue}] {n['titre']} — {n['message'][:80]}...")
    return "\n".join(lines)


def _get_resume_global(filters: dict, user_id: int) -> str:
    """Résumé général — utilisé pour les questions générales."""
    projets = _get_projets_list(filters)
    stats = _get_statistiques(filters, None)
    return f"{stats}\n\n{projets}"
