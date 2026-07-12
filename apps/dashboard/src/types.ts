export type RiskLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface TransactionSummary {
  id: string;
  eventId: string;
  transactionId: string;
  sourceSystem: string;
  accountId: string;
  amountMinorUnits: number;
  currency: string;
  channel: string;
  country: string;
  occurredAt: string;
  riskScore: number | null;
  riskLevel: RiskLevel | null;
  recommendedAction: string | null;
}

export interface RiskReason {
  code: string;
  description: string;
  contribution: number;
}

export interface TransactionDetail extends TransactionSummary {
  organizationId: string;
  customerId: string | null;
  beneficiaryId: string | null;
  transactionType: string;
  location: Record<string, unknown> | null;
  device: Record<string, unknown> | null;
  metadata: Record<string, unknown>;
  rawEvent: Record<string, unknown>;
  correlationId: string | null;
  risk: {
    transactionId: string;
    riskScore: number;
    riskLevel: RiskLevel;
    recommendedAction: string;
    modelVersion: string;
    reasons: RiskReason[];
    rulesTriggered: string[];
    scoredAt: string;
  } | null;
  processingTimeline: Array<{ stage: string; timestamp: string | null; status: string }>;
}

export interface AlertItem {
  id: string;
  transactionRecordId: string;
  predictionId: string;
  status: string;
  severity: RiskLevel;
  title: string;
  description: string;
  assignedTo: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface DeadLetterEvent {
  id: string;
  failureReason: string;
  source: string;
  sourceTopic: string | null;
  processingStage: string;
  attemptCount: number;
  correlationId: string | null;
  createdAt: string;
  replayedAt: string | null;
}

export interface SystemStatus {
  environment: string;
  topics: Record<string, string>;
  counts: {
    transactions: number;
    alerts: number;
    deadLetterEvents: number;
  };
  syntheticDemoData: boolean;
}

export interface ActiveModel {
  name: string;
  version: string;
  status: string;
  metrics: Record<string, unknown>;
}

export interface ModelPerformance {
  sampleSize: number;
  positiveLabels: number;
  threshold: string;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  falsePositiveRate: number | null;
  confusionMatrix: Record<string, number>;
  syntheticLabelsOnly: boolean;
}
