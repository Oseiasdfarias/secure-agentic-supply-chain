import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { applyTheme, initialTheme } from "./theme";
import "./style.css";

// Before the first render, so the page never flashes the wrong theme (no inline script: the CSP forbids it).
const theme = initialTheme(localStorage, window.matchMedia("(prefers-color-scheme: dark)").matches);
applyTheme(theme);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App initialTheme={theme} />
  </StrictMode>,
);
