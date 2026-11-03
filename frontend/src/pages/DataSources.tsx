import { App, Button, Input, Select, Upload } from "antd";
import { useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { DataSourceItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { DetailDrawer, KV, Section } from "../components/DetailDrawer";
import { PageState } from "../components/PageState";
import { StatusTag } from "../components/StatusTag";
import { useRefresh } from "../context/RefreshContext";
import { useQuery } from "../hooks/useQuery";

interface SourceDetail {
  source: DataSourceItem & { description: string; sync_mode: string; error_log: string };
  sync_logs: { time: string; result: string; message: string }[];
}

const TYPES = ["", "ERP", "WMS", "采购系统", "供应商系统", "物流系统", "Excel", "CSV", "RPA", "API"];
const IMPORT_TYPES = [
  { value: "inventory", label: "库存" },
  { value: "purchase_orders", label: "采购订单" },
  { value: "suppliers", label: "供应商" },
  { value: "logistics", label: "物流" },
  { value: "prices", label: "价格" },
];

export function DataSources() {
  const { message } = App.useApp();
  const { markUpdated } = useRefresh();
  const [draft, setDraft] = useState({ keyword: "", source_type: "" });
  const [query, setQuery] = useState({ ...draft, page: 1, pageSize: 20, sort_by: "", sort_order: "desc" });
  const [openId, setOpenId] = useState<number | null>(null);
  const [busy, setBusy] = useState("");
  const [importType, setImportType] = useState("inventory");
  const [importFile, setImportFile] = useState<File | null>(null);
  const list = useQuery(() => api.dataSources({ keyword: query.keyword, source_type: query.source_type, page: query.page, page_size: query.pageSize, sort_by: query.sort_by || undefined, sort_order: query.sort_order }), [query]);
  const detailQuery = useQuery(() => (openId ? api.dataSourceDetail(openId) as Promise<SourceDetail> : Promise.resolve(null)), [openId]);
  const detail = detailQuery.data && detailQuery.data.source.id === openId ? detailQuery.data : null;

  async function run(action: "sync" | "test") {
    if (!detail) return;
    setBusy(action);
    try {
      const result = action === "sync" ? await api.syncSource(detail.source.id) : await api.testSource(detail.source.id);
      message.success(String((result as { message?: string }).message ?? "操作成功"));
      detailQuery.reload();
      list.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function upload() {
    if (!importFile) {
      message.warning("请先选择 CSV 或 Excel 文件");
      return;
    }
    setBusy("upload");
    try {
      const result = await api.uploadImport(importType, importFile);
      message.success(result.message);
      setImportFile(null);
      markUpdated();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  return (
    <PageState loading={list.loading && !list.data} error={list.data ? "" : list.error} onRetry={list.reload}>
      <div className="page-head"><div><h2>数据源管理</h2><p>影刀抓取后可直接上传 CSV 或 Excel，或向 /api/imports 提交 JSON。已有编号会更新，没有的编号会写入，并重新做异常检测。</p></div></div>
      <section className="panel">
        <h3>上传抓取数据</h3>
        <div className="filters">
          <label>数据类型<Select style={{ width: 160 }} value={importType} onChange={setImportType} options={IMPORT_TYPES} /></label>
          <Upload accept=".csv,.xlsx,.xls" maxCount={1} beforeUpload={(file) => { setImportFile(file); return false; }} onRemove={() => setImportFile(null)} fileList={importFile ? [{ uid: importFile.name, name: importFile.name }] : []}>
            <Button>选择文件</Button>
          </Upload>
          <Button type="primary" loading={busy === "upload"} onClick={() => void upload()}>上传并导入</Button>
        </div>
        <p className="muted">表头可以不在第一行。库存认物料编号或物料号，采购订单、物流认单号，供应商认供应商编号。对得上的记录会更新，对不上的会新增。</p>
      </section>
      <section className="panel">
        <div className="filters">
          <label>数据源类型<Select style={{ width: 160 }} value={draft.source_type} onChange={(value) => setDraft({ ...draft, source_type: value })} options={TYPES.map((item) => ({ value: item, label: item || "全部" }))} /></label>
          <label>关键词<Input placeholder="名称 / 负责人" value={draft.keyword} onChange={(event) => setDraft({ ...draft, keyword: event.target.value })} onPressEnter={() => setQuery({ ...query, ...draft, page: 1 })} /></label>
          <Button type="primary" onClick={() => setQuery({ ...query, ...draft, page: 1 })}>查询</Button>
          <Button onClick={() => { const empty = { keyword: "", source_type: "" }; setDraft(empty); setQuery({ ...query, ...empty, page: 1 }); }}>重置</Button>
        </div>
        <DataTable<DataSourceItem>
          columns={[
            { title: "数据源名称", dataIndex: "name", key: "name", sorter: true },
            { title: "数据源类型", dataIndex: "source_type" },
            { title: "连接状态", dataIndex: "status", render: (value: string) => <StatusTag value={value} /> },
            { title: "最近同步", dataIndex: "last_sync_at", key: "last_sync_at", sorter: true, render: (value: string | null) => value ?? "—" },
            { title: "同步频率", dataIndex: "frequency" },
            { title: "数据量", dataIndex: "record_count", key: "record_count", sorter: true, render: (value: number) => `${value}条` },
            { title: "负责人", dataIndex: "owner" },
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
      <DetailDrawer title={detail ? detail.source.name : "数据源详情"} open={openId != null} onClose={() => setOpenId(null)}>
        {detail ? (
          <>
            <Section title="基本信息"><KV items={[{ label: "名称", value: detail.source.name }, { label: "类型", value: detail.source.source_type }, { label: "状态", value: detail.source.status }, { label: "负责人", value: detail.source.owner }, { label: "数据量", value: `${detail.source.record_count}条` }]} /></Section>
            <Section title="数据来源"><p>{detail.source.description}</p></Section>
            <Section title="同步方式"><p>{detail.source.sync_mode}</p></Section>
            <Section title="同步频率"><p>{detail.source.frequency}</p></Section>
            <Section title="最近同步"><p>{detail.source.last_sync_at ?? "—"}</p></Section>
            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              <Button type="primary" loading={busy === "sync"} onClick={() => void run("sync")}>立即同步</Button>
              <Button loading={busy === "test"} onClick={() => void run("test")}>测试连接</Button>
            </div>
            <Section title="同步记录">{detail.sync_logs.length === 0 ? <p className="muted">暂无同步记录</p> : detail.sync_logs.map((item) => <p key={`${item.time}-${item.message}`}>{item.time} · {item.result} · {item.message}</p>)}</Section>
            <Section title="错误日志"><p>{detail.source.error_log}</p></Section>
          </>
        ) : null}
      </DetailDrawer>
    </PageState>
  );
}
