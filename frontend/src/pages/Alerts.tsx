import { App, Button, DatePicker, Input, Select } from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { AlertItem, Analysis } from "../api/types";
import { AIAnalysisCard } from "../components/AIAnalysisCard";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

const TYPES = ["", "库存不足", "库存缺货", "采购延期", "供应商延期", "物流停滞", "价格异常", "供应商风险"];
const STATUSES = ["", "待处理", "处理中", "已处理"];

interface AlertDetail {
  alert: AlertItem & { rule_name: string; rule_detail: string; cause: string; impact: string; suggestions: string[]; snapshot: Record<string, string | number> };
  analysis: Analysis | null;
  purchase_order: { code: string; status: string; risk_level: string; plan_arrival: string; eta_arrival: string } | null;
  supplier: { code: string; name: string; risk_level: string; risk_score: number; on_time_rate: number } | null;
  logistics: { code: string; status: string; risk_level: string; current_node: string; stale_hours: number } | null;
  work_orders: { id: number; code: string; status: string; owner: string; progress: number; due_at: string }[];
  operation_logs: { id: number; username: string; action: string; result: string; detail: string; created_at: string }[];
}

export function Alerts() {
  const { message } = App.useApp();
  const [searchParams, setSearchParams] = useSearchParams();
  const [draft, setDraft] = useState({ keyword: "", risk_level: "", alert_type: "", status: "", start_date: "", end_date: "" });
  const [query, setQuery] = useState({ ...draft, page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openKey, setOpenKey] = useState<string | null>(searchParams.get("open"));
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState("");
  const list = useQuery(() => api.alerts({ keyword: query.keyword, risk_level: query.risk_level, alert_type: query.alert_type, status: query.status, start_date: query.start_date, end_date: query.end_date, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openKey ? api.alertDetail(openKey) as Promise<AlertDetail> : Promise.resolve(null)), [openKey]);
  const detail = detailQuery.data && (detailQuery.data.alert.code === openKey || String(detailQuery.data.alert.id) === openKey) ? detailQuery.data : null;
  const summary = list.data?.summary;
  const unfiltered = !query.keyword && !query.risk_level && !query.alert_type && !query.status && !query.start_date && !query.end_date;

  function cardActive(riskLevel: string, status: string) {
    return query.risk_level === riskLevel && query.status === status && !query.keyword && !query.alert_type && !query.start_date && !query.end_date;
  }

  function showCard(riskLevel: string, status: string) {
    const empty = { keyword: "", risk_level: "", alert_type: "", status: "", start_date: "", end_date: "" };
    const next = cardActive(riskLevel, status) ? empty : { ...empty, risk_level: riskLevel, status };
    setDraft(next);
    setQuery({ ...query, ...next, page: 1 });
  }

  const activeCard = cardActive("高风险", "") ? "高风险" : cardActive("中风险", "") ? "中风险" : cardActive("低风险", "") ? "低风险" : cardActive("", "待处理") ? "待处理" : "";

  useEffect(() => {
    const code = searchParams.get("open");
    if (code) setOpenKey(code);
  }, [searchParams]);

  function openAlert(code: string) {
    setAnalysis(null);
    setOpenKey(code);
    setSearchParams({ open: code });
  }

  async function runAnalysis() {
    if (!detail) return;
    setBusy("ai");
    try {
      const result = await api.analyzeAlert(detail.alert.id);
      setAnalysis(result);
      message.success("AI 分析已保存");
      detailQuery.reload();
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
      const created = await api.createWorkOrder({ alert_id: detail.alert.id, opinion: "由异常预警中心创建处置工单" });
      message.success(`已创建工单 ${created.code}，状态 ${created.status}`);
      detailQuery.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  const shown = analysis ?? detail?.analysis ?? null;

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>异常预警中心</h2><p>规则引擎发现异常，AI 给出分析，处置工单由人工确认后创建。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="全部异常" value={summary?.total ?? "—"} />
        <StatCard label="高风险" value={summary?.high ?? "—"} active={cardActive("高风险", "")} onClick={() => showCard("高风险", "")} />
        <StatCard label="中风险" value={summary?.medium ?? "—"} active={cardActive("中风险", "")} onClick={() => showCard("中风险", "")} />
        <StatCard label="低风险" value={summary?.low ?? "—"} active={cardActive("低风险", "")} onClick={() => showCard("低风险", "")} />
        <StatCard label="待处理" value={summary?.pending ?? "—"} active={cardActive("", "待处理")} onClick={() => showCard("", "待处理")} />
      </div>
      {unfiltered && summary?.total === 0 ? (
        <section className="panel"><div className="empty-hero"><div>🎉</div><strong>当前暂无异常事件</strong><span>系统运行正常</span></div></section>
      ) : (
        <section className="panel">
          <div className="filters">
            <label>风险等级<Select style={{ width: 130 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
            <label>异常类型<Select style={{ width: 140 }} value={draft.alert_type} onChange={(value) => setDraft({ ...draft, alert_type: value })} options={TYPES.map((item) => ({ value: item, label: item || "全部" }))} /></label>
            <label>异常状态<Select style={{ width: 130 }} value={draft.status} onChange={(value) => setDraft({ ...draft, status: value })} options={STATUSES.map((item) => ({ value: item, label: item || "全部" }))} /></label>
            <label>时间范围
              <DatePicker.RangePicker
                value={draft.start_date ? [dayjs(draft.start_date), dayjs(draft.end_date)] : null}
                onChange={(values) => setDraft({ ...draft, start_date: values?.[0]?.format("YYYY-MM-DD") ?? "", end_date: values?.[1]?.format("YYYY-MM-DD") ?? "" })}
              />
            </label>
            <label>关键词<Input placeholder="编号 / 对象 / 描述" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
            <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
            <Button onClick={() => { const empty = { keyword: "", risk_level: "", alert_type: "", status: "", start_date: "", end_date: "" }; setDraft(empty); setQuery({ ...query, ...empty, page: 1 }); }}>重置</Button>
            {activeCard ? <span className="muted">{activeCard} {list.data?.total ?? 0} 条</span> : null}
          </div>
          <DataTable<AlertItem>
            columns={[
              { title: "异常编号", dataIndex: "code" },
              { title: "风险等级", dataIndex: "risk_level", key: "risk_level", sorter: true, render: (value: string) => <RiskTag value={value} /> },
              { title: "异常类型", dataIndex: "alert_type", key: "alert_type", sorter: true },
              { title: "对象", dataIndex: "object_name", ellipsis: true },
              { title: "异常描述", dataIndex: "description", ellipsis: true },
              { title: "发现时间", dataIndex: "discovered_at", key: "discovered_at", sorter: true },
              { title: "AI分析", dataIndex: "ai_status", render: (value: string) => <StatusTag value={value} /> },
              { title: "处理状态", dataIndex: "status", key: "status", sorter: true, render: (value: string) => <StatusTag value={value} /> },
              { title: "操作", render: (_v, row) => <Button type="link" onClick={() => openAlert(row.code)}>查看</Button> },
            ]}
            data={list.data?.items ?? []}
            loading={list.loading}
            total={list.data?.total ?? 0}
            page={query.page}
            pageSize={query.pageSize}
            onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "desc" })}
          />
        </section>
      )}
      <DetailDrawer title={detail ? `${detail.alert.code} 异常详情` : "异常详情"} open={openKey != null} onClose={() => { setOpenKey(null); setSearchParams({}); }}>
        {detailQuery.error ? <p>{detailQuery.error}</p> : null}
        {detail ? (
          <>
            <Section title="异常概览"><KV items={[{ label: "异常编号", value: detail.alert.code }, { label: "对象", value: detail.alert.object_name }, { label: "类型", value: detail.alert.alert_type }, { label: "发现时间", value: detail.alert.discovered_at }, { label: "处理状态", value: detail.alert.status }, { label: "AI状态", value: detail.alert.ai_status }]} /></Section>
            <Section title="业务数据"><KV items={Object.entries(detail.alert.snapshot || {}).map(([key, value]) => ({ label: key, value: String(value) }))} /></Section>
            <Section title="触发规则"><p>{detail.alert.rule_name}</p><p className="muted">{detail.alert.rule_detail}</p></Section>
            <Section title="风险等级"><RiskTag value={detail.alert.risk_level} /></Section>
            <Section title="风险原因"><p>{detail.alert.cause || detail.alert.description}</p></Section>
            <Section title="影响评估"><p>{typeof detail.alert.impact === "string" ? detail.alert.impact || "—" : String((detail.alert.impact as { text?: string } | null)?.text || "—")}</p></Section>
            <Section title="处置建议"><ol>{(detail.alert.suggestions || []).map((item) => <li key={item}>{item}</li>)}</ol></Section>
            <Section title="关联采购订单">{detail.purchase_order ? <p>{detail.purchase_order.code} · {detail.purchase_order.status} · {detail.purchase_order.plan_arrival} → {detail.purchase_order.eta_arrival}</p> : <p className="muted">无关联采购订单</p>}</Section>
            <Section title="关联供应商">{detail.supplier ? <p>{detail.supplier.code} {detail.supplier.name} · 评分 {detail.supplier.risk_score} · 准时率 {detail.supplier.on_time_rate}%</p> : <p className="muted">无关联供应商</p>}</Section>
            <Section title="关联物流">{detail.logistics ? <p>{detail.logistics.code} · {detail.logistics.current_node} · 未更新 {detail.logistics.stale_hours} 小时</p> : <p className="muted">无关联物流</p>}</Section>
            <Section title="处置工单">{detail.work_orders.length === 0 ? <p className="muted">尚未创建工单</p> : detail.work_orders.map((item) => <p key={item.id}>{item.code} · {item.status} · {item.owner} · 进度 {item.progress}%</p>)}</Section>
            <Section title="操作日志">{detail.operation_logs.length === 0 ? <p className="muted">暂无操作日志</p> : detail.operation_logs.map((item) => <p key={item.id}>{item.created_at} · {item.username} · {item.action} · {item.result}</p>)}</Section>
            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              <Button type="primary" loading={busy === "ai"} onClick={() => void runAnalysis()}>AI分析</Button>
              <Button loading={busy === "wo"} onClick={() => void createOrder()}>创建处置工单</Button>
            </div>
            {shown ? <Section title="AI分析"><AIAnalysisCard analysis={shown} /></Section> : <p className="muted">尚未生成 AI 分析。分析结果不会直接修改业务单据。</p>}
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
