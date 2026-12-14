/* Gantt chart sederhana tanpa library. rows: [{code,name,...}], charts: [{title,s,e,cls,crit}] */
function gxRender(boardId, rows, charts, opts) {
  var board = document.getElementById(boardId); if (!board || !rows.length) return;
  opts = opts || {}; rows = rows.slice().sort(function (a, b) { return a.code.localeCompare(b.code); });
  var total = 0;
  rows.forEach(function (r) { charts.forEach(function (c) { total = Math.max(total, r[c.e]); }); });
  var tmax = Math.ceil(total - 1e-9);
  var wrap = board.parentNode, n = charts.length;
  var avail = Math.max(wrap.clientWidth - 90, 600);
  var U = Math.max(5, Math.min(22, Math.floor((avail - 28 * (n - 1)) / n / Math.max(tmax, 1))));
  var W = tmax * U, step = U >= 18 ? 1 : (U >= 10 ? 2 : 5);
  var critKey = opts.labelCrit || 'critical';
  var lab = '<div class="gx-labels">' + rows.map(function (r) { return '<div class="' + (r[critKey] ? 'k' : '') + '">' + r.code + '</div>'; }).join('') + '</div>';
  function f(v) { return Math.round(v * 100) / 100; }
  function chart(c) {
    var ticks = ''; for (var i = 0; i <= tmax; i += step) ticks += '<span style="left:' + (i * U) + 'px">' + i + '</span>';
    var grid = 'background-image:repeating-linear-gradient(to right,#e2e8f0 0,#e2e8f0 1px,transparent 1px,transparent ' + U + 'px)';
    var body = rows.map(function (r) {
      var cls = c.cls;
      if (c.crit && r[c.crit]) cls = 'kritis';
      if (c.delayed && r.code === c.delayed) cls = 'tunda';
      return '<div class="gx-row"><div class="gx-grid" style="' + grid + '"></div><div class="gx-bar ' + cls + '" style="left:' + (r[c.s] * U) + 'px;width:' + Math.max((r[c.e] - r[c.s]) * U, 2) + 'px" title="' + r.code + ' · ' + r.name + ': mulai ' + f(r[c.s]) + ' – selesai ' + f(r[c.e]) + '"></div></div>';
    }).join('');
    return '<div class="gx-chart" style="width:' + (W + 1) + 'px"><div class="gx-title">' + c.title + '</div><div class="gx-axis">' + ticks + '</div><div class="gx-body">' + body + '</div></div>';
  }
  board.innerHTML = lab + charts.map(chart).join('');
}
