interface Props {
  busy: boolean;
  onCancel: () => void;
}

export default function CancelButton({ busy, onCancel }: Props) {
  if (!busy) return null;
  return (
    <button
      type="button"
      onClick={onCancel}
      className="rounded-lg border border-rose-700 bg-rose-900/30 px-5 py-3 text-sm font-semibold text-rose-200 transition hover:bg-rose-900/60"
    >
      Batalkan proses
    </button>
  );
}
