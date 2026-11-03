import { App, Button, Select } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { ReportItem } from "../api/types";
import { PageState } from "../components/PageState";
import { useQuery } from "../hooks/useQuery";

const TYPES = [
  { value: "daily", label: "今日风险报告" },
  { value: "weekly", label: "本周风险报告" },
  { value: "supplier", label: "供应商风险报告" },
  { value: "inventory", label: "库存风险报告" },
  { value: "purchase", label: "采购风险报告" },
];

function exportReport(report: ReportItem) {
  const stats = report.content.stats;
  const lines = [
    report.content.title,
    "",
    `监控对象 ${stats.monitored_objects}`,
    `发现异常 ${stats.alerts}`,
    `高风险 ${stats.high}`,
    `中风险 ${stats.medium}`,
    `已处理 ${stats.handled}`,
    "",
    ...report.content.sections.flatMap((section) => [section.heading, ...section.paragraphs, ""]),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${report.title}.txt`;
  link.click();
  URL.revokeObjectURL(url);
}

export function RiskReports() {
  const { message } = App.useApp();
  const [reportType, setReportType] = useState("daily");
  const [busy, setBusy] = useState(false);
  const list = useQuery(() => api.reports(reportType), [reportType]);
  const current = list.data?.items[0];

  async function generate() {
    setBusy(true);
    try {
      await api.generateReport(reportType);
      message.success("报告已生成");
      list.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head">
        <div><h2>供应链风险报告</h2><p>报告由当前监控数据汇总。Mock 模式也可以生成，不会调用外部模型。</p></div>
        <div style={{ display: "flex", gap: 8 }}>
          <Button type="primary" loading={busy} onClick={() => void generate()}>{current ? "重新生成" : "AI生成报告"}</Button>
          <Button disabled={!current} onClick={() => current && exportReport(current)}>导出报告</Button>
        </div>
      </div>
      <section className="panel">
        <Select style={{ width: 220, marginBottom: 16 }} value={reportType} onChange={setReportType} options={TYPES} />
        {current ? (
          <>
            <h3 style={{ marginTop: 0 }}>{current.content.title}</h3>
            <div className="kpi-grid cols-5">
              <div className="kpi"><span className="kpi-label">监控对象</span><strong className="kpi-value">{current.content.stats.monitored_objects.toLocaleString("zh-CN")}</strong></div>
              <div className="kpi"><span className="kpi-label">发现异常</span><strong className="kpi-value">{current.content.stats.alerts}</strong></div>
              <div className="kpi"><span className="kpi-label">高风险</span><strong className="kpi-value">{current.content.stats.high}</strong></div>
              <div className="kpi"><span className="kpi-label">中风险</span><strong className="kpi-value">{current.content.stats.medium}</strong></div>
              <div className="kpi"><span className="kpi-label">已处理</span><strong className="kpi-value">{current.content.stats.handled}</strong></div>
            </div>
            {current.content.sections.map((section) => (
              <div key={section.heading} className="report-section">
                <h3>{section.heading}</h3>
                {section.paragraphs.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
              </div>
            ))}
          </>
        ) : <div className="empty-hero"><strong>还没有这类报告</strong><span>点击 AI生成报告 即可根据当前数据生成。</span></div>}
      </section>
    </PageState>
  );
}
