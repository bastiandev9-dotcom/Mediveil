import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import PasswordInput from "../components/PasswordInput";
import PatientForm from "../components/PatientForm";
import { useSessionState } from "../hooks/useSessionState";
import {
  downloadUrl,
  embed,
  EmbedResult,
  EMPTY_RECORD,
  errorMessage,
  isAbortError,
  PatientRecord,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

export default function EmbedPage() {
  const [file, setFile] = useState<File | null>(null);
  const [record, setRecord] = useState<PatientRecord>(EMPTY_RECORD);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useSessionState<EmbedResult | null>(
    "mediveil.embed.result",
    null,
  );
  const [error, setError] = useState("");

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
      setResult(await embed(file, record, password, controller.signal));
    } catch (err: any) {
      if (!isAbortError(err)) setError(errorMessage(err));
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-5">
      <Dropzone
        label="Citra medis (carrier)"
        accept={IMAGE_ACCEPT}
        file={file}
        onFile={setFile}
        disabled={busy}
      />

      <PatientForm value={record} onChange={setRecord} />

      <PasswordInput
        className={input}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Password (opsional, AES-256-GCM)"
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
            <Badge ok={result.encrypted}>
              {result.encrypted ? "AES-256-GCM" : "Tanpa enkripsi"}
            </Badge>
            <span className="text-xs text-slate-400">
              {result.used_bits.toLocaleString()} /{" "}
              {result.capacity_bits.toLocaleString()} bit · {result.copies} salinan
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
