# Chatbot IA — Guide d'installation complet

## Prérequis

- Python 3.11+
- Node.js (déjà installé pour ton backend)
- MySQL avec la base `gestion_projet`
- [Ollama](https://ollama.com/) installé sur ta machine

---

## Étape 1 — Installer Ollama et le modèle

```bash
# Linux/Mac
curl -fsSL https://ollama.com/install.sh | sh

# Windows : télécharge depuis https://ollama.com/

# Télécharger le modèle Qwen 2.5 (environ 4.7 Go)
ollama pull qwen2.5:7b

# Lancer Ollama en arrière-plan
ollama serve
```

---

## Étape 2 — Installer les dépendances Python

```bash
cd chatbot-ia
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate

pip install -r requirements.txt
```

---

## Étape 3 — Configurer le .env

```bash
cp .env .env.local   # ou édite .env directement
```

Paramètres importants :
```
MYSQL_HOST=localhost
MYSQL_USER=root
MYSQL_PASSWORD=ton_mot_de_passe
MYSQL_DATABASE=gestion_projet
OLLAMA_MODEL=qwen2.5:7b
```

---

## Étape 4 — Lancer le serveur Flask

```bash
python app.py
# → Le serveur démarre sur http://localhost:5001
```

Tu verras :
```
==================================================
  CHATBOT IA — Démarrage
==================================================
[DB] Connexion OK — 8 projets trouvés
[✅] Ollama accessible — modèle : qwen2.5:7b
[🚀] Serveur Flask prêt sur http://localhost:5001
==================================================
```

---

## Étape 5 — Intégrer dans Node.js

Dans ton `server.js` ou `index.js` :
```javascript
const chatbotRoutes = require('./routes/chatbotRoutes');
app.use('/api', chatbotRoutes);
```

Et dans `.env` de ton Node.js :
```
FLASK_URL=http://localhost:5001
```

---

## Étape 6 — Intégrer le ChatWidget React

```jsx
// Dans ton App.jsx ou Layout.jsx
import ChatWidget from './components/ChatWidget';

function App() {
  return (
    <>
      {/* ... ton app existante ... */}
      <ChatWidget />   {/* ← ajoute juste cette ligne */}
    </>
  );
}
```

---

## Structure des fichiers

```
chatbot-ia/
├── app.py                    ← Point d'entrée Flask
├── requirements.txt          ← Dépendances Python
├── .env                      ← Configuration
│
├── config/
│   └── database.py           ← Connexion MySQL
│
├── services/
│   ├── intent_service.py     ← Détection d'intention
│   ├── context_service.py    ← Requêtes SQL selon l'intention
│   ├── role_filter.py        ← Filtrage admin/chef/employé
│   ├── memory_service.py     ← ChromaDB — historique + mémoire
│   └── llm_service.py        ← Interface avec Ollama/Qwen
│
├── chains/
│   └── chatbot_chain.py      ← Pipeline principal (orchestre tout)
│
├── routes/
│   └── chat_routes.py        ← Endpoints Flask
│
├── prompts/
│   └── system_prompt.py      ← Instructions du chatbot
│
├── chatbotRoutes_nodejs.js   ← Route à copier dans ton Node.js
└── ChatWidget.jsx            ← Composant React à copier dans ton frontend
```

---

## Test rapide avec curl

```bash
# Test de santé
curl http://localhost:5001/health

# Test d'un message (simule Node.js)
curl -X POST http://localhost:5001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "quels projets sont en cours ?",
    "user_id": 37,
    "role": "chef_projet",
    "session_id": "test_session_1"
  }'
```

---

## Dépannage

| Problème | Solution |
|---|---|
| `Connection refused` sur port 5001 | Lance `python app.py` |
| `Ollama non accessible` | Lance `ollama serve` dans un autre terminal |
| Réponses lentes | Normal — le LLM prend 5-30s selon ta machine |
| Erreur MySQL | Vérifie MYSQL_PASSWORD dans .env |
| `ModuleNotFoundError` | Vérifie que le venv est activé |
