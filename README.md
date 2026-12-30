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
Raychem RPG, searches the selected team's reusable examples, and uses Groq to prepare
drafts for human review. SQLite stores stories and review decisions. Drafts are
not published automatically.

News search requires `TAVILY_API_KEY`; AI drafting requires `GROQ_API_KEY` in
`app/.env`. The search runs when requested, not continuously. If a source
article cannot be read automatically, paste its text into **Add a story**.

If Windows blocks a Chroma dependency such as `rpds`, BrandPulse logs a
warning and uses keyword matching on approved posts from the same subsidiary.
This can miss related wording. Once Chroma can load again, restart the backend
to resume semantic search. The next search refreshes that team's example index.

## Writing lab

Open [Writing lab](http://127.0.0.1:5173/writing) and select a subsidiary.
Development startup adds the new tables alongside existing stories. On a database
managed by Alembic, run `alembic upgrade head` from `app` before starting.

1. **Brand library** starts with editable guidance. Each team should confirm its
   guide, add 10–15 permitted examples and annotate two that represent its voice.
   Add verified company facts separately with a source, approver and expiry date.
   Each save creates a revision. Retiring a guide restores the starter for future
   drafts. Historical drafts keep their original snapshots.
2. **Approved drafts** lets a reviewer choose **Use as a future example**.
   Approval alone no longer adds posts to search. Older approvals also require
   this choice. Examples guide style only.
3. **Draft review** shows the passages, facts and examples behind a new draft.
   Check claims manually. **Recent stories** accepts wrong-match and missed-business
   flags for later review. Flags do not change the matching rules automatically.

Use only content permitted for the configured writing service. Approver names
are self-reported in this pilot. Business-specific retrieval does not enforce
user permissions. Use the lab in a trusted local environment.

## Create a LinkedIn poster

Open **Approved**, select a post and choose **Create poster**. Check the suggested
headline or enter up to 90 characters. Choose a background, generate a preview
and download the 1080 × 1080 PNG. The headline does not change the approved
draft. Review the finished artwork separately before sharing it.

- **Local graphic** uses Pillow on the backend. No external image service is needed.
- **AI photo** uses Groq when configured to choose one of three preset scenes
  for the subsidiary. Only that generic scene and fixed image instructions go
  to AI Horde for SDXL 1.0 generation. The headline and logo are added locally.
  Anonymous access is the default. An optional `AI_HORDE_API_KEY` in `app/.env`
  uses your registered account. Restart the backend after changing it.

The community queue can take more than 30 minutes. **Pause checking** stops
polling without cancelling the job. Reopen the same draft in the same tab and
use **Check queued poster** to resume before the provider expires the result.
Download previews you want to keep. BrandPulse does not store generated images.

The four starter palettes are provisional. To replace company names with
approved logos, place PNGs in `app/assets/logos/` named `ceat.png`, `kec.png`,
`zensar.png` and `raychem.png`. Use logos that work on white. The renderer
uses DejaVu Sans Bold or Arial Bold when installed. Review any special characters.
