import { App } from "antd";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../api/endpoints";
import { errorMessage } from "../api/client";
import type { Meta } from "../api/types";

interface RefreshValue {
  tick: number;
  meta: Meta | null;
  refreshing: boolean;
  refresh: () => Promise<void>;
  markUpdated: () => void;
}

const RefreshContext = createContext<RefreshValue>({ tick: 0, meta: null, refreshing: false, refresh: async () => undefined, markUpdated: () => undefined });

export function RefreshProvider({ children }: { children: ReactNode }) {
  const { message } = App.useApp();
  const [tick, setTick] = useState(0);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const loadMeta = useCallback(async () => {
    const data = await api.meta();
    setMeta(data);
  }, []);

  useEffect(() => {
    loadMeta().catch((error) => message.error(errorMessage(error)));
  }, [loadMeta, message, tick]);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const data = await api.refresh();
      setMeta(data);
      setTick((value) => value + 1);
      message.success("数据已刷新");
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setRefreshing(false);
    }
  }, [message]);

  const markUpdated = useCallback(() => setTick((value) => value + 1), []);

  const value = useMemo(() => ({ tick, meta, refreshing, refresh, markUpdated }), [tick, meta, refreshing, refresh, markUpdated]);
  return <RefreshContext.Provider value={value}>{children}</RefreshContext.Provider>;
}

export function useRefresh() {
  return useContext(RefreshContext);
}
