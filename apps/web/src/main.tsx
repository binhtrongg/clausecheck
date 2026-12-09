import { StrictMode } from "react";
import { createBrowserHistory } from "@tanstack/react-router";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { consumeLoginError } from "./session/loginError";
import "./styles.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing #root element");
}

createRoot(root).render(
  <StrictMode>
    <App loginError={consumeLoginError()} history={createBrowserHistory()} />
  </StrictMode>,
);
