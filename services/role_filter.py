"""
services/role_filter.py
========================
Gère les permissions selon le rôle de l'utilisateur.

Ta base a 3 rôles : admin | chef_projet | employe

- admin       → voit TOUT (tous les projets, toutes les tâches, tous les users)
- chef_projet → voit les projets dont il est chef_projet_id + ses propres tâches
- employe     → voit SEULEMENT ses tâches assignées

Cette fonction retourne des clauses SQL à injecter dans les requêtes,
ce qui évite de duplicer la logique de filtrage partout.
"""


def get_sql_filters(user_id: int, role: str) -> dict:
    """
    Retourne un dictionnaire de clauses SQL selon le rôle.

    Retour :
    {
        "projet_where": "...",     # clause WHERE pour filtrer les projets
        "tache_where": "...",      # clause WHERE pour filtrer les tâches
        "user_where": "...",       # clause WHERE pour filtrer les users
        "can_see_all_users": bool  # si True, peut voir tous les employés
    }
    """

    if role == "admin":
        # L'admin voit absolument tout, sans filtre
        return {
            "projet_where": "p.deleted_at IS NULL",
            "tache_where": "t.deleted_at IS NULL",
            "user_where": "u.deleted_at IS NULL AND u.status = 1",
            "can_see_all_users": True,
        }

    elif role == "chef_projet":
        # Le chef voit ses projets (ceux où il est chef) ET ses propres tâches assignées
        return {
            "projet_where": f"p.deleted_at IS NULL AND p.chef_projet_id = {user_id}",
            "tache_where": (
                f"t.deleted_at IS NULL AND ("
                f"  t.assigne_a = {user_id} "
                f"  OR t.projet_id IN (SELECT id FROM projets WHERE chef_projet_id = {user_id} AND deleted_at IS NULL)"
                f")"
            ),
            "user_where": (
                f"u.deleted_at IS NULL AND u.status = 1 AND u.id IN ("
                f"  SELECT DISTINCT t2.assigne_a FROM taches t2 "
                f"  WHERE t2.projet_id IN (SELECT id FROM projets WHERE chef_projet_id = {user_id}) "
                f"  AND t2.assigne_a IS NOT NULL"
                f")"
            ),
            "can_see_all_users": False,
        }

    else:
        # employe : voit uniquement ses propres tâches
        return {
            "projet_where": (
                f"p.deleted_at IS NULL AND p.id IN ("
                f"  SELECT DISTINCT projet_id FROM taches WHERE assigne_a = {user_id} AND deleted_at IS NULL"
                f")"
            ),
            "tache_where": f"t.deleted_at IS NULL AND t.assigne_a = {user_id}",
            "user_where": f"u.id = {user_id}",  # ne voit que lui-même
            "can_see_all_users": False,
        }


def get_role_label(role: str) -> str:
    """Retourne un label lisible pour le prompt."""
    labels = {
        "admin": "administrateur (accès total)",
        "chef_projet": "chef de projet",
        "employe": "employé",
    }
    return labels.get(role, "utilisateur")
