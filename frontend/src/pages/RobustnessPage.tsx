import { useEffect, useRef, useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import { useSessionState } from "../hooks/useSessionState";
import {
  errorMessage,
  isAbortError,
  listAttacks,
  Method,
  METHODS,
  robustness,
  RobustnessResult,
  RoiMode,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";
const DEFAULT_ATTACKS = ["jpeg90", "jpeg70", "jpeg50", "resize50", "crop10"];

export default function RobustnessPage() {
  const [file, setFile] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method>("hybrid");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [available, setAvailable] = useState<
    { name: string; description: string }[]
  >([]);
  const [selected, setSelected] = useState<string[]>(DEFAULT_ATTACKS);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useSessionState<RobustnessResult | null>(
    "mediveil.robustness.result",
    null,
  );
  const [error, setError] = useState("");

  useEffect(() => {
    listAttacks()
      .then(setAvailable)
      .catch(() => setAvailable([]));
  }, []);

  const toggle = (name: string) =>
    setSelected((current) =>
      current.includes(name)
        ? current.filter((n) => n !== name)
        : [...current, name],
    );

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setError("pilih citra stego dulu");
    if (selected.length === 0) return setError("pilih minimal satu serangan");
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setResult(
        await robustness(
          file,
          password,
          method,
          roiMode,
          selected,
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
          label="Citra stego medis"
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

      <div className="grid gap-3 sm:grid-cols-3">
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

      <fieldset className="rounded-lg border border-slate-700 p-3">
        <legend className="px-1 text-xs uppercase tracking-wide text-slate-400">
          Serangan
        </legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {(available.length
            ? available
            : DEFAULT_ATTACKS.map((name) => ({ name, description: name }))
          ).map((attack) => (
            <label
              key={attack.name}
              className="flex items-start gap-2 text-sm text-slate-300"
            >
              <input
                type="checkbox"
                className="mt-1"
                checked={selected.includes(attack.name)}
                onChange={() => toggle(attack.name)}
              />
              <span>
                <span className="font-medium">{attack.name}</span>
                <span className="block text-xs text-slate-500">
                  {attack.description}
                </span>
              </span>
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
          {busy ? "Menguji…" : "Uji Ketahanan"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="py-2 pr-2">Serangan</th>
                <th className="py-2 pr-2">Header</th>
                <th className="py-2 pr-2">Hash</th>
                <th className="py-2 pr-2">BER</th>
                <th className="py-2">Catatan</th>
              </tr>
            </thead>
            <tbody>
              {result.attacks.map((a) => (
                <tr key={a.name} className="border-t border-slate-800">
                  <td className="py-2 pr-2">
                    <span className="font-medium">{a.name}</span>
                    <span className="block text-xs text-slate-500">
                      {a.description}
                    </span>
                  </td>
                  <td className="py-2 pr-2">
                    <Badge ok={a.header_ok}>{a.header_ok ? "ya" : "tidak"}</Badge>
                  </td>
                  <td className="py-2 pr-2">
                    <Badge ok={a.hash_valid}>
                      {a.hash_valid ? "valid" : "gagal"}
                    </Badge>
                  </td>
                  <td className="py-2 pr-2 font-mono text-xs">
                    {a.ber === null ? "—" : `${(a.ber * 100).toFixed(2)}%`}
                  </td>
                  <td className="py-2 text-xs text-slate-400">
                    {a.error ?? ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs text-slate-400">
            LSB/PVD memang rapuh terhadap kompresi lossy. BER = persentase bit
            payload yang berubah; hash gagal berarti integritas tidak valid.
            Bandingkan hasil sebelum dan sesudah Reed-Solomon.
          </p>
        </div>
      )}
    </form>
  );
}
