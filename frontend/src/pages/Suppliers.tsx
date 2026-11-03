import { Button, Input, Select } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import type { SupplierItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { useQuery } from "../hooks/useQuery";
import { percentNumber } from "../utils/format";

interface SupplierDetail {
  supplier: SupplierItem & { category: string; contact: string; phone: string; city: string; address: string; lead_time_days: number; fulfillment_rate: number };
  orders: { id: number; code: string; status: string; amount: number; plan_arrival: string; eta_arrival: string; risk_level: string }[];
}

export function Suppliers() {
  const [draft, setDraft] = useState({ keyword: "", risk_level: "" });
  const [query, setQuery] = useState({ ...draft, metric: "", page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const list = useQuery(() => api.suppliers({ keyword: query.keyword, risk_level: query.risk_level, metric: query.metric, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.supplierDetail(openId) as Promise<SupplierDetail> : Promise.resolve(null)), [openId]);
  const summary = list.data?.summary;
  const model = summary?.score_model;
  const detail = detailQuery.data;
  const metricLabels: Record<string, string> = { high_risk: "高风险供应商", delay: "延期供应商" };

  function showMetric(metric: string) {
    const next = query.metric === metric ? "" : metric;
    const empty = { keyword: "", risk_level: "" };
    setDraft(empty);
    setQuery({ ...query, ...empty, metric: next, page: 1 });
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>供应商监控</h2><p>风险分由交付、延期、质量和履约四项加权得到，分数越高风险越高。</p></div></div>
      <div className="kpi-grid cols-4">
        <StatCard label="供应商总数" value={summary?.total ?? "—"} />
        <StatCard label="高风险供应商" value={summary?.high_risk ?? "—"} active={query.metric === "high_risk"} onClick={() => showMetric("high_risk")} />
        <StatCard label="平均准时率" value={summary ? percentNumber(summary.avg_on_time_rate) : "—"} />
        <StatCard label="延期供应商" value={summary?.delay_suppliers ?? "—"} active={query.metric === "delay"} onClick={() => showMetric("delay")} />
      </div>
      {model ? (
        <section className="panel">
          <h3>风险评分组成</h3>
          <p className="muted">{model.explanation}</p>
          <div className="score-grid">
            {model.weights.map((item) => <div key={item.name} className="score-item"><span>{item.name}</span><b>{item.weight}%</b></div>)}
          </div>
          <p className="muted" style={{ marginTop: 10 }}>{model.bands.map((item) => `${item.range} ${item.level}`).join("  ·  ")}</p>
        </section>
      ) : null}
      <section className="panel">
        <div className="filters">
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "严重风险", "高风险", "中风险", "低风险"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="供应商 / 物料" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", risk_level: "" }; setDraft(empty); setQuery({ ...query, ...empty, metric: "", page: 1 }); }}>重置</Button>
          {query.metric ? <span className="muted">{metricLabels[query.metric]} {list.data?.total ?? 0} 家</span> : null}
        </div>
        <DataTable<SupplierItem>
          columns={[
            { title: "供应商编号", dataIndex: "code", key: "code", sorter: true },
            { title: "供应商名称", dataIndex: "name" },
            { title: "供应物料", dataIndex: "materials", ellipsis: true },
            { title: "订单数量", dataIndex: "order_count", key: "order_count", sorter: true },
            { title: "准时交付率", dataIndex: "on_time_rate", key: "on_time_rate", sorter: true, render: (value: number) => percentNumber(value) },
            { title: "历史延期", dataIndex: "delay_count", key: "delay_count", sorter: true },
            { title: "质量异常", dataIndex: "quality_issues" },
            { title: "当前风险", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
            { title: "最近合作", dataIndex: "last_cooperation_at", render: (value: string | null) => value?.slice(0, 10) ?? "—" },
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
      <DetailDrawer title={detail ? detail.supplier.name : "供应商详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <Section title="基本信息"><KV items={[{ label: "编号", value: detail.supplier.code }, { label: "类别", value: detail.supplier.category }, { label: "城市", value: detail.supplier.city }, { label: "地址", value: detail.supplier.address }, { label: "联系人", value: `${detail.supplier.contact} ${detail.supplier.phone}` }, { label: "交期", value: `${detail.supplier.lead_time_days} 天` }]} /></Section>
            <Section title="评分明细">
              <p>总分 {detail.supplier.risk_score} · <RiskTag value={detail.supplier.risk_level} /></p>
              <div className="score-grid">
                {(["timeliness", "delay", "quality", "fulfillment"] as const).map((key) => {
                  const part = detail.supplier.score_detail[key];
                  return <div key={key} className="score-item"><span>{part.name} {Math.round(part.weight * 100)}%</span><b>{part.contribution}</b><small className="muted">分项 {part.score}</small></div>;
                })}
              </div>
            </Section>
            <Section title="近期订单">{detail.orders.length === 0 ? <p className="muted">暂无订单</p> : detail.orders.map((item) => <p key={item.id}>{item.code} · {item.status} · {item.plan_arrival} → {item.eta_arrival}</p>)}</Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
