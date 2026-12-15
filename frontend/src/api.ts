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
  encrypted: boolean;
  capacity_bits: number;
  used_bits: number;
  copies: number;
  download_url: string;
  output_name: string;
}

export interface ExtractResult {
  ok: boolean;
  encrypted: boolean;
  hash_valid: boolean;
  message: string | null;
  record: (PatientRecord & { _raw?: string }) | null;
  error?: string | null;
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

export async function embed(
  file: File,
  patient: PatientRecord,
  password: string,
  signal?: AbortSignal,
): Promise<EmbedResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("patient_json", JSON.stringify(patient));
  form.append("password", password);
  const { data } = await api.post<EmbedResult>("/medical/embed", form, {
    signal,
  });
  return data;
}

export async function extract(
  file: File,
  password: string,
  signal?: AbortSignal,
): Promise<ExtractResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("password", password);
  const { data } = await api.post<ExtractResult>("/medical/extract", form, {
    signal,
  });
  return data;
}

export async function robustness(
  file: File,
  modified: File,
  password: string,
  signal?: AbortSignal,
): Promise<RobustnessResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("modified", modified);
  form.append("password", password);
  const { data } = await api.post<RobustnessResult>(
    "/medical/robustness",
    form,
    { signal },
  );
  return data;
}