interface Props {
  metrics: Record<string, number>;
  keys?: { key: string; label: string; digits?: number; suffix?: string }[];
}

const DEFAULT_KEYS = [
  { key: "psnr", label: "PSNR", digits: 1, suffix: " dB" },
  { key: "mse", label: "MSE", digits: 2 },
  { key: "ssim", label: "SSIM", digits: 4 },
  { key: "bpp", label: "Kapasitas", digits: 3, suffix: " bpp" },
];

export default function MetricGrid({ metrics, keys = DEFAULT_KEYS }: Props) {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {keys.map(({ key, label, digits = 2, suffix = "" }) => {
        const value = metrics[key];
        return (
          <div
            key={key}
            className="rounded-lg border border-slate-700 bg-slate-900 p-3 text-center"
          >
            <p className="text-[10px] uppercase tracking-wide text-slate-500">
              {label}
            </p>
            <p className="mt-1 text-sm font-semibold">
              {value === undefined
                ? "—"
                : Number.isFinite(value)
                  ? `${value.toFixed(digits)}${suffix}`
                  : "∞"}
            </p>
          </div>
        );
      })}
    </div>
  );
}
