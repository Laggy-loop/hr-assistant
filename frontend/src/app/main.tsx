import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { fa } from "../shared/i18n/fa";
import "../shared/ui/global.css";

// Persian title is set from the i18n module (index.html keeps an English fallback).
document.title = fa.app.title;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
