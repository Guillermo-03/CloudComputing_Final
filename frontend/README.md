# Frontend

React + Vite single-page app with hash routing. It's built to static files and uploaded
to the S3 website bucket behind Cloudflare. No Amplify: Cognito sign-in is a hand-written
authorization code + PKCE flow.

Runs fully in mock mode (`VITE_API_MODE=mock`, `VITE_AUTH_MODE=mock`) with no backend.
See `.env.example` for settings.
