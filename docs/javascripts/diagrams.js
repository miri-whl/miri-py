/* Diagrams — rendered here rather than by the theme.
 *
 * Material's own mermaid integration renders each diagram into a CLOSED
 * shadow root. Nothing outside can reach in: not the page stylesheet, not
 * a click handler, not a measurement. That is why diagrams arrived pale,
 * small and inert, and why styling them from miri.css had no effect.
 *
 * So the fence carries the class `miri-diagram`, which Material does not
 * mount, and this module renders it into ordinary DOM instead.
 *
 * Sizing is the part worth reading. A diagram's natural width is decided
 * by its own node layout, and some run very wide — the linter pipeline is
 * 3801px across because sixteen leaf nodes sit in one row. Scaling that to
 * a 628px column is a 0.17 factor, which puts its 15px labels at 2.5px.
 * So width is never the only input: every scale below is chosen against a
 * floor on the resulting TEXT size, and the diagram is allowed to overflow
 * and scroll rather than shrink past the point of being readable.
 */
(function () {
  "use strict";

  /* Pinned to an exact version with a Subresource Integrity hash. This
     read `mermaid@11`, which resolves to whatever 11.x unpkg served that
     day — a third party choosing, per page load, what script runs on a
     reader's machine. The hash makes the browser refuse anything else,
     so the worst case becomes a diagram that does not render rather
     than code nobody reviewed.

     To move it: fetch the new file, recompute with
     `openssl dgst -sha384 -binary mermaid.min.js | openssl base64 -A`,
     and change both lines together. */
  var MERMAID_SRC = "https://unpkg.com/mermaid@11.17.2/dist/mermaid.min.js";
  var MERMAID_SRI = "sha384-EOXBFmc3gx5mb+vn0vPvvGqACToJD24hhacX5Yx+8NUUQrHIle/Qi5Bg9o3zKwW2";
  var RENDERED = "data-miri-rendered";

  /* The label size handed to mermaid. Every effective size below is this
     number times the scale the SVG is drawn at. */
  var BASE_FONT_PX = 15;

  /* Inline, a diagram may shrink until its labels hit this size and no
     further; past it the frame scrolls sideways instead. */
  var MIN_INLINE_FONT_PX = 11;

  /* Enlarged, every label is drawn at least this big. */
  var VIEWER_FONT_PX = 15;

  /* A small diagram grows to fill the column, but only so far — past this
     the nodes read as oversized rather than generous. This also caps the
     floors below, so one stray tiny label cannot blow a diagram up. */
  var MAX_INLINE_SCALE = 1.6;
  var MAX_VIEWER_SCALE = 3;
  var ZOOM_STEP = 1.25;
  var ZOOM_MIN = 0.1;
  var ZOOM_MAX = 6;

  var seq = 0;
  var pending = null;

  function token(name, fallback) {
    var value = getComputedStyle(document.documentElement)
      .getPropertyValue(name)
      .trim();
    return value || fallback;
  }

  function clamp(value, low, high) {
    return Math.min(high, Math.max(low, value));
  }

  /* The authored size, read off the viewBox: the SVG's own width attribute
     is whatever the last scale set it to, so it cannot be trusted here. */
  function naturalSize(svg) {
    var box = (svg.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
    return { width: box[2] || 0, height: box[3] || 0 };
  }

  /* The smallest label mermaid actually drew, in the SVG's own units.
     Flooring on scale alone is not enough: edge and cluster labels are set
     smaller than node labels, so the same scale leaves different diagrams
     at different readable sizes. Every floor is computed against this. */
  function smallestLabelPx(svg) {
    var labels = svg.querySelectorAll(
      "text, .nodeLabel, .edgeLabel, .cluster-label, foreignObject div, foreignObject span"
    );
    var smallest = 0;
    Array.prototype.forEach.call(labels, function (label) {
      if (!label.textContent || !label.textContent.trim()) return;
      var size = parseFloat(getComputedStyle(label).fontSize);
      if (!size) return;
      if (!smallest || size < smallest) smallest = size;
    });
    return smallest || BASE_FONT_PX;
  }

  function drawAt(svg, natural, scale) {
    svg.style.maxWidth = "none";
    svg.style.width = Math.round(natural.width * scale) + "px";
    svg.style.height = "auto";
    svg.removeAttribute("height");
  }

  function loadMermaid() {
    if (window.mermaid) return Promise.resolve(window.mermaid);
    if (pending) return pending;
    pending = new Promise(function (resolve, reject) {
      var script = document.createElement("script");
      script.src = MERMAID_SRC;
      script.integrity = MERMAID_SRI;
      /* Required for the browser to check `integrity` on a cross-origin
         script; without it the attribute is ignored silently. */
      script.crossOrigin = "anonymous";
      script.onload = function () { resolve(window.mermaid); };
      script.onerror = function () { reject(new Error("mermaid unavailable")); };
      document.head.appendChild(script);
    });
    return pending;
  }

  function configure(mermaid) {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      theme: "base",
      fontFamily: token("--md-text-font-family", "system-ui, sans-serif"),
      themeVariables: {
        background: token("--paper-white", "#ffffff"),
        primaryColor: token("--gold-50", "#f5efd5"),
        primaryBorderColor: token("--gold-600", "#8a7420"),
        primaryTextColor: token("--ink-900", "#232322"),
        secondaryColor: token("--ink-50", "#f3f0e7"),
        secondaryBorderColor: token("--ink-300", "#a7a49b"),
        secondaryTextColor: token("--ink-900", "#232322"),
        tertiaryColor: token("--paper", "#faf7ee"),
        tertiaryBorderColor: token("--ink-200", "#d1cbbb"),
        tertiaryTextColor: token("--ink-900", "#232322"),
        lineColor: token("--ink-500", "#6b6a68"),
        textColor: token("--ink-800", "#2f2e2d"),
        mainBkg: token("--gold-50", "#f5efd5"),
        nodeBorder: token("--gold-600", "#8a7420"),
        clusterBkg: token("--paper", "#faf7ee"),
        clusterBorder: token("--ink-200", "#d1cbbb"),
        titleColor: token("--ink-900", "#232322"),
        edgeLabelBackground: token("--paper-white", "#ffffff"),
        fontSize: BASE_FONT_PX + "px"
      },
      flowchart: { curve: "basis", padding: 14, useMaxWidth: false },
      sequence: { useMaxWidth: false },
      gantt: { useMaxWidth: false }
    });
  }

  /* ---- the full-screen viewer, built once and reused ---- */

  var viewer = null;
  var viewerState = { natural: null, scale: 1 };
  var lastFocus = null;

  function buildViewer() {
    if (viewer) return viewer;
    var overlay = document.createElement("div");
    overlay.className = "miri-figure__viewer";
    overlay.hidden = true;
    overlay.setAttribute("role", "dialog");
    overlay.setAttribute("aria-modal", "true");
    overlay.setAttribute("aria-label", "Enlarged diagram");
    overlay.innerHTML =
      '<div class="miri-figure__bar">' +
        '<button type="button" data-zoom="out" aria-label="Zoom out">−</button>' +
        '<span class="miri-figure__level" aria-live="polite">100%</span>' +
        '<button type="button" data-zoom="in" aria-label="Zoom in">+</button>' +
        '<button type="button" data-zoom="fit">Fit</button>' +
        '<button type="button" class="miri-figure__close">Close ×</button>' +
      '</div>' +
      '<div class="miri-figure__stage"></div>';

    overlay.addEventListener("click", function (event) {
      var zoom = event.target.closest("[data-zoom]");
      if (zoom) { applyZoom(zoom.getAttribute("data-zoom")); return; }
      if (event.target.closest(".miri-figure__close")) { closeViewer(); return; }
      /* Only the backdrop dismisses — a click on the diagram itself, or on
         the bar, must not close what the reader is trying to read. */
      if (event.target === overlay) closeViewer();
    });
    document.body.appendChild(overlay);
    viewer = overlay;
    return overlay;
  }

  function stageWidth() {
    var stage = viewer.querySelector(".miri-figure__stage");
    return stage.clientWidth - 48;
  }

  function fitScale() {
    if (!viewerState.natural.width) return 1;
    return stageWidth() / viewerState.natural.width;
  }

  function setScale(scale) {
    var svg = viewer.querySelector(".miri-figure__stage svg");
    if (!svg) return;
    viewerState.scale = clamp(scale, ZOOM_MIN, ZOOM_MAX);
    drawAt(svg, viewerState.natural, viewerState.scale);
    viewer.querySelector(".miri-figure__level").textContent =
      Math.round(viewerState.scale * 100) + "%";
  }

  function applyZoom(kind) {
    if (kind === "in") setScale(viewerState.scale * ZOOM_STEP);
    else if (kind === "out") setScale(viewerState.scale / ZOOM_STEP);
    else setScale(fitScale());
  }

  function openViewer(svgMarkup) {
    var overlay = buildViewer();
    var stage = overlay.querySelector(".miri-figure__stage");
    stage.innerHTML = svgMarkup;
    overlay.hidden = false;
    document.body.classList.add("miri-figure--open");

    var svg = stage.querySelector("svg");
    viewerState.natural = naturalSize(svg);

    /* Opening below the readable floor is what made the wide diagrams
       unreadable even once enlarged. Fit is a button, never the default. */
    var floor = VIEWER_FONT_PX / smallestLabelPx(svg);
    setScale(Math.min(Math.max(fitScale(), floor), MAX_VIEWER_SCALE));
    stage.scrollTop = 0;
    stage.scrollLeft = 0;

    lastFocus = document.activeElement;
    overlay.querySelector(".miri-figure__close").focus();
  }

  function closeViewer() {
    if (!viewer || viewer.hidden) return;
    viewer.hidden = true;
    viewer.querySelector(".miri-figure__stage").innerHTML = "";
    document.body.classList.remove("miri-figure--open");
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { closeViewer(); return; }
    if (!viewer || viewer.hidden) return;
    if (event.key === "+" || event.key === "=") applyZoom("in");
    else if (event.key === "-") applyZoom("out");
    else if (event.key === "0") applyZoom("fit");
  });

  /* ---- rendering ---- */

  function mount(host, svgMarkup) {
    var figure = document.createElement("figure");
    figure.className = "miri-figure";

    var frame = document.createElement("div");
    frame.className = "miri-figure__frame";
    frame.innerHTML = svgMarkup;

    var caption = document.createElement("figcaption");
    caption.className = "miri-figure__caption";

    var note = document.createElement("span");
    note.className = "miri-figure__note";

    var button = document.createElement("button");
    button.type = "button";
    button.className = "miri-figure__zoom";
    button.textContent = "Enlarge";

    caption.appendChild(note);
    caption.appendChild(button);
    figure.appendChild(frame);
    figure.appendChild(caption);
    host.replaceWith(figure);

    var svg = frame.querySelector("svg");
    if (!svg) return;
    var natural = naturalSize(svg);

    var floor = MIN_INLINE_FONT_PX / smallestLabelPx(svg);

    function layout() {
      if (!natural.width) return;
      var column = frame.clientWidth - 40;
      var scale = clamp(column / natural.width, floor, MAX_INLINE_SCALE);
      drawAt(svg, natural, scale);
      var reduced = natural.width * scale > column + 1;
      frame.classList.toggle("miri-figure__frame--scrolls", reduced);
      /* Say plainly when the diagram is not being shown whole, rather than
         leaving the reader to wonder why the labels are small. */
      note.textContent = reduced
        ? "Wider than the page — scroll, or enlarge to read"
        : "";
    }

    layout();
    window.addEventListener("resize", layout);

    function open() { openViewer(svgMarkup); }
    button.addEventListener("click", open);
    frame.addEventListener("click", function (event) {
      /* A click that ends a scroll gesture should not open the viewer. */
      if (window.getSelection && String(window.getSelection())) return;
      if (event.target.closest("button")) return;
      open();
    });
  }

  function render(mermaid) {
    var hosts = document.querySelectorAll(
      "pre.miri-diagram:not([" + RENDERED + "]), " +
      "div.miri-diagram:not([" + RENDERED + "])"
    );
    Array.prototype.forEach.call(hosts, function (host) {
      host.setAttribute(RENDERED, "true");
      var source = host.textContent.trim();
      if (!source) return;
      seq += 1;
      Promise.resolve(mermaid.render("miri-diagram-" + seq, source))
        .then(function (result) {
          mount(host, typeof result === "string" ? result : result.svg);
        })
        .catch(function (error) {
          /* A broken diagram should say so in place, not vanish. */
          host.setAttribute("data-miri-error", String(error && error.message));
        });
    });
  }

  function run() {
    if (!document.querySelector(".miri-diagram")) return;
    loadMermaid()
      .then(function (mermaid) {
        configure(mermaid);
        render(mermaid);
      })
      .catch(function () { /* offline: the fence text stays readable */ });
  }

  /* Instant navigation swaps the content without reloading scripts, so the
     work is bound to Material's document stream rather than to load. */
  if (window.document$ && typeof window.document$.subscribe === "function") {
    window.document$.subscribe(function () { closeViewer(); run(); });
  } else if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", run);
  } else {
    run();
  }
})();
