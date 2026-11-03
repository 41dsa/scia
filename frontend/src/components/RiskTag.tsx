import { Tag } from "antd";

const COLOR: Record<string, string> = {
  高风险: "error",
  中风险: "warning",
  低风险: "gold",
  正常: "success",
  严重风险: "magenta",
  HIGH: "error",
  MEDIUM: "warning",
  LOW: "gold",
  CRITICAL: "magenta",
};

export function RiskTag({ value }: { value?: string | null }) {
  if (!value) return <span>—</span>;
  return <Tag color={COLOR[value] ?? "default"}>{value}</Tag>;
}
