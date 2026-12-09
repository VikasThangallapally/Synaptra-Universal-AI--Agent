# Synaptra frontend

React single-page interface built with Vite. It connects to the FastAPI backend
at `http://localhost:8000` by default.

## Run locally

From `frontend`, install dependencies once and start the development server:

```powershell
npm install
npm run dev
```

Open <http://localhost:5173>. Start the FastAPI backend separately. To use a
different API address, set `VITE_API_BASE` before running Vite.

## Production build

```powershell
npm run build
```

The production bundle is written to `dist`.
