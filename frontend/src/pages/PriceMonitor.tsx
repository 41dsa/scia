import { Button, Input, Select } from "antd";
import type { EChartsOption } from "echarts";
import { useMemo, useState } from "react";
import { api } from "../api/endpoints";
import type { PriceItem } from "../api/types";
import { Chart } from "../components/Chart";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { useQuery } from "../hooks/useQuery";
import { money, signedMoney, signedPercent } from "../utils/format";

export function PriceMonitor() {
  const [draft, setDraft] = useState({ keyword: "", risk_level: "" });
  const [query, setQuery] = useState({ keyword: "", risk_level: "", metric: "", page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [open, setOpen] = useState(false);
  const [detailId, setDetailId] = useState<number | null>(null);
  const list = useQuery(() => api.prices({ ...query, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query.keyword, query.risk_level, query.metric, query.page, query.pageSize, query.sort_by, query.sort_order]);
  const detailQuery = useQuery(() => (detailId ? api.priceDetail(detailId) : Promise.resolve(null)), [detailId]);
  const current = detailQuery.data as {
    price: PriceItem;
    supplier: { name: string; code: string; on_time_rate: number; risk_level: string };
    history: { label: string; price: number }[];
    orders: { id: number; code: string; qty: number; amount: number; status: string; eta_arrival: string }[];
    risk: { level: string; reason: string };
    thresholds: { mid: number; high: number };
    suggestions: string[];
  } | null;
  const chart = useMemo<EChartsOption>(() => ({
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: current?.history.map((item) => item.label) ?? [] },
    yAxis: { type: "value" },
    series: [{ type: "line", smooth: true, data: current?.history.map((item) => item.price) ?? [], color: "#1F5A8A" }],
    grid: { left: 48, right: 12, top: 20, bottom: 28 },
  }), [current]);
  const summary = list.data?.summary;
  const metricLabels: Record<string, string> = { up: "价格上涨", down: "价格下降", abnormal: "价格异常" };

  function showMetric(metric: string) {
    const next = query.metric === metric ? "" : metric;
    setDraft({ keyword: "", risk_level: "" });
    setQuery({ ...query, keyword: "", risk_level: "", metric: next, page: 1 });
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>价格波动监控</h2><p>上涨达到提醒阈值记为中风险，达到高风险阈值记为高风险。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="监控物料" value={summary?.monitored ?? "—"} />
        <StatCard label="价格上涨" value={summary?.up ?? "—"} active={query.metric === "up"} onClick={() => showMetric("up")} />
        <StatCard label="价格下降" value={summary?.down ?? "—"} active={query.metric === "down"} onClick={() => showMetric("down")} />
        <StatCard label="价格异常" value={summary?.abnormal ?? "—"} active={query.metric === "abnormal"} onClick={() => showMetric("abnormal")} />
        <StatCard label="平均采购成本变化" value={summary ? signedPercent(Number(summary.avg_change_ratio)) : "—"} />
      </div>
      <section className="panel">
        <div className="filters">
          <label>风险等级
            <Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险", "正常"].map((item) => ({ value: item, label: item || "全部" }))} />
          </label>
          <label>关键词<Input placeholder="物料 / 供应商" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { setDraft({ keyword: "", risk_level: "" }); setQuery({ ...query, keyword: "", risk_level: "", metric: "", page: 1 }); }}>重置</Button>
          {query.metric ? <span className="muted">{metricLabels[query.metric]} {list.data?.total ?? 0} 项</span> : null}
        </div>
        <DataTable<PriceItem>
          columns={[
            { title: "物料编号", dataIndex: "material_code", key: "material_code" },
            { title: "物料名称", dataIndex: "material_name" },
            { title: "当前采购价格", dataIndex: "current_price", key: "current_price", sorter: true, align: "right", render: (value: number) => money(value) },
            { title: "上次采购价格", dataIndex: "previous_price", align: "right", render: (value: number) => money(value) },
            { title: "价格变化", dataIndex: "change_amount", align: "right", render: (value: number) => signedMoney(value) },
            { title: "变化比例", dataIndex: "change_ratio", key: "change_ratio", sorter: true, align: "right", render: (value: number) => signedPercent(value) },
            { title: "供应商", dataIndex: "supplier_name" },
            { title: "更新时间", dataIndex: "updated_at", key: "updated_at", sorter: true },
            { title: "风险等级", dataIndex: "risk_level", key: "risk_level", sorter: true, render: (value: string) => <RiskTag value={value} /> },
            { title: "操作", render: (_v, row) => <Button type="link" onClick={() => { setDetailId(row.id); setOpen(true); }}>查看</Button> },
          ]}
          data={list.data?.items ?? []}
          loading={list.loading}
          total={list.data?.total ?? 0}
          page={query.page}
          pageSize={query.pageSize}
          onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "desc" })}
        />
      </section>
      <DetailDrawer title={current ? `${current.price.material_code} 价格详情` : "价格详情"} open={open} onClose={() => setOpen(false)}>
        {detailQuery.loading && !current ? <p>加载中...</p> : null}
        {detailQuery.error ? <p>{detailQuery.error}</p> : null}
        {current ? (
          <>
            <Section title="物料信息"><KV items={[{ label: "物料编号", value: current.price.material_code }, { label: "物料名称", value: current.price.material_name }, { label: "供应商", value: current.supplier.name }, { label: "准时率", value: `${current.supplier.on_time_rate}%` }]} /></Section>
            <Section title="当前采购价格"><KV items={[{ label: "当前价格", value: money(current.price.current_price) }, { label: "上次价格", value: money(current.price.previous_price) }, { label: "变化", value: `${signedMoney(current.price.change_amount)} / ${signedPercent(current.price.change_ratio)}` }, { label: "更新时间", value: current.price.updated_at }]} /></Section>
            <Section title="价格趋势"><Chart option={chart} height={240} /></Section>
            <Section title="历史价格变化"><KV items={current.history.map((item) => ({ label: item.label, value: money(item.price) }))} /></Section>
            <Section title="价格风险判断"><p><RiskTag value={current.risk.level} /></p><p>{current.risk.reason}</p><p className="muted">中风险阈值 {current.thresholds.mid}%，高风险阈值 {current.thresholds.high}%。下降只记录，不默认记为高风险。</p></Section>
            <Section title="处置建议"><ol>{current.suggestions.map((item) => <li key={item}>{item}</li>)}</ol></Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
