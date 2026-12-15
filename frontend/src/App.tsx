import { useState } from "react";
import EmbedPage from "./pages/EmbedPage";
import ExtractPage from "./pages/ExtractPage";
import AnalyzePage from "./pages/AnalyzePage";
import RobustnessPage from "./pages/RobustnessPage";
import ComparePage from "./pages/ComparePage";

type Tab = "embed" | "extract" | "analyze" | "robustness" | "compare";

const TABS: { id: Tab; label: string }[] = [
  { id: "embed", label: "Sisipkan" },
  { id: "extract", label: "Ekstrak" },
  { id: "analyze", label: "Analisis" },
  { id: "robustness", label: "Ketahanan" },
  { id: "compare", label: "Perbandingan" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("embed");

  return (
    <div className="mx-auto min-h-screen max-w-5xl px-4 py-10">
      <header className="mb-8 text-center">
        <h1 className="text-3xl font-bold">MediVeil</h1>
        <p className="mt-1 text-sm text-slate-400">
          Pengamanan data rekam medis pada citra medis dengan hybrid PVD-LSB
        </p>
        <p className="mt-1 text-xs text-slate-500">
          AES-256-GCM · SHA-256 · Reed-Solomon · ROI masking
        </p>
      </header>

      <nav className="mb-6 flex flex-wrap justify-center gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-lg px-5 py-2 text-sm font-medium transition ${
              tab === t.id
                ? "bg-indigo-600"
                : "bg-slate-800 hover:bg-slate-700"
            }`}
          >
            {t.label}
          </button>
        ))}
      </nav>

      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
        <div className={tab === "embed" ? "" : "hidden"}>
          <EmbedPage />
        </div>
        <div className={tab === "extract" ? "" : "hidden"}>
          <ExtractPage />
        </div>
        <div className={tab === "analyze" ? "" : "hidden"}>
          <AnalyzePage />
        </div>
        <div className={tab === "robustness" ? "" : "hidden"}>
          <RobustnessPage />
        </div>
        <div className={tab === "compare" ? "" : "hidden"}>
          <ComparePage />
        </div>
      </div>

      <footer className="mt-8 text-center text-xs text-slate-600">
        Prototipe akademik. Gunakan data pasien fiktif dan citra medis
        berlisensi terbuka. Bukan pengganti standar keamanan klinis.
      </footer>
    </div>
  );
}
