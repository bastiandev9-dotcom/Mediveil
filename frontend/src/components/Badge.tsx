interface Props {
  ok: boolean;
  children: React.ReactNode;
}

export default function Badge({ ok, children }: Props) {
  return (
    <span
      className={`inline-flex items-center rounded px-2 py-0.5 text-xs font-semibold ${
        ok
          ? "bg-emerald-900/40 text-emerald-300"
          : "bg-rose-900/40 text-rose-300"
      }`}
    >
      {children}
    </span>
  );
}
