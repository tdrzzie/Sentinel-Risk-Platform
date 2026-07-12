import {
  Alert,
  Box,
  Button,
  Chip,
  Divider,
  Drawer,
  LinearProgress,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Toolbar,
  Tooltip,
  Typography
} from "@mui/material";
import {
  Activity,
  Bell,
  DatabaseZap,
  GitBranch,
  HeartPulse,
  LayoutDashboard,
  PlugZap,
  RefreshCw,
  ShieldAlert,
  TableProperties
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  fetchActiveModel,
  fetchAlerts,
  fetchDeadLetters,
  fetchHealth,
  fetchModelPerformance,
  fetchSystemStatus,
  fetchTransactionDetail,
  fetchTransactions
} from "./api";
import type {
  ActiveModel,
  AlertItem,
  DeadLetterEvent,
  ModelPerformance,
  RiskLevel,
  SystemStatus,
  TransactionDetail,
  TransactionSummary
} from "./types";

const pages = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "transactions", label: "Transactions", icon: TableProperties },
  { id: "details", label: "Transaction Details", icon: ShieldAlert },
  { id: "alerts", label: "Alerts", icon: Bell },
  { id: "models", label: "Models", icon: GitBranch },
  { id: "deadletters", label: "Dead Letters", icon: DatabaseZap },
  { id: "integrations", label: "Integrations", icon: PlugZap },
  { id: "health", label: "System Health", icon: HeartPulse }
] as const;

type PageId = (typeof pages)[number]["id"];

function riskColor(level: RiskLevel | null): "default" | "success" | "warning" | "error" {
  if (level === "LOW") return "success";
  if (level === "MEDIUM") return "warning";
  if (level === "HIGH" || level === "CRITICAL") return "error";
  return "default";
}

function money(minorUnits: number, currency: string): string {
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(minorUnits / 100);
}

function Metric({
  label,
  value,
  detail
}: {
  label: string;
  value: string | number;
  detail: string;
}) {
  return (
    <Paper className="metric" variant="outlined">
      <Typography variant="body2" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="h1">{value}</Typography>
      <Typography variant="body2">{detail}</Typography>
    </Paper>
  );
}

