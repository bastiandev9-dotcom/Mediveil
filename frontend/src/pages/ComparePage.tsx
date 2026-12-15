import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import PatientForm from "../components/PatientForm";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import { useSessionState } from "../hooks/useSessionState";
import {
  compare,
  CompareRow,
  EMPTY_RECORD,
  errorMessage,
  isAbortError,
  PatientRecord,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

interface VariantFlags {
  lsb: boolean;
  pvd: boolean;
  hybrid: boolean;
  hybridRs: boolean;
}

const VARIANT_LABELS: { key: keyof VariantFlags; label: string }[] = [
  { key: "lsb", label: "LSB murni" },
  { key: "pvd", label: "PVD murni" },
  { key: "hybrid", label: "Hybrid PVD-LSB" },
  { key: "hybridRs", label: "Hybrid + Reed-Solomon" },
];

export default function ComparePage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [record, setRecord] = useState<PatientRecord>(EMPTY_RECORD);
  const [password, setPassword] = useState("");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [flags, setFlags] = useState<VariantFlags>({
    lsb: true,
    pvd: true,
    hybrid: true,
    hybridRs: true,
  });
  const [parity, setParity] = useState(32);
  const [busy, setBusy] = useState(false);
  const [rows, setRows] = useSessionState<CompareRow[] | null>(
    "mediveil.compare.rows",
    null,
  );
  const [error, setError] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra medis dulu");
    const methods: string[] = [];
    const parities: number[] = [];
    if (flags.lsb) {
      methods.push("lsb");
      parities.push(0);
    }
    if (flags.pvd) {
      methods.push("pvd");
      parities.push(0);
    }
    if (flags.hybrid) {
      methods.push("hybrid");
      parities.push(0);
    }
    if (flags.hybridRs) {
      methods.push("hybrid");
      parities.push(parity);
    }
    if (methods.length === 0) return setError("pilih minimal satu varian");

    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setRows(
        await compare(
          file,
          record,
          password,
          methods,
          parities,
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
      <div className="grid gap-4 sm:grid-cols-2">
        <Dropzone
          label="Citra medis (carrier)"
          accept={IMAGE_ACCEPT}
          file={file}
          onFile={setFile}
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

      <PatientForm value={record} onChange={setRecord} />

      <div className="grid gap-3 sm:grid-cols-3">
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
            placeholder="Opsional"
          />
        </label>
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Parity RS</span>
          <input
            className={input}
            type="number"
            min={1}
            max={64}
            value={parity}
            onChange={(e) => setParity(Number(e.target.value))}
          />
        </label>
      </div>

      <fieldset className="rounded-lg border border-slate-700 p-3">
        <legend className="px-1 text-xs uppercase tracking-wide text-slate-400">
          Varian yang dibandingkan
        </legend>
        <div className="flex flex-wrap gap-4">
          {VARIANT_LABELS.map(({ key, label }) => (
            <label
              key={key}
              className="flex items-center gap-2 text-sm text-slate-300"
            >
              <input
                type="checkbox"
                checked={flags[key]}
                onChange={() =>
                  setFlags((current) => ({ ...current, [key]: !current[key] }))
                }
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="flex flex-col gap-2 sm:flex-row">
        <button
          type="submit"
          disabled={busy || !file}
          className="flex-1 rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Membandingkan…" : "Jalankan Perbandingan"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {rows && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="py-2 pr-2">Varian</th>
                <th className="py-2 pr-2">Kapasitas</th>
                <th className="py-2 pr-2">PSNR</th>
                <th className="py-2 pr-2">SSIM</th>
                <th className="py-2 pr-2">Embed</th>
                <th className="py-2 pr-2">Extract</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.variant} className="border-t border-slate-800">
                  <td className="py-2 pr-2 font-medium">{row.variant}</td>
                  <td className="py-2 pr-2 text-xs">
                    {row.capacity_bits.toLocaleString()} bit
                    <span className="block text-slate-500">
                      {row.bpp.toFixed(3)} bpp
                    </span>
                  </td>
                  <td className="py-2 pr-2 font-mono text-xs">
                    {row.psnr === null
                      ? "∞"
                      : `${row.psnr.toFixed(1)} dB`}
                  </td>
                  <td className="py-2 pr-2 font-mono text-xs">
                    {row.ssim.toFixed(4)}
                  </td>
                  <td className="py-2 pr-2 font-mono text-xs">
                    {row.embed_ms.toFixed(0)} ms
                  </td>
                  <td className="py-2 pr-2 font-mono text-xs">
                    {row.extract_ms.toFixed(0)} ms
                  </td>
                  <td className="py-2">
                    <Badge ok={row.extract_ok}>
                      {row.extract_ok ? "OK" : "gagal"}
                    </Badge>
                    {row.error && (
                      <span className="block text-[10px] text-rose-400">
                        {row.error}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </form>
  );
}
