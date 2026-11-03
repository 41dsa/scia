import axios from "axios";

export const http = axios.create({ baseURL: "/api", timeout: 60000 });

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string" && detail) return detail;
    if (Array.isArray(detail)) {
      return detail.map((item) => (typeof item?.msg === "string" ? item.msg : "请求参数不正确")).join("；");
    }
    if (error.code === "ECONNABORTED") return "请求超时，请稍后重试";
    if (!error.response) return "无法连接后端服务，请确认 API 已启动";
    return "服务暂时不可用，请稍后重试";
  }
  return "系统出现异常，请稍后重试";
}

export function cleanParams(params: Record<string, string | number | boolean | undefined | null>) {
  const result: Record<string, string | number | boolean> = {};
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === "" || value === false) return;
    result[key] = value;
  });
  return result;
}
