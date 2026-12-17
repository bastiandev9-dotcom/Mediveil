import { useRef, useState } from "react";
import Dropzone from "../Dropzone";
import Badge from "../components/Badge";
import CancelButton from "../components/CancelButton";
import PasswordInput from "../components/PasswordInput";
import RoiControls from "../components/RoiControls";
import { useSessionState } from "../hooks/useSessionState";
import {
  errorMessage,
  isAbortError,
  Method,
  METHODS,
  robustness,
  RobustnessResult,
  RoiMode,
  SideResult,
} from "../api";

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";
const IMAGE_ACCEPT = ".png,.bmp,.tif,.tiff,.jpg,.jpeg";

const VERDICTS: Record<string, { label: string; ok: boolean; hint: string }> = {
  utuh: {
    label: "Payload utuh",
    ok: true,
    hint: "Pesan masih bisa diekstrak dan SHA-256 cocok.",
  },
  pesan_sama: {
    label: "Pesan sama, hash gagal",
    ok: false,
    hint: "Pesan berhasil dipulihkan tetapi integritas tidak valid.",
  },
  berbeda: {
    label: "Pesan berbeda",
    ok: false,
    hint: "Pesan hasil ekstraksi berbeda dari aslinya.",
  },
  tidak_terverifikasi: {
    label: "Tidak terverifikasi",
    ok: false,
    hint: "Payload terbaca tetapi pesan tidak bisa dipulihkan untuk dihitung BER-nya.",
  },
  gagal_ekstraksi: {
    label: "Gagal ekstraksi",
    ok: false,
    hint: "Header/payload tidak bisa dibaca setelah modifikasi.",
  },
  original_invalid: {
    label: "Citra asli tidak valid",
    ok: false,
    hint: "File pertama bukan stego valid atau password salah.",
  },
};

function SideCard({ title, side }: { title: string; side: SideResult }) {
  return (
    <div className="space-y-2 rounded-lg border border-slate-700 bg-slate-900/60 p-4">
      <p className="text-xs uppercase tracking-wide text-slate-400">{title}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Badge ok={side.ok}>{side.ok ? "Ekstraksi OK" : "Ekstraksi gagal"}</Badge>
        <Badge ok={side.hash_valid}>
          {side.hash_valid ? "SHA-256 valid" : "SHA-256 gagal"}
        </Badge>
        {side.ber !== null && side.ber !== undefined && (
          <span className="font-mono text-xs text-slate-400">
            BER {(side.ber * 100).toFixed(2)}%
          </span>
        )}
      </div>
      {side.message && (
        <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-all rounded bg-slate-950 p-2 text-xs text-slate-300">
          {side.message}
        </pre>
      )}
      {side.error && <p className="text-xs text-rose-400">{side.error}</p>}
    </div>
  );
}

export default function RobustnessPage() {
  const [file, setFile] = useState<File | null>(null);
  const [modified, setModified] = useState<File | null>(null);
  const [mask, setMask] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [method, setMethod] = useState<Method | "auto">("auto");
  const [roiMode, setRoiMode] = useState<RoiMode>("auto");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useSessionState<RobustnessResult | null>(
    "mediveil.robustness.result",
    null,
  );
  const [error, setError] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const cancel = () => abortRef.current?.abort();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !modified) {
      return setError("pilih citra stego asli dan citra hasil kompresi");
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError("");
    try {
      setResult(
        await robustness(
          file,
          modified,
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

  const verdict = result ? VERDICTS[result.verdict] : undefined;
  const diff = result?.image;

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Dropzone
          label="Citra stego asli (hasil Sisipkan)"
          accept={IMAGE_ACCEPT}
          file={file}
          onFile={setFile}
          disabled={busy}
        />
        <Dropzone
          label="Citra setelah dikompresi / dimodifikasi manual"
          accept={IMAGE_ACCEPT}
          file={modified}
          onFile={setModified}
          disabled={busy}
        />
      </div>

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
            placeholder="Password (jika ada)"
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

      <p className="rounded-lg border border-slate-700 bg-slate-900 p-3 text-xs text-slate-400">
        Kompres file stego sendiri di luar aplikasi (misalnya simpan ulang
        sebagai JPEG atau PNG kualitas lebih rendah), lalu unggah hasilnya di
        kanan untuk dibandingkan.
      </p>

      <div className="flex flex-col gap-2 sm:flex-row">
        <button
          type="submit"
          disabled={busy || !file || !modified}
          className="flex-1 rounded-lg bg-indigo-600 py-3 font-semibold transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {busy ? "Membandingkan…" : "Bandingkan Ketahanan"}
        </button>
        <CancelButton busy={busy} onCancel={cancel} />
      </div>

      {error && <p className="text-sm text-rose-400">{error}</p>}

      {result && (
        <div className="space-y-4">
          <div
            className={`rounded-lg border p-4 ${
              verdict?.ok
                ? "border-emerald-700 bg-emerald-900/20"
                : "border-amber-700 bg-amber-900/20"
            }`}
          >
            <p className="font-semibold">
              {verdict?.label ?? result.verdict}
            </p>
            <p className="text-xs text-slate-400">
              {verdict?.hint ?? "Hasil perbandingan payload."}
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <SideCard title="Citra asli" side={result.original} />
            <SideCard title="Citra termodifikasi" side={result.modified} />
          </div>

          {diff && (
            <div className="space-y-3 rounded-lg border border-slate-700 bg-slate-900/60 p-4">
              <p className="text-xs uppercase tracking-wide text-slate-400">
                Perbedaan citra
              </p>
              {diff.aligned && (
                <p className="text-xs text-slate-400">
                  Perbandingan dilakukan setelah citra termodifikasi disejajarkan
                  ke ukuran citra asli.
                </p>
              )}
              {!diff.same_size ? (
                <p className="text-sm text-amber-300">
                  Ukuran kedua citra berbeda, metrik piksel tidak dihitung.
                </p>
              ) : (
                <div className="grid grid-cols-3 gap-3 text-center">
                  <div>
                    <p className="text-[10px] uppercase text-slate-500">PSNR</p>
                    <p className="text-sm font-semibold">
                      {diff.psnr === null ? "identik" : `${diff.psnr.toFixed(1)} dB`}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px] uppercase text-slate-500">MSE</p>
                    <p className="text-sm font-semibold">
                      {diff.mse === null ? "—" : diff.mse.toFixed(2)}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px] uppercase text-slate-500">
                      Piksel berubah
                    </p>
                    <p className="text-sm font-semibold">
                      {diff.changed_ratio === null
                        ? "—"
                        : `${(diff.changed_ratio * 100).toFixed(2)}%`}
                    </p>
                  </div>
                </div>
              )}
              {diff.diff_png_b64 && (
                <img
                  src={`data:image/png;base64,${diff.diff_png_b64}`}
                  alt="diff"
                  className="w-full rounded-lg border border-slate-700"
                />
              )}
            </div>
          )}
        </div>
      )}
    </form>
  );
}
