# Frontend

React 19, TypeScript and Vite. See the [main README](../README.md) for what the app does and how to run the whole thing.

## Commands

```bash
npm install
npm run dev         # http://localhost:5173
npm run typecheck
npm run lint
npm test            # Vitest, runs once
npm run build       # type check, then a production build in dist/
```

## Settings

The backend address defaults to `http://localhost:5000`. To change it, create `.env.local` in this folder:

```
VITE_API_URL=http://localhost:5001
```

The backend only accepts requests from the origins listed in `backend/app.py`.

## Layout

```
src/
├── config.ts        # Backend address, the only place it's set
├── api/             # Upload request
├── hooks/           # Webcam capture
├── lib/             # Live connection, payload checks, warnings, geometry
├── types/           # Shapes of the backend's replies
└── components/      # Upload and Live modes, and the overlay they share
```
