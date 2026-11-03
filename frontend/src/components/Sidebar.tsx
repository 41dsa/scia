import {
  AlertOutlined,
  CarOutlined,
  DashboardOutlined,
  DatabaseOutlined,
  FileTextOutlined,
  InboxOutlined,
  LineChartOutlined,
  ProfileOutlined,
  RobotOutlined,
  SettingOutlined,
  ShoppingOutlined,
  BulbOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";

const GROUPS: { title: string; items: { to: string; label: string; icon: ReactNode; end?: boolean }[] }[] = [
  { title: "供应链总览", items: [{ to: "/", label: "供应链总览", icon: <DashboardOutlined />, end: true }] },
  {
    title: "供应链监控",
    items: [
      { to: "/purchase-orders", label: "采购订单监控", icon: <ShoppingOutlined /> },
      { to: "/inventory", label: "库存风险监控", icon: <InboxOutlined /> },
      { to: "/suppliers", label: "供应商监控", icon: <TeamOutlined /> },
      { to: "/logistics", label: "物流运输监控", icon: <CarOutlined /> },
      { to: "/price-monitor", label: "价格波动监控", icon: <LineChartOutlined /> },
    ],
  },
  {
    title: "异常管理",
    items: [
      { to: "/alerts", label: "异常预警中心", icon: <AlertOutlined /> },
      { to: "/work-orders", label: "异常处置跟踪", icon: <ProfileOutlined /> },
    ],
  },
  {
    title: "AI智能分析",
    items: [
      { to: "/ai-analysis", label: "AI风险分析", icon: <BulbOutlined /> },
      { to: "/risk-reports", label: "供应链风险报告", icon: <FileTextOutlined /> },
    ],
  },
  {
    title: "自动化中心",
    items: [
      { to: "/rpa", label: "RPA任务中心", icon: <RobotOutlined /> },
      { to: "/data-sources", label: "数据源管理", icon: <DatabaseOutlined /> },
    ],
  },
  { title: "系统管理", items: [{ to: "/settings", label: "系统设置", icon: <SettingOutlined /> }] },
];

export function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark">SCI</span>
        <div>
          <strong>供应链智能监控</strong>
          <small>Supply Chain</small>
        </div>
      </div>
      <nav className="side-nav">
        {GROUPS.map((group) => (
          <div key={group.title}>
            <div className="nav-group">{group.title}</div>
            {group.items.map((item) => (
              <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}>
                {item.icon}
                <span>{item.label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="side-foot">影刀 RPA 负责数据采集<br />Dify 辅助风险分析<br />人工负责最终决策</div>
    </aside>
  );
}
