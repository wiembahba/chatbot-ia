"""
config/database.py
==================
Connexion à la base MySQL gestion_projet.

On utilise PyMySQL (pur Python, pas besoin de driver C).
La fonction get_connection() retourne une connexion fraîche à chaque appel —
c'est suffisant pour un chatbot (faible concurrence).
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    """
    Retourne une connexion MySQL prête à l'emploi.
    À utiliser avec un bloc 'with' ou fermer manuellement après usage.

    Exemple d'utilisation :
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT ...")
                rows = cur.fetchall()
        finally:
            conn.close()
    """
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", 3306)),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "gestion_projet"),
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,  # retourne des dicts au lieu de tuples
        autocommit=True,
    )


def test_connection():
    """Vérifie que la base est accessible au démarrage."""
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) as nb FROM projets")
            result = cur.fetchone()
        conn.close()
        print(f"[DB] Connexion OK — {result['nb']} projets trouvés")
        return True
    except Exception as e:
        print(f"[DB] ERREUR connexion : {e}")
        return False
