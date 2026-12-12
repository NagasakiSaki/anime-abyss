/* Progressive enhancements. Without JS the same posters form a regular grid. */
(() => {
  "use strict";
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  const switcher = document.querySelector("#abyss-motion-toggle");
  let paused = motion.matches;
  const clamp = (n, min, max) => Math.max(min, Math.min(max, n));

  function setPaused(value) {
    paused = value;
    document.body.classList.toggle("motion-paused", value);
    switcher.title = value ? "开启动效" : "暂停动效";
    switcher.setAttribute("aria-label", switcher.title);
    document.dispatchEvent(new Event("abyss-motion"));
  }
  try {
    const saved = localStorage.getItem("abyss_motion");
    if (saved) paused = saved === "paused";
  } catch {}
  switcher.hidden = false;
  setPaused(paused);
  motion.addEventListener("change", e => setPaused(e.matches));
  switcher.addEventListener("click", () => {
    setPaused(!paused);
    try { localStorage.setItem("abyss_motion", paused ? "paused" : "active"); } catch {}
  });

  const search = document.querySelector(".global-search");
  const input = search.querySelector("input");
  search.querySelector("button").addEventListener("pointerdown", e => {
    if (matchMedia("(max-width:760px)").matches && document.activeElement !== input) {
      e.preventDefault();
      input.focus();
    }
  });
  search.addEventListener("submit", e => {
    if (!input.value.trim()) {
      e.preventDefault();
      input.focus();
    }
  });
  input.addEventListener("keydown", e => { if (e.key === "Escape") input.blur(); });

  function reel(root) {
    const rail = root.querySelector(".reel-window");
    const cards = [...rail.querySelectorAll(".poster")];
    const count = cards.length;
    if (count < 10 || !window.PointerEvent) return;

    const toggle = root.querySelector(".reel-toggle");
    const status = root.querySelector('[role="status"]');
    const wrap = n => (n % count + count) % count;
    const offset = n => wrap(n + count / 2) - count / 2;
    let position = 2, target = position, speed = 0, selected = -1;
    let width, stride, radius, flat = false, gesture = null, suppressClick = false;
    let frame = 0, last = 0;
    const dots = cards.map((card, i) => {
      const dot = document.createElement("button");
      dot.type = "button";
      dot.setAttribute("aria-label", "切换到" + card.querySelector(".poster-title").textContent);
      dot.addEventListener("click", () => go(Math.round(position + offset(i - position))));
      root.querySelector(".reel-dots").append(dot);
      return dot;
    });

    // A single copy of each poster is projected onto a wrapping parabolic arc.
    function draw() {
      const index = wrap(Math.round(position));
      cards.forEach((card, i) => {
        const d = offset(i - position);
        const y = width * .044 * d * d;
        const hidden = Math.abs(d) > radius;
        card.style.visibility = hidden ? "hidden" : "";
        card.inert = hidden;
        card.classList.toggle("is-current", index === i);
        if (!hidden) {
          card.style.transform = "translate3d(" + d * stride + "px," + y + "px," + -y +
            "px) rotateY(" + -4 * d + "deg) rotateZ(" + 4 * d + "deg)";
        }
      });
      if (index !== selected) {
        selected = index;
        dots.forEach((dot, i) => dot.setAttribute("aria-current", String(index === i)));
        status.textContent = (index + 1) + " / " + count + " " + cards[index].querySelector(".poster-title").textContent;
      }
    }

    function measure() {
      if (flat) return;
      width = cards[0].offsetWidth;
      stride = width * 1.105;
      radius = Math.min(count / 2, rail.clientWidth / stride * .56 + .54);
      draw();
    }

    // Exact critically damped spring step. Velocity is measured in posters per second.
    function settle(now) {
      const dt = Math.min((now - last) / 1000, .064);
      last = now;
      const error = position - target;
      const impulse = speed + 14 * error;
      const decay = Math.exp(-14 * dt);
      position = target + (error + impulse * dt) * decay;
      speed = (speed - 14 * impulse * dt) * decay;
      if (paused || (Math.abs(position - target) < .001 && Math.abs(speed) < .02)) {
        position = target = wrap(target);
        speed = frame = 0;
      } else frame = requestAnimationFrame(settle);
      draw();
    }

    function go(next) {
      if (flat) return;
      target = next;
      if (frame) cancelAnimationFrame(frame);
      last = performance.now();
      settle(last);
    }
    function layout(useGrid) {
      cancelAnimationFrame(frame);
      frame = speed = 0;
      flat = useGrid;
      root.classList.toggle("is-arc", !flat);
      for (const el of root.querySelectorAll(".reel-arrows,.reel-index")) el.hidden = flat;
      toggle.hidden = false;
      toggle.querySelector("span").textContent = flat ? "弧形" : "平铺";
      toggle.setAttribute("aria-label", flat ? "切换到弧形放映架" : "切换到平铺海报");
      if (flat) {
        rail.removeAttribute("tabindex");
        rail.removeAttribute("aria-label");
        cards.forEach(card => {
          card.style.removeProperty("transform");
          card.style.removeProperty("visibility");
          card.inert = false;
          card.classList.remove("is-current");
        });
      } else {
        rail.tabIndex = 0;
        rail.setAttribute("aria-label", "放映架，可拖动或按左右方向键切换");
        position = target = Math.round(position);
        measure();
      }
    }
    try { flat = sessionStorage.getItem("abyss_reel") === "grid"; } catch {}
    layout(flat);
    toggle.addEventListener("click", () => {
      layout(!flat);
      try { sessionStorage.setItem("abyss_reel", flat ? "grid" : "arc"); } catch {}
    });
    if ("ResizeObserver" in window) new ResizeObserver(measure).observe(rail);
    else window.addEventListener("resize", measure);
    root.querySelectorAll("[data-step]").forEach(button =>
      button.addEventListener("click", () => go(target + Number(button.dataset.step))));
    rail.addEventListener("keydown", e => {
      if (flat || e.altKey || e.ctrlKey || e.metaKey) return;
      const next = { ArrowLeft: target - 1, ArrowRight: target + 1, Home: 0, End: count - 1 }[e.key];
      if (next === undefined) return;
      e.preventDefault();
      rail.focus({ preventScroll: true });
      go(next);
    });
    rail.addEventListener("focusin", e => {
      const card = e.target.closest(".poster");
      if (!flat && card && e.target.matches(":focus-visible")) {
        const d = offset(cards.indexOf(card) - position);
        if (Math.abs(d) > radius - 1.45) go(Math.round(position + d));
      }
    });
    rail.addEventListener("pointerdown", e => {
      if (!e.isPrimary) return;
      suppressClick = false;
      if (flat || e.button || e.target.closest("button,.poster-actions,.poster-genres")) return;
      gesture = { id:e.pointerId, x:e.clientX, y:e.clientY, time:e.timeStamp, active:false };
    });
    rail.addEventListener("pointermove", e => {
      if (!gesture || gesture.id !== e.pointerId || !(e.buttons & 1)) return;
      const dx = gesture.x - e.clientX;
      if (!gesture.active) {
        if (Math.abs(dx) < 6 || Math.abs(dx) < Math.abs(e.clientY - gesture.y)) return;
        cancelAnimationFrame(frame);
        rail.setPointerCapture(e.pointerId);
        rail.classList.add("dragging");
        gesture.active = true;
        speed = 0;
      }
      position += dx / stride;
      const dt = Math.max(8, e.timeStamp - gesture.time);
      speed = .55 * speed + .45 * clamp(dx / stride * 1000 / dt, -10, 10);
      gesture.x = e.clientX;
      gesture.time = e.timeStamp;
      draw();
    });
    // Keep horizontal flings on the reel. A vertical swipe still scrolls the page.
    rail.addEventListener("touchmove", e => {
      if (gesture?.active && e.cancelable && e.touches.length === 1) e.preventDefault();
    }, { passive:false });
    function release(e) {
      // Touch starts with implicit capture on the image. Its loss bubbles when
      // capture moves to the rail, before the actual gesture has finished.
      if (e.type === "lostpointercapture" && e.target !== rail) return;
      if (!gesture || gesture.id !== e.pointerId) return;
      if (gesture.active) {
        suppressClick = true;
        rail.classList.remove("dragging");
        if (e.timeStamp - gesture.time > 85 || e.type !== "pointerup") speed = 0;
        go(Math.round(position + speed * .18));
      }
      gesture = null;
    }
    ["pointerup", "pointercancel", "lostpointercapture"].forEach(type => rail.addEventListener(type, release));
    rail.addEventListener("click", e => {
      if (suppressClick && e.detail) {
        e.preventDefault();
        e.stopPropagation();
        suppressClick = false;
      }
    }, true);
  }

  const screening = document.querySelector(".screening");
  if (screening) reel(screening);

  for (const art of document.querySelectorAll(".poster-art")) {
    art.addEventListener("pointermove", e => {
      if (paused || e.pointerType === "touch" || e.buttons) return;
      const box = art.getBoundingClientRect();
      const x = (e.clientX - box.left) / box.width;
      const y = (e.clientY - box.top) / box.height;
      art.style.setProperty("--shine-x", x * 100 + "%");
      art.style.setProperty("--shine-y", y * 100 + "%");
      art.style.setProperty("--tilt-x", (0.5 - y) * 13 + "deg");
      art.style.setProperty("--tilt-y", (x - 0.5) * 15 + "deg");
    });
    art.addEventListener("pointerleave", () => {
      art.style.removeProperty("--tilt-x");
      art.style.removeProperty("--tilt-y");
    });
  }

  // Name just the selected artwork, leaving every other link as normal navigation.
  function shareCover(transition, otherURL) {
    if (!transition) return;
    // A fast second navigation or a motion opt-out cancels the ready promise.
    transition.ready.catch(error => {
      if (error.name !== "AbortError") console.warn("View transition unavailable", error);
    });
    if (paused) return transition.skipTransition();
    if (document.querySelector(".preview-sheet[open]")) return;
    const id = otherURL && new URL(otherURL).pathname.match(/\/anime\/(\d+)\/?$/)?.[1];
    const el = id ? document.querySelector('[data-poster="' + id + '"] .poster-art')
                  : document.querySelector("[data-detail-cover]");
    if (!el) return;
    el.style.viewTransitionName = "chosen-poster";
    const clear = () => el.style.removeProperty("view-transition-name");
    transition.finished.then(clear, clear);
  }
  addEventListener("pageswap", e => shareCover(e.viewTransition, e.activation?.entry.url));
  addEventListener("pagereveal", e => shareCover(e.viewTransition, window.navigation?.activation?.from?.url));
})();
