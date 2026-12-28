// The only place the backend address lives. Set VITE_API_URL in frontend/.env.local
// to point somewhere else, and allow that origin in backend/app.py too.
export const API_URL: string = import.meta.env.VITE_API_URL || 'http://localhost:5000'
