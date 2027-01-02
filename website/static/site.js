// The site's one script. A page reads the same without it.
//
// - A copy button copies the commands of its block, one a line, without the prompts
//   the stylesheet draws.
// - "On this page" marks the section being read.
(() => {
  const DONE_MS = 1500;
  document.addEventListener("click", async (event) => {
    const button = event.target.closest("button.copy");
    if (!button) return;
    const block = button.closest("[data-copy]");
    const lines = [...block.querySelectorAll(".cmd")].map((line) => line.textContent);
    const text = lines.length ? lines.join("\n") : block.querySelector("pre code").textContent;
    try {
      await navigator.clipboard.writeText(text);
      button.classList.add("done");
      button.textContent = "copied";
    } catch {
      button.textContent = "not allowed";
    }
    window.setTimeout(() => {
      button.classList.remove("done");
      button.textContent = "copy";
    }, DONE_MS);
  });
})();

(() => {
  const READING_LINE_PX = 110; // under the top bar, with a little air
  const entries = [...document.querySelectorAll("aside.toc a")]
    .map((link) => ({ link, heading: document.getElementById(decodeURIComponent(link.hash.slice(1))) }))
    .filter((entry) => entry.heading);
  if (!entries.length) return;
  let waiting = false;
  const mark = () => {
    waiting = false;
    const atEnd = window.innerHeight + window.scrollY >= document.body.scrollHeight - 2;
    const passed = entries.filter((e) => e.heading.getBoundingClientRect().top <= READING_LINE_PX);
    const here = atEnd && window.scrollY > 0 ? entries.at(-1) : passed.at(-1) ?? entries[0];
    entries.forEach((entry) => entry.link.classList.toggle("here", entry === here));
    const list = here.link.closest("nav");
    const offset = here.link.offsetTop - list.offsetTop;
    if (offset < list.scrollTop || offset > list.scrollTop + list.clientHeight - 40) {
      list.scrollTop = offset - list.clientHeight / 2;
    }
  };
  window.addEventListener("scroll", () => {
    if (!waiting) { waiting = true; window.requestAnimationFrame(mark); }
  }, { passive: true });
  mark();
})();
