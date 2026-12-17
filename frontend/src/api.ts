import axios from "axios";

export const api = axios.create({ baseURL: "/api" });

export type Method = "lsb" | "pvd" | "hybrid" | "dct-qim";
export type RoiMode = "auto" | "manual" | "none";
export type ExamType = "internal" | "external";

export const METHODS: { id: Method; label: string }[] = [
  { id: "dct-qim", label: "DCT-QIM (robust)" },
  { id: "hybrid", label: "Hybrid PVD-LSB" },
  { id: "pvd", label: "PVD" },
  { id: "lsb", label: "LSB" },
];

export const ROI_LABELS: { id: RoiMode; label: string }[] = [
  { id: "auto", label: "Auto (Otsu)" },
  { id: "manual", label: "Manual (mask)" },
  { id: "none", label: "Tanpa ROI" },
];

export interface PatientRecord {
  name: string;
  medical_record_id: string;
  age: number;
  sex: string;
  diagnosis: string;
  lab_results: string;
  notes: string;
}

export const EMPTY_RECORD: PatientRecord = {
  name: "",
  medical_record_id: "",
  age: 0,
  sex: "L",
  diagnosis: "",
  lab_results: "",
  notes: "",
};

export interface EmbedResult {
  method: string;
  encrypted: boolean;
  capacity_bits: number;
  used_bits: number;
  copies: number;
  download_url: string;
  output_name: string;
}

export interface ExtractResult {
  ok: boolean;
  method: string;
  encrypted: boolean;
  hash_valid: boolean;
  message: string | null;
  record: (PatientRecord & { _raw?: string }) | null;
  image_mode: string | null;
  error?: string | null;
}

export interface PreviewResult {
  method: string;
  capacity_bits: number;
  pixels: number;
  roi_ratio: number;
  mask_png_b64: string;
  overlay_png_b64: string;
}

export interface SideResult {
  ok: boolean;
  hash_valid: boolean;
  message: string | null;
  ber: number | null;
  error?: string | null;
}

export interface ImageDiff {
  same_size: boolean;
  aligned: boolean;
  psnr: number | null;
  mse: number | null;
  changed_ratio: number | null;
  diff_png_b64: string | null;
}

export interface RobustnessResult {
  original: SideResult;
  modified: SideResult;
  image: ImageDiff;
  verdict: string;
}

export interface CompareRow {
  method: string;
  capacity_bits: number;
  used_bits: number;
  bpp: number;
  psnr: number | null;
  mse: number;
  ssim: number;
  extract_ok: boolean;
  hash_valid: boolean;
  ber: number | null;
  embed_ms: number;
  extract_ms: number;
  error?: string | null;
}

export function errorMessage(err: any): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d: any) => d?.msg ?? JSON.stringify(d)).join("; ");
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

export async function preview(
  file: File,
  method: Method,
  password: string,
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<PreviewResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("method", method);
  form.append("password", password);
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<PreviewResult>("/medical/preview", form, {
    signal,
  });
  return data;
}

export async function embed(
  file: File,
  patient: PatientRecord,
  password: string,
  method: Method,
  parity: number,
  roiMode: RoiMode,
  examType: ExamType,
  mask: File | null,
  signal?: AbortSignal,
): Promise<EmbedResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_json", JSON.stringify(patient));
  form.append("password", password);
  form.append("method", method);
  form.append("parity", String(parity));
  form.append("roi_mode", roiMode);
  form.append("exam_type", examType);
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

export async function robustness(
  file: File,
  modified: File,
  password: string,
  method: Method | "auto",
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<RobustnessResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("modified", modified);
  form.append("password", password);
  form.append("method", method);
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<RobustnessResult>(
    "/medical/robustness",
    form,
    { signal },
  );
  return data;
}

export async function compareMethods(
  file: File,
  patient: PatientRecord,
  password: string,
  methods: string[],
  parity: number,
  roiMode: RoiMode,
  mask: File | null,
  signal?: AbortSignal,
): Promise<CompareRow[]> {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_json", JSON.stringify(patient));
  form.append("password", password);
  form.append("methods", methods.join(","));
  form.append("parity", String(parity));
  form.append("roi_mode", roiMode);
  attach(form, "mask", mask);
  const { data } = await api.post<{ rows: CompareRow[] }>(
    "/medical/compare-methods",
    form,
    { signal },
  );
  return data.rows;
}
