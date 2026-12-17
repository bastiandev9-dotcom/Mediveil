import Dropzone from "../Dropzone";
import { ROI_LABELS, RoiMode } from "../api";

interface Props {
  roiMode: RoiMode;
  onRoiMode: (mode: RoiMode) => void;
  mask: File | null;
  onMask: (file: File | null) => void;
  disabled?: boolean;
}

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";

export default function RoiControls({
  roiMode,
  onRoiMode,
  mask,
  onMask,
  disabled = false,
}: Props) {
  return (
    <div className="space-y-3">
      <label className="block max-w-xs space-y-1">
        <span className="text-xs text-slate-400">ROI</span>
        <select
          className={input}
          value={roiMode}
          disabled={disabled}
          onChange={(e) => onRoiMode(e.target.value as RoiMode)}
        >
          {ROI_LABELS.map((r) => (
            <option key={r.id} value={r.id}>
              {r.label}
            </option>
          ))}
        </select>
      </label>

      {roiMode === "manual" ? (
        <Dropzone
          label="Mask ROI (putih = area dilindungi)"
          accept="image/png,image/bmp,image/tiff"
          file={mask}
          onFile={onMask}
          disabled={disabled}
        />
      ) : (
        <p className="text-xs text-slate-500">
          {roiMode === "auto"
            ? "Area gelap dianggap ROI dan tidak dipakai untuk menyisipkan data."
            : "Seluruh area citra dipakai."}
        </p>
      )}
    </div>
  );
}
