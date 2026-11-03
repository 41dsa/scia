import { App, Button, Input, Progress, Select, Upload } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { Analysis, WorkOrderItem } from "../api/types";
import { AIAnalysisCard } from "../components/AIAnalysisCard";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

interface WorkDetail {
  work_order: WorkOrderItem;
  attachments: { name: string; size: number; uploaded_at: string }[];
  alert: { id: number; code: string; risk_level: string; alert_type: string; description: string; ai_status: string; object_name: string } | null;
  logs: { id: number; action: string; operator: string; content: string; created_at: string }[];
}

export function WorkOrders() {
  const { message } = App.useApp();
  const [draft, setDraft] = useState({ keyword: "", status: "", risk_level: "" });
  const [query, setQuery] = useState({ ...draft, page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const [opinion, setOpinion] = useState("");
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState("");
  const list = useQuery(() => api.workOrders({ keyword: query.keyword, status: query.status, risk_level: query.risk_level, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.workOrderDetail(openId) as Promise<WorkDetail> : Promise.resolve(null)), [openId]);
  const detail = detailQuery.data && detailQuery.data.work_order.id === openId ? detailQuery.data : null;
  const summary = list.data?.summary;

  function cardActive(status: string) {
    return query.status === status && !query.keyword && !query.risk_level;
  }

  function showCard(status: string) {
    const empty = { keyword: "", status: "", risk_level: "" };
    const next = cardActive(status) ? empty : { ...empty, status };
    setDraft(next);
    setQuery({ ...query, ...next, page: 1 });
  }

  const activeCard = ["待处理", "处理中", "待确认", "已完成"].find((status) => cardActive(status)) ?? "";

  async function act(action: string) {
    if (!detail) return;
    setBusy(action);
    try {
      await api.workOrderAction(detail.work_order.id, { action, opinion, delay_hours: 24 });
      message.success("工单已更新");
      setOpinion("");
      detailQuery.reload();
      list.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function showAnalysis() {
    if (!detail?.alert) return;
    setBusy("ai");
    try {
      const payload = await api.alertDetail(detail.alert.id) as { analysis: Analysis | null };
      const result = payload.analysis ?? await api.analyzeAlert(detail.alert.id);
      setAnalysis(result);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>异常处置跟踪</h2><p>工单记录人工处置过程。关闭工单不会回写 ERP 或库存。</p></div></div>
      <div className="kpi-grid cols-5">
        <StatCard label="待处理" value={summary?.pending ?? "—"} active={cardActive("待处理")} onClick={() => showCard("待处理")} />
        <StatCard label="处理中" value={summary?.processing ?? "—"} active={cardActive("处理中")} onClick={() => showCard("处理中")} />
        <StatCard label="待确认" value={summary?.confirming ?? "—"} active={cardActive("待确认")} onClick={() => showCard("待确认")} />
        <StatCard label="已完成" value={summary?.done ?? "—"} active={cardActive("已完成")} onClick={() => showCard("已完成")} />
        <StatCard label="平均处理时长" value={summary ? `${summary.avg_hours}小时` : "—"} />
      </div>
      <section className="panel">
        <div className="filters">
          <label>当前状态<Select style={{ width: 140 }} value={draft.status} onChange={(value) => setDraft({ ...draft, status: value })} options={["", "待处理", "处理中", "待确认", "已完成"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "高风险", "中风险", "低风险"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="工单 / 异常 / 负责人" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", status: "", risk_level: "" }; setDraft(empty); setQuery({ ...query, ...empty, page: 1 }); }}>重置</Button>
          {activeCard ? <span className="muted">{activeCard} {list.data?.total ?? 0} 单</span> : null}
        </div>
        <DataTable<WorkOrderItem>
          columns={[
            { title: "工单编号", dataIndex: "code" },
            { title: "关联异常", dataIndex: "alert_code" },
            { title: "风险等级", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
            { title: "异常类型", dataIndex: "alert_type" },
            { title: "处理部门", dataIndex: "department" },
            { title: "负责人", dataIndex: "owner" },
            { title: "创建时间", dataIndex: "created_at", key: "created_at", sorter: true },
            { title: "截止时间", dataIndex: "due_at" },
            { title: "当前状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
            { title: "处理进度", dataIndex: "progress", render: (value: number) => <Progress percent={value} size="small" /> },
            { title: "操作", render: (_v, row) => <Button type="link" onClick={() => { setAnalysis(null); setOpinion(""); setOpenId(row.id); }}>查看</Button> },
          ]}
          data={list.data?.items ?? []}
          loading={list.loading}
          total={list.data?.total ?? 0}
          page={query.page}
          pageSize={query.pageSize}
          onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "desc" })}
        />
      </section>
      <DetailDrawer title={detail ? `${detail.work_order.code} 工单详情` : "工单详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <Section title="工单信息"><KV items={[{ label: "工单编号", value: detail.work_order.code }, { label: "关联异常", value: detail.work_order.alert_code || "—" }, { label: "负责人", value: detail.work_order.owner }, { label: "部门", value: detail.work_order.department }, { label: "截止时间", value: detail.work_order.due_at }, { label: "状态", value: detail.work_order.status }]} /></Section>
            <Section title="查看异常">{detail.alert ? <p>{detail.alert.code} · {detail.alert.object_name} · {detail.alert.description}</p> : <p className="muted">没有关联异常</p>}</Section>
            <Section title="处理意见"><Input.TextArea rows={3} value={opinion} onChange={(event) => setOpinion(event.target.value)} placeholder="填写处理意见" /></Section>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "12px 0" }}>
              <Button loading={busy === "start"} onClick={() => void act("start")}>开始处理</Button>
              <Button loading={busy === "submit"} onClick={() => void act("submit")}>提交处理结果</Button>
              <Button loading={busy === "delay"} onClick={() => void act("delay")}>申请延期</Button>
              <Button danger loading={busy === "close"} onClick={() => void act("close")}>关闭工单</Button>
              <Button loading={busy === "ai"} onClick={() => void showAnalysis()}>查看AI分析</Button>
              <Upload
                showUploadList={false}
                beforeUpload={async (file) => {
                  if (!detail) return false;
                  setBusy("file");
                  try {
                    await api.uploadAttachment(detail.work_order.id, file);
                    message.success("附件已上传");
                    detailQuery.reload();
                  } catch (error) {
                    message.error(errorMessage(error));
                  } finally {
                    setBusy("");
                  }
                  return false;
                }}
              >
                <Button loading={busy === "file"}>上传附件</Button>
              </Upload>
            </div>
            <Section title="附件">{detail.attachments.length === 0 ? <p className="muted">暂无附件</p> : detail.attachments.map((file) => <p key={`${file.name}-${file.uploaded_at}`}>{file.name} · {Math.ceil(file.size / 1024)} KB · {file.uploaded_at}</p>)}</Section>
            <Section title="处理记录">{detail.logs.map((item) => <p key={item.id}>{item.created_at} · {item.operator} · {item.action} · {item.content}</p>)}</Section>
            {analysis ? <Section title="AI分析"><AIAnalysisCard analysis={analysis} /></Section> : null}
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
