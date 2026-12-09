# Frontend — Next.js

Read the root `CLAUDE.md` first. Also read `AGENTS.md` in this folder: Next.js writes it, and it says that this Next.js version (16) differs from older versions. Check the docs in `node_modules/next/dist/docs/` before you use a Next.js API.

## Layout

```
src/proxy.ts                 Clerk route protection (Next.js 16 uses proxy.ts, not middleware.ts)
src/app/(auth)/sign-in/      Clerk sign-in. No public sign-up (invitation only)
src/app/(erp)/<module>/      Pages. Same module names as the backend
src/features/<module>/       Components, hooks, and forms for one module
src/features/shell/          Navigation and layout parts
src/components/ui/           Base components (Button, Checkbox). Our own parts, not shadcn/ui
src/components/erp/          Shared ERP parts: Amount, StatusMark, WaitBar (later: line grid, money input)
src/lib/design-preview.ts    DESIGN_PREVIEW flag: dev-only page access without Clerk, for screenshots
src/lib/api/client.ts        useApi(): typed client with the Clerk token
src/lib/api/generated/       GENERATED from the FastAPI schema. Do not edit. Run `make gen-client`
src/lib/format.ts            Indian money, quantity, and date formats
e2e/                         Playwright tests for scenarios A–E (later)
```

## Rules

1. **No business rules here.** Calculations of tax, cost, stock, or totals come from the API. The UI can show a preview, but the API value is final.
2. **API calls only through `useApi()`** with TanStack Query. Never write request or response types by hand.
3. **Money and quantity** arrive as strings. Show them with `formatMoney` and `formatQty`. Do not do arithmetic with `Number` for money.
4. **Clerk v7:** use `<Show>` for signed-in and signed-out content. `SignedIn` and `SignedOut` are removed in this version.
5. **Cache Components are on** (Next.js 16 default). A client component that reads the URL (`usePathname`, Clerk `<SignIn>`, `<UserButton>`) must be inside `<Suspense>`. Run `make build-frontend` to find these errors; `npm run dev` does not show all of them.
6. **Roles and permissions** come from the ERP API, not from Clerk metadata.
7. **Design:** use the impeccable skill for design work. Follow `DESIGN.md` in the repository root. Do not invent a new style for each page.
8. **Design preview:** `DESIGN_PREVIEW=1 npm run dev` opens ERP pages without a sign-in. It works only in `next dev`. Never set it in a deployed environment.
9. **Load states:** Every new component that waits for data must show a skeleton that matches its layout. Keep load, empty, and error states distinct. Use the shared skeleton parts in `src/components/erp/skeleton.tsx`.

## Commands

```bash
npm run dev         # http://localhost:3000
npm run lint
npm run typecheck
npm run test
```
