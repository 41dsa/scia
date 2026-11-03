import { App, Button, Input, Select, Tag } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { RpaTaskItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { StatusTag } from "../components/StatusTag";
import { useQuery } from "../hooks/useQuery";

interface RpaDetail {
  task: RpaTaskItem;
  steps: { time: string; message: string }[];
  files: { type: string; path: string; records: number }[];
}

const STATUS_COLOR: Record<string, string> = { 在线: "success", 空闲: "default", 执行中: "processing", 异常: "error" };

export function RPATasks() {
  const { message } = App.useApp();
  const [draft, setDraft] = useState({ keyword: "", status: "", task_type: "" });
  const [query, setQuery] = useState({ ...draft, page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const [runningType, setRunningType] = useState("");
  const [runLog, setRunLog] = useState<string[]>([]);
  const list = useQuery(() => api.rpaTasks({ keyword: query.keyword, status: query.status, task_type: query.task_type, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.rpaDetail(openId) as Promise<RpaDetail> : Promise.resolve(null)), [openId]);
  const detail = detailQuery.data && detailQuery.data.task.id === openId ? detailQuery.data : null;

  async function mockRun(taskType: string, duty: string) {
    setRunningType(taskType);
    setRunLog([`创建任务：${duty}`]);
    try {
      const created = await api.createRpaTask(taskType);
      setRunLog((lines) => [...lines, `已创建 ${created.code}，触发文件已写入`, "执行中"]);
      const result = await api.mockRun(created.id) as RpaDetail;
      const lines = (result.steps || []).map((step) => `${step.time} ${step.message}`);
      const files = (result.files || []).map((file) => `${file.type} ${file.records} 条 · ${file.path}`);
      setRunLog(["创建任务", "执行中", "成功", ...lines, ...files, result.task.message || "已导入并完成异常检测"]);
      message.success(`${created.code} 模拟执行成功`);
      setOpenId(created.id);
      list.reload();
    } catch (error) {
      setRunLog((lines) => [...lines, errorMessage(error)]);
      message.error(errorMessage(error));
      list.reload();
    } finally {
      setRunningType("");
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>RPA任务中心</h2><p>创建任务会写入 trigger 目录。模拟执行会生成 CSV 和 result JSON，再由系统导入并检测异常。</p></div></div>
      <div className="robot-grid">
        {(list.data?.robots ?? []).map((robot) => (
          <div key={robot.task_type} className="robot-card">
            <h3>{robot.name}</h3>
            <p className="muted">{robot.duty}</p>
            <p><Tag color={STATUS_COLOR[robot.status] ?? "default"}>{robot.status}</Tag></p>
            <Button type="primary" loading={runningType === robot.task_type} disabled={Boolean(runningType)} onClick={() => void mockRun(robot.task_type, robot.duty)}>模拟执行</Button>
          </div>
        ))}
      </div>
      {runLog.length > 0 ? <pre className="run-log">{runLog.join("\n")}</pre> : null}
      <section className="panel">
        <div className="filters">
          <label>状态<Select style={{ width: 140 }} value={draft.status} onChange={(value) => setDraft({ ...draft, status: value })} options={["", "待执行", "执行中", "成功", "异常"].map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>任务类型<Select style={{ width: 180 }} value={draft.task_type} onChange={(value) => setDraft({ ...draft, task_type: value })} options={[{ value: "", label: "全部" }, { value: "COLLECT_INVENTORY", label: "库存巡检" }, { value: "COLLECT_PURCHASE_ORDERS", label: "采购采集" }, { value: "COLLECT_SUPPLIERS", label: "供应商采集" }, { value: "COLLECT_LOGISTICS", label: "物流采集" }]} /></label>
          <label>关键词<Input placeholder="任务 / 数字员工" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", status: "", task_type: "" }; setDraft(empty); setQuery({ ...query, ...empty, page: 1 }); }}>重置</Button>
        </div>
        <DataTable<RpaTaskItem>
          columns={[
            { title: "任务ID", dataIndex: "code" },
            { title: "任务名称", dataIndex: "name" },
            { title: "数字员工", dataIndex: "robot_name" },
            { title: "任务类型", dataIndex: "task_type" },
            { title: "触发方式", dataIndex: "trigger_mode" },
            { title: "状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
            { title: "开始时间", dataIndex: "started_at", render: (value: string | null) => value ?? "—" },
            { title: "结束时间", dataIndex: "finished_at", render: (value: string | null) => value ?? "—" },
            { title: "执行耗时", dataIndex: "duration_sec", render: (value: number | null) => (value == null ? "—" : `${value}s`) },
            { title: "结果", dataIndex: "result", ellipsis: true, render: (value: string) => value || "—" },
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
      <DetailDrawer title={detail ? `${detail.task.code} 任务详情` : "任务详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <Section title="任务信息"><KV items={[{ label: "任务ID", value: detail.task.code }, { label: "名称", value: detail.task.name }, { label: "数字员工", value: detail.task.robot_name }, { label: "触发方式", value: detail.task.trigger_mode }, { label: "状态", value: detail.task.status }, { label: "结果", value: detail.task.message || detail.task.result || "—" }]} /></Section>
            <Section title="执行过程"><div className="run-log">{detail.steps.map((step) => `${step.time}  ${step.message}`).join("\n") || "暂无步骤"}</div></Section>
            <Section title="结果文件">{detail.files.length === 0 ? <p className="muted">还没有结果文件</p> : detail.files.map((file) => <p key={file.path}>{file.type} · {file.records} 条 · {file.path}</p>)}</Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
