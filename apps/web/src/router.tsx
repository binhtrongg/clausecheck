import {
  createRootRoute,
  createRoute,
  createRouter,
  redirect,
  useRouterState,
  type RouterHistory,
} from "@tanstack/react-router";
import type { ReactNode } from "react";
import { DATA_POLICY_PATH, DataPolicyPage } from "./pages/DataPolicyPage";

/** "/" is a new conversation; "/c/:conversationId" is a stored one; the policy is a page. */
export function createAppRouter(history: RouterHistory, shell: () => ReactNode) {
  // The policy needs no session or chat, so it replaces the shell instead of sitting in it.
  function Root() {
    const pathname = useRouterState({ select: (state) => state.location.pathname });
    return pathname === DATA_POLICY_PATH ? <DataPolicyPage /> : shell();
  }
  const rootRoute = createRootRoute({ component: Root });
  const policyRoute = createRoute({ getParentRoute: () => rootRoute, path: DATA_POLICY_PATH });
  const startRoute = createRoute({ getParentRoute: () => rootRoute, path: "/" });
  const conversationRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "/c/$conversationId",
  });
  // An unknown path is the start page, not an error screen.
  const unknownRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: "$",
    beforeLoad: () => {
      throw redirect({ to: "/", replace: true });
    },
  });
  return createRouter({
    routeTree: rootRoute.addChildren([startRoute, conversationRoute, policyRoute, unknownRoute]),
    history,
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
