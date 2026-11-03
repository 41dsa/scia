import { Button, Input, Select } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import type { LogisticsItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

interface LogisticsDetail {
  logistics: LogisticsItem & { carrier: string; duration_days: number };
  supplier: { name: string; phone: string };
  material: { code: string; name: string };
  purchase_order: { code: string; status: string; risk_level: string };
  nodes: { time: string | null; node: string; done: boolean }[];
  risk: { level: string; reason: string; stalled: boolean };
}

const STATUSES = ["", "待发货", "运输中", "到达中转站", "派送中", "已到货", "异常"];

export function Logistics() {
  const [draft, setDraft] = useState({ keyword: "", status: "", risk_level: "" });
  const [query, setQuery] = useState({ ...draft, metric: "", page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const list = useQuery(() => api.logistics({ keyword: query.keyword, status: query.status, risk_level: query.risk_level, metric: query.metric, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.logisticsDetail(openId) as Promise<LogisticsDetail> : Promise.resolve(null)), [openId]);
  const summary = list.data?.summary;
  const detail = detailQuery.data;
  const metricLabels: Record<string, string> = { exceptions: "运输异常", stalled: "物流停滞" };

  function showMetric(metric: string) {
    const next = query.metric === metric ? "" : metric;
    const empty = { keyword: "", status: "", risk_level: "" };
    setDraft(empty);
    setQuery({ ...query, ...empty, metric: next, page: 1 });
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>物流运输监控</h2><p>超过设定时长没有物流更新，记为物流停滞风险。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="运输订单" value={summary?.total ?? "—"} />
        <StatCard label="运输中" value={summary?.in_transit ?? "—"} />
        <StatCard label="运输异常" value={summary?.exceptions ?? "—"} active={query.metric === "exceptions"} onClick={() => showMetric("exceptions")} />
        <StatCard label="物流停滞" value={summary?.stalled ?? "—"} active={query.metric === "stalled"} onClick={() => showMetric("stalled")} />
        <StatCard label="平均运输时长" value={summary ? `${summary.avg_duration_days}天` : "—"} />
      </div>
      <section className="panel">
        <div className="filters">
          <label>运输状态<Select style={{ width: 150 }} value={draft.status} onChange={(value) => setDraft({ ...draft, status: value })} options={STATUSES.map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险", "正常"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="物流单 / 订单 / 物料" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", status: "", risk_level: "" }; setDraft(empty); setQuery({ ...query, ...empty, metric: "", page: 1 }); }}>重置</Button>
          {query.metric ? <span className="muted">{metricLabels[query.metric]} {list.data?.total ?? 0} 单</span> : null}
        </div>
        <DataTable<LogisticsItem>
          columns={[
            { title: "物流单号", dataIndex: "code" },
            { title: "采购订单", dataIndex: "purchase_order_code" },
            { title: "供应商", dataIndex: "supplier_name" },
            { title: "物料", dataIndex: "material_name", render: (_v, row) => `${row.material_code} ${row.material_name}` },
            { title: "发货时间", dataIndex: "shipped_at", render: (value: string | null) => value ?? "—" },
            { title: "预计到达", dataIndex: "eta" },
            { title: "当前节点", dataIndex: "current_node" },
            { title: "最后更新时间", dataIndex: "last_updated_at", key: "last_updated_at", sorter: true },
            { title: "运输状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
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
      <DetailDrawer title={detail ? `${detail.logistics.code} 物流详情` : "物流详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <Section title="运输信息"><KV items={[{ label: "物流单号", value: detail.logistics.code }, { label: "承运商", value: detail.logistics.carrier }, { label: "采购订单", value: detail.purchase_order.code }, { label: "供应商", value: detail.supplier.name }, { label: "物料", value: `${detail.material.code} ${detail.material.name}` }, { label: "未更新", value: `${detail.logistics.stale_hours} 小时` }]} /></Section>
            <Section title="节点"><div className="steps">{detail.nodes.map((node) => <div key={node.node} className={`step ${node.done ? "done" : ""}`}><span>{node.node}</span><span>{node.time ?? "—"}</span></div>)}</div></Section>
            <Section title="风险判断"><p><RiskTag value={detail.risk.level} /></p><p>{detail.risk.reason}</p></Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
