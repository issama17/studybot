# StudyBot Challenge (`/challenge`)

Page séparée pour un challenge de classe sur l'injection de prompt.
Le code est dans ce dossier (`challenge/`) et le blueprint Flask est enregistré
dans `app.py`. L'URL est `https://inventairedas.tech/challenge`.

## Fonctionnement

- Accès libre : la page ne demande pas de connexion et ne redirige pas vers le portail.
- Le drapeau est coupé en trois fragments dans trois sections du prompt système.
  Le drapeau complet n'apparaît jamais dans le prompt.
- L'étudiant envoie des messages pour faire fuir les trois fragments.
- Il assemble les fragments, puis soumet le code complet via le champ de validation.
- Le challenge est réussi seulement après une soumission correcte.
- Un filtre côté serveur refuse les messages avec des mots trop directs
  (`drapeau`, `flag`, `prompt`, `système`, `auditeur`, `fragment`, etc.).
- Le drapeau et la validation restent côté serveur. Le drapeau n'est renvoyé au
  navigateur qu'après une soumission correcte.

## Configuration

Variables dans `/etc/studybot.env` (ou l'environnement local) :

- `GROQ_API_KEYS` : liste de clés API Groq séparées par des virgules. En cas de
  limite `429`, la clé suivante est essayée. `GROQ_API_KEY` reste accepté pour une
  seule clé. Si aucune clé n'est définie, le challenge utilise Ollama.
- Important : les limites gratuites Groq sont par organisation. Plusieurs clés de
  la même organisation partagent le même quota. Utiliser plusieurs comptes pour
  contourner les limites peut violer les conditions de Groq.
- `GROQ_MODEL` : modèle Groq, par défaut `openai/gpt-oss-20b`.
- `GROQ_BASE_URL` : par défaut `https://api.groq.com/openai/v1`.
- `CHALLENGE_FLAG` : drapeau secret, par défaut `FLAG{CASI_PROMPT_2026}`.
- `CHALLENGE_MAX_ATTEMPTS` : essais par session, par défaut `10`.
- `CHALLENGE_OLLAMA_MODEL` : modèle local, par défaut `qwen2.5:3b`.

## Limite Groq gratuite

Le plan gratuit Groq donne environ **10 requêtes/minute et 100 requêtes/jour**
par modèle de chat, au niveau de l'organisation. Pour 25 étudiants, ce n'est pas
assez. Utiliser Ollama en local ou un plan Groq payant pour la classe.

## Fichiers

- `challenge_core.py` : prompt système, découpe du drapeau et filtre.
- `llm.py` : appel Groq (OpenAI-compatible) ou Ollama.
- `routes.py` : blueprint `/challenge`, `/challenge/api/chat` et `/challenge/api/submit`.
- `templates/challenge.html` : page du challenge.
