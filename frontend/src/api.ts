import axios from "axios";

export const api = axios.create({ baseURL: "/api" });

export interface PatientRecord {
  name: string;
  medical_record_id: string;
  age: number;
  sex: string;
  diagnosis: string;
  lab_results: string;
  notes: string;
}

export interface CapacityResult {
  capacity_bits: number;
  pixels: number;
  roi_ratio: number;
  mask_png_b64: string;
  overlay_png_b64: string;
}

export interface EmbedResult {
  method: string;
  ecc: string;
  parity: number;
  encrypted: boolean;
  capacity_bits: number;
  used_bits: number;
  bpp: number;
  metrics: Record<string, number>;
  download_url: string;
  output_name: string;
}

export interface ExtractResult {
  ok: boolean;
  method: string;
  encrypted: boolean;
  hash_valid: boolean;
  record: (PatientRecord & { _raw?: string }) | null;
  error?: string | null;
}

export interface AnalyzeResult {
  metrics: Record<string, number>;
  diff_png_b64: string;
  extract: ExtractResult;
  warnings: string[];
}

export interface AttackResult {
  name: string;
  description: string;
  header_ok: boolean;
  hash_valid: boolean;
  ber: number | null;
  error?: string | null;
}

export interface RobustnessResult {
  method: string;
  attacks: AttackResult[];
}

export interface CompareRow {
  variant: string;
  method: string;
  ecc: string;
  parity: number;
  encrypted: boolean;
  capacity_bits: number;
  used_bits: number;
  bpp: number;
  psnr: number | null;
  mse: number;
  ssim: number;
  embed_ms: number;
  extract_ms: number;
  extract_ok: boolean;
  error?: string | null;
}

export type Method = "lsb" | "pvd" | "hybrid";
export type RoiMode = "auto" | "manual" | "none";
export type Ecc = "none" | "rs";

export const METHODS: { id: Method; label: string }[] = [
  { id: "hybrid", label: "Hybrid PVD-LSB" },
  { id: "pvd", label: "PVD" },
  { id: "lsb", label: "LSB" },
];

export const EMPTY_RECORD: PatientRecord = {
  name: "",
  medical_record_id: "",
  age: 0,
  sex: "L",
  diagnosis: "",
  lab_results: "",
  notes: "",
};

export function errorMessage(err: any): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: any) => d?.msg ?? JSON.stringify(d))
      .join("; ");
  }
  if (detail) return JSON.stringify(detail);
  return err?.message ?? String(err);
}

export function isAbortError(err: any): boolean {
  return (
    axios.isCancel(err) ||
    err?.code === "ERR_CANCELED" ||
    err?.name === "CanceledError"
  );
}

export function downloadUrl(path: string): string {
  return path.startsWith("/api") ? path : `/api${path}`;
}

function attach(form: FormData, key: string, file: File | null) {
  if (file) form.append(key, file);
}

export async function capacity(
  file: File,
  method: Method,
  roiMode: RoiMode,
  password: string,
  mask: File | null,
  signal?: AbortSignal,
): Promise<CapacityResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  form.append("password", password);
  attach(form, "mask", mask);
  const { data } = await api.post<CapacityResult>("/medical/capacity", form, {
    signal,
  });
  return data;
}

export async function embed(
  file: File,
  patient: PatientRecord,
  password: string,
  method: Method,
  roiMode: RoiMode,
  ecc: Ecc,
  parity: number,
  mask: File | null,
  signal?: AbortSignal,
): Promise<EmbedResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_json", JSON.stringify(patient));
  form.append("password", password);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  form.append("ecc", ecc);
  form.append("parity", String(parity));
  attach(form, "mask", mask);
  const { data } = await api.post<EmbedResult>("/medical/embed", form, {
    signal,
  });
  return data;
}

export async function extract(
  file: File,
  password: string,
  method: Method | "auto",
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<ExtractResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("password", password);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<ExtractResult>("/medical/extract", form, {
    signal,
  });
  return data;
}

export async function analyze(
  original: File,
  stego: File,
  password: string,
  method: Method | "auto",
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<AnalyzeResult> {
  const form = new FormData();
  form.append("original", original);
  form.append("stego", stego);
  form.append("password", password);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<AnalyzeResult>("/medical/analyze", form, {
    signal,
  });
  return data;
}

export async function robustness(
  file: File,
  password: string,
  method: Method,
  roiMode: RoiMode,
  attacks: string[],
  mask: File | null,
  signal?: AbortSignal,
): Promise<RobustnessResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("password", password);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  form.append("attacks", attacks.join(","));
  attach(form, "mask", mask);
  const { data } = await api.post<RobustnessResult>("/medical/robustness", form, {
    signal,
  });
  return data;
}

export async function compare(
  file: File,
  patient: PatientRecord,
  password: string,
  methods: string[],
  parities: number[],
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<CompareRow[]> {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_json", JSON.stringify(patient));
  form.append("password", password);
  form.append("methods", methods.join(","));
  form.append("parities", parities.join(","));
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<{ rows: CompareRow[] }>(
    "/medical/compare",
    form,
    { signal },
  );
  return data.rows;
}

export async function listAttacks(): Promise<
  { name: string; description: string }[]
> {
  const { data } = await api.get<{
    attacks: { name: string; description: string }[];
  }>("/medical/attacks");
  return data.attacks;
}
