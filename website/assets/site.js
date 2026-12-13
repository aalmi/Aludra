/* Aludra website: the little the page needs a script for. Without it the page is complete and
   still: pictures instead of recordings, every section in place.
   - recordings play only while in sight, never with reduced motion, and one button stops them all
   - the showcase switches the tablet's screen to the step being read
   - the big number counts up once, in the digits of the language
   - sections come up once as they enter (motion.css)
   - the choice of language closes when a tap lands elsewhere or Escape is pressed */

(() => {
  "use strict";

  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let stopped = calm.matches;

  /* Recordings ------------------------------------------------------------------------------ */

  const videos = [...document.querySelectorAll("video[data-motion], video.show-screen")];
  const inSight = new Set();

  function wanted(video) {
    if (stopped || !inSight.has(video) || video.offsetParent === null) return false;
    if (video.classList.contains("show-screen")) return video.classList.contains("is-active");
    if (video.dataset.when === "portrait") return portraitChosen();
    if (video.classList.contains("screen-landscape")) return !portraitChosen();
    return true;
  }

  function update(video) {
    if (wanted(video)) {
      if (video.preload === "none") video.preload = "auto";
      video.play().catch(() => {});
    } else if (!video.paused) {
      video.pause();
      if (video.classList.contains("show-screen")) setTimeout(() => release(video), 800);
    }
  }

  /* A screen of the showcase that has faded out gives its decoder back (it shows its poster). */
  function release(video) {
    if (wanted(video) || !video.paused) return;
    video.preload = "none";
    video.load();
  }

  const updateAll = () => videos.forEach(update);

  const watcher = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (entry.isIntersecting) inSight.add(entry.target);
      else inSight.delete(entry.target);
      update(entry.target);
    }
  }, { rootMargin: "120px 0px" });
  videos.forEach(video => watcher.observe(video));

  /* One button next to the tablet stops and starts every recording of the page. */
  const toggle = document.querySelector(".motion-toggle");
  function showToggle() {
    toggle.setAttribute("aria-pressed", String(stopped));
    toggle.setAttribute("aria-label", toggle.dataset[stopped ? "play" : "pause"]);
  }
  if (toggle) {
    toggle.hidden = false;
    showToggle();
    toggle.addEventListener("click", () => {
      stopped = !stopped;
      showToggle();
      updateAll();
    });
  }
  calm.addEventListener("change", () => {
    stopped = calm.matches;
    if (toggle) showToggle();
    updateAll();
  });

  /* Hero: landscape or portrait ------------------------------------------------------------- */

  const portrait = document.getElementById("shape-portrait");
  const narrow = window.matchMedia("(max-width: 699px)");
  function portraitChosen() {
    return narrow.matches || (portrait !== null && portrait.checked);
  }
  narrow.addEventListener("change", updateAll);
  document.querySelectorAll("input[name=shape]").forEach(input => input.addEventListener("change", updateAll));

  /* Showcase: the step in the middle of the window chooses the screen ----------------------- */

  const steps = [...document.querySelectorAll(".show-step")];
  const screens = [...document.querySelectorAll(".show-screen")];
  function choose(key) {
    steps.forEach(step => step.classList.toggle("is-active", step.dataset.step === key));
    screens.forEach(screen => screen.classList.toggle("is-active", screen.dataset.screen === key));
    updateAll();
  }
  if (steps.length) {
    choose(steps[0].dataset.step);
    const reader = new IntersectionObserver(entries => {
      const seen = entries.filter(entry => entry.isIntersecting);
      if (seen.length) choose(seen[seen.length - 1].target.dataset.step);
    }, { rootMargin: "-45% 0px -45% 0px" });
    steps.forEach(step => reader.observe(step));
  }

  /* The choice of language: open with a tap on its summary (no script needed), closed by a tap
     anywhere else or by Escape. */

  const menu = document.querySelector(".lang details");
  if (menu) {
    document.addEventListener("click", event => { if (!menu.contains(event.target)) menu.open = false; });
    document.addEventListener("keydown", event => {
      if (event.key !== "Escape" || !menu.open) return;
      menu.open = false;
      menu.querySelector("summary").focus();
    });
  }

  /* Header: a hairline once the page has moved ----------------------------------------------- */

  const header = document.querySelector(".top");
  const mark = () => header && header.classList.toggle("is-scrolled", window.scrollY > 8);
  window.addEventListener("scroll", mark, { passive: true });
  mark();

  /* The big number counts up once, when it comes into sight --------------------------------- */

  const counters = document.querySelectorAll("[data-count]");
  const counter = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      counter.unobserve(entry.target);
      if (calm.matches) continue;
      countUp(entry.target, Number(entry.target.dataset.count), new Intl.NumberFormat(entry.target.dataset.locale));
    }
  }, { threshold: 0.6 });
  counters.forEach(element => {
    element.setAttribute("aria-label", element.textContent);
    counter.observe(element);
  });

  function countUp(element, target, digits) {
    const start = performance.now();
    const length = 1100;
    function frame(now) {
      const share = Math.min(1, (now - start) / length);
      const eased = 1 - Math.pow(1 - share, 3);
      element.textContent = digits.format(Math.round(target * eased));
      if (share < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  /* Sections come up as they enter. Only after the first scroll, and only what is still below
     the window, is set to wait: before that the page is complete, also for pictures of it. */

  function prepareReveal() {
    if (calm.matches) return;
    const below = [...document.querySelectorAll(".reveal")]
      .filter(element => element.getBoundingClientRect().top > window.innerHeight);
    below.forEach(element => element.classList.add("is-waiting"));
    const revealer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.remove("is-waiting");
        revealer.unobserve(entry.target);
      }
    }, { rootMargin: "0px 0px -10% 0px" });
    below.forEach(element => revealer.observe(element));
  }
  window.addEventListener("scroll", prepareReveal, { once: true, passive: true });
})();
