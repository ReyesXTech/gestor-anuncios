// Toast notifications. Stack is a fixed container at bottom-right.

let stackEl = null;

function ensureStack() {
  if (!stackEl || !document.body.contains(stackEl)) {
    stackEl = document.getElementById("toast-stack");
    if (!stackEl) {
      stackEl = document.createElement("div");
      stackEl.id = "toast-stack";
      stackEl.className = "toast-stack";
      stackEl.setAttribute("aria-live", "polite");
      stackEl.setAttribute("aria-atomic", "true");
      document.body.appendChild(stackEl);
    }
  }
  return stackEl;
}

const ICONS = {
  success: "✓",
  error: "✕",
  warning: "!",
  info: "i",
};

export function toast(message, type = "info", duration = 3500) {
  const stack = ensureStack();
  const el = document.createElement("div");
  el.className = `toast toast--${type}`;
  el.innerHTML = `
    <span class="toast__icon" aria-hidden="true">${ICONS[type] || ICONS.info}</span>
    <span class="toast__body"></span>
  `;
  el.querySelector(".toast__body").textContent = String(message ?? "");
  stack.appendChild(el);

  setTimeout(() => {
    el.style.transition = "opacity 180ms ease, transform 180ms ease";
    el.style.opacity = "0";
    el.style.transform = "translateY(8px)";
    setTimeout(() => el.remove(), 220);
  }, duration);
}

export const toastSuccess = (msg, d = 3000) => toast(msg, "success", d);
export const toastError = (msg, d = 5000) => toast(msg, "error", d);
export const toastWarning = (msg, d = 4500) => toast(msg, "warning", d);
export const toastInfo = (msg, d = 3500) => toast(msg, "info", d);
