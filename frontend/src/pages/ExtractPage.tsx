import { useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import {
  errorMessage,
  extract,
  ExtractResult,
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
  { key: "lab_results", label: "Hasil lab" },
  { key: "notes", label: "Catatan" },
];

export default function ExtractPage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method | "auto">("auto");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ExtractResult | null>(null);
  const [error, setError] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra stego dulu");
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await extract(file, password, method, roiMode, mask));
    } catch (err: any) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Dropzone
          label="Citra stego medis"
          accept={IMAGE_ACCEPT}
          file={file}
          onFile={setFile}
        />
        <Dropzone
          label="Mask ROI (opsional; sama seperti saat embed)"
          accept="image/png,image/bmp,image/tiff"
          file={mask}
          onFile={setMask}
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
            <option value="auto">Auto (coba semua)</option>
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
            placeholder="Jika data dienkripsi"
          />
        </label>
      </div>

      <button
        type="submit"
        disabled={busy || !file}
        className="w-full rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {busy ? "Mengekstrak…" : "Ekstrak Data Rekam Medis"}
      </button>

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
          </div>

          {result.record && (
            <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-2">
              {FIELDS.filter((f) => result.record?.[f.key] !== undefined).map(
                (f) => (
                  <div key={f.key}>
                    <dt className="text-[10px] uppercase tracking-wide text-slate-500">
                      {f.label}
                    </dt>
                    <dd>{String(result.record?.[f.key])}</dd>
                  </div>
                ),
              )}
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
          {result.error && <p className="text-sm text-rose-400">{result.error}</p>}
        </div>
      )}
    </form>
  );
}
