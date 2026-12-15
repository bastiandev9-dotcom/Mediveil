import { useRef, useState } from "react";

interface Props {
  label: string;
  accept: string;
  file: File | null;
  onFile: (f: File | null) => void;
  disabled?: boolean;
}

export default function Dropzone({
  label,
  accept,
  file,
  onFile,
  disabled = false,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (!disabled && files && files.length > 0) onFile(files[0]);
  };

  const clear = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (inputRef.current) inputRef.current.value = "";
    onFile(null);
  };

  return (
    <div
      onClick={() => {
        if (!disabled) inputRef.current?.click();
      }}
      onDragOver={(e) => {
        if (disabled) return;
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        if (disabled) return;
        e.preventDefault();
        setDragging(false);
        handleFiles(e.dataTransfer.files);
      }}
      className={`rounded-xl border-2 border-dashed p-6 text-center transition ${
        disabled
          ? "cursor-not-allowed border-slate-800 opacity-60"
          : dragging
            ? "cursor-pointer border-indigo-400 bg-indigo-500/10"
            : "cursor-pointer border-slate-700 hover:border-slate-500"
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        disabled={disabled}
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      <p className="text-sm font-medium text-slate-300">{label}</p>
      {file ? (
        <div className="mt-1 flex items-center justify-center gap-2">
          <p className="truncate text-xs text-emerald-400">{file.name}</p>
          <button
            type="button"
            disabled={disabled}
            aria-label={`Batalkan ${file.name}`}
            onClick={clear}
            className="shrink-0 rounded bg-rose-900/60 px-2 py-0.5 text-[10px] font-semibold text-rose-200 transition hover:bg-rose-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Batal
          </button>
        </div>
      ) : (
        <p className="mt-1 text-xs text-slate-500">
          klik atau seret file ke sini
        </p>
      )}
    </div>
  );
}
