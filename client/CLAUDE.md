# Client

- React 19, Vite 8, TypeScript 6 (dependency-cruiser does not work with TypeScript 7.0. Move to 7.1 when it is released.). Run from the repository root: `pnpm --filter @franca/client test`, `typecheck`, `boundaries`, `build`.
- Features go in `src/features/<name>/`. A feature may import another feature only through that feature's `index.ts` or `index.tsx`. `pnpm --filter @franca/client boundaries` checks this.
- Shared components are typed with their entry in `contracts/ui/components.ts`. A change to those props is a change to the contract.
- Browser tests are in `e2e/` and run with `pnpm --filter @franca/client e2e` against the built client and the real server. Put a Chromium path in FRANCA_CHROMIUM if Playwright's own Chromium is not installed.
- Accessibility: every component has a test with an axe check (`expectNoAxeViolations` in `src/testing/axe.ts`), and interactive components are built with React Aria Components. The browser tests check pages with `expectNoAccessibilityViolations` in `e2e/helpers.ts`.
- Sign-in messages that are used on several pages are in `src/account/messages.tsx`, and the date format is in `src/format.ts`.
- Interface text follows the writing rules in the language-standard skill and is reviewed by an independent agent.
- The API types in `src/api/schema.d.ts` are generated from `contracts/openapi.yaml` by `scripts/update-contract` (or `pnpm --filter @franca/client generate:api`). The pipeline fails if they are out of date.
- Tests use a mock API made from the contract (`src/mocks/`). A request that no handler answers fails the test. To give a specific answer in a test, use `server.use(http.get(...))`.
- Property tests are written with fast-check (`fc.assert` in Vitest's `it`). Give `size: "max"` with a `maxLength`, because fast-check generates small values by default. Scorecard's Fuzzing check counts a `.ts` file that imports fast-check.
- `pnpm build` writes `dist/THIRD-PARTY-LICENSES.txt` with the licences of the bundled packages (`build/third-party-licenses.ts`) and checks it against the source maps (`build/check-third-party-licenses.ts`), so keep `build.sourcemap` on. The build stops if a bundled package has no licence file. The check needs Node 22.18 or later, which runs TypeScript files without a build step.
