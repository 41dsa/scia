import { App, Button, Input, Select } from "antd";
import type { EChartsOption } from "echarts";
import { useMemo, useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { Analysis, InventoryItem } from "../api/types";
import { AIAnalysisCard } from "../components/AIAnalysisCard";
import { Chart } from "../components/Chart";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { useQuery } from "../hooks/useQuery";
import { days, percentNumber, qty } from "../utils/format";

interface InventoryDetail {
  inventory: InventoryItem;
  material: { category: string; unit: string; spec: string };
  supplier: { code: string; name: string; on_time_rate: number; phone: string };
  trend: { date: string; consumption: number; stock: number }[];
  purchase_orders: { id: number; code: string; status: string; qty: number; eta_arrival: string; risk_level: string }[];
  risk: { level: string; reason: string; available_days: number; lead_time_days: number; gap_days: number };
  alert: { id: number; code: string; status: string } | null;
  analysis: Analysis | null;
}

export function Inventory() {
  const { message } = App.useApp();
  const [draft, setDraft] = useState({ keyword: "", risk_level: "" });
  const [query, setQuery] = useState({ keyword: "", risk_level: "", metric: "", page: 1, pageSize: 20, sort_by: "", sort_order: "asc" });
  const [detailId, setDetailId] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState("");
  const list = useQuery(() => api.inventory({ keyword: query.keyword, risk_level: query.risk_level, metric: query.metric, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (detailId ? api.inventoryDetail(detailId) as Promise<InventoryDetail> : Promise.resolve(null)), [detailId]);
  const detail = detailQuery.data;
  const shownAnalysis = analysis ?? detail?.analysis ?? null;
  const chart = useMemo<EChartsOption>(() => ({
    tooltip: { trigger: "axis" },
    legend: { data: ["库存", "消耗"] },
    xAxis: { type: "category", data: (detail?.trend ?? []).map((item) => item.date.slice(5)) },
    yAxis: [{ type: "value" }, { type: "value" }],
    series: [
      { name: "库存", type: "line", data: (detail?.trend ?? []).map((item) => item.stock), color: "#1F5A8A" },
      { name: "消耗", type: "bar", yAxisIndex: 1, data: (detail?.trend ?? []).map((item) => item.consumption), itemStyle: { color: "#94a3b8" } },
    ],
    grid: { left: 48, right: 40, top: 36, bottom: 28 },
  }), [detail]);
  const summary = list.data?.summary;
  const metricLabels: Record<string, string> = { insufficient: "库存不足", severe: "严重不足", stockout_soon: "预计缺货" };

  function showMetric(metric: string) {
    const next = query.metric === metric ? "" : metric;
    setDraft({ keyword: "", risk_level: "" });
    setQuery({ ...query, keyword: "", risk_level: "", metric: next, page: 1 });
  }

  async function runAnalysis() {
    if (!detail?.alert) {
      message.warning("当前物料没有可分析的异常");
      return;
    }
    setBusy("ai");
    try {
      const result = await api.analyzeAlert(detail.alert.id);
      setAnalysis(result);
      message.success("AI 分析已生成");
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function createOrder() {
    if (!detail) return;
    setBusy("wo");
    try {
      const created = await api.createWorkOrder({ alert_id: detail.alert?.id, object_type: "inventory", object_code: detail.inventory.material_code, department: "仓储部", owner: "陈敏", opinion: "确认供应缺口并跟踪到货" });
      message.success(`已创建工单 ${created.code}，状态 ${created.status}`);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>库存风险监控</h2><p>可用天数 = 当前库存 / 日均消耗。低于 3 天为高风险，低于 7 天为中风险；若到货更晚且缺口达到阈值，会升级为高风险。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="监控物料" value={summary?.total?.toLocaleString("zh-CN") ?? "—"} />
        <StatCard label="库存不足" value={summary?.insufficient ?? "—"} active={query.metric === "insufficient"} onClick={() => showMetric("insufficient")} />
        <StatCard label="严重不足" value={summary?.severe ?? "—"} active={query.metric === "severe"} onClick={() => showMetric("severe")} />
        <StatCard label="库存健康率" value={summary ? percentNumber(Number(summary.health_rate)) : "—"} />
        <StatCard label="预计缺货" value={summary?.stockout_soon ?? "—"} active={query.metric === "stockout_soon"} onClick={() => showMetric("stockout_soon")} />
      </div>
      <section className="panel">
        <div className="filters">
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险", "正常"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="物料编号 / 名称" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { setDraft({ keyword: "", risk_level: "" }); setQuery({ ...query, keyword: "", risk_level: "", metric: "", page: 1 }); }}>重置</Button>
          {query.metric ? <span className="muted">{metricLabels[query.metric]} {list.data?.total ?? 0} 项</span> : null}
        </div>
        <DataTable<InventoryItem>
          columns={[
            { title: "物料编号", dataIndex: "material_code" },
            { title: "物料名称", dataIndex: "material_name" },
            { title: "仓库", dataIndex: "warehouse" },
            { title: "当前库存", dataIndex: "current_qty", key: "current_qty", sorter: true, render: (value: number) => qty(value) },
            { title: "安全库存", dataIndex: "safety_qty", render: (value: number) => qty(value) },
            { title: "日均消耗", dataIndex: "daily_consumption", render: (value: number) => qty(value) },
            { title: "可用天数", dataIndex: "available_days", key: "available_days", sorter: true, render: (value: number) => days(value) },
            { title: "在途数量", dataIndex: "in_transit_qty", render: (value: number) => qty(value) },
            { title: "预计到货", dataIndex: "eta_date", render: (value: string | null) => value ?? "—" },
            { title: "风险等级", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
            { title: "更新时间", dataIndex: "updated_at", key: "updated_at", sorter: true },
            { title: "操作", render: (_v, row) => <Button type="link" onClick={() => { setAnalysis(null); setDetailId(row.id); setOpen(true); }}>查看</Button> },
          ]}
          data={list.data?.items ?? []}
          loading={list.loading}
          total={list.data?.total ?? 0}
          page={query.page}
          pageSize={query.pageSize}
          onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "asc" })}
        />
      </section>
      <DetailDrawer title={detail ? `${detail.inventory.material_code} 库存详情` : "库存详情"} open={open} onClose={() => setOpen(false)}>
        {detailQuery.error ? <p>{detailQuery.error}</p> : null}
        {detail ? (
          <>
            <Section title="库存基本信息">
              <KV items={[
                { label: "物料", value: `${detail.inventory.material_code} ${detail.inventory.material_name}` },
                { label: "仓库", value: detail.inventory.warehouse },
                { label: "当前库存", value: qty(detail.inventory.current_qty) },
                { label: "安全库存", value: qty(detail.inventory.safety_qty) },
                { label: "日均消耗", value: qty(detail.inventory.daily_consumption) },
                { label: "可用天数", value: days(detail.inventory.available_days) },
                { label: "在途数量", value: qty(detail.inventory.in_transit_qty) },
                { label: "预计到货", value: detail.inventory.eta_date ?? "—" },
              ]} />
            </Section>
            <Section title="库存趋势"><Chart option={chart} height={240} /></Section>
            <Section title="供应商"><KV items={[{ label: "供应商", value: detail.supplier.name }, { label: "预计到货", value: `${detail.risk.lead_time_days} 天` }, { label: "供应缺口", value: `${detail.risk.gap_days} 天` }, { label: "准时率", value: `${detail.supplier.on_time_rate}%` }]} /></Section>
            <Section title="采购订单">
              {detail.purchase_orders.length === 0 ? <p className="muted">暂无关联采购订单</p> : detail.purchase_orders.map((item) => <p key={item.id}>{item.code} · {item.status} · 数量 {qty(item.qty)} · 预计 {item.eta_arrival}</p>)}
            </Section>
            <Section title="库存风险"><p><RiskTag value={detail.risk.level} /></p><p>{detail.risk.reason}</p></Section>
            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              <Button type="primary" loading={busy === "ai"} onClick={() => void runAnalysis()}>AI分析风险</Button>
              <Button loading={busy === "wo"} onClick={() => void createOrder()}>创建处置工单</Button>
            </div>
            {shownAnalysis ? <Section title="AI分析"><AIAnalysisCard analysis={shownAnalysis} /></Section> : <p className="muted">尚未生成 AI 分析。分析结果只作为建议，不会改写库存或采购订单。</p>}
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
