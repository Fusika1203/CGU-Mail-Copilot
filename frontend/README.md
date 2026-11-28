# Frontend

React 19 + TypeScript + Vite 8 + Tailwind 4 UI for CGU Mail Copilot. Setup, running and project notes are in the root [README](../README.md) and [CLAUDE.md](../CLAUDE.md).

```powershell
npm install
npm run dev     # http://localhost:5173, proxies /api to the backend on :8001
npx tsc -b; npx eslint src; npm run build
node test_ui.mjs   # browser checks against a running app (needs local Chrome)
```
