export interface PageResult<T, S = Record<string, number>> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  summary?: S;
}

export interface Meta {
  data_date: string;
  last_updated: string;
  monitor_status: string;
  user_name: string;
  user_title: string;
  company: string;
}

export interface Overview {
  supplier_count: number;
  material_count: number;
  purchase_order_count: number;
  inventory_risk_count: number;
  logistics_exception_count: number;
  high_risk_alerts: number;
  medium_risk_alerts: number;
  low_risk_alerts: number;
  pending_work_orders: number;
  today_rpa_tasks: number;
  trend: { date: string; total: number; high: number; medium: number; low: number }[];
  risk_distribution: { name: string; value: number }[];
  supplier_delivery: { name: string; on_time_rate: number; code: string }[];
  high_risk_events: AlertItem[];
}

export interface InventoryItem {
  id: number;
  material_code: string;
  material_name: string;
  warehouse: string;
  current_qty: number;
  safety_qty: number;
  daily_consumption: number;
  available_days: number;
  in_transit_qty: number;
  eta_date: string | null;
  lead_time_days: number;
  supplier_name: string;
  risk_level: string;
  updated_at: string;
}

export interface PurchaseItem {
  id: number;
  code: string;
  supplier_name: string;
  material_code: string;
  material_name: string;
  qty: number;
  delivered_qty: number;
  plan_arrival: string;
  eta_arrival: string;
  amount: number;
  status: string;
  risk_level: string;
  delay_days: number;
}

export interface SupplierItem {
  id: number;
  code: string;
  name: string;
  materials: string;
  order_count: number;
  on_time_rate: number;
  delay_count: number;
  quality_issues: number;
  risk_level: string;
  risk_score: number;
  last_cooperation_at: string | null;
  score_detail: ScoreDetail;
}

export interface ScorePart {
  name: string;
  score: number;
  weight: number;
  contribution: number;
}

export interface ScoreDetail {
  timeliness: ScorePart;
  delay: ScorePart;
  quality: ScorePart;
  fulfillment: ScorePart;
  total: number;
  level: string;
  bands: { label: string; range: string }[];
}

export interface LogisticsItem {
  id: number;
  code: string;
  purchase_order_code: string;
  supplier_name: string;
  material_code: string;
  material_name: string;
  shipped_at: string | null;
  eta: string | null;
  current_node: string;
  last_updated_at: string;
  status: string;
  risk_level: string;
  stale_hours: number;
}

export interface PriceItem {
  id: number;
  material_code: string;
  material_name: string;
  current_price: number;
  previous_price: number;
  change_amount: number;
  change_ratio: number;
  supplier_name: string;
  updated_at: string;
  risk_level: string;
  history: number[];
}

export interface AlertItem {
  id: number;
  code: string;
  risk_level: string;
  alert_type: string;
  object_name: string;
  description: string;
  discovered_at: string;
  ai_status: string;
  status: string;
  object_code?: string;
}

export interface Analysis {
  id: number;
  code: string;
  analysis_type?: string;
  risk_level: string;
  summary: string;
  root_causes: string[];
  impact: Record<string, string>;
  recommendations: string[];
  verification_questions: string[];
  confidence: number;
  analyzed_at: string;
  status: string;
  provider: string;
  alert_code?: string;
  alert_id?: number;
}

export interface WorkOrderItem {
  id: number;
  code: string;
  alert_id: number | null;
  alert_code: string;
  risk_level: string;
  alert_type: string;
  department: string;
  owner: string;
  created_at: string;
  due_at: string;
  status: string;
  progress: number;
  opinion: string;
}

export interface RpaTaskItem {
  id: number;
  code: string;
  name: string;
  robot_name: string;
  task_type: string;
  trigger_mode: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration_sec: number | null;
  result: string;
  message: string;
  created_at: string;
}

export interface RobotCard {
  name: string;
  status: string;
  task_type: string;
  duty: string;
}

export interface DataSourceItem {
  id: number;
  name: string;
  source_type: string;
  status: string;
  last_sync_at: string | null;
  frequency: string;
  record_count: number;
  owner: string;
}

export interface RiskRuleItem {
  key: string;
  name: string;
  value: number;
  unit: string;
  description: string;
  group: string;
}

export interface ReportItem {
  id: number;
  report_type: string;
  title: string;
  report_date: string;
  status: string;
  generated_at: string;
  content: {
    title: string;
    date: string;
    stats: { monitored_objects: number; alerts: number; high: number; medium: number; handled: number };
    sections: { heading: string; paragraphs: string[] }[];
  };
}
