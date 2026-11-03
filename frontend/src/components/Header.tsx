import { Button, Dropdown } from "antd";
import { useNavigate } from "react-router-dom";
import { useRefresh } from "../context/RefreshContext";

export function Header() {
  const navigate = useNavigate();
  const { meta, refresh, refreshing } = useRefresh();
  return (
    <header className="topbar">
      <h1>供应链智能监控中心</h1>
      <div className="topbar-meta">
        <span>数据日期 {meta?.data_date ?? "—"}</span>
        <span>最后更新 <b>{meta?.last_updated ?? "—"}</b></span>
        <span className="sync"><i className="dot" />{meta?.monitor_status ?? "监控正常"}</span>
      </div>
      <div className="topbar-actions">
        <Button onClick={() => void refresh()} loading={refreshing}>刷新数据</Button>
        <Dropdown
          menu={{
            items: [{ key: "settings", label: "系统设置", onClick: () => navigate("/settings") }],
          }}
        >
          <button className="user-trigger" type="button">
            <span className="avatar">供</span>
            <span className="user-text"><b>{meta?.user_title ?? "供应链负责人"}</b><small>{meta?.company ?? "星澜智造"}</small></span>
          </button>
        </Dropdown>
      </div>
    </header>
  );
}
