export function qty(value: number | null | undefined) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}

export function money(value: number | null | undefined) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const text = Number(value).toLocaleString("zh-CN", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
  return `¥${text}`;
}

export function signedMoney(value: number) {
  const sign = value > 0 ? "+" : value < 0 ? "-" : "";
  return `${sign}${money(Math.abs(value))}`;
}

export function signedPercent(ratio: number) {
  const value = ratio * 100;
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(1)}%`;
}

export function percentNumber(value: number) {
  return `${Number(value).toFixed(1)}%`;
}

export function days(value: number) {
  const rounded = Math.round(value * 10) / 10;
  return Number.isInteger(rounded) ? `${rounded}天` : `${rounded}天`;
}
