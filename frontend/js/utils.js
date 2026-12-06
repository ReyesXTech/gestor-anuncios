// Formatting, DOM and text helpers.

const CURRENCY_LABELS = {
  CUP: "CUP",
  USD: "USD",
  MLC: "MLC",
  EUR: "EUR",
};

export function currencyLabel(c) {
  return CURRENCY_LABELS[c] || c || "";
}

export function formatMoney(amount, currency) {
  if (amount === null || amount === undefined) return "—";
  const n = typeof amount === "string" ? Number(amount) : amount;
  if (Number.isNaN(n)) return "—";
  const hasDecimals = n % 1 !== 0;
  const formatted = n.toLocaleString("es-CU", {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: 2,
  });
  return currency ? `${formatted} ${currencyLabel(currency)}` : formatted;
}

export function formatMoneyShort(amount) {
  if (amount === null || amount === undefined) return "—";
  const n = typeof amount === "string" ? Number(amount) : amount;
  if (Number.isNaN(n)) return "—";
  return n.toLocaleString("es-CU", { maximumFractionDigits: 2 });
}

export function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("es-CU", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDateShort(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("es-CU", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

export function debounce(fn, ms = 300) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

export function escapeHtml(s) {
  if (s === null || s === undefined) return "";
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function stripAccents(s) {
  if (s === null || s === undefined) return "";
  return String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

/**
 * Highlight query matches inside `text`. Case- and accent-insensitive.
 * Output is HTML-escaped, matches wrapped in <mark>.
 */
export function highlightMatch(text, query) {
  if (!text) return "";
  if (!query) return escapeHtml(text);

  const textNorm = stripAccents(text.toLowerCase());
  const queryNorm = stripAccents(query.toLowerCase());
  if (!queryNorm) return escapeHtml(text);

  const parts = [];
  let i = 0;
  while (i < text.length) {
    const idx = textNorm.indexOf(queryNorm, i);
    if (idx === -1) {
      parts.push({ text: text.slice(i), match: false });
      break;
    }
    if (idx > i) parts.push({ text: text.slice(i, idx), match: false });
    parts.push({
      text: text.slice(idx, idx + queryNorm.length),
      match: true,
    });
    i = idx + queryNorm.length;
  }
  return parts
    .map((p) =>
      p.match ? `<mark>${escapeHtml(p.text)}</mark>` : escapeHtml(p.text)
    )
    .join("");
}

export async function copyToClipboard(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) {
    // fall through to legacy path
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch (e) {
    return false;
  }
}
