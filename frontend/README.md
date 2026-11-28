# SurveyGuard Frontend 🛡️

The React 19 + TypeScript + Vite frontend for **SurveyGuard**.

Please refer to the main [Project README](../README.md) for full project documentation, features, architecture, and backend integration details.

## Interface

- Vite builds the React application and configures Tailwind and file-based routing with automatic route code splitting. [vite.config.ts:defineConfig]
- The ESLint configuration applies TypeScript, React Hooks, and React Refresh rules to TypeScript source. [eslint.config.js:defineConfig]
- [Application source](./src/README.md) indexes the browser entry point, routes, components, and API client.

## Invariants

- The `@` import alias resolves to `src`. [vite.config.ts:defineConfig]
- ESLint excludes the generated `dist` directory. [eslint.config.js:globalIgnores]

## Side Effects

- In development Vite proxies `/api` to `http://localhost:8000`. [vite.config.ts:defineConfig]
- The production build runs TypeScript build mode and emits the Vite bundle. [package.json:scripts.build]

## Verification

- From `frontend`, run `pnpm build`.

## Quick Start

```bash
pnpm install
pnpm dev
```

To build for production:

```bash
pnpm build
```
