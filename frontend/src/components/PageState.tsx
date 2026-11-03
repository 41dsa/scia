import { Alert, Button, Spin } from "antd";
import type { ReactNode } from "react";

export function PageState({ loading, error, onRetry, children }: { loading: boolean; error: string; onRetry?: () => void; children: ReactNode }) {
  if (loading && !children) {
    return <div style={{ padding: 48, textAlign: "center" }}><Spin /></div>;
  }
  return (
    <>
      {error ? <Alert type="error" showIcon style={{ marginBottom: 12 }} message="数据加载失败" description={error} action={onRetry ? <Button onClick={onRetry}>重试</Button> : undefined} /> : null}
      {loading ? <Spin spinning>{children}</Spin> : children}
    </>
  );
}
