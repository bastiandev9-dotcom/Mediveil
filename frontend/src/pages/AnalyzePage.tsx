import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import MetricGrid from "../components/MetricGrid";
import { useSessionState } from "../hooks/useSessionState";
import {
  analyze,
  AnalyzeResult,
  errorMessage,
  isAbortError,
  Method,
  METHODS,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

export default function AnalyzePage() {
  const [original, setOriginal] = useState<File | null>(null);
  const [stego, setStego] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method | "auto">("auto");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useSessionState<AnalyzeResult | null>(
    "mediveil.analyze.result",
    null,
  );
  const [error, setError] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!original || !stego) return setError("pilih citra asli dan stego");
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setResult(
        await analyze(
          original,
          stego,
          password,
          method,
          roiMode,
          mask,
          controller.signal,
        ),
      );
    } catch (err: any) {
      if (!isAbortError(err)) setError(errorMessage(err));
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-3">
        <Dropzone
          label="Citra asli"
          accept={IMAGE_ACCEPT}
          file={original}
          onFile={setOriginal}
          disabled={busy}
        />
        <Dropzone
          label="Citra stego"
          accept={IMAGE_ACCEPT}
          file={stego}
          onFile={setStego}
          disabled={busy}
        />
        <Dropzone
          label="Mask ROI (opsional)"
          accept="image/png,image/bmp,image/tiff"
          file={mask}
          onFile={setMask}
          disabled={busy}
        />
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Metode</span>
          <select
            className={input}
            value={method}
            onChange={(e) => setMethod(e.target.value as Method | "auto")}
          >
            <option value="auto">Auto</option>
            {METHODS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-xs text-slate-400">ROI</span>
          <select
            className={input}
            value={roiMode}
            onChange={(e) => setRoiMode(e.target.value as RoiMode)}
          >
            <option value="auto">Auto (Otsu)</option>
            <option value="manual">Manual (mask)</option>
            <option value="none">Tanpa ROI</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Password</span>
          <input
            type="password"
            className={input}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Jika ada"
          />
        </label>
      </div>

      <div className="flex flex-col gap-2 sm:flex-row">
        <button
          type="submit"
          disabled={busy || !original || !stego}
          className="flex-1 rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Menganalisis…" : "Analisis Kualitas"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="space-y-4">
          <MetricGrid metrics={result.metrics} />
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge ok={result.extract.ok}>
              {result.extract.ok ? "Payload terbaca" : "Payload gagal"}
            </Badge>
            <Badge ok={result.extract.hash_valid}>
              {result.extract.hash_valid ? "SHA-256 valid" : "SHA-256 tidak cocok"}
            </Badge>
            <span className="text-xs text-slate-400">
              metode: {result.extract.method}
            </span>
          </div>
          {result.extract.error && (
            <p className="text-sm text-rose-400">{result.extract.error}</p>
          )}

          <div>
            <p className="mb-1 text-xs uppercase tracking-wide text-slate-400">
              Diff heatmap (perubahan diperbesar)
            </p>
            <img
              src={`data:image/png;base64,${result.diff_png_b64}`}
              alt="diff"
              className="w-full rounded-lg border border-slate-700"
            />
          </div>

          {result.warnings.length > 0 && (
            <ul className="space-y-1 rounded-lg border border-amber-700 bg-amber-900/20 p-3 text-sm text-amber-300">
              {result.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </form>
  );
}
