import { PatientRecord } from "../api";

interface Props {
  value: PatientRecord;
  onChange: (value: PatientRecord) => void;
}

const input =
  "w-full rounded-lg border border-slate-700 bg-slate-900 p-3 text-sm focus:border-indigo-400 focus:outline-none";

export default function PatientForm({ value, onChange }: Props) {
  const set = (field: keyof PatientRecord, v: string | number) =>
    onChange({ ...value, [field]: v });

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="space-y-1">
        <span className="text-xs text-slate-400">Nama pasien</span>
        <input
          className={input}
          value={value.name}
          onChange={(e) => set("name", e.target.value)}
          placeholder="Nama fiktif"
        />
      </label>
      <label className="space-y-1">
        <span className="text-xs text-slate-400">No. rekam medis</span>
        <input
          className={input}
          value={value.medical_record_id}
          onChange={(e) => set("medical_record_id", e.target.value)}
          placeholder="RM-2026-001"
        />
      </label>
      <label className="space-y-1">
        <span className="text-xs text-slate-400">Usia</span>
        <input
          className={input}
          type="number"
          min={0}
          max={130}
          value={value.age}
          onChange={(e) => set("age", Number(e.target.value))}
        />
      </label>
      <label className="space-y-1">
        <span className="text-xs text-slate-400">Jenis kelamin</span>
        <select
          className={input}
          value={value.sex}
          onChange={(e) => set("sex", e.target.value)}
        >
          <option value="L">Laki-laki</option>
          <option value="P">Perempuan</option>
        </select>
      </label>
      <label className="space-y-1 sm:col-span-2">
        <span className="text-xs text-slate-400">Diagnosis</span>
        <textarea
          className={input}
          rows={2}
          value={value.diagnosis}
          onChange={(e) => set("diagnosis", e.target.value)}
          placeholder="Diagnosis / indikasi"
        />
      </label>
      <label className="space-y-1 sm:col-span-2">
        <span className="text-xs text-slate-400">Hasil laboratorium</span>
        <textarea
          className={input}
          rows={2}
          value={value.lab_results}
          onChange={(e) => set("lab_results", e.target.value)}
          placeholder="Ringkasan hasil lab"
        />
      </label>
      <label className="space-y-1 sm:col-span-2">
        <span className="text-xs text-slate-400">Catatan</span>
        <input
          className={input}
          value={value.notes}
          onChange={(e) => set("notes", e.target.value)}
          placeholder="Catatan tambahan"
        />
      </label>
    </div>
  );
}
