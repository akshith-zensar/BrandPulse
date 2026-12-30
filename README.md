# BrandPulse

BrandPulse is a small, human-reviewed pilot for finding relevant news and
preparing business-specific LinkedIn-style drafts.

## Run locally on Windows

In the first PowerShell terminal:

```powershell
cd app
Copy-Item .env.example .env
# Set GROQ_API_KEY and TAVILY_API_KEY in app/.env.
uv venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
uvicorn api.main:app --reload --host 127.0.0.1 --port 8000
```

In a second PowerShell terminal:

```powershell
cd app\ui
npm install
npm run dev
```

Open `http://localhost:5173`. Search for recent articles or add an article
manually. BrandPulse checks topic fit for CEAT, KEC International, Zensar, and
Raychem RPG, finds similar approved drafts in Chroma, and uses Groq to prepare
drafts for human review. SQLite stores stories and review decisions. Drafts are
not published automatically.

News search requires `TAVILY_API_KEY`; AI drafting requires `GROQ_API_KEY` in
`app/.env`. The search runs when requested, not continuously. If a source
article cannot be read automatically, paste its text into **Add a story**.
