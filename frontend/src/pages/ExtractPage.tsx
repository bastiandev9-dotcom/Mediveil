import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import PasswordInput from "../components/PasswordInput";
import RoiControls from "../components/RoiControls";
import { useSessionState } from "../hooks/useSessionState";
import {
  errorMessage,
  extract,
  ExtractResult,
  isAbortError,
  Method,
  METHODS,
  PatientRecord,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

const FIELDS: { key: keyof PatientRecord; label: string }[] = [
  { key: "name", label: "Nama pasien" },
  { key: "medical_record_id", label: "No. rekam medis" },
  { key: "age", label: "Usia" },
  { key: "sex", label: "Jenis kelamin" },
  { key: "diagnosis", label: "Diagnosis" },
  { key: "lab_results", label: "Hasil laboratorium" },
  { key: "notes", label: "Catatan" },
];

export default function ExtractPage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method | "auto">("auto");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useSessionState<ExtractResult | null>(
    "mediveil.extract.result",
    null,
  );
  const [error, setError] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra stego dulu");
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setResult(
        await extract(
          file,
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

  const modeLabel =
    result?.image_mode === "L"
      ? "Grayscale (dalam tubuh)"
      : result?.image_mode === "RGB"
        ? "Warna (luar tubuh)"
        : null;

  return (
    <form onSubmit={submit} className="space-y-5">
      <Dropzone
        label="Citra stego medis"
        accept={IMAGE_ACCEPT}
        file={file}
        onFile={setFile}
        disabled={busy}
      />

      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Metode</span>
          <select
            className={input}
            value={method}
            onChange={(e) => setMethod(e.target.value as Method | "auto")}
          >
            <option value="auto">Auto (coba semua)</option>
            {METHODS.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Password</span>
          <PasswordInput
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Jika data dienkripsi"
          />
        </label>
      </div>

      <RoiControls
        roiMode={roiMode}
        onRoiMode={setRoiMode}
        mask={mask}
        onMask={setMask}
        disabled={busy}
      />

      <div className="flex flex-col gap-2 sm:flex-row">
        <button
          type="submit"
          disabled={busy || !file}
          className="flex-1 rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Mengekstrak…" : "Ekstrak Data Rekam Medis"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="space-y-3 rounded-lg border border-slate-700 bg-slate-900/60 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge ok={result.ok}>
              {result.ok ? "Data terekstrak" : "Ekstraksi gagal"}
            </Badge>
            <Badge ok={result.hash_valid}>
              {result.hash_valid ? "SHA-256 valid" : "SHA-256 tidak cocok"}
            </Badge>
            <Badge ok={result.encrypted}>
              {result.encrypted ? "Terenkripsi" : "Plain"}
            </Badge>
            <span className="text-xs text-slate-400">
              metode: {result.method}
            </span>
            {modeLabel && (
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                {modeLabel}
              </span>
            )}
          </div>

          {result.record && (
            <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-2">
              {FIELDS.filter(
                (f) => result.record?.[f.key] !== undefined,
              ).map((f) => (
                <div key={f.key}>
                  <dt className="text-[10px] uppercase tracking-wide text-slate-500">
                    {f.label}
                  </dt>
                  <dd>{String(result.record?.[f.key])}</dd>
                </div>
              ))}
              {result.record._raw && (
                <div className="sm:col-span-2">
                  <dt className="text-[10px] uppercase tracking-wide text-slate-500">
                    Isi mentah
                  </dt>
                  <dd className="whitespace-pre-wrap break-all text-xs text-amber-300">
                    {result.record._raw}
                  </dd>
                </div>
              )}
            </dl>
          )}
          {!result.record && result.message !== null && (
            <p className="whitespace-pre-wrap break-words text-sm">
              {result.message}
            </p>
          )}
          {result.error && <p className="text-sm text-rose-400">{result.error}</p>}
        </div>
      )}
    </form>
  );
}
