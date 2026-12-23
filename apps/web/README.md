# HappyFreight web

The public pages, sign-in and the broker's dashboard. Next.js, TypeScript and Tailwind CSS.

```bash
npm ci
npm run dev                 # http://localhost:3000
npx eslint && npm run build
```

Sign-in and the dashboard need the Python service: `uv run python -m harness.api --practice` from the repo root. Set `HARNESS_API` if it is not on `http://127.0.0.1:8010` (read at build time).

| Path | What it is |
|---|---|
| `src/app/page.tsx`, `landing.css`, `src/components/landing/` | Landing page. Runs no JavaScript of its own |
| `src/app/privacy/` | Privacy policy. Same text as `docs/privacy-policy.html`; change both together |
| `src/app/login/`, `signup/`, `src/components/auth/` | Sign-in and sign-up |
| `src/app/dashboard/`, `src/components/dashboard/`, `src/lib/api.ts` | Dashboard |
| `src/lib/site.ts` | Operator name, **privacy contact email (empty: fill in before launch)**, site address |
| `src/components/Logo.tsx`, `src/app/icon.svg` | Logo and icon |
| `src/app/fonts/` | Geist, under the SIL Open Font License |

Set `NEXT_PUBLIC_SITE_URL` when building for a real address, so that social previews link correctly.

The landing page may only claim what is built. No invented customers, numbers, quotes or contact details; examples must say they are examples.
