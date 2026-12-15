import { useEffect, useRef, useState } from "react";
import Dropzone from "../Dropzone";
import PatientForm from "../components/PatientForm";
import MetricGrid from "../components/MetricGrid";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import { useSessionState } from "../hooks/useSessionState";
import {
  capacity,
  CapacityResult,
  Ecc,
  embed,
  EmbedResult,
  EMPTY_RECORD,
  errorMessage,
  isAbortError,
  Method,
  METHODS,
  PatientRecord,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

export default function EmbedPage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [record, setRecord] = useState<PatientRecord>(EMPTY_RECORD);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method>("hybrid");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [ecc, setEcc] = useState<Ecc>("none");
  const [parity, setParity] = useState(32);
  const [busy, setBusy] = useState(false);
  const [cap, setCap] = useState<CapacityResult | null>(null);
  const [capError, setCapError] = useState("");
  const [result, setResult] = useSessionState<EmbedResult | null>(
    "mediveil.embed.result",
    null,
  );
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) {
      setCap(null);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      capacity(file, method, roiMode, password, mask, controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) {
            setCap(data);
            setCapError("");
          }
        })
        .catch((err) => {
          if (controller.signal.aborted || isAbortError(err)) return;
          setCap(null);
          setCapError(errorMessage(err));
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [file, method, roiMode, password, mask]);

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra medis dulu");
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setResult(
        await embed(
          file,
          record,
          password,
          method,
          roiMode,
          ecc,
          ecc === "rs" ? parity : 0,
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
      <div className="grid gap-4 sm:grid-cols-2">
        <Dropzone
          label="Citra medis (carrier)"
          accept={IMAGE_ACCEPT}
          file={file}
          onFile={setFile}
          disabled={busy}
        />
        <Dropzone
          label="Mask ROI (opsional, wajib untuk mode manual)"
          accept="image/png,image/bmp,image/tiff"
          file={mask}
          onFile={setMask}
          disabled={busy}
        />
      </div>

      <PatientForm value={record} onChange={setRecord} />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Metode</span>
          <select
            className={input}
            value={method}
            onChange={(e) => setMethod(e.target.value as Method)}
          >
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
          <span className="text-xs text-slate-400">ECC</span>
          <select
            className={input}
            value={ecc}
            onChange={(e) => setEcc(e.target.value as Ecc)}
          >
            <option value="none">Tanpa ECC</option>
            <option value="rs">Reed-Solomon</option>
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-xs text-slate-400">
            Parity RS {ecc === "rs" ? "(1-64)" : ""}
          </span>
          <input
            className={input}
            type="number"
            min={1}
            max={64}
            disabled={ecc !== "rs"}
            value={parity}
            onChange={(e) => setParity(Number(e.target.value))}
          />
        </label>
      </div>

      <input
        type="password"
        className={input}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Password (opsional, AES-256-GCM)"
      />

      {file && (
        <div className="rounded-lg border border-slate-700 bg-slate-900/60 p-4">
          {capError && <p className="text-sm text-rose-400">{capError}</p>}
          {cap && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <Badge ok>
                  Kapasitas {cap.capacity_bits.toLocaleString()} bit
                </Badge>
                <span className="text-xs text-slate-400">
                  {cap.pixels.toLocaleString()} piksel · ROI{" "}
                  {(cap.roi_ratio * 100).toFixed(1)}%
                </span>
              </div>
              <img
                src={`data:image/png;base64,${cap.overlay_png_b64}`}
                alt="overlay ROI"
                className="max-h-64 w-full rounded-lg border border-slate-700 object-contain"
              />
            </div>
          )}
        </div>
      )}

      <div className="flex flex-col gap-2 sm:flex-row">
        <button
          type="submit"
          disabled={busy || !file}
          className="flex-1 rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Menyisipkan…" : "Sisipkan Data Rekam Medis"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="space-y-3 rounded-lg border border-emerald-700 bg-emerald-900/20 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Badge ok>Metode {result.method.toUpperCase()}</Badge>
            <Badge ok={result.encrypted}>
              {result.encrypted ? "AES-256-GCM" : "Tanpa enkripsi"}
            </Badge>
            {result.ecc === "rs" && (
              <Badge ok>RS parity {result.parity}</Badge>
            )}
            <span className="text-xs text-slate-400">
              {result.used_bits.toLocaleString()} /{" "}
              {result.capacity_bits.toLocaleString()} bit
            </span>
          </div>
          <MetricGrid metrics={result.metrics} />
          <a
            href={result.download_url.startsWith("/api") ? result.download_url : `/api${result.download_url}`}
            download={result.output_name}
            className="inline-block rounded bg-emerald-600 px-4 py-2 font-medium hover:bg-emerald-500"
          >
            Unduh {result.output_name}
          </a>
        </div>
      )}
    </form>
  );
}
