/* Charts for the note. Data comes from data/data.js as window.KZ. */
(function () {
  "use strict";
  var KZ = window.KZ;
  if (!KZ || !window.echarts) return;

  var INK = "#111111", MUTED = "#6b6b6b", LINE = "#e3e3e3",
      HAIR = "#f0f0f0", ACCENT = "#14532d", NEG = "#9f1239", GREY = "#b9bdc4",
      PAPER = "#ffffff";

  var base = {
    textStyle: { fontFamily: "Heros", color: MUTED, fontSize: 12, fontWeight: "normal" },
    animation: false,
    tooltip: {
      backgroundColor: PAPER,
      borderColor: LINE,
      borderWidth: 1,
      textStyle: { color: INK, fontSize: 12 },
      extraCssText: "box-shadow:none;border-radius:2px;padding:6px 8px;"
    }
  };

  function axis(extra) {
    var a = {
      axisLine: { lineStyle: { color: LINE } },
      axisTick: { show: false },
      axisLabel: { color: MUTED, fontSize: 11 },
      splitLine: { show: false }
    };
    for (var k in extra || {}) a[k] = extra[k];
    return a;
  }

  function mount(id) {
    var el = document.getElementById(id);
    if (!el) return null;
    var chart = echarts.init(el, null, { renderer: "canvas" });
    window.addEventListener("resize", function () { chart.resize(); });
    return chart;
  }

  /* 1. rank IC by week */
  (function () {
    var c = mount("chart-ic");
    if (!c) return;
    var v = KZ.ic.values, d = KZ.ic.dates;
    c.setOption(Object.assign({}, base, {
      grid: { left: 40, right: 14, top: 16, bottom: 26 },
      xAxis: axis({ type: "category", data: d, axisLabel: { show: false } }),
      yAxis: axis({
        type: "value", splitLine: { show: true, lineStyle: { color: HAIR } },
        axisLabel: { color: MUTED, fontSize: 11, formatter: function (x) { return x.toFixed(1); } }
      }),
      tooltip: Object.assign({}, base.tooltip, {
        formatter: function (p) { return d[p.dataIndex] + " &nbsp; IC " + p.value.toFixed(3); }
      }),
      series: [{
        type: "bar",
        data: v.map(function (x) { return { value: x, itemStyle: { color: x >= 0 ? ACCENT : NEG } }; }),
        barWidth: 3,
        markLine: {
          silent: true, symbol: "none", label: { show: false },
          lineStyle: { color: LINE, width: 1 },
          data: [{ yAxis: 0 }]
        }
      }]
    }));
  })();

  /* 2. long-short growth before and after costs */
  (function () {
    var c = mount("chart-ls");
    if (!c) return;
    var d = KZ.ls.dates, g = KZ.ls.gross, cost = KZ.ls.cost_one_way * 2;
    var cg = [], cn = [], accG = 1, accN = 1;
    g.forEach(function (x) { accG *= 1 + x; accN *= 1 + x - cost; cg.push(accG); cn.push(accN); });
    c.setOption(Object.assign({}, base, {
      grid: { left: 44, right: 12, top: 30, bottom: 26 },
      legend: {
        right: 0, top: 0, itemWidth: 14, itemHeight: 2, itemGap: 14,
        textStyle: { color: MUTED, fontSize: 11 }, icon: "rect"
      },
      xAxis: axis({ type: "category", data: d, axisLabel: { show: false }, boundaryGap: false }),
      yAxis: axis({
        type: "value", scale: true,
        splitLine: { show: true, lineStyle: { color: HAIR } },
        axisLabel: { color: MUTED, fontSize: 11, formatter: function (x) { return x.toFixed(1); } }
      }),
      tooltip: Object.assign({}, base.tooltip, { trigger: "axis" }),
      series: [
        { name: "before costs", type: "line", data: cg, symbol: "none",
          lineStyle: { color: GREY, width: 1.4 } },
        { name: "after 25 bp", type: "line", data: cn, symbol: "none",
          lineStyle: { color: ACCENT, width: 1.8 } }
      ]
    }));
  })();

  /* 3. volatility, naive vs long-run covariance */
  (function () {
    var c = mount("chart-vol");
    if (!c) return;
    var names = KZ.meta.names.slice().reverse();
    var naive = names.map(function (n) { return +(KZ.vol[n].naive * 100).toFixed(1); });
    var hac = names.map(function (n) { return +(KZ.vol[n].hac * 100).toFixed(1); });
    c.setOption(Object.assign({}, base, {
      grid: { left: 108, right: 16, top: 30, bottom: 24 },
      legend: { right: 0, top: 0, itemWidth: 12, itemHeight: 8, itemGap: 12,
        textStyle: { color: MUTED, fontSize: 11 }, icon: "roundRect" },
      xAxis: axis({ type: "value", max: 55,
        splitLine: { show: true, lineStyle: { color: HAIR } },
        axisLabel: { color: MUTED, fontSize: 11, formatter: "{value}%" } }),
      yAxis: axis({ type: "category", data: names, axisLabel: { color: INK, fontSize: 12 } }),
      tooltip: Object.assign({}, base.tooltip, { trigger: "axis", axisPointer: { type: "shadow" } }),
      series: [
        { name: "sample covariance", type: "bar", data: naive, barWidth: 7,
          itemStyle: { color: GREY } },
        { name: "long-run covariance", type: "bar", data: hac, barWidth: 7,
          itemStyle: { color: ACCENT } }
      ]
    }));
  })();

  /* 4. pairwise correlations, sample against long-run */
  (function () {
    var c = mount("chart-corr");
    if (!c) return;
    var names = KZ.corr.names, pts = [], lo = 0, hi = 0;
    for (var i = 0; i < names.length; i++) {
      for (var j = i + 1; j < names.length; j++) {
        var x = KZ.corr.naive[i][j], y = KZ.corr.hac[i][j];
        pts.push([x, y]);
        lo = Math.min(lo, x, y);
        hi = Math.max(hi, x, y);
      }
    }
    var pad = 0.04;
    c.setOption(Object.assign({}, base, {
      grid: { left: 46, right: 16, top: 18, bottom: 26 },
      xAxis: axis({ type: "value", min: lo - pad, max: hi + pad,
        splitLine: { show: true, lineStyle: { color: HAIR } },
        axisLabel: { color: MUTED, fontSize: 11, formatter: function (x) { return x.toFixed(1); } } }),
      yAxis: axis({ type: "value", min: lo - pad, max: hi + pad,
        splitLine: { show: true, lineStyle: { color: HAIR } },
        axisLabel: { color: MUTED, fontSize: 11, formatter: function (x) { return x.toFixed(1); } } }),
      tooltip: Object.assign({}, base.tooltip, {
        formatter: function (p) {
          return "sample " + p.value[0].toFixed(2) + " &nbsp; long-run " + p.value[1].toFixed(2);
        }
      }),
      series: [{
        type: "scatter", data: pts, symbolSize: 6,
        itemStyle: { color: ACCENT, opacity: 0.8 },
        markLine: {
          silent: true, symbol: "none", label: { show: false },
          lineStyle: { color: LINE, width: 1, type: "solid" },
          data: [[{ coord: [lo - pad, lo - pad] }, { coord: [hi + pad, hi + pad] }]]
        }
      }]
    }));
  })();

  /* 5. out-of-sample Sharpe, before and after the correction */
  (function () {
    var c = mount("chart-wf");
    if (!c) return;
    var n = KZ.walk_forward.naive.sharpe, h = KZ.walk_forward.hac.sharpe;
    c.setOption(Object.assign({}, base, {
      grid: { left: 44, right: 20, top: 26, bottom: 26 },
      xAxis: axis({ type: "category", data: ["sample covariance", "long-run covariance"],
        axisLabel: { color: MUTED, fontSize: 11 } }),
      yAxis: axis({ type: "value", max: 1.3,
        splitLine: { show: true, lineStyle: { color: HAIR } } }),
      tooltip: Object.assign({}, base.tooltip, { trigger: "axis" }),
      series: [{
        type: "bar", barWidth: 44,
        data: [{ value: n, itemStyle: { color: GREY } }, { value: h, itemStyle: { color: ACCENT } }],
        label: { show: true, position: "top", color: INK, fontSize: 13,
          formatter: function (p) { return p.value.toFixed(2); } }
      }]
    }));
  })();
})();
