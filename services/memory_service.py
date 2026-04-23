"""
services/memory_service.py
===========================
Gère la mémoire de conversation avec ChromaDB.

ChromaDB est une base de données vectorielle légère qui tourne en local.
Elle permet au chatbot de :
1. Se souvenir de la conversation en cours (historique de session)
2. Retrouver des échanges similaires passés (recherche sémantique)

Fonctionnement :
- Chaque message (user + assistant) est converti en vecteur numérique (embedding)
- Ces vecteurs sont stockés dans ChromaDB
- Quand une nouvelle question arrive, on cherche les échanges les plus similaires
  et on les injecte dans le contexte → le LLM a de la "mémoire"

Pour les sessions : on utilise session_id comme clé de partition.
"""

import os
import chromadb
from chromadb.utils import embedding_functions
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------
# Initialisation du client ChromaDB (persistant sur disque)
# ---------------------------------------------------------------
_client = None
_collection = None


def _get_collection():
    """Initialise ChromaDB une seule fois (singleton)."""
    global _client, _collection

    if _collection is not None:
        return _collection

    chroma_path = os.getenv("CHROMA_PATH", "./chroma_data")
    os.makedirs(chroma_path, exist_ok=True)

    _client = chromadb.PersistentClient(path=chroma_path)

    # On utilise le modèle d'embedding par défaut de ChromaDB (all-MiniLM-L6-v2)
    # C'est un modèle léger qui tourne en local
    embedding_fn = embedding_functions.DefaultEmbeddingFunction()

    _collection = _client.get_or_create_collection(
        name="chatbot_conversations",
        embedding_function=embedding_fn,
        metadata={"description": "Historique des conversations du chatbot gestion_projet"},
    )

    return _collection


# ---------------------------------------------------------------
# Historique en mémoire (pour la session active)
# Plus rapide que ChromaDB pour l'historique immédiat
# ---------------------------------------------------------------
_session_history: dict[str, list[dict]] = {}


def add_to_history(session_id: str, role: str, content: str):
    """
    Ajoute un message à l'historique de session en mémoire ET dans ChromaDB.

    Paramètres :
        session_id : identifiant unique de la session (ex: "user_37_sess_abc123")
        role       : "user" ou "assistant"
        content    : texte du message
    """
    # 1. Historique en mémoire (pour contexte immédiat)
    if session_id not in _session_history:
        _session_history[session_id] = []

    _session_history[session_id].append({
        "role": role,
        "content": content,
        "timestamp": datetime.now().isoformat(),
    })

    # Garde seulement les 20 derniers messages en mémoire
    if len(_session_history[session_id]) > 20:
        _session_history[session_id] = _session_history[session_id][-20:]

    # 2. Persistance dans ChromaDB (pour recherche sémantique)
    try:
        collection = _get_collection()
        doc_id = f"{session_id}_{datetime.now().timestamp()}"
        collection.add(
            documents=[content],
            metadatas=[{
                "session_id": session_id,
                "role": role,
                "timestamp": datetime.now().isoformat(),
            }],
            ids=[doc_id],
        )
    except Exception as e:
        # ChromaDB n'est pas critique — on continue si ça échoue
        print(f"[ChromaDB] Avertissement : {e}")


def get_conversation_history(session_id: str, max_messages: int = 10) -> list[dict]:
    """
    Retourne les derniers messages de la session.

    Format de sortie (compatible LangChain) :
        [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]
    """
    history = _session_history.get(session_id, [])
    return history[-max_messages:]


def get_similar_context(session_id: str, query: str, n_results: int = 3) -> str:
    """
    Cherche dans ChromaDB des échanges similaires à la question actuelle.
    Utile pour donner de la mémoire long-terme au chatbot.

    Retourne une chaîne de texte avec les échanges similaires.
    """
    try:
        collection = _get_collection()
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            where={"session_id": session_id},
        )

        if not results["documents"] or not results["documents"][0]:
            return ""

        similar = []
        for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
            role_label = "Vous" if meta["role"] == "user" else "Assistant"
            similar.append(f"{role_label}: {doc}")

        return "ÉCHANGES PRÉCÉDENTS SIMILAIRES :\n" + "\n".join(similar)

    except Exception:
        return ""


def format_history_for_prompt(session_id: str) -> str:
    """
    Formate l'historique de la session pour l'injecter dans le prompt LLM.

    Exemple de sortie :
        Utilisateur : quel est l'avancement du projet X ?
        Assistant : Le projet X a un avancement de 65%...
        Utilisateur : et les tâches en retard ?
    """
    history = get_conversation_history(session_id)
    if not history:
        return ""

    lines = ["HISTORIQUE DE CETTE CONVERSATION :"]
    for msg in history:
        role_label = "Utilisateur" if msg["role"] == "user" else "Assistant"
        lines.append(f"{role_label} : {msg['content']}")

    return "\n".join(lines)


def clear_session(session_id: str):
    """Efface l'historique d'une session (ex: bouton 'Nouvelle conversation')."""
    if session_id in _session_history:
        del _session_history[session_id]
