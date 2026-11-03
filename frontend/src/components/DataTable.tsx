import { Empty, Table } from "antd";
import type { ColumnsType, TableProps } from "antd/es/table";

export interface TableQuery {
  page: number;
  pageSize: number;
  sortBy: string;
  sortOrder: "asc" | "desc" | "";
}

interface DataTableProps<T extends { id: number }> {
  columns: ColumnsType<T>;
  data: T[];
  loading: boolean;
  total: number;
  page: number;
  pageSize: number;
  onChange?: (next: TableQuery) => void;
  emptyText?: string;
}

export function DataTable<T extends { id: number }>({ columns, data, loading, total, page, pageSize, onChange, emptyText }: DataTableProps<T>) {
  const handleChange: TableProps<T>["onChange"] = (pagination, _filters, sorter) => {
    const current = Array.isArray(sorter) ? sorter[0] : sorter;
    const field = String(current?.columnKey ?? current?.field ?? "");
    const order = current?.order === "ascend" ? "asc" : current?.order === "descend" ? "desc" : "";
    onChange?.({
      page: pagination.current ?? 1,
      pageSize: pagination.pageSize ?? pageSize,
      sortBy: order ? field : "",
      sortOrder: order,
    });
  };
  return (
    <Table<T>
      rowKey="id"
      size="middle"
      columns={columns}
      dataSource={data}
      loading={loading}
      onChange={handleChange}
      pagination={{
        current: page,
        pageSize,
        total,
        showSizeChanger: true,
        pageSizeOptions: [10, 20, 50, 100],
        showTotal: (count, range) => `${range[0]}-${range[1]} / ${count}`,
      }}
      locale={{ emptyText: <Empty description={emptyText ?? "没有符合条件的数据"} /> }}
      scroll={{ x: "max-content" }}
    />
  );
}