export default function App() {
  const [page, setPage] = useState<PageId>("overview");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [transactions, setTransactions] = useState<TransactionSummary[]>([]);
  const [selectedTransactionId, setSelectedTransactionId] = useState<string | null>(null);
  const [detail, setDetail] = useState<TransactionDetail | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [deadLetters, setDeadLetters] = useState<DeadLetterEvent[]>([]);
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [model, setModel] = useState<ActiveModel | null>(null);
  const [modelPerformance, setModelPerformance] = useState<ModelPerformance | null>(null);
  const [health, setHealth] = useState<{ status: string; service: string } | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const [
        statusData,
        transactionData,
        alertData,
        modelData,
        modelPerformanceData,
        deadLetterData,
        healthData
      ] =
        await Promise.all([
          fetchSystemStatus(),
          fetchTransactions(),
          fetchAlerts(),
          fetchActiveModel(),
          fetchModelPerformance(),
          fetchDeadLetters(),
          fetchHealth()
        ]);
      setStatus(statusData);
      setTransactions(transactionData);
      setAlerts(alertData);
      setModel(modelData);
      setModelPerformance(modelPerformanceData);
      setDeadLetters(deadLetterData);
      setHealth(healthData);
      const nextSelected = selectedTransactionId ?? transactionData[0]?.transactionId ?? null;
      setSelectedTransactionId(nextSelected);
      if (nextSelected) {
        setDetail(await fetchTransactionDetail(nextSelected));
      }
    } catch (refreshError) {
      setError(refreshError instanceof Error ? refreshError.message : "Unable to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  useEffect(() => {
    if (!selectedTransactionId) return;
    fetchTransactionDetail(selectedTransactionId).then(setDetail).catch(() => undefined);
  }, [selectedTransactionId]);

  const riskDistribution = useMemo(() => {
    return transactions.reduce<Record<string, number>>(
      (acc, transaction) => {
        const key = transaction.riskLevel ?? "PENDING";
        acc[key] = (acc[key] ?? 0) + 1;
        return acc;
      },
      { LOW: 0, MEDIUM: 0, HIGH: 0, CRITICAL: 0, PENDING: 0 }
    );
  }, [transactions]);

  return (
    <Box className="shell">
      <Drawer variant="permanent" className="nav" PaperProps={{ className: "navPaper" }}>
        <Toolbar className="brand">
          <Activity size={24} />
          <Box>
            <Typography variant="h2">SentinelRisk</Typography>
            <Typography variant="caption">Synthetic demo data</Typography>
          </Box>
        </Toolbar>
        <Divider />
        <List>
          {pages.map((item) => {
            const Icon = item.icon;
            return (
              <ListItemButton
                key={item.id}
                selected={page === item.id}
                onClick={() => setPage(item.id)}
              >
                <ListItemIcon>
                  <Icon size={19} />
                </ListItemIcon>
                <ListItemText primary={item.label} />
              </ListItemButton>
            );
          })}
        </List>
      </Drawer>

      <Box className="main">
        <Box className="topbar">
          <Box>
            <Typography variant="h1">{pages.find((item) => item.id === page)?.label}</Typography>
            <Typography variant="body2" color="text.secondary">
              Production-style transaction risk operations for synthetic financial events.
            </Typography>
          </Box>
          <Tooltip title="Refresh dashboard data">
            <Button variant="outlined" startIcon={<RefreshCw size={17} />} onClick={refresh}>
              Refresh
            </Button>
          </Tooltip>
        </Box>

        <Alert severity="info" className="demoBanner">
          Bundled data, rules and model outputs are synthetic demonstration artifacts and are not
          validated for real financial decision-making.
        </Alert>
        {loading && <LinearProgress />}
        {error && <Alert severity="error">{error}</Alert>}

        {page === "overview" && (
          <Stack spacing={2}>
            <Box className="metricsGrid">
              <Metric
                label="Transactions"
                value={status?.counts.transactions ?? transactions.length}
                detail="Persisted canonical events"
              />
              <Metric
                label="Open Alerts"
                value={alerts.filter((alert) => alert.status === "OPEN").length}
                detail="High and critical advisory reviews"
              />
              <Metric
                label="Dead Letters"
                value={status?.counts.deadLetterEvents ?? deadLetters.length}
                detail="Rejected or failed events"
              />
              <Metric
                label="Active Model"
                value={model ? `${model.name}:${model.version}` : "-"}
                detail={model?.status ?? "No active model reported"}
              />
            </Box>
            <Paper className="section" variant="outlined">
              <Typography variant="h2">Risk-Level Distribution</Typography>
              <Box className="chipRow">
                {Object.entries(riskDistribution).map(([level, count]) => (
                  <Chip
                    key={level}
                    label={`${level} ${count}`}
                    color={riskColor(level as RiskLevel)}
                    variant="outlined"
                  />
                ))}
              </Box>
            </Paper>
            <TransactionTable
              transactions={transactions.filter((transaction) =>
                ["HIGH", "CRITICAL"].includes(transaction.riskLevel ?? "")
              )}
              onSelect={(transactionId) => {
                setSelectedTransactionId(transactionId);
                setPage("details");
              }}
            />
          </Stack>
        )}

        {page === "transactions" && (
          <TransactionTable
            transactions={transactions}
            onSelect={(transactionId) => {
              setSelectedTransactionId(transactionId);
              setPage("details");
            }}
          />
        )}

        {page === "details" && <TransactionDetails detail={detail} />}

        {page === "alerts" && <AlertsTable alerts={alerts} />}

        {page === "models" && (
          <Stack spacing={2}>
            <Paper className="section" variant="outlined">
              <Typography variant="h2">Active Model</Typography>
              <Typography>
                {model ? `${model.name}:${model.version}` : "No active model reported"}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                Status: {model?.status ?? "-"}
              </Typography>
              <pre>{JSON.stringify(model?.metrics ?? {}, null, 2)}</pre>
            </Paper>
            <Paper className="section" variant="outlined">
              <Typography variant="h2">Synthetic Label Evaluation</Typography>
              <Typography variant="body2" color="text.secondary">
                {modelPerformance?.sampleSize
                  ? `${modelPerformance.sampleSize} labelled replay events at ${modelPerformance.threshold}`
                  : "No labelled replay events are available."}
              </Typography>
              <Table size="small">
                <TableBody>
                  {[
                    ["Precision", modelPerformance?.precision],
                    ["Recall", modelPerformance?.recall],
                    ["F1", modelPerformance?.f1],
                    ["False-positive rate", modelPerformance?.falsePositiveRate]
                  ].map(([label, value]) => (
                    <TableRow key={String(label)}>
                      <TableCell>{label}</TableCell>
                      <TableCell>
                        {typeof value === "number" ? `${(value * 100).toFixed(1)}%` : "-"}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Paper>
          </Stack>
        )}

        {page === "deadletters" && <DeadLetterTable deadLetters={deadLetters} />}

        {page === "integrations" && (
          <Paper className="section" variant="outlined">
            <Typography variant="h2">Configured Topics</Typography>
            <Table size="small">
              <TableBody>
                {Object.entries(status?.topics ?? {}).map(([name, topic]) => (
                  <TableRow key={name}>
                    <TableCell>{name}</TableCell>
                    <TableCell>{topic}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </Paper>
        )}

        {page === "health" && (
          <Paper className="section" variant="outlined">
            <Typography variant="h2">Service Health</Typography>
            <Stack direction="row" spacing={1} className="chipRow">
              <Chip label={`API ${health?.status ?? "unknown"}`} color="success" variant="outlined" />
              <Chip label={`Environment ${status?.environment ?? "-"}`} variant="outlined" />
              <Chip label="Prometheus /metrics" variant="outlined" />
            </Stack>
          </Paper>
        )}
      </Box>
    </Box>
  );
}

function TransactionTable({
  transactions,
  onSelect
}: {
  transactions: TransactionSummary[];
  onSelect: (transactionId: string) => void;
}) {
  return (
    <Paper className="section" variant="outlined">
      <Typography variant="h2">Recent Transactions</Typography>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Transaction</TableCell>
            <TableCell>Source</TableCell>
            <TableCell>Amount</TableCell>
            <TableCell>Channel</TableCell>
            <TableCell>Risk</TableCell>
            <TableCell>Action</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {transactions.map((transaction) => (
            <TableRow
              hover
              key={transaction.transactionId}
              onClick={() => onSelect(transaction.transactionId)}
            >
              <TableCell>{transaction.transactionId}</TableCell>
              <TableCell>{transaction.sourceSystem}</TableCell>
              <TableCell>{money(transaction.amountMinorUnits, transaction.currency)}</TableCell>
              <TableCell>{transaction.channel}</TableCell>
              <TableCell>
                <Chip
                  size="small"
                  label={transaction.riskLevel ?? "PENDING"}
                  color={riskColor(transaction.riskLevel)}
                />
              </TableCell>
              <TableCell>{transaction.recommendedAction ?? "-"}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}

function TransactionDetails({ detail }: { detail: TransactionDetail | null }) {
  if (!detail) {
    return (
      <Paper className="section" variant="outlined">
        <Typography>No transaction selected.</Typography>
      </Paper>
    );
  }
  return (
    <Stack spacing={2}>
      <Paper className="section" variant="outlined">
        <Stack direction="row" spacing={1} alignItems="center" className="wrapRow">
          <Typography variant="h2">{detail.transactionId}</Typography>
          <Chip label={detail.risk?.riskLevel ?? "PENDING"} color={riskColor(detail.risk?.riskLevel ?? null)} />
          <Chip label={detail.risk?.recommendedAction ?? "-"} variant="outlined" />
        </Stack>
        <Box className="detailGrid">
          <div>
            <Typography variant="body2" color="text.secondary">
              Amount
            </Typography>
            <Typography>{money(detail.amountMinorUnits, detail.currency)}</Typography>
          </div>
          <div>
            <Typography variant="body2" color="text.secondary">
              Correlation ID
            </Typography>
            <Typography>{detail.correlationId ?? "-"}</Typography>
          </div>
          <div>
            <Typography variant="body2" color="text.secondary">
              Model
            </Typography>
            <Typography>{detail.risk?.modelVersion ?? "-"}</Typography>
          </div>
        </Box>
      </Paper>
      <Paper className="section" variant="outlined">
        <Typography variant="h2">Risk Reasons</Typography>
        <Table size="small">
          <TableBody>
            {(detail.risk?.reasons ?? []).map((reason) => (
              <TableRow key={reason.code}>
                <TableCell>{reason.code}</TableCell>
                <TableCell>{reason.description}</TableCell>
                <TableCell>{Math.round(reason.contribution * 100)}%</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Paper>
      <Paper className="section" variant="outlined">
        <Typography variant="h2">Processing Timeline</Typography>
        <Table size="small">
          <TableBody>
            {detail.processingTimeline.map((item) => (
              <TableRow key={item.stage}>
                <TableCell>{item.stage}</TableCell>
                <TableCell>{item.status}</TableCell>
                <TableCell>{item.timestamp ?? "-"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Paper>
      <Paper className="section" variant="outlined">
        <Typography variant="h2">Original Transaction Data</Typography>
        <pre>{JSON.stringify(detail.rawEvent, null, 2)}</pre>
      </Paper>
    </Stack>
  );
}

function AlertsTable({ alerts }: { alerts: AlertItem[] }) {
  return (
    <Paper className="section" variant="outlined">
      <Typography variant="h2">Alerts</Typography>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Severity</TableCell>
            <TableCell>Status</TableCell>
            <TableCell>Title</TableCell>
            <TableCell>Created</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {alerts.map((alert) => (
            <TableRow key={alert.id}>
              <TableCell>
                <Chip size="small" label={alert.severity} color={riskColor(alert.severity)} />
              </TableCell>
              <TableCell>{alert.status}</TableCell>
              <TableCell>{alert.title}</TableCell>
              <TableCell>{alert.createdAt}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}

function DeadLetterTable({ deadLetters }: { deadLetters: DeadLetterEvent[] }) {
  return (
    <Paper className="section" variant="outlined">
      <Typography variant="h2">Dead-Letter Events</Typography>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Stage</TableCell>
            <TableCell>Source</TableCell>
            <TableCell>Reason</TableCell>
            <TableCell>Attempts</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {deadLetters.map((event) => (
            <TableRow key={event.id}>
              <TableCell>{event.processingStage}</TableCell>
              <TableCell>{event.sourceTopic ?? event.source}</TableCell>
              <TableCell>{event.failureReason}</TableCell>
              <TableCell>{event.attemptCount}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}
