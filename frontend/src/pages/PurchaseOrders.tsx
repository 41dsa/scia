import { Button, Input, Select } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import type { PurchaseItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";
import { money, percentNumber, qty } from "../utils/format";

interface OrderDetail {
  order: PurchaseItem;
  supplier: { code: string; name: string; on_time_rate: number; risk_level: string; contact: string; phone: string; city: string };
  material: { code: string; name: string; category: string; unit: string };
  logistics: { id: number; code: string; status: string; current_node: string; risk_level: string; last_updated_at: string }[];
  progress: { name: string; state: string }[];
  delivery_history: { time: string; qty: number; note: string }[];
  risk_analysis: { level: string; reason: string };
  ai_suggestion: string;
}

const STATUSES = ["", "待确认", "采购中", "生产中", "运输中", "部分到货", "已完成", "延期"];

export function PurchaseOrders() {
  const [draft, setDraft] = useState({ keyword: "", status: "", risk_level: "" });
  const [query, setQuery] = useState({ ...draft, metric: "", page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const list = useQuery(() => api.orders({ keyword: query.keyword, status: query.status, risk_level: query.risk_level, metric: query.metric, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.orderDetail(openId) as Promise<OrderDetail> : Promise.resolve(null)), [openId]);
  const detail = detailQuery.data;
  const summary = list.data?.summary;
  const metricLabels: Record<string, string> = { pending_delivery: "待交付", delayed: "延期订单" };

  function showMetric(metric: string) {
    const next = query.metric === metric ? "" : metric;
    const empty = { keyword: "", status: "", risk_level: "" };
    setDraft(empty);
    setQuery({ ...query, ...empty, metric: next, page: 1 });
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>采购订单监控</h2><p>跟踪待交付、延期和到货偏差。系统不替代采购下单。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="采购订单" value={summary?.total?.toLocaleString("zh-CN") ?? "—"} />
        <StatCard label="待交付" value={summary?.pending_delivery ?? "—"} active={query.metric === "pending_delivery"} onClick={() => showMetric("pending_delivery")} />
        <StatCard label="延期订单" value={summary?.delayed ?? "—"} active={query.metric === "delayed"} onClick={() => showMetric("delayed")} />
        <StatCard label="延期率" value={summary ? percentNumber(Number(summary.delay_rate)) : "—"} />
        <StatCard label="采购金额" value={summary ? money(Number(summary.amount)) : "—"} />
      </div>
      <section className="panel">
        <div className="filters">
          <label>订单状态<Select style={{ width: 140 }} value={draft.status} onChange={(value) => setDraft({ ...draft, status: value })} options={STATUSES.map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险", "正常"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="订单 / 供应商 / 物料" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", status: "", risk_level: "" }; setDraft(empty); setQuery({ ...query, ...empty, metric: "", page: 1 }); }}>重置</Button>
          {query.metric ? <span className="muted">{metricLabels[query.metric]} {list.data?.total ?? 0} 项</span> : null}
        </div>
        <DataTable<PurchaseItem>
          columns={[
            { title: "订单编号", dataIndex: "code" },
            { title: "供应商", dataIndex: "supplier_name" },
            { title: "物料", dataIndex: "material_name", render: (_v, row) => `${row.material_code} ${row.material_name}` },
            { title: "采购数量", dataIndex: "qty", render: (value: number) => qty(value) },
            { title: "已交付", dataIndex: "delivered_qty", render: (value: number) => qty(value) },
            { title: "计划到货日期", dataIndex: "plan_arrival", key: "plan_arrival", sorter: true },
            { title: "预计到货日期", dataIndex: "eta_arrival", key: "eta_arrival", sorter: true },
            { title: "订单金额", dataIndex: "amount", key: "amount", sorter: true, render: (value: number) => money(value) },
            { title: "订单状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
            { title: "风险等级", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
            { title: "操作", render: (_v, row) => <Button type="link" onClick={() => setOpenId(row.id)}>查看</Button> },
          ]}
          data={list.data?.items ?? []}
          loading={list.loading}
          total={list.data?.total ?? 0}
          page={query.page}
          pageSize={query.pageSize}
          onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "desc" })}
        />
      </section>
      <DetailDrawer title={detail ? `${detail.order.code} 订单详情` : "订单详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detailQuery.error ? <p>{detailQuery.error}</p> : null}
        {detail ? (
          <>
            <Section title="订单基本信息"><KV items={[{ label: "订单编号", value: detail.order.code }, { label: "物料", value: `${detail.material.code} ${detail.material.name}` }, { label: "数量", value: `${qty(detail.order.qty)} / 已交付 ${qty(detail.order.delivered_qty)}` }, { label: "金额", value: money(detail.order.amount) }, { label: "计划到货", value: detail.order.plan_arrival }, { label: "预计到货", value: detail.order.eta_arrival }, { label: "状态", value: detail.order.status }]} /></Section>
            <Section title="采购进度"><div className="steps">{detail.progress.map((step) => <div key={step.name} className={`step ${step.state}`}>{step.name}</div>)}</div></Section>
            <Section title="供应商信息"><KV items={[{ label: "供应商", value: detail.supplier.name }, { label: "准时率", value: `${detail.supplier.on_time_rate}%` }, { label: "风险", value: detail.supplier.risk_level }, { label: "联系人", value: `${detail.supplier.contact} ${detail.supplier.phone}` }]} /></Section>
            <Section title="物流信息">{detail.logistics.length === 0 ? <p className="muted">暂无物流记录</p> : detail.logistics.map((item) => <p key={item.id}>{item.code} · {item.status} · {item.current_node} · {item.last_updated_at}</p>)}</Section>
            <Section title="历史交付记录">{detail.delivery_history.length === 0 ? <p className="muted">尚无到货记录</p> : detail.delivery_history.map((item) => <p key={item.note}>{item.time} · {item.note} · {qty(item.qty)}</p>)}</Section>
            <Section title="风险分析"><p><RiskTag value={detail.risk_analysis.level} /></p><p>{detail.risk_analysis.reason}</p></Section>
            <Section title="AI建议"><p>{detail.ai_suggestion}</p></Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
