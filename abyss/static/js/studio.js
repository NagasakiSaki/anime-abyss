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
      tray.hidden = !count || Boolean(page);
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
    document.getElementById("compare-clear").addEventListener("click", () => {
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

    input.addEventListener("input", (event) => {
      close();
      if (mode === "library") {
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
    });

    input.addEventListener("keydown", (event) => {
      if (event.isComposing) return;
      if (event.key === "Escape") {
        event.preventDefault();
        close();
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
    document.addEventListener("click", (event) => {
      if (!wrap.contains(event.target)) close();
    });
  }

  initComparison();
  document.querySelectorAll("[data-anime-picker]").forEach(initPicker);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
    if (event.target.closest?.("input, textarea, select, [contenteditable]")) return;
    event.preventDefault();
    document.querySelector(".global-search input").focus();
  });
  document.querySelectorAll("[data-confirm-delete]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm("删除这条观影记录？评分、进度和备注将一并删除。")) event.preventDefault();
    });
  });
})();
