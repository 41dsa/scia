import { Button } from "antd";
import type { EChartsOption } from "echarts";
import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/endpoints";
import type { Overview } from "../api/types";
import { Chart } from "../components/Chart";
import { DataTable } from "../components/DataTable";
import { PageState } from "../components/PageState";
import { RiskTag } from "../components/RiskTag";
import { StatCard } from "../components/StatCard";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

export function Dashboard() {
  const navigate = useNavigate();
  const { loading, error, data, reload } = useQuery<Overview>(() => api.overview(), []);
  const trendOption = useMemo<EChartsOption>(() => ({
    tooltip: { trigger: "axis" },
    legend: { data: ["异常数量", "高风险", "中风险", "低风险"] },
    grid: { left: 36, right: 12, top: 36, bottom: 28 },
    xAxis: { type: "category", data: (data?.trend ?? []).map((item) => item.date.slice(5)) },
    yAxis: { type: "value", minInterval: 1 },
    series: [
      { name: "异常数量", type: "line", smooth: true, data: (data?.trend ?? []).map((item) => item.total), color: "#1F5A8A" },
      { name: "高风险", type: "line", smooth: true, data: (data?.trend ?? []).map((item) => item.high), color: "#DC2626" },
      { name: "中风险", type: "line", smooth: true, data: (data?.trend ?? []).map((item) => item.medium), color: "#F59E0B" },
      { name: "低风险", type: "line", smooth: true, data: (data?.trend ?? []).map((item) => item.low), color: "#64748B" },
    ],
  }), [data]);
  const pieOption = useMemo<EChartsOption>(() => ({
    tooltip: { trigger: "item" },
    legend: { bottom: 0 },
    series: [{
      type: "pie",
      radius: ["42%", "68%"],
      data: data?.risk_distribution ?? [],
      color: ["#1F5A8A", "#0F766E", "#D97706", "#DC2626", "#64748B"],
    }],
  }), [data]);
  const barOption = useMemo<EChartsOption>(() => ({
    tooltip: { trigger: "axis" },
    grid: { left: 120, right: 16, top: 16, bottom: 28 },
    xAxis: { type: "value", max: 100 },
    yAxis: { type: "category", data: (data?.supplier_delivery ?? []).map((item) => item.name) },
    series: [{ type: "bar", data: (data?.supplier_delivery ?? []).map((item) => item.on_time_rate), itemStyle: { color: "#1F5A8A" }, barMaxWidth: 18 }],
  }), [data]);

  return (
    <PageState loading={loading && !data} error={data ? "" : error} onRetry={reload}>
      <div className="page-head"><div><h2>供应链总览</h2><p>业务数据经过规则扫描后形成异常，AI 只提供分析建议，处置由人工确认。</p></div></div>
      {data ? (
        <>
          <div className="kpi-grid cols-5">
            <StatCard label="供应商数量" value={data.supplier_count.toLocaleString("zh-CN")} onClick={() => navigate("/suppliers")} />
            <StatCard label="监控物料" value={data.material_count.toLocaleString("zh-CN")} onClick={() => navigate("/inventory")} />
            <StatCard label="采购订单" value={data.purchase_order_count.toLocaleString("zh-CN")} onClick={() => navigate("/purchase-orders")} />
            <StatCard label="库存风险" value={data.inventory_risk_count} onClick={() => navigate("/inventory")} />
            <StatCard label="物流异常" value={data.logistics_exception_count} onClick={() => navigate("/logistics")} />
          </div>
          <div className="kpi-grid cols-4">
            <StatCard label="高风险异常" value={data.high_risk_alerts} onClick={() => navigate("/alerts")} />
            <StatCard label="中风险异常" value={data.medium_risk_alerts} onClick={() => navigate("/alerts")} />
            <StatCard label="待处理工单" value={data.pending_work_orders} onClick={() => navigate("/work-orders")} />
            <StatCard label="今日RPA任务" value={data.today_rpa_tasks} onClick={() => navigate("/rpa")} />
          </div>
          <div className="split">
            <section className="panel"><h3>供应链风险趋势</h3><Chart option={trendOption} /></section>
            <section className="panel"><h3>风险类型分布</h3><Chart option={pieOption} /></section>
          </div>
          <div className="split">
            <section className="panel"><h3>供应商交付表现</h3><Chart option={barOption} height={300} /></section>
            <section className="panel">
              <h3>高风险事件</h3>
              <DataTable
                columns={[
                  { title: "风险等级", dataIndex: "risk_level", render: (value: string) => <RiskTag value={value} /> },
                  { title: "异常类型", dataIndex: "alert_type" },
                  { title: "对象", dataIndex: "object_name", ellipsis: true },
                  { title: "风险描述", dataIndex: "description", ellipsis: true },
                  { title: "发现时间", dataIndex: "discovered_at" },
                  { title: "状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
                  { title: "操作", render: (_value, row) => <Button type="link" onClick={() => navigate(`/alerts?open=${row.code}`)}>查看</Button> },
                ]}
                data={data.high_risk_events}
                loading={false}
                total={data.high_risk_events.length}
                page={1}
                pageSize={8}
                onChange={() => undefined}
              />
            </section>
          </div>
        </>
      ) : null}
    </PageState>
  );
}
