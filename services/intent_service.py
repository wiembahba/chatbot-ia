"""
services/intent_service.py
===========================
Détecte l'intention de l'utilisateur à partir de son message.

On utilise une approche hybride :
1. D'abord on essaie de détecter par mots-clés (rapide, fiable pour les cas courants)
2. Si rien ne matche → on retourne "general" et le LLM gère

Les intentions possibles :
- avancement_projet     : "quel est l'avancement du projet X ?"
- taches_retard         : "quelles tâches sont en retard ?"
- charge_employe        : "quelle est la charge de X ?"
- deadline_tache        : "quand est la deadline de la tâche Y ?"
- liste_projets         : "liste mes projets"
- liste_taches          : "quelles sont mes tâches ?"
- risques               : "quels sont les risques ?"
- statistiques          : "donne-moi les stats du projet X"
- general               : tout le reste

IMPORTANT : Les mots-clés sont en français et incluent les variations
(avec/sans accents, pluriel, fautes courantes de frappe).
"""

import re


# ---------------------------------------------------------------
# Dictionnaire des intentions avec leurs mots-clés associés
# ---------------------------------------------------------------
INTENT_KEYWORDS = {
    "avancement_projet": [
        "avancement", "avance", "progression", "progres", "progrès",
        "pourcentage", "pourcent", "%", "état", "etat", "status",
        "où en est", "ou en est", "avancé", "avance"
    ],
    "taches_retard": [
        "retard", "retards", "en retard", "dépassé", "depasse",
        "overdue", "pas terminé", "pas fini", "bloqué", "bloque",
        "deadline dépassée", "en attente depuis"
    ],
    "charge_employe": [
        "charge", "workload", "occupé", "occupe", "travail de",
        "tâches de", "taches de", "assigné à", "assigne a",
        "combien de tâches", "combien de taches"
    ],
    "deadline_tache": [
        "deadline", "échéance", "echeance", "date limite", "date de fin",
        "quand", "expire", "due date", "finit quand", "termine quand"
    ],
    "liste_projets": [
        "liste des projets", "mes projets", "projets en cours",
        "tous les projets", "quels projets", "voir les projets",
        "affiche les projets"
    ],
    "liste_taches": [
        "mes tâches", "mes taches", "liste des tâches", "liste des taches",
        "toutes les tâches", "toutes les taches", "quelles tâches",
        "quelles taches", "voir mes tâches"
    ],
    "risques": [
        "risque", "risques", "alerte", "alertes", "danger",
        "problème", "probleme", "critique", "urgent"
    ],
    "statistiques": [
        "statistique", "statistiques", "stats", "résumé", "resume",
        "rapport", "bilan", "synthèse", "synthese", "dashboard"
    ],
    "notifications": [
        "notification", "notifications", "alerte reçue", "message reçu",
        "nouveauté", "nouveaute"
    ],
}


def detect_intent(message: str) -> str:
    """
    Détecte l'intention principale du message.

    Paramètre :
        message : le texte brut de l'utilisateur

    Retourne :
        str : nom de l'intention (ex: "avancement_projet")
    """
    msg = message.lower().strip()
    # Supprime la ponctuation pour simplifier la détection
    msg = re.sub(r"[?!.,;:]", " ", msg)

    # Compte les hits pour chaque intention et prend celle qui a le plus de matches
    scores = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in msg)
        if score > 0:
            scores[intent] = score

    if not scores:
        return "general"

    # Retourne l'intention avec le meilleur score
    return max(scores, key=scores.get)


def extract_project_name(message: str) -> str | None:
    """
    Tente d'extraire un nom de projet du message.

    Exemples :
        "quel est l'avancement du projet chatbot ?" → "chatbot"
        "le projet gestion de stock est en retard" → "gestion de stock"
    """
    msg = message.lower()

    # Patterns courants pour mentionner un projet
    patterns = [
        r"projet\s+[\"']?([a-zàâäéèêëïîôùûüÿ\s]+?)[\"']?\s*(?:$|[?!.,]|\s+(?:est|a|les|des))",
        r"du projet\s+[\"']?([a-zàâäéèêëïîôùûüÿ\s]+?)[\"']?\s*(?:$|[?!.,])",
        r"le projet\s+[\"']?([a-zàâäéèêëïîôùûüÿ\s]+?)[\"']?\s*(?:$|[?!.,])",
    ]

    for pattern in patterns:
        match = re.search(pattern, msg)
        if match:
            name = match.group(1).strip()
            if len(name) > 2:  # évite les faux positifs trop courts
                return name

    return None


def extract_user_name(message: str) -> str | None:
    """
    Tente d'extraire un nom d'utilisateur/employé du message.

    Exemples :
        "quelle est la charge de Ahmed ?" → "Ahmed"
        "les tâches de Wijden" → "Wijden"
    """
    msg = message.lower()

    patterns = [
        r"(?:charge|tâches|taches)\s+(?:de|d\')\s+([a-zàâäéèêëïîôùûüÿ\-]+)",
        r"(?:assigné|assigne)\s+(?:à|a)\s+([a-zàâäéèêëïîôùûüÿ\-]+)",
        r"(?:l\'employé|l\'employe|l\'utilisateur)\s+([a-zàâäéèêëïîôùûüÿ\-]+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, msg)
        if match:
            return match.group(1).strip().capitalize()

    return None
