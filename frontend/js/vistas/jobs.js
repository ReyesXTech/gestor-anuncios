// Publish jobs: queue, dry-run and status.

import { api } from "../api.js";
import { escapeHtml, formatDate } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { confirmModal } from "../ui/modal.js";


export async function mount(root) {
  const reload = async () => {
    const [jobs, schedules] = await Promise.all([
      api.listJobs({ limit: 50 }),
      api.listSchedules(),
    ]);
    render(root, jobs, schedules, reload);
  };
  try {
    await reload();
  } catch (err) {
    root.innerHTML = `<div class="empty"><div class="empty__title">No se pudieron cargar las publicaciones</div>
      <div class="empty__hint">${escapeHtml(err.message)}</div></div>`;
  }
}

function render(root, jobs, schedules, reload) {
  root.innerHTML = `
    <div class="onboarding-view">
      <div class="onboarding-head">
        <div>
          <div class="onboarding-kicker">Worker</div>
          <h2 class="onboarding-title">Publicaciones</h2>
          <p class="onboarding-subtitle">
            Un solo Chrome en el servidor. Los jobs se ejecutan en serie por tenant.
          </p>
        </div>
        <button type="button" class="btn" id="jobs-refresh">Actualizar</button>
      </div>

      <section class="onboarding-card">
        <div class="onboarding-card__head"><h3>Encolar publicación</h3></div>
        <div class="onboarding-inline" style="margin-bottom:var(--space-2);">
          <label class="field__label" style="display:flex;gap:8px;align-items:center;">
            <input type="checkbox" id="jobs-dry-run" checked />
            Dry-run (no publica)
          </label>
        </div>
        <div class="onboarding-inline">
          <button type="button" class="btn btn--primary" id="jobs-all">Publicar todos los publicables</button>
          <span class="field__hint">Máximo 50 por job, sin selección manual.</span>
        </div>
        <div class="onboarding-inline" style="margin-top:var(--space-3);">
          <input class="input" id="jobs-ids" placeholder="IDs de anuncios: 1,2,3" />
          <button type="button" class="btn" id="jobs-ids-btn">Encolar IDs</button>
        </div>
      </section>

      <section class="onboarding-card">
        <div class="onboarding-card__head">
          <h3>Programaciones</h3>
          <span class="badge">${schedules.length}</span>
        </div>
        <div class="onboarding-inline" style="margin-bottom:var(--space-3);">
          <input class="input" id="sched-name" placeholder="Nombre (ej: cada mañana)" style="max-width:220px;" />
          <input class="input" id="sched-interval" type="number" min="5" value="60" style="max-width:120px;" title="Minutos" />
          <input class="input" id="sched-max" type="number" min="1" max="200" value="50" style="max-width:100px;" title="Máx. ítems" />
          <label class="field__label" style="display:flex;gap:6px;align-items:center;">
            <input type="checkbox" id="sched-dry" checked /> Dry-run
          </label>
          <button type="button" class="btn btn--primary" id="sched-add">Programar</button>
        </div>
        <div class="onboarding-list">
          ${schedules.length ? schedules.map(scheduleRowHtml).join("") : `<div class="empty__hint">Sin programaciones.</div>`}
        </div>
      </section>

      <section class="onboarding-card">
        <div class="onboarding-card__head">
          <h3>Historial</h3>
          <span class="badge">${jobs.length}</span>
        </div>
        <div class="onboarding-list">
          ${jobs.length ? jobs.map(jobRowHtml).join("") : `<div class="empty__hint">Sin publicaciones todavía.</div>`}
        </div>
      </section>
    </div>
  `;

  root.querySelector("#jobs-refresh")?.addEventListener("click", () => reload());

  const create = async (body) => {
    const dry = root.querySelector("#jobs-dry-run").checked;
    const payload = { ...body, dry_run: dry };
    if (!dry) {
      const ok = await confirmModal({
        title: "Publicar en Facebook",
        message: "Esto encolará una publicación real. ¿Continuar?",
        confirmText: "Publicar",
        danger: false,
      });
      if (!ok) return;
    }
    try {
      const job = await api.createJob(payload);
      toastSuccess(`Job #${job.id} encolado (${job.total} ítems)`);
      await reload();
    } catch (err) {
      toastError("No se pudo encolar: " + err.message);
    }
  };

  root.querySelector("#jobs-all")?.addEventListener("click", () => {
    create({ all_publishable: true, limit: 50 });
  });

  root.querySelector("#jobs-ids-btn")?.addEventListener("click", () => {
    const raw = root.querySelector("#jobs-ids").value;
    const ids = raw.split(",").map((x) => Number(x.trim())).filter((x) => x > 0);
    if (!ids.length) return toastError("Escribe al menos un ID");
    create({ listing_ids: ids });
  });

  root.querySelector("#sched-add")?.addEventListener("click", async () => {
    const name = root.querySelector("#sched-name").value.trim();
    if (!name) return toastError("Escribe un nombre para la programación");
    try {
      await api.createSchedule({
        name,
        interval_minutes: Number(root.querySelector("#sched-interval").value) || 60,
        max_items: Number(root.querySelector("#sched-max").value) || 50,
        dry_run: root.querySelector("#sched-dry").checked,
        is_active: true,
      });
      toastSuccess("Programación creada");
      await reload();
    } catch (err) {
      toastError("No se pudo programar: " + err.message);
    }
  });

  root.querySelectorAll("[data-delete-schedule]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.deleteSchedule(btn.dataset.deleteSchedule);
        toastSuccess("Programación eliminada");
        await reload();
      } catch (err) {
        toastError("No se pudo eliminar: " + err.message);
      }
    });
  });

  root.querySelectorAll("[data-cancel-job]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.cancelJob(btn.dataset.cancelJob);
        toastSuccess("Job cancelado");
        await reload();
      } catch (err) {
        toastError("No se pudo cancelar: " + err.message);
      }
    });
  });
}

function jobRowHtml(job) {
  const badge = {
    queued: "badge",
    running: "badge badge--accent",
    succeeded: "badge badge--accent",
    partial: "badge badge--warning",
    failed: "badge badge--danger",
    cancelled: "badge",
  }[job.status] || "badge";

  return `
    <div class="onboarding-row">
      <div>
        <div class="onboarding-row__name">
          Job #${job.id} ${job.dry_run ? "· dry-run" : ""}
          <span class="${badge}" style="margin-left:6px;">${escapeHtml(job.status)}</span>
        </div>
        <div class="onboarding-row__meta">
          ${escapeHtml(formatDate(job.created_at))} ·
          ${job.succeeded}/${job.total} OK · ${job.failed} fallidos
          ${job.error ? " · " + escapeHtml(job.error) : ""}
        </div>
      </div>
      ${job.status === "queued" ? `
        <button type="button" class="btn btn--sm btn--danger"
                data-cancel-job="${job.id}">Cancelar</button>` : ""}
    </div>
  `;
}


function scheduleRowHtml(s) {
  return `
    <div class="onboarding-row">
      <div>
        <div class="onboarding-row__name">
          ${escapeHtml(s.name)}
          ${s.dry_run ? '<span class="badge" style="margin-left:6px;">dry-run</span>' : ""}
          ${s.is_active ? "" : '<span class="badge" style="margin-left:6px;">inactiva</span>'}
        </div>
        <div class="onboarding-row__meta">
          cada ${s.interval_minutes} min · máx ${s.max_items} · próxima ${escapeHtml(formatDate(s.next_run_at))}
        </div>
      </div>
      <button type="button" class="btn btn--sm btn--danger"
              data-delete-schedule="${s.id}">Eliminar</button>
    </div>
  `;
}
