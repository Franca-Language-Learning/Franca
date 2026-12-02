// The app's root: data fetching (TanStack Query) and routes (TanStack Router).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createBrowserHistory,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Link,
  Outlet,
  RouterProvider,
  useRouter,
} from "@tanstack/react-router";
import { useState } from "react";
import { RouterProvider as AriaRouterProvider } from "react-aria-components";
import { DevicesPage } from "./features/devices";
import { HomePage } from "./features/home";
import { type LessonMode, LessonPage } from "./features/lesson-player";
import { PasskeysPage } from "./features/passkeys";
import { RecoveryCodeSignInPage, RecoveryCodesPage } from "./features/recovery-codes";
import { SettingsPage } from "./features/settings";
import { SignInPage } from "./features/sign-in";

function NotFound() {
  return (
    <main>
      <h1>Page not found</h1>
      <p>
        There is no page at this address. <Link to="/">Go to the home page</Link>.
      </p>
    </main>
  );
}

/**
 * The frame of the routes. Links from React Aria Components, such as the Link of the component library, open a path in
 * the app through the app's router, so the page is not loaded again. A link to another site, or one that opens in a
 * new tab, is followed by the browser.
 */
export function RouteFrame() {
  const router = useRouter();
  return (
    <AriaRouterProvider navigate={(to) => router.navigate({ to })} useHref={(to) => router.buildLocation({ to }).href}>
      <Outlet />
    </AriaRouterProvider>
  );
}

const rootRoute = createRootRoute({ component: RouteFrame, notFoundComponent: NotFound });
const homeRoute = createRoute({ getParentRoute: () => rootRoute, path: "/", component: HomePage });
const signInRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/sign-in",
  validateSearch: (search: Record<string, unknown>): { error?: string } =>
    typeof search.error === "string" ? { error: search.error } : {},
  component: function SignInRouteComponent() {
    return <SignInPage error={signInRoute.useSearch().error} />;
  },
});
const passkeysRoute = createRoute({ getParentRoute: () => rootRoute, path: "/passkeys", component: PasskeysPage });
const recoveryCodesRoute = createRoute({ getParentRoute: () => rootRoute, path: "/recovery-codes", component: RecoveryCodesPage });
const recoverySignInRoute = createRoute({ getParentRoute: () => rootRoute, path: "/sign-in/recovery-code", component: RecoveryCodeSignInPage });
const devicesRoute = createRoute({ getParentRoute: () => rootRoute, path: "/devices", component: DevicesPage });
const settingsRoute = createRoute({ getParentRoute: () => rootRoute, path: "/settings", component: SettingsPage });
const LESSON_MODES: readonly LessonMode[] = ["learn", "redo", "preview"];
const lessonRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/courses/$language/lessons/$lessonKey",
  validateSearch: (search: Record<string, unknown>): { mode?: LessonMode } =>
    LESSON_MODES.includes(search.mode as LessonMode) ? { mode: search.mode as LessonMode } : {},
  component: function LessonRouteComponent() {
    const { language, lessonKey } = lessonRoute.useParams();
    const mode = lessonRoute.useSearch().mode ?? "learn";
    // A new key for another lesson or mode, so that the page starts again with a new run.
    return <LessonPage key={`${language} ${lessonKey} ${mode}`} language={language} lessonKey={lessonKey} mode={mode} />;
  },
});
const routeTree = rootRoute.addChildren([homeRoute, signInRoute, passkeysRoute, recoveryCodesRoute, recoverySignInRoute, devicesRoute, settingsRoute, lessonRoute]);

function makeRouter(initialPath?: string) {
  const history = initialPath ? createMemoryHistory({ initialEntries: [initialPath] }) : createBrowserHistory();
  return createRouter({ routeTree, history });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}

/** initialPath is for tests. In the browser, the path is read from the address bar. */
export function AppRoot({ initialPath }: { initialPath?: string }) {
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: initialPath ? false : 2 } } }));
  const [router] = useState(() => makeRouter(initialPath));
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
