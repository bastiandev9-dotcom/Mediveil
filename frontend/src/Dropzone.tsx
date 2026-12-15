import { useRef, useState } from "react";

interface Props {
  label: string;
  accept: string;
  file: File | null;
  onFile: (f: File | null) => void;
}

export default function Dropzone({ label, accept, file, onFile }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (files: FileList | null) => {
    if (files && files.length > 0) onFile(files[0]);
  };

  return (
    <div
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        handleFiles(e.dataTransfer.files);
      }}
      className={`cursor-pointer rounded-xl border-2 border-dashed p-6 text-center transition ${
        dragging
          ? "border-indigo-400 bg-indigo-500/10"
          : "border-slate-700 hover:border-slate-500"
      }`}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
      />
      <p className="text-sm font-medium text-slate-300">{label}</p>
      {file ? (
        <p className="mt-1 truncate text-xs text-emerald-400">{file.name}</p>
      ) : (
        <p className="mt-1 text-xs text-slate-500">
          klik atau seret file ke sini
        </p>
      )}
    </div>
  );
}
