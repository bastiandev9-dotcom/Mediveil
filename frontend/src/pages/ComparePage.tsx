import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import PatientForm from "../components/PatientForm";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import PasswordInput from "../components/PasswordInput";
import RoiControls from "../components/RoiControls";
import { useSessionState } from "../hooks/useSessionState";
import {
  compareMethods,
  CompareRow,
  EMPTY_RECORD,
  errorMessage,
  isAbortError,
  METHODS,
  PatientRecord,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

export default function ComparePage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [record, setRecord] = useState<PatientRecord>(EMPTY_RECORD);
  const [password, setPassword] = useState("");
  const [selected, setSelected] = useState<string[]>(
    METHODS.map((m) => m.id),
  );
  const [parity, setParity] = useState(128);
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [busy, setBusy] = useState(false);
  const [rows, setRows] = useSessionState<CompareRow[] | null>(
    "mediveil.compare.rows",
    null,
  );
  const [error, setError] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const toggle = (method: string) =>
    setSelected((current) =>
      current.includes(method)
        ? current.filter((m) => m !== method)
        : [...current, method],
    );

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra medis dulu");
    if (selected.length === 0) return setError("pilih minimal satu metode");
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setRows(
        await compareMethods(
          file,
          record,
          password,
          selected,
          parity,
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

  const exportCsv = () => {
    if (!rows) return;
    const header = [
      "method",
      "capacity_bits",
      "used_bits",
      "bpp",
      "psnr",
      "mse",
      "ssim",
      "extract_ok",
      "hash_valid",
      "ber",
      "embed_ms",
      "extract_ms",
      "error",
    ];
    const lines = [
      header.join(","),
      ...rows.map((row) =>
        header
          .map((key) => JSON.stringify((row as any)[key] ?? ""))
          .join(","),
      ),
    ];
    const blob = new Blob([lines.join("\n")], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "perbandingan_metode.csv";
    anchor.click();
    URL.revokeObjectURL(url);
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

      <div className="grid gap-3 sm:grid-cols-2">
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
        <label className="space-y-1">
          <span className="text-xs text-slate-400">Password</span>
          <PasswordInput
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Opsional"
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

      <fieldset className="rounded-lg border border-slate-700 p-3">
        <legend className="px-1 text-xs uppercase tracking-wide text-slate-400">
          Metode yang dibandingkan
        </legend>
        <div className="flex flex-wrap gap-4">
          {METHODS.map((method) => (
            <label
              key={method.id}
              className="flex items-center gap-2 text-sm text-slate-300"
            >
              <input
                type="checkbox"
                checked={selected.includes(method.id)}
                onChange={() => toggle(method.id)}
              />
              {method.label}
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
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={exportCsv}
              className="rounded border border-slate-600 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800"
            >
              Ekspor CSV
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="py-2 pr-2">Metode</th>
                  <th className="py-2 pr-2">Kapasitas</th>
                  <th className="py-2 pr-2">PSNR</th>
                  <th className="py-2 pr-2">SSIM</th>
                  <th className="py-2 pr-2">BER</th>
                  <th className="py-2 pr-2">Embed</th>
                  <th className="py-2 pr-2">Extract</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.method} className="border-t border-slate-800">
                    <td className="py-2 pr-2 font-medium">{row.method}</td>
                    <td className="py-2 pr-2 text-xs">
                      {row.capacity_bits.toLocaleString()} bit
                      <span className="block text-slate-500">
                        {row.bpp.toFixed(3)} bpp
                      </span>
                    </td>
                    <td className="py-2 pr-2 font-mono text-xs">
                      {row.psnr === null ? "∞" : `${row.psnr.toFixed(1)} dB`}
                    </td>
                    <td className="py-2 pr-2 font-mono text-xs">
                      {row.ssim.toFixed(4)}
                    </td>
                    <td className="py-2 pr-2 font-mono text-xs">
                      {row.ber === null
                        ? "—"
                        : `${(row.ber * 100).toFixed(2)}%`}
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
        </div>
      )}
    </form>
  );
}
