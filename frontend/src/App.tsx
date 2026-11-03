import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/Layout";
import { AIAnalysis } from "./pages/AIAnalysis";
import { Alerts } from "./pages/Alerts";
import { Dashboard } from "./pages/Dashboard";
import { DataSources } from "./pages/DataSources";
import { Inventory } from "./pages/Inventory";
import { Logistics } from "./pages/Logistics";
import { PriceMonitor } from "./pages/PriceMonitor";
import { PurchaseOrders } from "./pages/PurchaseOrders";
import { RiskReports } from "./pages/RiskReports";
import { RPATasks } from "./pages/RPATasks";
import { Settings } from "./pages/Settings";
import { Suppliers } from "./pages/Suppliers";
import { WorkOrders } from "./pages/WorkOrders";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/purchase-orders" element={<PurchaseOrders />} />
        <Route path="/inventory" element={<Inventory />} />
        <Route path="/suppliers" element={<Suppliers />} />
        <Route path="/logistics" element={<Logistics />} />
        <Route path="/price-monitor" element={<PriceMonitor />} />
        <Route path="/alerts" element={<Alerts />} />
        <Route path="/work-orders" element={<WorkOrders />} />
        <Route path="/ai-analysis" element={<AIAnalysis />} />
        <Route path="/risk-reports" element={<RiskReports />} />
        <Route path="/rpa" element={<RPATasks />} />
        <Route path="/data-sources" element={<DataSources />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
