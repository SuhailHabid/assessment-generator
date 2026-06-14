import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { api } from "./lib/api";
import AssessmentPage from "./pages/AssessmentPage";
import HomePage from "./pages/HomePage";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

/* Small badge showing whether questions come from the LLM or the mock provider. */
function ProviderBadge() {
  const { data } = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  if (!data) return null;
  const isLlm = data.provider === "anthropic";
  return (
    <span
      className={`rounded border px-2 py-1 text-xs font-semibold ${
        isLlm
          ? "border-green-300 bg-green-50 text-green-800"
          : "border-amber-300 bg-amber-50 text-amber-800"
      }`}
    >
      {isLlm ? `LLM: ${data.model ?? "unknown"}` : "Mock provider (no API key set)"}
    </span>
  );
}

function App() {
  return (
    <div className="min-h-screen bg-slate-100 text-slate-800">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <Link to="/" className="text-xl font-bold hover:text-slate-600">
            Assessment Generator
          </Link>
          <ProviderBadge />
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-8">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/assessments/:id" element={<AssessmentPage />} />
        </Routes>
      </main>

      <footer className="mx-auto max-w-5xl px-6 pb-8 text-xs text-slate-500">
        Generated questions are drafts: an academic must review the quality flags
        and moderate content before use in a live assessment.
      </footer>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
