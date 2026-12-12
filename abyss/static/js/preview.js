/* A native modal keeps focus and Escape handling local to this shelf. */
(() => {
  "use strict";
  const modal = document.querySelector(".preview-sheet");
  if (!modal?.showModal) return;
  const art = modal.querySelector(".ticket-poster");
  const backdrop = modal.querySelector(".backdrop");
  const copy = modal.querySelector(".ticket-copy");
  const counters = modal.querySelector(".ticket-controls");
  let list, current, touch;

  function render(step) {
    current = (current + step + list.length) % list.length;
    const card = list[current];
    const text = selector => card.querySelector(selector)?.textContent.trim() || "";
    const rating = text(".poster-rating");
    art.src = backdrop.src = card.querySelector(".poster-art img").src;
    copy.querySelector("strong").textContent = rating ? "★ " + rating : "暂无评分";
    copy.querySelector("h2").textContent = text(".poster-title");
    copy.querySelector(".ticket-meta").textContent = text(".poster-meta");
    copy.querySelector(".synopsis").textContent =
      card.querySelector(".preview-trigger").dataset.synopsis || "这部作品还没有简介。";
    copy.querySelector("a").href = card.querySelector(".poster-title").href;
    counters.hidden = list.length < 2;
    counters.querySelector("span").textContent = (current + 1) + " / " + list.length;
    modal.scrollTop = 0;
    if (!art.animate || document.body.classList.contains("motion-paused")) return;
    for (const el of [art,copy]) el.getAnimations().forEach(a => a.cancel());
    art.animate([
      { transform: "perspective(800px) translateX(" + step * 50 + "px) rotateY(" + step * 35 + "deg) scale(.88)", opacity: .3 },
      { transform: "perspective(800px) rotate(-3deg)", opacity: 1 }
    ], { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" });
    copy.animate([{ transform:"translateY(12px)", opacity:.3 }, { transform:"none", opacity:1 }], { duration:300 });
  }
  for (const trigger of document.querySelectorAll(".preview-trigger")) {
    trigger.hidden = false;
    trigger.addEventListener("click", () => {
      list = [...trigger.closest(".poster-grid").querySelectorAll(".poster")];
      current = list.indexOf(trigger.closest(".poster"));
      modal.showModal();
      render(0);
    });
  }
  modal.querySelector(".close-preview").addEventListener("click", () => modal.close());
  modal.addEventListener("click", event => {
    const button = event.target.closest("[data-shift]");
    if (button) render(Number(button.dataset.shift));
    if (event.target === modal) {
      const rect = modal.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) modal.close();
    }
  });
  modal.addEventListener("keydown", event => {
    if (event.altKey || event.metaKey || event.ctrlKey || list.length < 2) return;
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      render(event.key === "ArrowRight" ? 1 : -1);
    }
  });
  modal.addEventListener("touchstart", e => {
    touch = e.touches.length === 1 ? e.touches[0] : null;
  }, { passive:true });
  modal.addEventListener("touchend", e => {
    if (!touch || list.length < 2) return;
    const dx = touch.clientX - e.changedTouches[0].clientX;
    const dy = touch.clientY - e.changedTouches[0].clientY;
    if (Math.abs(dx) > Math.max(42, Math.abs(dy) * 1.5)) render(Math.sign(dx));
    touch = null;
  });
})();
