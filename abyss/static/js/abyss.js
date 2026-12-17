/* Anime Abyss Frontend Controller - Native JS + Apache ECharts */
(function () {
  "use strict";

  const TIER_COLORS = ["#69b9c8", "#4994a8", "#ed8f9a", "#e7ae47", "#b46e54"];
  const CHART_INSTANCES = [];

  function initChart(elId) {
    const el = document.getElementById(elId);
    if (!el || typeof echarts === "undefined") return null;
    const inst = echarts.init(el, {
      textStyle: { color: "#67412d" },
      animation: !document.body.classList.contains("motion-paused"),
      color: TIER_COLORS
    });
    CHART_INSTANCES.push(inst);
    return inst;
  }

  window.addEventListener("resize", () => {
    CHART_INSTANCES.forEach((c) => {
      try { c.resize(); } catch (_) {}
    });
  });

  document.addEventListener("abyss-motion", () => {
    const animation = !document.body.classList.contains("motion-paused");
    CHART_INSTANCES.forEach(chart => chart.setOption({ animation }));
  });

  function baseAxis() {
    return {
      axisLine: { lineStyle: { color: "rgba(175, 115, 81, 0.35)" } },
      axisLabel: { color: "#79574a", fontSize: 11, hideOverlap: true },
      splitLine: { lineStyle: { color: "rgba(158, 102, 70, 0.1)" } },
    };
  }

  function baseTooltip(trigger) {
    return {
      trigger: trigger || "axis",
      confine: true,
      backgroundColor: "rgba(255, 252, 246, 0.97)",
      borderColor: "rgba(158, 102, 70, 0.4)",
      textStyle: { color: "#51392d", fontSize: 12 },
    };
  }

  function renderDecadeChart(elId, decadeTrend) {
    const chart = initChart(elId);
    if (!chart || !decadeTrend || !decadeTrend.labels.length) return;
    chart.setOption({
      tooltip: baseTooltip("axis"),
      legend: { type: "scroll", itemWidth: 18, data: ["作品数量", "平均评分"], textStyle: { color: "#684636" }, top: 0 },
      grid: { left: 48, right: 48, top: 60, bottom: 52 },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 6, borderColor: "rgba(158, 102, 70,0.2)", textStyle: { color: "#815b48" } }],
      xAxis: { type: "category", data: decadeTrend.labels, ...baseAxis() },
      yAxis: [
        { type: "value", name: "作品数", nameTextStyle: { color: "#815b48" }, ...baseAxis() },
        { type: "value", name: "均分", min: 0, max: 10, nameTextStyle: { color: "#815b48" }, ...baseAxis(), splitLine: { show: false } },
      ],
      series: [
        {
          name: "作品数量",
          type: "bar",
          data: decadeTrend.counts,
          barMaxWidth: 34,
          itemStyle: {
            borderRadius: [6, 6, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "#5eafbe" },
              { offset: 1, color: "rgba(134, 202, 213, 0.45)" },
            ]),
          },
        },
        {
          name: "平均评分",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          data: decadeTrend.avg_scores,
          symbolSize: 7,
          lineStyle: { color: "#d46073", width: 2.5 },
          itemStyle: { color: "#b46e54" },
        },
      ],
    });
    if (elId === "home-decade-chart") {
      chart.on("click", ({name}) => {
        const decade = name === "<1960s" ? "pre1960" : name?.replace(/s$/, "");
        if (decade) window.location.assign("/discover?decade=" + encodeURIComponent(decade));
      });
    }
  }

  function renderGenreChart(elId, genreDist) {
    const chart = initChart(elId);
    if (!chart || !genreDist || !genreDist.labels.length) return;
    const labels = [...genreDist.labels].reverse();
    const counts = [...genreDist.counts].reverse();
    chart.setOption({
      tooltip: baseTooltip("axis"),
      grid: { left: 86, right: 28, top: 12, bottom: 26 },
      xAxis: { type: "value", ...baseAxis() },
      yAxis: { type: "category", data: labels, ...baseAxis(), splitLine: { show: false } },
      series: [
        {
          name: "作品数",
          type: "bar",
          data: counts,
          barMaxWidth: 18,
          itemStyle: {
            borderRadius: [0, 6, 6, 0],
            color: (p) => ["#69b9c8", "#5eafbe", "#4994a8", "#f6cbb6", "#d46c7c", "#b46e54", "#ed8f9a", "#d46073", "#f3af74", "#e7ae47", "#d69546", "#905a4a"][p.dataIndex % 12],
          },
        },
      ],
    });
    chart.on("click", (params) => {
      if (params && params.name) {
        window.location.href = "/discover?genre=" + encodeURIComponent(params.name);
      }
    });
  }

  function renderScoreDistChart(elId, scoreDist) {
    const chart = initChart(elId);
    if (!chart || !scoreDist) return;
    chart.setOption({
      tooltip: baseTooltip("axis"),
      grid: { left: 50, right: 20, top: 20, bottom: 32 },
      xAxis: { type: "category", data: scoreDist.labels, ...baseAxis() },
      yAxis: { type: "value", ...baseAxis() },
      series: [
        {
          name: "作品数",
          type: "bar",
          data: scoreDist.counts,
          barMaxWidth: 36,
          itemStyle: {
            borderRadius: [6, 6, 0, 0],
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "#69b9c8" },
              { offset: 1, color: "#d2eef2" },
            ]),
          },
        },
      ],
    });
  }

  function renderScatterChart(elId, scatterPoints) {
    const chart = initChart(elId);
    if (!chart || !scatterPoints || !scatterPoints.length) return;
    const grouped = [0, 1, 2, 3, 4].map((t) => ({
      tier: t,
      points: scatterPoints.filter((p) => p.tier === t),
    }));
    const tierLabels = ["大众热门", "主流作品", "小众入门", "深度冷门", "深渊级冷门"];
    chart.setOption({
      tooltip: {
        ...baseTooltip("item"),
        formatter: (p) => {
          const d = p.data.raw;
          return `<strong>${escapeHtml(d.title)}</strong><br/>` +
            `冰山层：${escapeHtml(d.tier_label)} (广度 ${d.reach})<br/>` +
            `Bangumi 评分：${d.score}<br/>` +
            `收藏总数：${d.collections.toLocaleString()} · 评分人数：${d.ratings.toLocaleString()}<br/>` +
            `<span style="color:#ae4157">点击查看作品详情</span>`;
        },
      },
      legend: { type: "scroll", itemWidth: 18, data: tierLabels, textStyle: { color: "#684636" }, top: 0 },
      grid: { left: 56, right: 24, top: 62, bottom: 44 },
      xAxis: {
        type: "log",
        name: "收藏总数 (对数)",
        nameLocation: "middle",
        nameGap: 26,
        nameTextStyle: { color: "#815b48" },
        min: 1,
        ...baseAxis(),
      },
      yAxis: {
        type: "value",
        name: "Bangumi 评分",
        min: 2,
        max: 10,
        nameTextStyle: { color: "#815b48" },
        ...baseAxis(),
      },
      series: grouped.map((g) => ({
        name: tierLabels[g.tier],
        type: "scatter",
        symbolSize: (val, params) => Math.max(6, Math.min(20, Math.log10((params.data.raw.ratings || 1) + 1) * 4.2)),
        itemStyle: { color: TIER_COLORS[g.tier], opacity: 0.82 },
        data: g.points.map((d) => ({ value: [Math.max(1, d.collections), d.score], raw: d })),
      })),
    });
    chart.on("click", (params) => {
      if (params && params.data && params.data.raw) {
        window.location.href = "/anime/" + params.data.raw.id;
      }
    });
  }

  function renderTopBarChart(elId, topBar) {
    const chart = initChart(elId);
    if (!chart || !topBar || !topBar.labels.length) return;
    const labels = [...topBar.labels].reverse();
    const collections = [...topBar.collections].reverse();
    const ratings = [...topBar.ratings].reverse();
    const ids = [...topBar.ids].reverse();
    chart.setOption({
      tooltip: baseTooltip("axis"),
      legend: { type: "scroll", itemWidth: 18, data: ["收藏总数", "评分人数"], textStyle: { color: "#684636" }, top: 0 },
      grid: { left: 135, right: 24, top: 34, bottom: 26 },
      xAxis: { type: "value", ...baseAxis() },
      yAxis: {
        type: "category",
        data: labels,
        ...baseAxis(),
        axisLabel: {
          color: "#704a36",
          fontSize: 11,
          formatter: (v) => (v.length > 10 ? v.slice(0, 10) + "…" : v),
        },
        splitLine: { show: false },
      },
      series: [
        { name: "收藏总数", type: "bar", data: collections, itemStyle: { color: "#5eafbe", borderRadius: [0, 4, 4, 0] } },
        { name: "评分人数", type: "bar", data: ratings, itemStyle: { color: "#e88895", borderRadius: [0, 4, 4, 0] } },
      ],
    });
    chart.on("click", (params) => {
      if (params && typeof params.dataIndex === "number" && ids[params.dataIndex]) {
        window.location.href = "/anime/" + ids[params.dataIndex];
      }
    });
  }

  function renderDetailHistogram(elId, ratingsSeries) {
    const chart = initChart(elId);
    if (!chart || !ratingsSeries) return;
    chart.setOption({
      tooltip: baseTooltip("axis"),
      grid: { left: 48, right: 16, top: 18, bottom: 28 },
      xAxis: { type: "category", data: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"].map((s) => s + "分"), ...baseAxis() },
      yAxis: { type: "value", ...baseAxis() },
      series: [
        {
          name: "评分人数",
          type: "bar",
          data: ratingsSeries,
          barMaxWidth: 32,
          itemStyle: {
            borderRadius: [6, 6, 0, 0],
            color: (params) => (params.dataIndex >= 7 ? "#5eafbe" : params.dataIndex >= 4 ? "#ecb65d" : "#e88895"),
          },
        },
      ],
    });
  }

  function renderCompareCharts(payload) {
    if (!payload) return;
    const curveChart = initChart("compare-curve-chart");
    if (curveChart) {
      curveChart.setOption({
        tooltip: baseTooltip("axis"),
        legend: { type: "scroll", itemWidth: 18, data: payload.names, textStyle: { color: "#704a36" }, top: 0 },
        grid: { left: 48, right: 20, top: 62, bottom: 30 },
        xAxis: { type: "category", data: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"].map((s) => s + "分"), ...baseAxis() },
        yAxis: { type: "value", name: "占比 %", nameTextStyle: { color: "#815b48" }, ...baseAxis() },
        color: ["#5eafbe", "#d46073", "#d69546", "#e7ae47"],
        series: payload.curves.map((c) => ({
          name: c.name,
          type: "line",
          smooth: true,
          symbolSize: 6,
          lineStyle: { width: 2.5 },
          data: c.data,
        })),
      });
    }

    const barChart = initChart("compare-metric-chart");
    if (barChart) {
      barChart.setOption({
        tooltip: baseTooltip("axis"),
        legend: { type: "scroll", itemWidth: 18, data: ["受众广度", "婆罗门指数", "评分×10"], textStyle: { color: "#704a36" }, top: 0 },
        grid: { left: 48, right: 20, top: 38, bottom: 38 },
        xAxis: {
          type: "category",
          data: payload.names,
          ...baseAxis(),
          axisLabel: { color: "#704a36", formatter: (v) => (v.length > 9 ? v.slice(0, 9) + "…" : v) },
        },
        yAxis: { type: "value", max: 100, ...baseAxis() },
        series: [
          { name: "受众广度", type: "bar", data: payload.reaches, itemStyle: { color: "#5eafbe", borderRadius: [4, 4, 0, 0] } },
          { name: "婆罗门指数", type: "bar", data: payload.brahmins, itemStyle: { color: "#d46c7c", borderRadius: [4, 4, 0, 0] } },
          { name: "评分×10", type: "bar", data: payload.scores.map((s) => Number((s * 10).toFixed(1))), itemStyle: { color: "#d69546", borderRadius: [4, 4, 0, 0] } },
        ],
      });
    }
  }

  function renderProfileCharts(report) {
    if (!report || report.empty) return;
    const radarEl = document.getElementById("profile-radar-chart");
    if (radarEl && report.radar_dims) {
      const valid = report.radar_dims.filter((d) => d.value !== null);
      if (valid.length >= 3) {
        const radar = initChart("profile-radar-chart");
        if (radar) {
          radar.setOption({
            tooltip: baseTooltip("item"),
            radar: {
              indicator: valid.map((d) => ({ name: d.name, max: 100 })),
              splitNumber: 4,
              axisName: { color: "#704a36", fontSize: 12 },
              splitLine: { lineStyle: { color: "rgba(158, 102, 70, 0.22)" } },
              splitArea: { areaStyle: { color: ["rgba(158, 102, 70, 0.03)", "rgba(247, 187, 122, 0.05)"] } },
              axisLine: { lineStyle: { color: "rgba(158, 102, 70, 0.25)" } },
            },
            series: [
              {
                name: "个人观影偏好",
                type: "radar",
                data: [
                  {
                    value: valid.map((d) => d.value),
                    name: "个人画像",
                    lineStyle: { color: "#5eafbe", width: 2.5 },
                    itemStyle: { color: "#d46073" },
                    areaStyle: { color: "rgba(243, 137, 148, 0.26)" },
                  },
                ],
              },
            ],
          });
        }
      } else {
        radarEl.innerHTML = `<div class="h-100 d-flex align-items-center justify-content-center text-secondary small text-center px-3">当前有效偏好维度不足 3 项，请标记更多带评分和发行日期的已看作品以绘制雷达图。</div>`;
      }
    }

    const gChart = initChart("profile-genre-chart");
    if (gChart && report.genre_chart && report.genre_chart.labels.length) {
      gChart.setOption({
        tooltip: baseTooltip("axis"),
        grid: { left: 72, right: 20, top: 14, bottom: 26 },
        xAxis: { type: "value", minInterval: 1, ...baseAxis() },
        yAxis: { type: "category", data: [...report.genre_chart.labels].reverse(), ...baseAxis(), splitLine: { show: false } },
        series: [{ name: "已看部数", type: "bar", data: [...report.genre_chart.counts].reverse(), barMaxWidth: 18, itemStyle: { color: "#5eafbe", borderRadius: [0, 5, 5, 0] } }],
      });
    }

    const dChart = initChart("profile-decade-chart");
    if (dChart && report.decade_chart && report.decade_chart.labels.length) {
      dChart.setOption({
        tooltip: baseTooltip("axis"),
        grid: { left: 42, right: 16, top: 16, bottom: 28 },
        xAxis: { type: "category", data: report.decade_chart.labels, ...baseAxis() },
        yAxis: { type: "value", minInterval: 1, ...baseAxis() },
        series: [{ name: "已看部数", type: "bar", data: report.decade_chart.counts, barMaxWidth: 32, itemStyle: { color: "#e88895", borderRadius: [5, 5, 0, 0] } }],
      });
    }

    const sChart = initChart("profile-status-chart");
    if (sChart && report.status_chart && report.status_chart.labels.length) {
      sChart.setOption({
        tooltip: baseTooltip("axis"),
        grid: { left: 42, right: 16, top: 16, bottom: 28 },
        xAxis: { type: "category", data: report.status_chart.labels, ...baseAxis() },
        yAxis: { type: "value", minInterval: 1, ...baseAxis() },
        series: [{
          name: "记录数",
          type: "bar",
          data: report.status_chart.counts,
          barMaxWidth: 32,
          itemStyle: {
            borderRadius: [5, 5, 0, 0],
            color: (p) => ["#5eafbe", "#69b9c8", "#d69546", "#e7ae47", "#af7351"][p.dataIndex % 5],
          },
        }],
      });
    }
  }

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function initIceberg() {
    const stage = document.getElementById("iceberg-stage");
    if (!stage) return;
    const grid = document.getElementById("iceberg-grid");
    const heading = document.getElementById("iceberg-layer-heading");
    const meta = document.getElementById("iceberg-layer-meta");
    const pager = document.getElementById("iceberg-pager");
    const regionEl = document.getElementById("iceberg-region");
    const platformEl = document.getElementById("iceberg-platform");
    const sourceEl = document.getElementById("iceberg-source");
    const genreEl = document.getElementById("iceberg-genre");
    const sortEl = document.getElementById("iceberg-sort");
    const message = document.getElementById("iceberg-message");
    const retry = document.getElementById("iceberg-retry");
    const fields = {region:regionEl, platform:platformEl, source:sourceEl, genre:genreEl, sort:sortEl};
    const readFields = () => Object.fromEntries(Object.entries(fields).map(([key, el]) => [key, el.value]));
    function restore(filters) {
      for (const [key, el] of Object.entries(fields)) el.value = filters[key];
    }
    let currentTier = Number(stage.dataset.selectedTier || 0);
    let applied = readFields();
    let pending = null;
    let failed = null;

    function setActiveTierUI(tier) {
      stage.dataset.selectedTier = tier;
      document.querySelectorAll(".depth-rail").forEach((rail) => {
        const active = Number(rail.dataset.tier) === tier;
        rail.classList.toggle("is-active", active);
        rail.setAttribute("aria-pressed", String(active));
      });
    }

    async function loadTier(tier, page, filters = readFields()) {
      pending?.controller.abort();
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 12000);
      pending = { controller, tier };
      failed = null;
      const params = new URLSearchParams({tier, page});
      for (const [key, value] of Object.entries(filters)) {
        if (value) params.set(key, value);
      }
      restore(filters);
      message.textContent = "正在更新作品…";
      retry.hidden = true;
      grid.setAttribute("aria-busy", "true");
      pager.inert = true;
      try {
        const res = await fetch("/api/iceberg?" + params, {signal:controller.signal});
        if (!res.ok) throw new Error("Loading tier failed");
        const data = await res.json();
        if (pending?.controller !== controller) return;
        if (!Array.isArray(data.items) || !Array.isArray(data.layers) || !data.selected_layer) {
          throw new Error("Incomplete tier data");
        }

        data.layers.forEach((l) => {
          const countEl = document.getElementById("rail-tier-count-" + l.tier);
          if (countEl) countEl.textContent = l.count.toLocaleString();
          const prevEl = document.getElementById("rail-tier-previews-" + l.tier);
          if (prevEl && Array.isArray(l.previews)) {
            prevEl.innerHTML = l.previews.map((p) =>
              `<img src="/cover/${p.id}" alt="${escapeHtml(p.title)}" title="${escapeHtml(p.title)}" class="depth-mini-poster" loading="lazy" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src='/static/img/cover-placeholder.svg';">`
            ).join("");
          }
        });

        if (heading) {
          heading.innerHTML = `<span class="tier-badge tier-${data.selected_tier} me-2">${escapeHtml(data.selected_layer.code)}</span>` +
            `${escapeHtml(data.selected_layer.label)} <small class="text-secondary ms-1">${escapeHtml(data.selected_layer.range)}</small>`;
        }
        if (meta) {
          meta.textContent = `本层共 ${data.total.toLocaleString()} 部（当前筛选全层共 ${data.total_all.toLocaleString()} 部） · 第 ${data.page}/${data.pages} 页`;
        }

        if (grid) {
          if (!data.items.length) {
            grid.innerHTML = `<div class="col-12"><div class="abyss-card p-4 text-center text-secondary">当前筛选条件下该分层暂无作品。</div></div>`;
          } else {
            grid.innerHTML = data.items.map((a) => `
              <div class="col-6 col-md-4 col-lg-3">
                <a class="anime-card" href="/anime/${a.id}">
                  <div class="anime-cover-box">
                    <img src="/cover/${a.id}" alt="${escapeHtml(a.title)}" class="anime-cover-bg" loading="lazy" referrerpolicy="no-referrer" onerror="this.onerror=null;this.src='/static/img/cover-placeholder.svg';">
                    <div class="anime-cover-overlay">
                      <span class="tier-badge tier-${a.tier}">${escapeHtml(a.tier_label)}</span>
                      <span class="anime-cover-score">${a.bgm_rank ? "#" + a.bgm_rank + " · " : ""}${a.score != null ? a.score.toFixed(1) : "—"}</span>
                    </div>
                  </div>
                  <div class="anime-card-body">
                    <div class="anime-title">${escapeHtml(a.title)}</div>
                    <div class="anime-meta">${a.region ? escapeHtml(a.region) + " · " : ""}${escapeHtml(a.platform)}${a.year ? " · " + a.year : ""} · 广度 ${a.reach != null ? a.reach.toFixed(1) : "—"}</div>
                  </div>
                </a>
              </div>
            `).join("");
          }
        }

        if (pager) {
          const prevDisabled = data.page <= 1 ? "disabled" : "";
          const nextDisabled = data.page >= data.pages ? "disabled" : "";
          pager.innerHTML = `
            <button type="button" class="btn btn-sm btn-outline-abyss" ${prevDisabled} data-go-page="${data.page - 1}">上一页</button>
            <span class="text-secondary small mx-2">${data.page} / ${data.pages}</span>
            <button type="button" class="btn btn-sm btn-outline-abyss" ${nextDisabled} data-go-page="${data.page + 1}">下一页</button>
          `;
        }
        // Commit the controls and the URL together with the new result.
        currentTier = data.selected_tier;
        applied = filters;
        setActiveTierUI(currentTier);
        params.set("page", data.page);
        window.history.replaceState(null, "", "/iceberg?" + params);
        message.textContent = "";
      } catch {
        if (pending?.controller !== controller) return;
        restore(applied);
        failed = { tier, page, filters };
        message.textContent = "暂时无法更新，已保留上次的筛选和结果。";
        retry.hidden = false;
      } finally {
        clearTimeout(timer);
        if (pending?.controller === controller) {
          pending = null;
          grid.removeAttribute("aria-busy");
          pager.inert = false;
        }
      }
    }

    retry.addEventListener("click", () => {
      if (failed) loadTier(failed.tier, failed.page, failed.filters);
    });
    pager.addEventListener("click", event => {
      const el = event.target.closest("a,button[data-go-page]");
      if (!el || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
      event.preventDefault();
      const page = el.dataset.goPage || new URL(el.href).searchParams.get("page");
      loadTier(currentTier, Number(page));
    });

    document.querySelectorAll(".depth-rail").forEach((rail) => {
      rail.addEventListener("click", () => loadTier(Number(rail.dataset.tier), 1));
    });

    [regionEl, platformEl, sourceEl, genreEl, sortEl].forEach((el) => {
      if (el) el.addEventListener("change", () => loadTier(pending?.tier ?? currentTier, 1));
    });
  }

  function initWeightForms() {
    document.querySelectorAll("[data-weight-form]").forEach((form) => {
      const sliders = Array.from(form.querySelectorAll("input[type='range']"));
      const errBox = form.querySelector("[data-weight-error]");
      const card = form.closest(".abyss-card");
      const previewBox = (card && card.querySelector("[data-live-brahmin]")) || form.querySelector("[data-live-brahmin]");

      function sync() {
        let sum = 0;
        sliders.forEach((s) => {
          const v = Number(s.value || 0);
          sum += v;
          const out = form.querySelector(`[data-weight-val="${s.name}"]`);
          if (out) out.textContent = v.toFixed(0);
        });
        if (errBox) errBox.classList.toggle("d-none", sum > 0);
        if (previewBox) {
          const vals = sliders.map((s) => (s.dataset.compVal === "" || s.dataset.compVal === undefined ? null : Number(s.dataset.compVal)));
          const weights = sliders.map((s) => Number(s.value || 0));
          let availW = 0;
          let acc = 0;
          for (let i = 0; i < sliders.length; i++) {
            if (vals[i] !== null) {
              availW += weights[i];
              acc += vals[i] * weights[i];
            }
          }
          sliders.forEach((s, i) => {
            const effEl = form.querySelector(`[data-eff-val="${s.name}"]`);
            if (effEl) {
              const eff = vals[i] !== null && availW > 0 ? (weights[i] / availW * 100) : 0;
              effEl.textContent = eff.toFixed(1) + "%";
            }
          });
          previewBox.textContent = availW > 0 ? (acc / availW).toFixed(2) : "—";
          const adjusted = card?.querySelector("[data-adjusted-delta]");
          if (adjusted) {
            const revised = Number(previewBox.textContent) + Number(adjusted.dataset.adjustedDelta);
            adjusted.textContent = availW > 0 ? Math.max(0, Math.min(100, revised)).toFixed(2) : "—";
          }
        }
      }

      sliders.forEach((s) => s.addEventListener("input", () => {
        sync();
        if (!sliders.some(input => Number(input.value) > 0)) return;
        for (const link of document.querySelectorAll("[data-keep-weights]")) {
          const target = new URL(link.href);
          for (const input of sliders) target.searchParams.set(input.name, input.value);
          link.href = target.href;
        }
      }));
      form.addEventListener("submit", (e) => {
        const sum = sliders.reduce((a, s) => a + Number(s.value || 0), 0);
        if (sum <= 0) {
          e.preventDefault();
          if (errBox) errBox.classList.remove("d-none");
        }
      });
      sync();
    });
  }

  function initMobileNav() {
    const toggle = document.getElementById("abyss-nav-toggle");
    const sidebar = document.getElementById("abyss-sidebar");
    if (!toggle || !sidebar) return;
    const setOpen = (open) => {
      sidebar.classList.toggle("open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "关闭菜单" : "打开菜单");
      if (open) sidebar.querySelector("a")?.focus();
    };
    toggle.addEventListener("click", () => setOpen(!sidebar.classList.contains("open")));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && sidebar.classList.contains("open")) {
        setOpen(false);
        toggle.focus();
      }
    });
    document.addEventListener("click", (e) => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && !toggle.contains(e.target)) {
        setOpen(false);
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (typeof lucide !== "undefined" && lucide.createIcons) {
      lucide.createIcons();
    }
    initMobileNav();
    initIceberg();
    initWeightForms();

    const payloadEl = document.getElementById("abyss-page-data");
    if (!payloadEl) return;
    let payload = null;
    try { payload = JSON.parse(payloadEl.textContent); } catch (_) { return; }

    if (payload.page === "home") {
      renderDecadeChart("home-decade-chart", payload.charts.decade_trend);
      renderGenreChart("home-genre-chart", payload.charts.genre_dist);
    } else if (payload.page === "analytics") {
      renderScatterChart("analytics-scatter-chart", payload.charts.scatter);
      renderScoreDistChart("analytics-score-chart", payload.charts.score_dist);
      renderTopBarChart("analytics-topbar-chart", payload.charts.top_bar);
      renderDecadeChart("analytics-decade-chart", payload.charts.decade_trend);
      renderGenreChart("analytics-genre-chart", payload.charts.genre_dist);
    } else if (payload.page === "detail") {
      renderDetailHistogram("detail-ratings-chart", payload.ratings_series);
    } else if (payload.page === "compare") {
      renderCompareCharts(payload.chart_payload);
    } else if (payload.page === "report") {
      renderProfileCharts(payload.report);
    }
  });
})();
