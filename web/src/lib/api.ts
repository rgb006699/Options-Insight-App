"use client";

import useSWR, { type SWRConfiguration } from "swr";
import type {
  CalibrationResponse, CallPutResponse, ChainResponse, ExpirationsResponse, FlowResponse, ForecastResponse, GexResponse, HealthResponse, HistoryResponse,
  NewsResponse, OverviewResponse, Position, PositionCreate, PositionsResponse, SimulateRequest,
  SignalsResponse, SimulateResponse, StrategiesResponse, UnusualFeedResponse, WatchlistResponse,
} from "./types";

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000/api/v1").replace(/\/$/, "");

// ---- access code (hosted backend) and slow-start tracking ----

export const ACCESS_KEY = "oi.accessCode";
export const AUTH_EVENT = "oi:auth-required";

export function getAccessCode(): string {
  try { return localStorage.getItem(ACCESS_KEY) ?? ""; } catch { return ""; }
}

export function setAccessCode(code: string) {
  try { localStorage.setItem(ACCESS_KEY, code.trim()); } catch { /* ignore */ }
}

// A request still pending after a few seconds usually means a free-tier server is waking up.
const SLOW_MS = 4000;
let slowCount = 0;
const slowListeners = new Set<() => void>();
const emitSlow = () => slowListeners.forEach((l) => l());
export const slowRequests = {
  subscribe: (cb: () => void) => { slowListeners.add(cb); return () => { slowListeners.delete(cb); }; },
  get: () => slowCount > 0,
  getServer: () => false,
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  const code = getAccessCode();
  let slow = false;
  const timer = setTimeout(() => { slow = true; slowCount++; emitSlow(); }, SLOW_MS);
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(code ? { "X-Access-Code": code } : {}),
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(0, `백엔드(${API_BASE})에 연결할 수 없습니다. 서버가 실행 중인지 확인하세요.`);
  } finally {
    clearTimeout(timer);
    if (slow) { slowCount--; emitSlow(); }
  }
  if (res.status === 401 && typeof window !== "undefined") window.dispatchEvent(new Event(AUTH_EVENT));
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    const msg = typeof detail === "string" ? detail
      : Array.isArray(detail) ? detail.map((d: { msg?: string }) => d.msg).join(", ")
      : `요청 실패 (${res.status})`;
    throw new ApiError(res.status, msg);
  }
  return body as T;
}

const fetcher = <T,>(path: string) => request<T>(path);

function useApi<T>(path: string | null, config?: SWRConfiguration) {
  return useSWR<T, ApiError>(path, fetcher, { revalidateOnFocus: false, ...config });
}

const MIN = 60_000;

export const useHealth = () => useApi<HealthResponse>("/health", { refreshInterval: MIN });
export const useWatchlist = () => useApi<WatchlistResponse>("/watchlist", { refreshInterval: MIN });
export const useOverview = (t: string | null) =>
  useApi<OverviewResponse>(t ? `/tickers/${t}/overview` : null, { refreshInterval: MIN });
export const useHistory = (t: string | null, days = 130) =>
  useApi<HistoryResponse>(t ? `/tickers/${t}/history?days=${days}` : null, { refreshInterval: 15 * MIN });
export const useExpirations = (t: string | null) =>
  useApi<ExpirationsResponse>(t ? `/tickers/${t}/expirations` : null, { refreshInterval: 15 * MIN });
export const useChain = (t: string | null, exp: string | null) =>
  useApi<ChainResponse>(t && exp ? `/tickers/${t}/chain?expiration=${exp}` : null, { refreshInterval: 5 * MIN });
export const useGex = (t: string | null) =>
  useApi<GexResponse>(t ? `/tickers/${t}/gex` : null, { refreshInterval: 5 * MIN });
export const useForecast = (t: string | null, exp: string | null) =>
  useApi<ForecastResponse>(t && exp ? `/tickers/${t}/forecast?expiration=${exp}` : null, { refreshInterval: 5 * MIN });
export const useCalibration = () => useApi<CalibrationResponse>("/calibration", { refreshInterval: 60 * MIN });
export const useFlow = (t: string | null) =>
  useApi<FlowResponse>(t ? `/tickers/${t}/flow` : null, { refreshInterval: 5 * MIN });
export const useUnusual = (limit = 40) =>
  useApi<UnusualFeedResponse>(`/flow/unusual?limit=${limit}`, { refreshInterval: 5 * MIN });
export const useCallPut = (top = 10) =>
  useApi<CallPutResponse>(`/flow/call-put?top=${top}`, { refreshInterval: 5 * MIN });
export const useSignals = () => useApi<SignalsResponse>("/signals", { refreshInterval: 5 * MIN });
export const useStrategies = (t: string | null, exp: string | null) =>
  useApi<StrategiesResponse>(
    t ? `/tickers/${t}/strategies${exp ? `?expiration=${exp}` : ""}` : null,
    { refreshInterval: 5 * MIN, keepPreviousData: true },
  );
export const usePositions = () => useApi<PositionsResponse>("/positions", { refreshInterval: MIN / 2 });
export const useNews = (ticker: string | null, category: string | null) => {
  const q = new URLSearchParams({ limit: "60", hours: "48" });
  if (ticker) q.set("ticker", ticker);
  if (category) q.set("category", category);
  return useApi<NewsResponse>(`/news?${q}`, { refreshInterval: 5 * MIN });
};

export const api = {
  simulate: (body: SimulateRequest) =>
    request<SimulateResponse>("/simulate", { method: "POST", body: JSON.stringify(body) }),
  createPosition: (body: PositionCreate) =>
    request<Position>("/positions", { method: "POST", body: JSON.stringify(body) }),
  closePosition: (id: number) => request<Position>(`/positions/${id}/close`, { method: "POST" }),
  deletePosition: (id: number) => request<void>(`/positions/${id}`, { method: "DELETE" }),
  refreshNews: () => request<{ status: string }>("/news/refresh", { method: "POST" }),
};
