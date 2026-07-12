import axios from "axios";
import type {
  ActiveModel,
  AlertItem,
  DeadLetterEvent,
  ModelPerformance,
  SystemStatus,
  TransactionDetail,
  TransactionSummary
} from "./types";

const baseURL = import.meta.env.VITE_SENTINELRISK_API_URL ?? "http://localhost:8000";

export const api = axios.create({
  baseURL,
  timeout: 8000
});

export async function fetchSystemStatus(): Promise<SystemStatus> {
  const response = await api.get<SystemStatus>("/api/v1/system/status");
  return response.data;
}

export async function fetchTransactions(): Promise<TransactionSummary[]> {
  const response = await api.get<{ items: TransactionSummary[] }>("/api/v1/transactions");
  return response.data.items;
}

export async function fetchTransactionDetail(transactionId: string): Promise<TransactionDetail> {
  const response = await api.get<TransactionDetail>(`/api/v1/transactions/${transactionId}`);
  return response.data;
}

export async function fetchAlerts(): Promise<AlertItem[]> {
  const response = await api.get<{ items: AlertItem[] }>("/api/v1/alerts");
  return response.data.items;
}

export async function fetchActiveModel(): Promise<ActiveModel> {
  const response = await api.get<ActiveModel>("/api/v1/models/active");
  return response.data;
}

export async function fetchModelPerformance(): Promise<ModelPerformance> {
  const response = await api.get<ModelPerformance>("/api/v1/models/active/performance");
  return response.data;
}

export async function fetchDeadLetters(): Promise<DeadLetterEvent[]> {
  const response = await api.get<{ items: DeadLetterEvent[] }>("/api/v1/dead-letter-events");
  return response.data.items;
}

export async function fetchHealth(): Promise<{ status: string; service: string }> {
  const response = await api.get("/health");
  return response.data;
}
