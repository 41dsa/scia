import { cleanParams, http } from "./client";
import type {
  Analysis,
  DataSourceItem,
  InventoryItem,
  LogisticsItem,
  Meta,
  Overview,
  PageResult,
  PriceItem,
  PurchaseItem,
  ReportItem,
  RiskRuleItem,
  RpaTaskItem,
  RobotCard,
  SupplierItem,
  WorkOrderItem,
  AlertItem,
} from "./types";

type Query = Record<string, string | number | boolean | undefined | null>;

export const api = {
  meta: () => http.get<Meta>("/system/meta").then((res) => res.data),
  refresh: () => http.post<Meta>("/system/refresh").then((res) => res.data),
  reseed: () => http.post("/system/reseed").then((res) => res.data),
  overview: () => http.get<Overview>("/dashboard/overview").then((res) => res.data),
  inventory: (params: Query) => http.get<PageResult<InventoryItem>>("/inventory", { params: cleanParams(params) }).then((res) => res.data),
  inventoryDetail: (id: number | string) => http.get(`/inventory/${id}`).then((res) => res.data),
  orders: (params: Query) => http.get<PageResult<PurchaseItem>>("/purchase-orders", { params: cleanParams(params) }).then((res) => res.data),
  orderDetail: (id: number | string) => http.get(`/purchase-orders/${id}`).then((res) => res.data),
  suppliers: (params: Query) => http.get<PageResult<SupplierItem, { total: number; high_risk: number; avg_on_time_rate: number; delay_suppliers: number; score_model: { weights: { name: string; weight: number }[]; bands: { level: string; range: string }[]; explanation: string } }>>("/suppliers", { params: cleanParams(params) }).then((res) => res.data),
  supplierDetail: (id: number | string) => http.get(`/suppliers/${id}`).then((res) => res.data),
  logistics: (params: Query) => http.get<PageResult<LogisticsItem>>("/logistics", { params: cleanParams(params) }).then((res) => res.data),
  logisticsDetail: (id: number | string) => http.get(`/logistics/${id}`).then((res) => res.data),
  prices: (params: Query) => http.get<PageResult<PriceItem>>("/price-monitor", { params: cleanParams(params) }).then((res) => res.data),
  priceDetail: (id: number | string) => http.get(`/price-monitor/${id}`).then((res) => res.data),
  alerts: (params: Query) => http.get<PageResult<AlertItem>>("/alerts", { params: cleanParams(params) }).then((res) => res.data),
  alertDetail: (id: number | string) => http.get(`/alerts/${id}`).then((res) => res.data),
  analyzeAlert: (id: number | string) => http.post<Analysis>(`/alerts/${id}/analyze`).then((res) => res.data),
  workOrders: (params: Query) => http.get<PageResult<WorkOrderItem>>("/work-orders", { params: cleanParams(params) }).then((res) => res.data),
  workOrderDetail: (id: number | string) => http.get(`/work-orders/${id}`).then((res) => res.data),
  createWorkOrder: (body: { alert_id?: number; object_type?: string; object_code?: string; department?: string; owner?: string; opinion?: string }) =>
    http.post<WorkOrderItem>("/work-orders", body).then((res) => res.data),
  workOrderAction: (id: number, body: { action: string; opinion?: string; delay_hours?: number }) =>
    http.post<WorkOrderItem>(`/work-orders/${id}/action`, body).then((res) => res.data),
  uploadAttachment: (id: number, file: File) => {
    const data = new FormData();
    data.append("file", file);
    return http.post(`/work-orders/${id}/attachments`, data).then((res) => res.data);
  },
  analyses: (params: Query) => http.get<PageResult<Analysis>>("/ai/analyses", { params: cleanParams(params) }).then((res) => res.data),
  analysisDetail: (id: number | string) => http.get(`/ai/analyses/${id}`).then((res) => res.data),
  analyze: (alertId: number | string) => http.post<Analysis>("/ai/analyze", { alert_id: alertId }).then((res) => res.data),
  reports: (reportType = "") => http.get<{ items: ReportItem[]; total: number }>("/risk-reports", { params: cleanParams({ report_type: reportType }) }).then((res) => res.data),
  generateReport: (reportType: string) => http.post<ReportItem>("/risk-reports/generate", { report_type: reportType }).then((res) => res.data),
  rpaTasks: (params: Query) => http.get<PageResult<RpaTaskItem> & { robots: RobotCard[] }>("/rpa/tasks", { params: cleanParams(params) }).then((res) => res.data),
  rpaDetail: (id: number | string) => http.get(`/rpa/tasks/${id}`).then((res) => res.data),
  createRpaTask: (taskType: string) => http.post<RpaTaskItem>("/rpa/tasks", { task_type: taskType, trigger_mode: "手动", priority: "HIGH" }).then((res) => res.data),
  mockRun: (id: number) => http.post(`/rpa/tasks/${id}/mock-run`).then((res) => res.data),
  dataSources: (params: Query) => http.get<PageResult<DataSourceItem>>("/data-sources", { params: cleanParams(params) }).then((res) => res.data),
  dataSourceDetail: (id: number) => http.get(`/data-sources/${id}`).then((res) => res.data),
  syncSource: (id: number) => http.post(`/data-sources/${id}/sync`).then((res) => res.data),
  uploadImport: (dataType: string, file: File) => {
    const data = new FormData();
    data.append("data_type", dataType);
    data.append("file", file);
    return http.post<{ received: number; created: number; updated: number; unchanged: number; skipped_count: number; alerts: string[]; message: string }>("/imports/file", data).then((res) => res.data);
  },
  testSource: (id: number) => http.post(`/data-sources/${id}/test`).then((res) => res.data),
  rules: () => http.get<{ rules: RiskRuleItem[] }>("/settings/rules").then((res) => res.data),
  saveRules: (rules: Record<string, number>) => http.put("/settings/rules", { rules }).then((res) => res.data),
  recalculate: () => http.post("/settings/recalculate").then((res) => res.data),
  system: () => http.get("/settings/system").then((res) => res.data),
  saveSystem: (body: { mock_rpa?: boolean; company?: string; clear_mock_override?: boolean }) => http.put("/settings/system", body).then((res) => res.data),
  logs: (params: Query) => http.get("/operation-logs", { params: cleanParams(params) }).then((res) => res.data),
};
