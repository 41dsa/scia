import { App, Button, Input, Select } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { Analysis } from "../api/types";
import { AIAnalysisCard } from "../components/AIAnalysisCard";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

interface AnalysisRow {
  id: number;
  code: string;
  alert_id?: number;
  alert_code?: string;
  analysis_type?: string;
  risk_level: string;
  summary: string;
  confidence: number;
  analyzed_at: string;
  status: string;
}

interface AnalysisDetail extends Analysis {
  alert?: { code: string; object_name: string; description: string; snapshot: Record<string, string | number> } | null;
}

export function AIAnalysis() {
  const { message } = App.useApp();
  const [draft, setDraft] = useState({ keyword: "", risk_level: "" });
  const [query, setQuery] = useState({ ...draft, page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [alertCode, setAlertCode] = useState("ALT-20261102-001");
  const [openId, setOpenId] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const list = useQuery(() => api.analyses({ keyword: query.keyword, risk_level: query.risk_level, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.analysisDetail(openId) as Promise<AnalysisDetail> : Promise.resolve(null)), [openId]);
  const detail = detailQuery.data && detailQuery.data.id === openId ? detailQuery.data : null;

  async function run() {
    const code = alertCode.trim();
    if (!code) return;
    setBusy(true);
    try {
      const result = await api.analyze(code);
      message.success(`已生成 ${result.code}`);
      setOpenId(result.id);
      list.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>AI风险分析</h2><p>AI 只辅助判断风险。默认使用 Mock 分析，配置 Dify 后由后端切换，页面无需改动。</p></div></div>
      <section className="panel">
        <div className="filters">
          <label>关联异常<Input value={alertCode} onChange={(event) => setAlertCode(event.target.value)} placeholder="ALT-20261102-001" /></label>
          <Button type="primary" loading={busy} onClick={() => void run()}>生成分析</Button>
        </div>
      </section>
      <section className="panel">
        <div className="filters">
          <label>风险等级<Select style={{ width: 140 }} value={draft.risk_level} onChange={(value) => setDraft({ ...draft, risk_level: value })} options={["", "HIGH", "MEDIUM", "LOW"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="分析编号 / 异常 / 摘要" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", risk_level: "" }; setDraft(empty); setQuery({ ...query, ...empty, page: 1 }); }}>重置</Button>
        </div>
        <DataTable<AnalysisRow>
          columns={[
            { title: "分析编号", dataIndex: "code" },
            { title: "关联异常", dataIndex: "alert_code" },
            { title: "分析类型", dataIndex: "analysis_type" },
            { title: "风险等级", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
            { title: "AI结论", dataIndex: "summary", ellipsis: true },
            { title: "置信度", dataIndex: "confidence", key: "confidence", sorter: true, render: (value: number) => `${Math.round(value * 100)}%` },
            { title: "分析时间", dataIndex: "analyzed_at", key: "analyzed_at", sorter: true },
            { title: "状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
            { title: "操作", render: (_v, row) => <Button type="link" onClick={() => setOpenId(row.id)}>查看</Button> },
          ]}
          data={(list.data?.items ?? []) as AnalysisRow[]}
          loading={list.loading}
          total={list.data?.total ?? 0}
          page={query.page}
          pageSize={query.pageSize}
          onChange={({ page, pageSize, sortBy, sortOrder }) => setQuery({ ...query, page, pageSize, sort_by: sortBy, sort_order: sortOrder || "desc" })}
        />
      </section>
      <DetailDrawer title={detail ? `${detail.code} 分析详情` : "分析详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <AIAnalysisCard analysis={detail} />
            <Section title="关联业务数据">
              {detail.alert ? (
                <>
                  <p>{detail.alert.code} · {detail.alert.object_name}</p>
                  <p>{detail.alert.description}</p>
                  {Object.entries(detail.alert.snapshot || {}).map(([key, value]) => <p key={key} className="muted">{key}：{String(value)}</p>)}
                </>
              ) : <p className="muted">没有关联业务快照</p>}
            </Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
