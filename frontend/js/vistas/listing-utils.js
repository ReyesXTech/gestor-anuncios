// Shared constants and pure helpers for listing-related modules.

export const CURRENCIES = ["CUP", "USD", "MLC", "EUR"];
export const PAYMENT_METHODS = ["transfer", "cup_cash", "usd_cash", "mlc", "eur_cash", "zelle"];
export const PM_LABELS = {
  transfer: "Transferencia",
  cup_cash: "CUP efectivo",
  usd_cash: "USD efectivo",
  mlc: "MLC",
  eur_cash: "EUR efectivo",
  zelle: "Zelle",
};

export function calcNativeProfit(price, type, value) {
  if (!type || value === null || value === undefined) return null;
  const p = Number(price);
  const v = Number(value);
  if (!Number.isFinite(p) || !Number.isFinite(v)) return null;
  let raw;
  if (type === "percentage") raw = (p * v) / 100;
  else raw = v;
  return Math.round(raw * 100) / 100;
}

export function convert(amount, from, to, rates) {
  if (amount === null || amount === undefined) return null;
  if (from === to) return amount;
  const fromRate = rates[from];
  const toRate = rates[to];
  if (fromRate === null || fromRate === undefined) return null;
  if (toRate === null || toRate === undefined || Number(toRate) === 0) return null;
  return (Number(amount) * Number(fromRate)) / Number(toRate);
}
