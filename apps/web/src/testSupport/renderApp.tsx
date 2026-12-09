import { render, screen } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { App, type AppProps } from "../App";
import { createQueryClient } from "../api/queries";

/** The router resolves its first route asynchronously, so wait until the composer exists. */
export async function renderApp(props: AppProps = {}) {
  const result = render(<App {...props} />);
  await screen.findByLabelText("Câu hỏi về luật lao động");
  return result;
}

/** For a component that reads server data through TanStack Query. */
export function renderWithQuery(ui: ReactElement) {
  return render(<QueryClientProvider client={createQueryClient()}>{ui}</QueryClientProvider>);
}
