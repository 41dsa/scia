import { Tag } from "antd";

const COLOR: Record<string, string> = {
  待处理: "error",
  处理中: "processing",
  待确认: "warning",
  已处理: "success",
  已完成: "success",
  已关闭: "default",
  成功: "success",
  执行中: "processing",
  待执行: "default",
  异常: "error",
  在线: "success",
  空闲: "default",
  未分析: "default",
  已分析: "success",
  正常: "success",
};

export function StatusTag({ value }: { value?: string | null }) {
  if (!value) return <span>—</span>;
  return <Tag color={COLOR[value] ?? "default"}>{value}</Tag>;
}
