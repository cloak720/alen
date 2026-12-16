(function () {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const csrf = () => ($('meta[name="csrf-token"]') || {}).content || "";

  /* ---------- live clock in the header ---------- */
  const clock = $("[data-clock]");
  if (clock) {
    const tick = () => {
      const d = new Date();
      clock.textContent = "LIVE · " + d.toLocaleTimeString("en-GB", { hour12: false });
    };
    tick();
    setInterval(tick, 1000);
  }

  /* ---------- flash messages ---------- */
  $$(".flash").forEach((el, i) => {
    const close = () => {
      el.classList.add("is-leaving");
      setTimeout(() => el.remove(), 250);
    };
    $("button", el)?.addEventListener("click", close);
    setTimeout(close, 5200 + i * 400);
  });

  /* ---------- mobile sidebar ---------- */
  $$("[data-nav-toggle]").forEach((btn) =>
    btn.addEventListener("click", () => document.body.classList.toggle("nav-open"))
  );
  document.addEventListener("click", (e) => {
    if (document.body.classList.contains("nav-open") &&
        !e.target.closest(".sidebar") && !e.target.closest("[data-nav-toggle]")) {
      document.body.classList.remove("nav-open");
    }
  });

  /* ---------- top progress bar + button loading states ---------- */
  const bar = $(".progress");
  const startProgress = () => bar && bar.classList.add("is-active");
  window.addEventListener("pageshow", () => {
    bar && bar.classList.remove("is-active");
    $$(".btn.is-loading").forEach((b) => b.classList.remove("is-loading"));
  });

  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (form.dataset.async !== undefined) return;
    const msg = form.dataset.confirm;
    if (msg && !window.confirm(msg)) {
      e.preventDefault();
      return;
    }
    const btn = e.submitter || $("button[type=submit], .btn[type=submit]", form);
    if (btn) btn.classList.add("is-loading");
    startProgress();
  });

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || a.target === "_blank") return;
    const href = a.getAttribute("href");
    if (!href || href.startsWith("#") || href.startsWith("mailto:")) return;
    if (a.origin === location.origin) startProgress();
  });

  /* ---------- auto-submit filter forms ---------- */
  $$("form[data-autosubmit]").forEach((form) => {
    $$("select", form).forEach((s) => s.addEventListener("change", () => form.requestSubmit()));
  });

  /* ---------- dialogs ---------- */
  $$("[data-open]").forEach((btn) =>
    btn.addEventListener("click", () => {
      const dlg = document.getElementById(btn.dataset.open);
      if (!dlg) return;
      if (btn.dataset.skill) {
        const radio = $(`input[name=skill_id][value="${btn.dataset.skill}"]`, dlg);
        if (radio && !radio.disabled) radio.checked = true;
      }
      dlg.showModal();
    })
  );
  $$("dialog").forEach((dlg) => {
    $$("[data-close]", dlg).forEach((b) => b.addEventListener("click", () => dlg.close()));
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  });
  const autoOpen = $("dialog[data-autoopen]");
  if (autoOpen) autoOpen.showModal();

  /* ---------- character counters ---------- */
  $$("[data-count]").forEach((field) => {
    const out = document.getElementById(field.dataset.count);
    if (!out) return;
    const max = field.getAttribute("maxlength");
    const update = () => (out.textContent = `${field.value.length}/${max}`);
    field.addEventListener("input", update);
    update();
  });

  /* ---------- password strength meter ---------- */
  const pw = $("[data-strength]");
  if (pw) {
    const meter = $(pw.dataset.strength);
    pw.addEventListener("input", () => {
      const v = pw.value;
      let score = 0;
      if (v.length >= 8) score++;
      if (/[A-Za-z]/.test(v) && /\d/.test(v)) score++;
      if (/[^A-Za-z0-9]/.test(v)) score++;
      if (v.length >= 12) score++;
      const colors = ["#B93F2A", "#B93F2A", "#B7791F", "#1F8A70", "#1F8A70"];
      meter.style.width = (v ? Math.max(score, 1) * 25 : 0) + "%";
      meter.style.background = colors[score];
    });
  }

  /* ---------- image preview on profile edit ---------- */
  const fileInput = $("[data-preview]");
  if (fileInput) {
    fileInput.addEventListener("change", () => {
      const file = fileInput.files[0];
      const target = $(fileInput.dataset.preview);
      if (!file || !target) return;
      const hint = $("[data-file-name]");
      if (hint) hint.textContent = file.name + " — save to apply";
      const reader = new FileReader();
      reader.onload = () => (target.innerHTML = `<img src="${reader.result}" alt="">`);
      reader.readAsDataURL(file);
    });
  }

  /* ---------- reveal on scroll (landing) ---------- */
  const reveals = $$(".reveal");
  if (reveals.length && "IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((en) => {
        if (en.isIntersecting) {
          en.target.classList.add("in");
          io.unobserve(en.target);
        }
      });
    }, { threshold: 0.12 });
    reveals.forEach((el) => io.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("in"));
  }

  /* ---------- chat ---------- */
  const thread = $("[data-thread]");
  if (thread) initChat(thread);

  function initChat(root) {
    const box = $(".messages", root);
    const form = $(".composer", root);
    const input = $("textarea", form);
    const sendUrl = root.dataset.send;
    const pollUrl = root.dataset.poll;
    let lastId = Number(root.dataset.last || 0);
    let lastDate = root.dataset.lastDate || "";
    let busy = false;

    const scrollDown = () => (box.scrollTop = box.scrollHeight);
    scrollDown();

    const render = (m) => {
      if (m.id <= lastId) return;
      if (m.date !== lastDate) {
        const sep = document.createElement("div");
        sep.className = "day-sep";
        sep.textContent = m.date;
        box.appendChild(sep);
        lastDate = m.date;
      }
      const el = document.createElement("div");
      el.className = "bubble " + (m.mine ? "me" : "them");
      el.textContent = m.text;
      const t = document.createElement("span");
      t.className = "t";
      t.textContent = m.time;
      el.appendChild(t);
      box.appendChild(el);
      lastId = m.id;
      $(".chat-empty-msg", box)?.remove();
    };

    const autosize = () => {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 140) + "px";
    };
    input.addEventListener("input", autosize);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        form.requestSubmit();
      }
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (!text || busy) return;
      busy = true;
      const btn = $("button", form);
      btn.classList.add("is-loading");

      const ghost = document.createElement("div");
      ghost.className = "bubble me pending";
      ghost.textContent = text;
      box.appendChild(ghost);
      scrollDown();
      input.value = "";
      autosize();

      try {
        const body = new FormData();
        body.append("message", text);
        body.append("after", lastId);
        body.append("_csrf", csrf());
        const res = await fetch(sendUrl, {
          method: "POST",
          body,
          headers: { "X-Requested-With": "fetch", "X-CSRF-Token": csrf() },
        });
        const data = await res.json();
        ghost.remove();
        if (!res.ok || !data.ok) throw new Error(data.error || "Message not sent");
        data.messages.forEach(render);
        scrollDown();
      } catch (err) {
        ghost.classList.remove("pending");
        ghost.style.background = "#B93F2A";
        ghost.title = err.message;
        input.value = text;
      } finally {
        busy = false;
        btn.classList.remove("is-loading");
        input.focus();
      }
    });

    const poll = async () => {
      if (document.hidden || busy) return;
      try {
        const res = await fetch(`${pollUrl}?after=${lastId}`, { headers: { "X-Requested-With": "fetch" } });
        if (!res.ok) return;
        const data = await res.json();
        if (data.messages.length) {
          const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
          data.messages.forEach(render);
          if (nearBottom) scrollDown();
        }
        const badge = $('[data-badge="messages"]');
        if (badge) {
          badge.textContent = data.unread;
          badge.hidden = !data.unread;
        }
      } catch (_) { /* offline: try again next tick */ }
    };
    setInterval(poll, 4000);
  }
})();
