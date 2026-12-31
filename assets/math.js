// Real math typesetting, self-hosted: KaTeX with its own Computer Modern faces.
// The page's Helvetica, single-weight rule stops at the edge of the math.
(function () {
  function render() {
    var nodes = document.querySelectorAll("[data-tex]");
    for (var i = 0; i < nodes.length; i++) {
      var el = nodes[i];
      try {
        katex.render(el.getAttribute("data-tex"), el, {
          displayMode: el.getAttribute("data-display") === "1",
          throwOnError: false,
          strict: false
        });
      } catch (e) {
        el.textContent = "";
      }
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", render);
  } else {
    render();
  }
})();
