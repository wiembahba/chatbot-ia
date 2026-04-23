"""
chains/chatbot_chain.py
========================
Pipeline principal du chatbot — version SQL Agent.

L'ordre des opérations est :
1. Récupérer le nom de l'utilisateur si non fourni
2. Sauvegarder la question (memory_service)
3. Récupérer l'historique de conversation (memory_service)
4. L'agent SQL gère tout : génère le SQL → exécute → répond (sql_agent)
5. Sauvegarder la réponse (memory_service)
6. Retourner la réponse formatée
"""
from core.orchestrator import chat
from services.memory_service import (
    add_to_history,
    format_history_for_prompt,
)
from config.database import get_connection


def get_user_info(user_id: int) -> dict:
    """
    Récupère le nom et le rôle de l'utilisateur depuis la BD.
    (Normalement déjà envoyés par Node.js, mais on vérifie en fallback)
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT nom_complet, prenom, role FROM users WHERE id = %s AND deleted_at IS NULL",
                (user_id,),
            )
            user = cur.fetchone()
    finally:
        conn.close()

    if not user:
        return {"name": "Utilisateur", "role": "employe"}

    full_name = f"{user['nom_complet']} {user['prenom'] or ''}".strip()
    return {"name": full_name, "role": user["role"]}


def process_message(
    message: str,
    user_id: int,
    role: str,
    session_id: str,
    user_name: str = "",
) -> dict:
    """
    Fonction principale — traite un message et retourne la réponse.

    Paramètres :
        message    : texte de l'utilisateur
        user_id    : ID depuis le JWT Node.js
        role       : rôle depuis le JWT (admin/chef_projet/employe)
        session_id : identifiant de session pour la mémoire
        user_name  : nom de l'utilisateur (depuis Node.js)

    Retourne :
        {
            "response"  : str,
            "intent"    : str,
            "session_id": str,
        }
    """

    # -- Étape 1 : Récupérer le nom si non fourni --
    if not user_name:
        info = get_user_info(user_id)
        user_name = info["name"]

    # -- Étape 2 : Sauvegarder la question --
    add_to_history(session_id, "user", message)

    # -- Étape 3 : Récupérer l'historique --
    history = format_history_for_prompt(session_id)

    # -- Étape 4 : L'agent SQL gère tout --
    response = chat(
    message=message,
    user=user_name,
    history=history
)
    # -- Étape 5 : Sauvegarder la réponse --
    add_to_history(session_id, "assistant", response)

    return {
        "response": response,
        "intent": "sql_agent",
        "session_id": session_id,
    }