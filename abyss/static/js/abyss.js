/* Anime Abyss Frontend Controller - Native JS + Apache ECharts */
(function () {
  "use strict";

  const TIER_COLORS = ["#22d3ee", "#60a5fa", "#f472b6", "#fbbf24", "#e879f9"];
  const CHART_INSTANCES = [];

  function initChart(elId) {
    const el = document.getElementById(elId);
    if (!el || typeof echarts === "undefined") return null;
    const inst = echarts.init(el);
    CHART_INSTANCES.push(inst);
    return inst;
  }

  window.addEventListener("resize", () => {
    CHART_INSTANCES.forEach((c) => {
      try { c.resize(); } catch (_) {}
    });
  });

  function baseAxis() {
    return {
      axisLine: { lineStyle: { color: "rgba(143, 166, 201, 0.35)" } },
      axisLabel: { color: "#9db4d6", fontSize: 11 },
      splitLine: { lineStyle: { color: "rgba(56, 189, 248, 0.1)" } },
    };
  }

  function baseTooltip(trigger) {
    return {
      trigger: trigger || "axis",
      backgroundColor: "rgba(6, 14, 30, 0.94)",
      borderColor: "rgba(56, 189, 248, 0.4)",
      textStyle: { color: "#e6f0ff", fontSize: 12 },
    };
  }

  function renderDecadeChart(elId, decadeTrend) {
    const chart = initChart(elId);
    if (!chart || !decadeTrend || !decadeTrend.labels.length) return;
    chart.setOption({
      tooltip: baseTooltip("axis"),
      legend: { data: ["作品数量", "平均评分"], textStyle: { color: "#b7c8e3" }, top: 0 },
      grid: { left: 48, right: 48, top: 38, bottom: 52 },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 6, borderColor: "rgba(56,189,248,0.2)", textStyle: { color: "#8fa6c9" } }],
      xAxis: { type: "category", data: decadeTrend.labels, ...baseAxis() },
      yAxis: [
        { type: "value", name: "作品数", nameTextStyle: { color: "#8fa6c9" }, ...baseAxis() },
        { type: "value", name: "均分", min: 4, max: 10, nameTextStyle: { color: "#8fa6c9" }, ...baseAxis(), splitLine: { show: false } },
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
              { offset: 0, color: "#38bdf8" },
              { offset: 1, color: "rgba(99, 102, 241, 0.45)" },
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
          lineStyle: { color: "#c084fc", width: 2.5 },
          itemStyle: { color: "#e879f9" },
        },
      ],
    });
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
            color: (p) => ["#22d3ee", "#38bdf8", "#60a5fa", "#818cf8", "#a855f7", "#e879f9", "#f472b6", "#fb7185", "#fb923c", "#fbbf24", "#34d399", "#2dd4bf"][p.dataIndex % 12],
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
              { offset: 0, color: "#22d3ee" },
              { offset: 1, color: "#4f46e5" },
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
            `<span style="color:#7dd3fc">点击查看作品详情</span>`;
        },
      },
      legend: { data: tierLabels, textStyle: { color: "#b7c8e3" }, top: 0 },
      grid: { left: 56, right: 24, top: 42, bottom: 44 },
      xAxis: {
        type: "log",
        name: "收藏总数 (对数)",
        nameLocation: "middle",
        nameGap: 26,
        nameTextStyle: { color: "#8fa6c9" },
        min: 1,
        ...baseAxis(),
      },
      yAxis: {
        type: "value",
        name: "Bangumi 评分",
        min: 2,
        max: 10,
        nameTextStyle: { color: "#8fa6c9" },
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
      legend: { data: ["收藏总数", "评分人数"], textStyle: { color: "#b7c8e3" }, top: 0 },
      grid: { left: 135, right: 24, top: 34, bottom: 26 },
      xAxis: { type: "value", ...baseAxis() },
      yAxis: {
        type: "category",
        data: labels,
        ...baseAxis(),
        axisLabel: {
          color: "#cbd5e1",
          fontSize: 11,
          formatter: (v) => (v.length > 10 ? v.slice(0, 10) + "…" : v),
        },
        splitLine: { show: false },
      },
      series: [
        { name: "收藏总数", type: "bar", data: collections, itemStyle: { color: "#38bdf8", borderRadius: [0, 4, 4, 0] } },
        { name: "评分人数", type: "bar", data: ratings, itemStyle: { color: "#8b5cf6", borderRadius: [0, 4, 4, 0] } },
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
            color: (params) => (params.dataIndex >= 7 ? "#38bdf8" : params.dataIndex >= 4 ? "#6366f1" : "#8b5cf6"),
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
        legend: { data: payload.names, textStyle: { color: "#cbd5e1" }, top: 0 },
        grid: { left: 48, right: 20, top: 38, bottom: 30 },
        xAxis: { type: "category", data: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"].map((s) => s + "分"), ...baseAxis() },
        yAxis: { type: "value", name: "占比 %", nameTextStyle: { color: "#8fa6c9" }, ...baseAxis() },
        color: ["#38bdf8", "#c084fc", "#34d399", "#fbbf24"],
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
        legend: { data: ["受众广度", "婆罗门指数", "评分×10"], textStyle: { color: "#cbd5e1" }, top: 0 },
        grid: { left: 48, right: 20, top: 38, bottom: 38 },
        xAxis: {
          type: "category",
          data: payload.names,
          ...baseAxis(),
          axisLabel: { color: "#cbd5e1", formatter: (v) => (v.length > 9 ? v.slice(0, 9) + "…" : v) },
        },
        yAxis: { type: "value", max: 100, ...baseAxis() },
        series: [
          { name: "受众广度", type: "bar", data: payload.reaches, itemStyle: { color: "#38bdf8", borderRadius: [4, 4, 0, 0] } },
          { name: "婆罗门指数", type: "bar", data: payload.brahmins, itemStyle: { color: "#a855f7", borderRadius: [4, 4, 0, 0] } },
          { name: "评分×10", type: "bar", data: payload.scores.map((s) => Number((s * 10).toFixed(1))), itemStyle: { color: "#34d399", borderRadius: [4, 4, 0, 0] } },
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
              axisName: { color: "#cbd5e1", fontSize: 12 },
              splitLine: { lineStyle: { color: "rgba(56, 189, 248, 0.22)" } },
              splitArea: { areaStyle: { color: ["rgba(56, 189, 248, 0.03)", "rgba(139, 92, 246, 0.05)"] } },
              axisLine: { lineStyle: { color: "rgba(56, 189, 248, 0.25)" } },
            },
            series: [
              {
                name: "个人审美维度",
                type: "radar",
                data: [
                  {
                    value: valid.map((d) => d.value),
                    name: "个人画像",
                    lineStyle: { color: "#38bdf8", width: 2.5 },
                    itemStyle: { color: "#c084fc" },
                    areaStyle: { color: "rgba(56, 189, 248, 0.26)" },
                  },
                ],
              },
            ],
          });
        }
      } else {
        radarEl.innerHTML = `<div class="h-100 d-flex align-items-center justify-content-center text-secondary small text-center px-3">当前有效审美维度不足 3 项，请标记更多带评分和发行日期的已看作品以绘制雷达图。</div>`;
      }
    }

    const gChart = initChart("profile-genre-chart");
    if (gChart && report.genre_chart && report.genre_chart.labels.length) {
      gChart.setOption({
        tooltip: baseTooltip("axis"),
        grid: { left: 72, right: 20, top: 14, bottom: 26 },
        xAxis: { type: "value", minInterval: 1, ...baseAxis() },
        yAxis: { type: "category", data: [...report.genre_chart.labels].reverse(), ...baseAxis(), splitLine: { show: false } },
        series: [{ name: "已看部数", type: "bar", data: [...report.genre_chart.counts].reverse(), barMaxWidth: 18, itemStyle: { color: "#38bdf8", borderRadius: [0, 5, 5, 0] } }],
      });
    }

    const dChart = initChart("profile-decade-chart");
    if (dChart && report.decade_chart && report.decade_chart.labels.length) {
      dChart.setOption({
        tooltip: baseTooltip("axis"),
        grid: { left: 42, right: 16, top: 16, bottom: 28 },
        xAxis: { type: "category", data: report.decade_chart.labels, ...baseAxis() },
        yAxis: { type: "value", minInterval: 1, ...baseAxis() },
        series: [{ name: "已看部数", type: "bar", data: report.decade_chart.counts, barMaxWidth: 32, itemStyle: { color: "#8b5cf6", borderRadius: [5, 5, 0, 0] } }],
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
            color: (p) => ["#38bdf8", "#22d3ee", "#34d399", "#fbbf24", "#f87171"][p.dataIndex % 5],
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

  function initLiquidParticles() {
    const canvas = document.getElementById("abyss-particles");
    const toggleBtn = document.getElementById("abyss-motion-toggle");
    const toggleLabel = document.getElementById("abyss-motion-label");
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const palette = ["#22d3ee", "#38bdf8", "#f472b6", "#a855f7", "#fbbf24", "#34d399"];
    const reduceQuery = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)");
    let paused = Boolean(reduceQuery && reduceQuery.matches) || localStorage.getItem("abyss_motion") === "paused";
    let rafId = null;
    let width = 0;
    let height = 0;
    let mouseX = 0;
    let mouseY = 0;

    function syncMotionUI() {
      document.body.classList.toggle("motion-paused", paused);
      if (toggleLabel) toggleLabel.textContent = paused ? "开启动效" : "暂停动效";
    }

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    const particles = Array.from({ length: 44 }, (_, i) => ({
      x: Math.random() * window.innerWidth,
      y: Math.random() * window.innerHeight,
      r: 1.6 + Math.random() * 4.2,
      vy: -(0.14 + Math.random() * 0.36),
      vx: (Math.random() - 0.5) * 0.24,
      color: palette[i % palette.length],
      alpha: 0.22 + Math.random() * 0.42,
      bubble: i % 3 === 0,
      phase: Math.random() * Math.PI * 2,
    }));

    function drawFrame(advance) {
      ctx.clearRect(0, 0, width, height);
      for (const p of particles) {
        if (advance) {
          p.phase += 0.014;
          p.x += p.vx + Math.sin(p.phase) * 0.16 + mouseX * 0.18;
          p.y += p.vy + mouseY * 0.08;
          if (p.y < -20) { p.y = height + 20; p.x = Math.random() * width; }
          if (p.x < -20) p.x = width + 20;
          if (p.x > width + 20) p.x = -20;
        }
        ctx.save();
        if (p.bubble) {
          // Translucent liquid bubble with specular highlight
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r * 1.45, 0, Math.PI * 2);
          ctx.strokeStyle = p.color;
          ctx.globalAlpha = p.alpha * 0.72;
          ctx.lineWidth = 1.1;
          ctx.stroke();
          ctx.beginPath();
          ctx.arc(p.x - p.r * 0.4, p.y - p.r * 0.4, p.r * 0.35, 0, Math.PI * 2);
          ctx.fillStyle = "#ffffff";
          ctx.globalAlpha = p.alpha * 0.85;
          ctx.fill();
        } else {
          // Soft aurora bokeh particle
          const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 2.4);
          grad.addColorStop(0, p.color);
          grad.addColorStop(1, "rgba(0,0,0,0)");
          ctx.fillStyle = grad;
          ctx.globalAlpha = p.alpha;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r * 2.4, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }
    }

    function loop() {
      if (paused || document.hidden) {
        rafId = null;
        return;
      }
      drawFrame(true);
      rafId = window.requestAnimationFrame(loop);
    }

    resize();
    syncMotionUI();
    drawFrame(false);
    if (!paused) loop();

    window.addEventListener("resize", () => {
      resize();
      if (paused) drawFrame(false);
    });
    window.addEventListener("mousemove", (e) => {
      mouseX = (e.clientX / Math.max(1, width) - 0.5) * 0.8;
      mouseY = (e.clientY / Math.max(1, height) - 0.5) * 0.6;
    }, { passive: true });
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden && !paused && !rafId) loop();
    });

    if (toggleBtn) {
      toggleBtn.addEventListener("click", () => {
        paused = !paused;
        localStorage.setItem("abyss_motion", paused ? "paused" : "active");
        syncMotionUI();
        if (!paused && !rafId) loop();
        else drawFrame(false);
      });
    }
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
    let currentTier = Number(stage.dataset.selectedTier || 0);

    function setActiveTierUI(tier) {
      document.querySelectorAll(".depth-rail").forEach((rail) => {
        const active = Number(rail.dataset.tier) === tier;
        rail.classList.toggle("is-active", active);
        rail.setAttribute("aria-pressed", active ? "true" : "false");
      });
    }

    async function loadTier(tier, page) {
      currentTier = tier;
      const params = new URLSearchParams();
      params.set("tier", String(tier));
      if (regionEl && regionEl.value) params.set("region", regionEl.value);
      if (platformEl && platformEl.value) params.set("platform", platformEl.value);
      if (sourceEl && sourceEl.value) params.set("source", sourceEl.value);
      if (genreEl && genreEl.value) params.set("genre", genreEl.value);
      if (sortEl && sortEl.value) params.set("sort", sortEl.value);
      params.set("page", String(page || 1));

      setActiveTierUI(tier);

      try {
        const res = await fetch("/api/iceberg?" + params.toString());
        if (!res.ok) return;
        const data = await res.json();
        window.history.replaceState(null, "", "/iceberg?" + params.toString());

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
          pager.querySelectorAll("button[data-go-page]").forEach((btn) => {
            btn.addEventListener("click", () => {
              const p = Number(btn.dataset.goPage);
              if (p >= 1 && p <= data.pages) loadTier(currentTier, p);
            });
          });
        }
      } catch (_) {}
    }

    document.querySelectorAll(".depth-rail").forEach((rail) => {
      rail.addEventListener("click", () => loadTier(Number(rail.dataset.tier), 1));
    });

    [regionEl, platformEl, sourceEl, genreEl, sortEl].forEach((el) => {
      if (el) el.addEventListener("change", () => loadTier(currentTier, 1));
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
        if (previewBox && sum > 0) {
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
        }
      }

      sliders.forEach((s) => s.addEventListener("input", sync));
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

  function initAnimePickers() {
    document.querySelectorAll("[data-anime-picker]").forEach((wrap) => {
      const input = wrap.querySelector("input[type='text']");
      const results = wrap.querySelector(".picker-results");
      const mode = wrap.dataset.animePicker;
      let timer = null;

      if (!input || !results) return;

      input.addEventListener("input", () => {
        clearTimeout(timer);
        const q = input.value.trim();
        if (!q) {
          results.classList.add("d-none");
          results.innerHTML = "";
          return;
        }
        timer = setTimeout(async () => {
          try {
            const res = await fetch("/api/anime/search?q=" + encodeURIComponent(q));
            if (!res.ok) return;
            const data = await res.json();
            if (!data.items.length) {
              results.innerHTML = `<div class="p-2 text-secondary small">未找到匹配作品</div>`;
              results.classList.remove("d-none");
              return;
            }
            results.innerHTML = data.items.map((a) => `
              <div class="picker-item" data-id="${a.id}" data-title="${escapeHtml(a.title)}">
                <div>
                  <div class="fw-semibold text-light small">${escapeHtml(a.title)}</div>
                  <div class="text-secondary" style="font-size:0.72rem">${escapeHtml(a.platform)}${a.year ? " · " + a.year : ""} · 评分 ${a.score != null ? a.score.toFixed(1) : "—"}</div>
                </div>
                <span class="badge bg-azure-lt">${mode === "compare" ? "+ 对比" : "选择"}</span>
              </div>
            `).join("");
            results.classList.remove("d-none");
            results.querySelectorAll(".picker-item").forEach((item) => {
              item.addEventListener("click", () => {
                const id = item.dataset.id;
                const title = item.dataset.title;
                if (mode === "compare") {
                  const current = (wrap.dataset.currentIds || "").split(",").filter(Boolean);
                  if (!current.includes(id) && current.length < 4) current.push(id);
                  window.location.href = "/compare?ids=" + current.join(",");
                } else if (mode === "library") {
                  const hidden = document.getElementById("quick-add-anime-id");
                  const label = document.getElementById("quick-add-selected");
                  if (hidden) hidden.value = id;
                  if (label) label.textContent = `已选：${title} (#${id})`;
                  input.value = title;
                  results.classList.add("d-none");
                }
              });
            });
          } catch (_) {}
        }, 220);
      });

      document.addEventListener("click", (e) => {
        if (!wrap.contains(e.target)) results.classList.add("d-none");
      });
    });
  }

  function initMobileNav() {
    const toggle = document.getElementById("abyss-nav-toggle");
    const sidebar = document.getElementById("abyss-sidebar");
    if (!toggle || !sidebar) return;
    toggle.addEventListener("click", () => sidebar.classList.toggle("open"));
    document.addEventListener("click", (e) => {
      if (sidebar.classList.contains("open") && !sidebar.contains(e.target) && !toggle.contains(e.target)) {
        sidebar.classList.remove("open");
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    if (typeof lucide !== "undefined" && lucide.createIcons) {
      lucide.createIcons();
    }
    initLiquidParticles();
    initMobileNav();
    initIceberg();
    initWeightForms();
    initAnimePickers();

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
