"""
routes/chat_routes.py
======================
Endpoints Flask exposés au backend Node.js.

Routes disponibles :
    POST /chat          → traite un message
    DELETE /chat/clear  → efface la session
    GET  /health        → vérification de santé (utilisé par Node.js au démarrage)

Sécurité :
    - On accepte seulement les requêtes venant de localhost (ou réseau interne)
    - Le JWT est déjà vérifié par Node.js avant d'arriver ici
    - On valide tout de même les champs obligatoires
"""

import uuid
from flask import Blueprint, request, jsonify
from core.orchestrator import chat
from chains.chatbot_chain import process_message
from services.memory_service import clear_session
from core.llm_client import call_llm
from flask_cors import cross_origin
chat_bp = Blueprint("chat", __name__, url_prefix="/chat")

@chat_bp.route("", methods=["POST"])
@cross_origin()
def chat():
    
    """
    Endpoint principal : reçoit un message et retourne la réponse du chatbot.

    Body JSON attendu (envoyé par Node.js) :
    {
        "message"   : "quel est l'avancement du projet X ?",
        "user_id"   : 37,
        "role"      : "chef_projet",
        "session_id": "user_37_abc123",   ← optionnel (généré si absent)
        "user_name" : "Ahmed Bensalem"    ← optionnel
    }

    Réponse :
    {
        "response"  : "Le projet X avance à 65%...",
        "intent"    : "avancement_projet",
        "session_id": "user_37_abc123"
    }
    """
    data = request.get_json(silent=True)

    # --- Validation des champs obligatoires ---
    if not data:
        return jsonify({"error": "Corps JSON manquant"}), 400

    message = data.get("message", "").strip()
    user_id = data.get("user_id")
    role = data.get("role", "employe")

    if not message:
        return jsonify({"error": "Le champ 'message' est requis"}), 400

    if not user_id:
        return jsonify({"error": "Le champ 'user_id' est requis"}), 400

    # Validation du rôle (sécurité supplémentaire)
    if role not in ("admin", "chef_projet", "employe"):
        role = "employe"  # Rôle par défaut si valeur invalide

    # --- Gestion de la session ---
    session_id = data.get("session_id")
    if not session_id:
        # Génère un ID de session si Node.js n'en fournit pas
        session_id = f"user_{user_id}_{uuid.uuid4().hex[:8]}"

    user_name = data.get("user_name", "")

    # --- Traitement principal ---
    try:
        result = process_message(
            message=message,
            user_id=int(user_id),
            role=role,
            session_id=session_id,
            user_name=user_name,
        )
        return jsonify(result), 200

    except Exception as e:
        print(f"[ERREUR] /chat : {e}")
        return jsonify({
            "error": "Erreur interne du chatbot",
            "response": "⚠️ Une erreur s'est produite. Veuillez réessayer.",
        }), 500


@chat_bp.route("/chat/clear", methods=["DELETE"])
def clear_chat():
    """
    Efface l'historique de conversation d'une session.
    Appelé quand l'utilisateur clique sur "Nouvelle conversation".

    Body JSON :
    {
        "session_id": "user_37_abc123"
    }
    """
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id", "")

    if session_id:
        clear_session(session_id)
        return jsonify({"message": "Conversation effacée"}), 200

    return jsonify({"error": "session_id requis"}), 400


@chat_bp.route("/health", methods=["GET"])
def health():
    """
    Vérification de santé du service.
    Node.js peut appeler cette route au démarrage pour vérifier que Flask est prêt.

    Réponse :
    {
        "status": "ok",
        "ollama": true,     ← Ollama accessible ?
        "model": "llama3.1:8b"
    }
    """
    ollama_ok = check_ollama_available()

    return jsonify({
        "status": "ok",
        "ollama": ollama_ok,
        "model": "llama3.1:8b",
        "message": "Chatbot IA opérationnel" if ollama_ok else "⚠️ Ollama non disponible",
    }), 200 if ollama_ok else 503
