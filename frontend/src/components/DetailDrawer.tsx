import { Drawer } from "antd";
import { Fragment, type ReactNode } from "react";

export function DetailDrawer({ title, open, onClose, children }: { title: string; open: boolean; onClose: () => void; children: ReactNode }) {
  return (
    <Drawer title={title} open={open} onClose={onClose} width={760} destroyOnClose>
      {children}
    </Drawer>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="detail-section">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

export function KV({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <div className="kv">
      {items.map((item) => (
        <Fragment key={item.label}>
          <span>{item.label}</span>
          <b>{item.value ?? "—"}</b>
        </Fragment>
      ))}
    </div>
  );
}
