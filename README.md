# Synaptra

A multi-user AI workspace with a React/Vite frontend and FastAPI backend. It uses
MongoDB Atlas for account and conversation data, Groq for chat, OpenAI embeddings,
and Tavily for web search.

## Local development

- Frontend setup and run instructions: [frontend/README.md](./frontend/README.md)
- Backend setup, environment keys, database indexes, and tests:
  [backend/README.md](./backend/README.md)

Do not commit `.env` files, API keys, database credentials, virtual environments,
or local uploaded data.

## Deploy the frontend to Vercel

1. Import this repository in Vercel.
2. Set **Root Directory** to `frontend`.
3. Use the Vite defaults: `npm install`, `npm run build`, and output directory
   `dist`.
4. Add `VITE_API_BASE` as a production environment variable. Set it to the
   Render API's HTTPS URL, without a trailing slash, and redeploy.

`frontend/vercel.json` sends browser routes to the React app entry point.

## Deploy the backend to Render

Create a Render Blueprint from this repository using the root `render.yaml`.
It creates a free Python web service rooted at `backend`, starts FastAPI, and
uses `/health` as its health check.

Set these values in the Render dashboard only. Never commit or paste their
values into source files:

- `MONGODB_URI` — MongoDB Atlas connection URI
- `GROQ_API_KEY` — Groq API key
- `OPENAI_API_KEY` — OpenAI API key for embeddings
- `TAVILY_API_KEY` — Tavily API key while web search is enabled
- `JWT_SECRET_KEY` — random secret, at least 32 characters
- `CORS_ORIGINS` — JSON list with the deployed Vercel origin, for example
  `["https://your-project.vercel.app"]`
- `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and
  `TWILIO_VERIFY_SERVICE_SID` — Twilio Verify credentials for phone enrollment
  and SMS password recovery

After adding these values and deploying, users sign in, open **Phone security**,
and verify their number in international E.164 format before SMS password reset
can be used.

After both services deploy, verify the Render `/health` endpoint and sign in
through the Vercel site. Render's free service may sleep when idle, so the first
request after inactivity can take longer. Provider API usage and any MongoDB
plan charges are separate from hosting.
