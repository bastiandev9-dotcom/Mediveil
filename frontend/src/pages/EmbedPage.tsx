import { useEffect, useRef, useState } from "react";
import Dropzone from "../Dropzone";
import PatientForm from "../components/PatientForm";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import PasswordInput from "../components/PasswordInput";
import RoiControls from "../components/RoiControls";
import { useSessionState } from "../hooks/useSessionState";
import {
  downloadUrl,
  embed,
  EmbedResult,
  EMPTY_RECORD,
  errorMessage,
  ExamType,
  isAbortError,
  Method,
  METHODS,
  PatientRecord,
  preview,
  PreviewResult,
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
  const [method, setMethod] = useState<Method>("dct-qim");
  const [parity, setParity] = useState(128);
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [examType, setExamType] = useState<ExamType>("internal");
  const [busy, setBusy] = useState(false);
  const [previewInfo, setPreviewInfo] = useState<PreviewResult | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [result, setResult] = useSessionState<EmbedResult | null>(
    "mediveil.embed.result",
    null,
  );
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) {
      setPreviewInfo(null);
      setPreviewError("");
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      preview(file, method, password, roiMode, mask, controller.signal)
        .then((data) => {
          if (!controller.signal.aborted) {
            setPreviewInfo(data);
            setPreviewError("");
          }
        })
        .catch((err) => {
          if (controller.signal.aborted || isAbortError(err)) return;
          setPreviewInfo(null);
          setPreviewError(errorMessage(err));
        });
    }, 300);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [file, method, password, roiMode, mask]);

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra medis dulu");
    if (
      !record.name.trim() ||
      !record.medical_record_id.trim() ||
      !record.diagnosis.trim()
    ) {
      return setError("isi nama pasien, no. rekam medis, dan diagnosis");
    }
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
          parity,
          roiMode,
          examType,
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
      <div className="grid gap-2 sm:grid-cols-2">
        {(["internal", "external"] as ExamType[]).map((id) => {
          const active = examType === id;
          return (
            <button
              type="button"
              key={id}
              onClick={() => setExamType(id)}
              className={`rounded-lg border px-4 py-3 text-left transition ${
                active
                  ? "border-indigo-500 bg-indigo-500/10"
                  : "border-slate-700 bg-slate-900 hover:border-slate-500"
              }`}
            >
              <span className="font-semibold">
                {id === "internal" ? "Dalam tubuh (X-ray)" : "Luar tubuh (warna)"}
              </span>
              <span className="mt-0.5 block text-xs text-slate-400">
                {id === "internal"
                  ? "Hanya menerima citra grayscale"
                  : "Hanya menerima citra berwarna (RGB)"}
              </span>
            </button>
          );
        })}
      </div>

      <Dropzone
        label="Citra medis (carrier)"
        accept={IMAGE_ACCEPT}
        file={file}
        onFile={setFile}
        disabled={busy}
      />

      {file && (
        <div className="rounded-lg border border-slate-700 bg-slate-900/60 p-4">
          {previewError && <p className="text-sm text-rose-400">{previewError}</p>}
          {previewInfo && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 text-sm">
                <Badge ok>
                  Kapasitas {previewInfo.capacity_bits.toLocaleString()} bit
                </Badge>
                <span className="text-xs text-slate-400">
                  {previewInfo.pixels.toLocaleString()} piksel · ROI{" "}
                  {(previewInfo.roi_ratio * 100).toFixed(1)}%
                </span>
              </div>
              {previewInfo.overlay_png_b64 && (
                <img
                  src={`data:image/png;base64,${previewInfo.overlay_png_b64}`}
                  alt="overlay ROI"
                  className="max-h-64 w-full rounded-lg border border-slate-700 object-contain"
                />
              )}
            </div>
          )}
        </div>
      )}

      <PatientForm value={record} onChange={setRecord} />

      <div className="grid gap-3 sm:grid-cols-2">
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
          <span className="text-xs text-slate-400">
            Parity Reed-Solomon (0 = tanpa ECC)
          </span>
          <input
            className={input}
            type="number"
            min={0}
            max={192}
            value={parity}
            onChange={(e) => setParity(Number(e.target.value))}
          />
        </label>
      </div>

      <PasswordInput
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Password (opsional, AES-256-GCM)"
      />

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
          {busy ? "Menyisipkan…" : "Sisipkan Data Rekam Medis"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="space-y-3 rounded-lg border border-emerald-700 bg-emerald-900/20 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <Badge ok>Metode {result.method}</Badge>
            <Badge ok={result.encrypted}>
              {result.encrypted ? "AES-256-GCM" : "Tanpa enkripsi"}
            </Badge>
            <Badge ok>{result.copies} salinan</Badge>
            <span className="text-xs text-slate-400">
              {result.used_bits.toLocaleString()} /{" "}
              {result.capacity_bits.toLocaleString()} bit
            </span>
          </div>
          <a
            href={downloadUrl(result.download_url)}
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
