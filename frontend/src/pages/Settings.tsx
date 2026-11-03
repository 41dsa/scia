import { App, Button, Input, InputNumber, Switch, Tabs } from "antd";
import { useEffect, useState } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { RiskRuleItem } from "../api/types";
import { DataTable } from "../components/DataTable";
import { PageState } from "../components/PageState";
import { useRefresh } from "../context/RefreshContext";
import { useQuery } from "../hooks/useQuery";

interface SystemView {
  company: string;
  user_name: string;
  user_title: string;
  data_date: string;
  last_updated: string;
  monitor_status: string;
  mock_rpa: boolean;
  mock_rpa_source: string;
  ai_provider: string;
  dify_configured: boolean;
  dify_base_url: string;
  runtime_dir: string;
  directories: Record<string, string>;
}

interface LogRow {
  id: number;
  username: string;
  action: string;
  object_code: string;
  result: string;
  detail: string;
  created_at: string;
}

const GROUP_NAME: Record<string, string> = {
  inventory: "库存规则",
  logistics: "物流规则",
  price: "价格规则",
  purchase: "采购规则",
  supplier: "供应商评分",
};

export function Settings() {
  const { message } = App.useApp();
  const { refresh } = useRefresh();
  const [company, setCompany] = useState("");
  const [rules, setRules] = useState<Record<string, number>>({});
  const [keyword, setKeyword] = useState("");
  const [logQuery, setLogQuery] = useState({ keyword: "", page: 1, pageSize: 20 });
  const [busy, setBusy] = useState("");
  const systemQuery = useQuery(() => api.system() as Promise<SystemView>, []);
  const ruleQuery = useQuery(() => api.rules(), []);
  const logList = useQuery(() => api.logs({ keyword: logQuery.keyword, page: logQuery.page, page_size: logQuery.pageSize }) as Promise<{ items: LogRow[]; total: number }>, [logQuery]);
  const system = systemQuery.data;

  useEffect(() => {
    if (system) setCompany(system.company);
  }, [system]);

  useEffect(() => {
    if (ruleQuery.data) {
      const next: Record<string, number> = {};
      ruleQuery.data.rules.forEach((rule) => { next[rule.key] = rule.value; });
      setRules(next);
    }
  }, [ruleQuery.data]);

  async function saveCompany() {
    setBusy("company");
    try {
      await api.saveSystem({ company });
      message.success("基础设置已保存");
      await refresh();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function saveRules() {
    setBusy("rules");
    try {
      const result = await api.saveRules(rules) as { updated_alerts: number };
      message.success(`规则已生效，更新未关闭异常 ${result.updated_alerts} 条`);
      ruleQuery.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function toggleRpa(checked: boolean) {
    setBusy("rpa");
    try {
      await api.saveSystem({ mock_rpa: checked });
      message.success(checked ? "已开启模拟执行" : "已关闭模拟执行，任务只写入触发目录");
      systemQuery.reload();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  async function reseed() {
    setBusy("seed");
    try {
      await api.reseed();
      message.success("演示数据已重新生成");
      await refresh();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setBusy("");
    }
  }

  const grouped = (ruleQuery.data?.rules ?? []).reduce<Record<string, RiskRuleItem[]>>((acc, rule) => {
    const key = rule.group || "other";
    acc[key] = acc[key] ? [...acc[key], rule] : [rule];
    return acc;
  }, {});

  return (
    <PageState loading={(systemQuery.loading && !system) || (ruleQuery.loading && !ruleQuery.data)} error={system ? "" : systemQuery.error || ruleQuery.error} onRetry={() => { systemQuery.reload(); ruleQuery.reload(); }}>
      <div className="page-head"><div><h2>系统设置</h2><p>风险阈值保存在数据库里，规则引擎按最新配置计算。</p></div></div>
      <Tabs
        items={[
          {
            key: "base",
            label: "基础设置",
            children: system ? (
              <section className="panel">
                <div className="filters">
                  <label>企业名称<Input value={company} onChange={(event) => setCompany(event.target.value)} /></label>
                  <Button type="primary" loading={busy === "company"} onClick={() => void saveCompany()}>保存</Button>
                </div>
                <p>使用人：{system.user_title}</p>
                <p>数据日期：{system.data_date}</p>
                <p>监控状态：{system.monitor_status}</p>
                <Button danger loading={busy === "seed"} onClick={() => void reseed()}>重新生成演示数据</Button>
              </section>
            ) : null,
          },
          {
            key: "rules",
            label: "风险规则",
            children: (
              <section className="panel">
                {Object.entries(grouped).map(([group, items]) => (
                  <div key={group} style={{ marginBottom: 16 }}>
                    <h3>{GROUP_NAME[group] ?? group}</h3>
                    <div className="score-grid">
                      {items.map((rule) => (
                        <label key={rule.key} className="score-item">
                          <span>{rule.name}（{rule.unit}）</span>
                          <InputNumber style={{ width: "100%", marginTop: 8 }} value={rules[rule.key]} onChange={(value) => setRules({ ...rules, [rule.key]: Number(value ?? 0) })} />
                          <small className="muted">{rule.description}</small>
                        </label>
                      ))}
                    </div>
                  </div>
                ))}
                <Button type="primary" loading={busy === "rules"} onClick={() => void saveRules()}>保存并重算</Button>
              </section>
            ),
          },
          {
            key: "rpa",
            label: "RPA设置",
            children: system ? (
              <section className="panel">
                <p>模拟执行 <Switch checked={system.mock_rpa} loading={busy === "rpa"} onChange={(checked) => void toggleRpa(checked)} /></p>
                <p className="muted">当前来源：{system.mock_rpa_source === "database" ? "系统设置" : "环境变量 MOCK_RPA"}。关闭后，新任务仍会生成 trigger JSON，由影刀监听目录回写 result。</p>
              </section>
            ) : null,
          },
          {
            key: "ai",
            label: "AI设置",
            children: system ? (
              <section className="panel">
                <p>当前提供方：{system.ai_provider}</p>
                <p>Dify：{system.dify_configured ? `已配置 ${system.dify_base_url}` : "未配置"}</p>
                <p className="muted">密钥只放在后端环境变量 DIFY_BASE_URL、DIFY_API_KEY。把 AI_PROVIDER 改为 dify 后才会真正调用，页面不保存密钥。</p>
              </section>
            ) : null,
          },
          {
            key: "dirs",
            label: "数据目录",
            children: system ? (
              <section className="panel">
                <p>运行目录：{system.runtime_dir}</p>
                {Object.entries(system.directories).map(([name, path]) => <p key={name}>{name}：{path}</p>)}
              </section>
            ) : null,
          },
          {
            key: "logs",
            label: "系统日志",
            children: (
              <section className="panel">
                <div className="filters">
                  <label>关键词<Input value={keyword} onChange={(event) => setKeyword(event.target.value)} onPressEnter={() => setLogQuery({ ...logQuery, keyword, page: 1 })} /></label>
                  <Button type="primary" onClick={() => setLogQuery({ ...logQuery, keyword, page: 1 })}>查询</Button>
                </div>
                <DataTable<LogRow>
                  columns={[
                    { title: "用户", dataIndex: "username" },
                    { title: "操作", dataIndex: "action" },
                    { title: "对象", dataIndex: "object_code" },
                    { title: "时间", dataIndex: "created_at" },
                    { title: "结果", dataIndex: "result" },
                    { title: "说明", dataIndex: "detail", ellipsis: true },
                  ]}
                  data={logList.data?.items ?? []}
                  loading={logList.loading}
                  total={logList.data?.total ?? 0}
                  page={logQuery.page}
                  pageSize={logQuery.pageSize}
                  onChange={({ page, pageSize }) => setLogQuery({ ...logQuery, page, pageSize })}
                />
              </section>
            ),
          },
        ]}
      />
    </PageState>
  );
}
