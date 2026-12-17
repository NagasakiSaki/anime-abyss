(() => {
  "use strict";

  const toast = document.getElementById("studio-toast");
  let timeout;
  function notify(message) {
    clearTimeout(timeout);
    toast.textContent = message;
    toast.hidden = false;
    timeout = setTimeout(() => { toast.hidden = true; }, 3000);
  }

  function initComparison() {
    const key = "abyss.compare." + document.body.dataset.viewer;
    const tray = document.getElementById("compare-tray");
    const chips = document.getElementById("compare-items");
    const go = document.getElementById("compare-go");
    const base = go.getAttribute("href");
    const link = document.querySelector('.abyss-nav-link[href="' + base + '"]');
    const buttons = document.querySelectorAll("[data-compare-id]");
    const page = document.querySelector("[data-comparison]");
    const selection = new Map();
    const toggle = document.getElementById("tray-toggle");
    const clear = document.getElementById("compare-clear");
    function collapse(compact) {
      tray.classList.toggle("is-compact", compact);
      chips.hidden = clear.hidden = compact;
      toggle.title = compact ? "展开对比清单" : "收起对比清单";
      toggle.setAttribute("aria-label", toggle.title);
      toggle.setAttribute("aria-expanded", String(!compact));
    }
    toggle.addEventListener("click", () => collapse(!chips.hidden));

    function read() {
      try {
        const stored = JSON.parse(sessionStorage.getItem(key) || "[]");
        selection.clear();
        for (const [id, title] of stored.slice(0, 4)) {
          if (/^[1-9]\d*$/.test(id) && typeof title === "string") selection.set(String(id), title);
        }
      } catch { /* Buttons still work with storage disabled. */ }
    }

    function render() {
      const count = selection.size;
      try { sessionStorage.setItem(key, JSON.stringify([...selection])); } catch { /* memory only */ }
      const url = count ? base + "?ids=" + [...selection.keys()].join(",") : base;
      if (link) link.href = url;
      tray.hidden = !count || Boolean(page) || document.querySelector("main").dataset.page.startsWith("accounts.");
      if (!count) collapse(false);
      document.body.classList.toggle("has-tray", !tray.hidden);
      go.href = url;
      go.textContent = count === 1 ? "再选一部" : "开始对比";
      document.getElementById("compare-count").textContent = "已选 " + count + " / 4";
      chips.replaceChildren();
      for (const [id, title] of selection) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.title = "移除 " + title;
        chip.setAttribute("aria-label", chip.title);
        const name = document.createElement("span");
        name.textContent = title;
        chip.append(name, "×");
        chip.addEventListener("click", () => {
          selection.delete(id);
          render();
        });
        chips.append(chip);
      }
      for (const button of buttons) {
        const active = selection.has(button.dataset.compareId);
        button.setAttribute("aria-pressed", String(active));
        button.querySelector("span").textContent = active ? "已选" : "对比";
      }
    }

    read();
    if (page) {
      const titles = JSON.parse(page.dataset.comparison);
      const ids = page.querySelector("[data-current-ids]").dataset.currentIds.split(",");
      // Only an explicit comparison URL should replace the in-tab selection.
      if (new URLSearchParams(location.search).has("ids") || titles.length) {
        selection.clear();
        titles.forEach((title, i) => selection.set(ids[i], title));
      }
    }
    for (const button of buttons) {
      button.setAttribute("role", "button");
      button.addEventListener("keydown", (event) => {
        if (event.key === " ") {
          event.preventDefault();
          button.click();
        }
      });
      button.addEventListener("click", (event) => {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        const id = button.dataset.compareId;
        if (selection.has(id)) selection.delete(id);
        else if (selection.size < 4) selection.set(id, button.dataset.title);
        else return notify("最多对比 4 部作品，请先移除一部。");
        render();
      });
    }
    clear.addEventListener("click", () => {
      selection.clear();
      render();
    });
    window.addEventListener("pageshow", (event) => {
      if (event.persisted && !page) {
        read();
        render();
      }
    });
    render();
  }

  function initPicker(wrap) {
    const mode = wrap.dataset.animePicker;
    const input = wrap.querySelector('input[type="search"], input[type="text"]');
    const list = wrap.querySelector(".picker-results");
    const hidden = document.getElementById("quick-add-anime-id");
    const selectedLabel = document.getElementById("quick-add-selected");
    let timer;
    let pending;
    let index = -1;
    let items = [];
    list.id = "results-" + mode;
    list.setAttribute("role", "listbox");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-controls", list.id);
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");

    function close() {
      clearTimeout(timer);
      pending?.abort();
      list.classList.add("d-none");
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      items = [];
      index = -1;
    }

    if (mode === "library") {
      input.form.addEventListener("submit", event => {
        if (hidden.value) return;
        event.preventDefault();
        const error = document.getElementById("quick-add-error");
        error.hidden = false;
        error.textContent = "请从搜索结果中选择一部动画，再保存记录。";
        input.focus();
      });
    }

    function choose(item) {
      close();
      if (mode === "global") {
        window.location.assign("/anime/" + item.id);
      } else if (mode === "compare") {
        const ids = wrap.dataset.currentIds.split(",").filter(Boolean);
        if (ids.includes(String(item.id))) return notify("作品已在对比清单中。");
        if (ids.length === 4) return notify("最多对比 4 部作品。");
        ids.push(item.id);
        window.location.assign("/compare?ids=" + ids.join(","));
      } else {
        document.getElementById("quick-add-error").hidden = true;
        input.value = item.title;
        hidden.value = item.id;
        selectedLabel.textContent = "已选 #" + item.id;
      }
    }

    function show(rows, message) {
      list.replaceChildren();
      items = rows;
      if (!rows.length) {
        const notice = document.createElement("div");
        notice.className = "p-2 small text-secondary";
        notice.textContent = message;
        list.append(notice);
      }
      rows.forEach((item, i) => {
        const option = document.createElement("div");
        option.className = "picker-item";
        option.id = list.id + "-" + i;
        option.setAttribute("role", "option");
        option.setAttribute("aria-selected", "false");
        const title = document.createElement("span");
        title.textContent = item.title;
        const meta = document.createElement("small");
        meta.className = "text-nowrap text-secondary";
        meta.textContent = [item.platform, item.year, item.score?.toFixed(1)].filter(Boolean).join(" · ");
        option.append(title, meta);
        option.addEventListener("mousedown", (event) => event.preventDefault());
        option.addEventListener("click", () => choose(item));
        list.append(option);
      });
      list.classList.remove("d-none");
      input.setAttribute("aria-expanded", "true");
    }

    function search(event) {
      close();
      if (mode === "library") {
        if (event.type !== "focus") document.getElementById("quick-add-error").hidden = true;
        hidden.value = "";
        selectedLabel.textContent = "";
      }
      const q = input.value.trim();
      if (!q || event.isComposing) return;
      timer = setTimeout(async () => {
        const controller = new AbortController();
        pending = controller;
        try {
          const response = await fetch("/api/anime/search?q=" + encodeURIComponent(q), {signal: controller.signal});
          if (!response.ok) throw new Error("search");
          const data = await response.json();
          if (!controller.signal.aborted) show(data.items, "未找到匹配作品");
        } catch {
          if (!controller.signal.aborted) show([], "搜索暂时不可用，请重试");
        }
      }, 200);
    }
    input.addEventListener("input", search);
    input.addEventListener("compositionend", search);

    input.addEventListener("keydown", (event) => {
      if (event.isComposing) return;
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      }
      if (event.key === "Enter" && mode !== "global" && index < 0 && input.value.trim() && !hidden?.value) {
        event.preventDefault();
        if (items.length === 1) choose(items[0]);
        else if (items.length > 1) notify("按 ↑ ↓ 选择作品，再按 Enter 确认。");
        else search(event);
        return;
      }
      if (!items.length) return;
      if (event.key === "Enter" && index >= 0) {
        event.preventDefault();
        choose(items[index]);
      }
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const delta = event.key === "ArrowDown" ? 1 : -1;
        index = index < 0 ? (delta === 1 ? 0 : items.length - 1) : (index + delta + items.length) % items.length;
        Array.from(list.children).forEach((option, i) => option.setAttribute("aria-selected", String(i === index)));
        const active = list.children[index];
        input.setAttribute("aria-activedescendant", active.id);
        active.scrollIntoView?.({block: "nearest"});
      }
    });
    input.addEventListener("blur", close);
    input.addEventListener("focus", event => {
      if (mode !== "global" && input.value.trim() && !hidden?.value) search(event);
    });
    document.addEventListener("click", (event) => {
      if (!wrap.contains(event.target)) close();
    });
  }

  // Only use server-confirmed data. Replay-sensitive actions are never retried automatically.
  function markPoster(id, entry) {
    for (const poster of document.querySelectorAll('[data-poster="' + id + '"]')) {
      const previous = poster.querySelector('[data-quick-action="wish"], .marked');
      if (!previous) continue;
      const link = document.createElement("a");
      link.className = "btn btn-sm btn-outline-abyss marked";
      link.href = entry.entry_url;
      link.textContent = "✓ " + entry.label;
      link.title = "在片单中查看这条记录";
      const focused = previous.contains(document.activeElement);
      previous.replaceWith(link);
      if (focused) link.focus({preventScroll:true});
    }
  }

  function renderProgress(form, entry) {
    const row = form.closest(".watch-row,.continue-item");
    const old = form.dataset.status;
    for (const input of row.querySelectorAll('input[name="version"]')) input.value = entry.version;
    const total = entry.total ? " / " + entry.total : "";
    row.querySelector(".episode-readout span").textContent = "已看 " + entry.watched + total + " 集";
    const bar = row.querySelector("progress");
    if (bar) bar.value = entry.watched;
    const edit = row.querySelector("details form");
    if (edit) {
      edit.elements.watched.value = entry.watched;
      edit.elements.watched.defaultValue = entry.watched;
      edit.elements.watched.dispatchEvent(new Event("input"));
      edit.elements.status.value = entry.status;
      row.querySelector(".watch-status").textContent = entry.label;
      if (old !== entry.status) {
        for (const badge of document.querySelectorAll("[data-status-count]")) {
          if (badge.dataset.statusCount === old) badge.textContent = Number(badge.textContent) - 1;
          if (badge.dataset.statusCount === entry.status) badge.textContent = Number(badge.textContent) + 1;
        }
      }
    }
    // If a status filter is active, don't leave a completed title in "watching".
    const tab = document.querySelector(".library-tabs [aria-current] [data-status-count]");
    if (tab?.dataset.statusCount && tab.dataset.statusCount !== entry.status) {
      const next = row.nextElementSibling || row.previousElementSibling;
      row.remove();
      document.getElementById("match-count").textContent = document.querySelectorAll(".watch-row").length;
      if (next) next.querySelector(".poster-title")?.focus({preventScroll:true});
      else {
        const all = document.getElementById("clear-library");
        const link = document.createElement("a");
        link.href = all.href;
        link.className = "abyss-card p-4 text-center";
        link.textContent = "当前筛选下没有更多记录，查看全部片单";
        document.querySelector(".watch-list").append(link);
        link.focus();
      }
    }
    markPoster(form.dataset.animeId, entry);
    form.elements.previous.value = entry.watched;
    form.dataset.status = entry.status;
    if (entry.status === "done" || entry.watched >= 99999) {
      const done = document.createElement("a");
      done.className = "btn btn-sm btn-outline-abyss marked";
      done.href = entry.entry_url;
      done.textContent = entry.status === "done" ? "✓ 已看完" : "编辑进度";
      form.replaceWith(done);
    }
    notify(entry.status === "done" ? "已看完，作品已转入「看过」。" : "已记录到第 " + entry.watched + " 集。");
  }

  async function updateEntry(event) {
    if (event.defaultPrevented) return;
    const form = event.currentTarget;
    const kind = form.dataset.quickAction;
    const error = form.querySelector("#quick-add-error");
    const button = form.querySelector("button[type=submit]");
    event.preventDefault();
    if (form.getAttribute("aria-busy") === "true") return;
    if (kind === "advance" && form.closest(".watch-row")?.querySelector("details[open]")) {
      notify("正在编辑这条记录，请先保存或收起编辑区。");
      return;
    }
    if (error) error.hidden = true;
    form.setAttribute("aria-busy", "true");
    button.setAttribute("aria-disabled", "true");
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(form.action, {
        method: "POST", headers: {Accept:"application/json"}, body: new FormData(form),
        signal: controller.signal
      });
      if (response.redirected || response.status === 400) {
        throw new Error("登录或页面已过期，请刷新后重试。");
      }
      const result = await response.json();
      if (!response.ok) throw new Error(result.message);
      if (!result.entry_url || !result.status) throw new Error("未能确认保存结果，请刷新核对。");
      if (kind === "wish") {
        markPoster(form.closest(".poster").dataset.poster, result);
        notify(result.message);
        // On an unseen-only page the number of matches and page boundaries also change.
        if (new URLSearchParams(location.search).get("unseen") === "1") location.reload();
      } else if (kind === "advance") {
        renderProgress(form, result);
      } else {
        // Reload to include the new record even when the old filters excluded it.
        history.replaceState(null, "", result.entry_url);
        location.reload();
      }
    } catch (e) {
      const reason = e.name === "Error" && e.message ? e.message : "未能确认保存结果，请检查网络并刷新核对。";
      if (error) {
        error.textContent = reason;
        const row = document.getElementById("entry-" + form.elements.anime_id.value);
        if (row) {
          const jump = document.createElement("button");
          jump.type = "button";
          jump.className = "btn btn-sm btn-outline-abyss ms-2";
          jump.textContent = "定位并编辑原记录";
          jump.addEventListener("click", () => {
            row.querySelector("details").open = true;
            row.scrollIntoView({block:"center"});
            row.querySelector("textarea").focus({preventScroll:true});
          });
          error.append(jump);
        }
        error.hidden = false;
      } else notify(reason);
    } finally {
      clearTimeout(deadline);
      form.removeAttribute("aria-busy");
      button.removeAttribute("aria-disabled");
    }
  }

  function initLibraryForms() {
    for (const form of document.querySelectorAll("form[data-quick-action]")) {
      form.addEventListener("submit", updateEntry);
      if (form.dataset.quickAction === "advance") {
        form.querySelector("button").addEventListener("click", event => {
          if (event.detail > 1) event.preventDefault();
        });
      }
    }
    for (const watched of document.querySelectorAll('input[name="watched"]')) {
      const total = watched.form.elements.total;
      const validate = () => total.setCustomValidity(
        total.value && watched.valueAsNumber > total.valueAsNumber ? "总集数不能少于已看集数。" : ""
      );
      total.addEventListener("input", validate);
      watched.addEventListener("input", validate);
    }
  }

  function initDiscovery() {
    const toggle = document.getElementById("filter-toggle");
    if (!toggle) return;
    const more = document.getElementById("more-filters");
    function setExpanded(open) {
      more.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      const count = [...more.querySelectorAll("select,input")].filter(el =>
        el.type === "checkbox" ? el.checked : el.value !== "").length;
      const label = open ? "收起筛选" : "更多筛选";
      toggle.querySelector("span").textContent = count ? label + " (" + count + ")" : label;
    }
    toggle.hidden = false;
    setExpanded(false);
    toggle.addEventListener("click", () => setExpanded(more.hidden));
    more.addEventListener("change", () => setExpanded(true));
    more.addEventListener("keydown", event => {
      if (event.key === "Escape") {
        setExpanded(false);
        toggle.focus();
      }
    });
  }

  initDiscovery();
  initComparison();
  document.querySelectorAll("[data-anime-picker]").forEach(initPicker);
  initLibraryForms();
  document.addEventListener("keydown", (event) => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.target.closest?.("input, textarea, select, [contenteditable], dialog")) return;
    event.preventDefault();
    document.querySelector(".global-search input").focus();
  });
  document.querySelectorAll("[data-confirm-delete]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm("删除这条观影记录？评分、进度和备注将一并删除。")) event.preventDefault();
    });
  });
})();
