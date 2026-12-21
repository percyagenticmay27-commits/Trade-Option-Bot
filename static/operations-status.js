(function () {
  const statusNode = document.querySelector('[data-ops-status]');
  const booksNode = document.querySelector('[data-ops-books]');
  if (!statusNode || !booksNode) return;
  const age = value => (Date.now() - Date.parse(value)) / 1000;
  async function update() {
    try {
      const response = await fetch('option_001_operations.json', {cache: 'no-store'});
      if (!response.ok) throw new Error('report unavailable');
      const report = await response.json();
      const active = report.phase !== 'MARKET_CLOSED';
      const staleReport = !Number.isFinite(age(report.at)) || age(report.at) > 120 || age(report.at) < -5;
      const staleWorker = active && (!report.worker || !Number.isFinite(age(report.worker.at)) || age(report.worker.at) > 90);
      const staleWatchdog = !report.watchdog_at || !Number.isFinite(age(report.watchdog_at)) || age(report.watchdog_at) > 120;
      const stale = staleReport || staleWorker || staleWatchdog;
      const blocked = stale || report.new_entries_blocked !== false;
      const state = stale ? 'HEARTBEAT STALE — new entries blocked' :
        report.status + ' · ' + report.phase + ' · new entries ' + (blocked ? 'BLOCKED' : 'eligible for existing strategy gates');
      statusNode.textContent = state + ' · Entry: ' + (report.entry?.reason || 'unavailable') +
        ' · Management: ' + (report.management?.reason || 'unavailable') +
        ' · Observed ' + new Date(report.at).toLocaleString();
      statusNode.setAttribute('role', stale || report.status === 'DEGRADED' ? 'alert' : 'status');
      booksNode.replaceChildren();
      for (const [name, book] of Object.entries(report.books || {})) {
        const row = document.createElement('tr');
        const management = report.management?.books?.[name];
        for (const value of [name, stale ? 'STALE' : book.status,
          stale ? 'UNVERIFIED' : management?.status || report.management?.status || 'UNAVAILABLE',
          book.reason || 'No current evaluation']) {
          const td = document.createElement('td'); td.textContent = value; row.append(td);
        }
        booksNode.append(row);
      }
    } catch (_) {
      statusNode.textContent = 'COLLECTION STATUS UNAVAILABLE — new-entry readiness cannot be verified. Check server operations and watchdog.';
      statusNode.setAttribute('role', 'alert');
      booksNode.replaceChildren();
    }
  }
  update(); setInterval(update, 15000);
})();