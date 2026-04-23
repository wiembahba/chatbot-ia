"""
app.py
=======

Point d'entrée du backend IA — serveur Flask.
"""

import os
import requests
from flask import Flask
from flask_cors import CORS
from dotenv import load_dotenv

from routes.chat_routes import chat_bp
from config.database import test_connection

load_dotenv()


# ======================================================
#  CHECK OLLAMA
# ======================================================
def check_ollama_available():
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=3)
        return r.status_code == 200
    except:
        return False


# ======================================================
#  CREATE APP
# ======================================================
def create_app() -> Flask:
    app = Flask(__name__)

    CORS(app, resources={
        r"/*": {
            "origins": "*",
            "methods": ["GET", "POST", "DELETE", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"]
        }
    })

    # register routes
    app.register_blueprint(chat_bp)

    return app


# ======================================================
#  STARTUP CHECKS
# ======================================================
def startup_checks():

    print("\n" + "=" * 50)
    print("  CHATBOT IA — Démarrage")
    print("=" * 50)

    # DB check
    db_ok = test_connection()
    if db_ok:
        print("[✅] Base de données OK")
    else:
        print("[⚠️] Base de données inaccessible")

    # Ollama check
    ollama_ok = check_ollama_available()

    if ollama_ok:
        print(f"[✅] Ollama OK — modèle : {os.getenv('OLLAMA_MODEL', 'qwen2.5:3b')}")
    else:
        print("[⚠️] Ollama non disponible")
        print("    ➜ lance : ollama serve")

    print(f"\n[🚀] Serveur prêt sur http://localhost:{os.getenv('FLASK_PORT', 5001)}")
    print("=" * 50 + "\n")


# ======================================================
#  MAIN
# ======================================================
if __name__ == "__main__":
    startup_checks()

    app = create_app()

    app.run(
        host="0.0.0.0",
        port=int(os.getenv("FLASK_PORT", 5001)),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true"
    )