import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./design-tokens.css";
import latinFont from "@fontsource-variable/noto-sans/files/noto-sans-latin-wght-normal.woff2?url";

const preload = document.createElement("link");
preload.rel = "preload";
preload.as = "font";
preload.type = "font/woff2";
preload.crossOrigin = "anonymous";
preload.href = latinFont;
document.head.appendChild(preload);

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing #root element");
}

if (import.meta.env.DEV && window.location.pathname === "/dev/tokens") {
  void import("./dev/TokenPreview").then(({ TokenPreview }) => {
    createRoot(root).render(<StrictMode><TokenPreview /></StrictMode>);
  });
} else {
  createRoot(root).render(<StrictMode><App /></StrictMode>);
}
