import {
  createRootRoute,
  createRoute,
  createRouter,
  redirect,
  type RouterHistory,
} from "@tanstack/react-router";
import type { ReactNode } from "react";

/** "/" is a new conversation; "/c/:conversationId" is a stored one. */
export function createAppRouter(history: RouterHistory, shell: () => ReactNode) {
  const rootRoute = createRootRoute({ component: shell });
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
    routeTree: rootRoute.addChildren([startRoute, conversationRoute, unknownRoute]),
    history,
  });
}

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof createAppRouter>;
  }
}
