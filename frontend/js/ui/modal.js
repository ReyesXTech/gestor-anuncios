// Accessible modal: focus trap, Esc to close, scroll lock.

let activeModal = null;

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function openModal({
  title,
  body,
  footer,
  className = "",
  onClose,
  onMount,
} = {}) {
  closeModal();

  const root = document.getElementById("modal-root") || document.body;

  const wrapper = document.createElement("div");
  wrapper.className = `modal ${className}`.trim();
  wrapper.setAttribute("role", "dialog");
  wrapper.setAttribute("aria-modal", "true");
  if (title) wrapper.setAttribute("aria-label", title);

  wrapper.innerHTML = `
    <div class="modal__backdrop" data-close></div>
    <div class="modal__panel">
      <div class="modal__header">
        <h2 class="modal__title"></h2>
        <button type="button" class="modal__close" data-close aria-label="Cerrar">✕</button>
      </div>
      <div class="modal__body"></div>
      <div class="modal__footer hidden"></div>
    </div>
  `;

  const titleEl = wrapper.querySelector(".modal__title");
  titleEl.textContent = title || "";
  if (!title) titleEl.style.display = "none";

  const bodyEl = wrapper.querySelector(".modal__body");
  if (typeof body === "string") bodyEl.innerHTML = body;
  else if (body instanceof Node) bodyEl.appendChild(body);

  const footerEl = wrapper.querySelector(".modal__footer");
  if (footer) {
    footerEl.classList.remove("hidden");
    if (typeof footer === "string") footerEl.innerHTML = footer;
    else if (footer instanceof Node) footerEl.appendChild(footer);
  }

  wrapper.addEventListener("click", (e) => {
    if (e.target.closest("[data-close]")) closeModal();
  });

  root.appendChild(wrapper);

  const prevOverflow = document.body.style.overflow;
  document.body.style.overflow = "hidden";

  const firstFocusable = wrapper.querySelector(FOCUSABLE);
  if (firstFocusable) {
    setTimeout(() => firstFocusable.focus(), 20);
  }

  const onKeydown = (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      closeModal();
      return;
    }
    if (e.key === "Tab") {
      const focusables = wrapper.querySelectorAll(FOCUSABLE);
      if (focusables.length === 0) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  };
  document.addEventListener("keydown", onKeydown);

  activeModal = { wrapper, onClose, onKeydown, prevOverflow };

  if (onMount) onMount(wrapper);

  return wrapper;
}

export function closeModal() {
  if (!activeModal) return;
  const { wrapper, onClose, onKeydown, prevOverflow } = activeModal;
  activeModal = null;
  document.removeEventListener("keydown", onKeydown);
  document.body.style.overflow = prevOverflow || "";
  wrapper.remove();
  if (onClose) onClose();
}

export function confirmModal({
  title = "Confirmar",
  message = "¿Seguro?",
  confirmText = "Confirmar",
  cancelText = "Cancelar",
  danger = false,
  extra = null,
} = {}) {
  return new Promise((resolve) => {
    let resolved = false;
    const done = (v) => {
      if (resolved) return;
      resolved = true;
      resolve(v);
    };

    const body = document.createElement("div");
    body.innerHTML = `
      <p class="confirm-message" style="margin-bottom: 12px;"></p>
      <div class="confirm-extra"></div>
    `;
    body.querySelector(".confirm-message").textContent = message;
    if (extra) {
      const slot = body.querySelector(".confirm-extra");
      if (typeof extra === "string") slot.innerHTML = extra;
      else slot.appendChild(extra);
    }

    const footer = document.createElement("div");
    footer.style.display = "flex";
    footer.style.gap = "12px";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "btn btn--ghost";
    cancelBtn.textContent = cancelText;
    cancelBtn.addEventListener("click", () => {
      done(false);
      closeModal();
    });

    const confirmBtn = document.createElement("button");
    confirmBtn.type = "button";
    confirmBtn.className = danger ? "btn btn--danger" : "btn btn--primary";
    confirmBtn.textContent = confirmText;
    confirmBtn.addEventListener("click", () => {
      done(true);
      closeModal();
    });

    footer.appendChild(cancelBtn);
    footer.appendChild(confirmBtn);

    openModal({
      title,
      body,
      footer,
      className: "modal--narrow",
      onClose: () => done(false),
    });
  });
}
