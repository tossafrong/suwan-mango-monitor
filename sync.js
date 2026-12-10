const WEB_APP_URL = 'https://script.google.com/macros/s/AKfycbwPgVqeBPUwyd_DcvSPw5psclzNBRv2jbB-FTQD7hpS1Z4yLr4nxagBMifgvVtzSzsU/exec';

(function () {
  const WEIGH_KEY = 'suwan_orchard_weighing_v2';
  const FIN_KEY = 'suwan_orchard_finance_v1';
  const DEL_WEIGH_KEY = 'suwan_deleted_weighing_ids';
  const DEL_FIN_KEY = 'suwan_deleted_finance_ids';

  let isSyncing = false;
  let pushTimer = null;

  function readJSON(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) {
      return fallback;
    }
  }

  function writeJSON(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (e) {}
  }

  function setStatusUI(text, mode) {
    const badge = document.getElementById('netBadge');
    const pill = document.getElementById('syncStatusPill');
    if (badge) {
      badge.textContent = text;
      badge.className = mode === 'offline'
        ? 'shrink-0 text-[11px] font-bold px-3 py-1.5 rounded-full bg-amber-500 text-slate-950'
        : 'shrink-0 text-[11px] font-bold px-3 py-1.5 rounded-full bg-emerald-900/80 text-emerald-200 border border-emerald-600/60';
    }
    if (pill) {
      pill.textContent = text;
      pill.className = mode === 'offline'
        ? 'shrink-0 text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40'
        : 'shrink-0 text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40';
    }
  }

  function trackDelete(domain, id) {
    if (!id) return;
    const key = domain === 'weighing' ? DEL_WEIGH_KEY : DEL_FIN_KEY;
    const list = readJSON(key, []);
    if (!list.includes(id)) {
      list.push(id);
      writeJSON(key, list);
    }
    schedulePush();
  }

  async function postPayload(payload) {
    const res = await fetch(WEB_APP_URL, {
      method: 'POST',
      redirect: 'follow',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(payload)
    });
    return res.json();
  }

  async function syncNow() {
    if (!WEB_APP_URL || !WEB_APP_URL.startsWith('https://')) return;
    if (!navigator.onLine) {
      setStatusUI('● ออฟไลน์ (เก็บลงเครื่อง)', 'offline');
      return;
    }
    if (isSyncing) return;
    isSyncing = true;
    setStatusUI('🔄 กำลังซิงค์...', 'online');

    try {
      // 1. PUSH local unsynced Weighing logs & deletions
      const wState = readJSON(WEIGH_KEY, null);
      const delWeigh = readJSON(DEL_WEIGH_KEY, []);
      const unsyncedWeigh = (wState && Array.isArray(wState.logs))
        ? wState.logs.filter(i => !i.synced).map(i => ({
            ...i,
            date: i.date || wState.session?.date || '',
            orchardName: i.orchardName || wState.session?.orchardName || ''
          }))
        : [];

      if (unsyncedWeigh.length > 0 || delWeigh.length > 0) {
        const pRes = await postPayload({
          type: 'weighing',
          items: unsyncedWeigh,
          deletedIds: delWeigh
        });
        if (pRes && pRes.ok) {
          if (wState && Array.isArray(wState.logs)) {
            const pushedIds = new Set(unsyncedWeigh.map(i => i.id));
            wState.logs = wState.logs.map(i => pushedIds.has(i.id) ? { ...i, synced: true } : i);
            writeJSON(WEIGH_KEY, wState);
          }
          writeJSON(DEL_WEIGH_KEY, []);
        }
      }

      // 2. PUSH local unsynced Finance entries & deletions
      const fList = readJSON(FIN_KEY, []);
      const delFin = readJSON(DEL_FIN_KEY, []);
      const unsyncedFin = Array.isArray(fList) ? fList.filter(i => !i.synced) : [];

      if (unsyncedFin.length > 0 || delFin.length > 0) {
        const fRes = await postPayload({
          type: 'finance',
          items: unsyncedFin,
          deletedIds: delFin
        });
        if (fRes && fRes.ok) {
          const pushedIds = new Set(unsyncedFin.map(i => i.id));
          const updatedFin = fList.map(i => pushedIds.has(i.id) ? { ...i, synced: true } : i);
          writeJSON(FIN_KEY, updatedFin);
          writeJSON(DEL_FIN_KEY, []);
        }
      }

      // 3. PULL latest shared data from Google Sheets
      const getRes = await fetch(WEB_APP_URL + '?t=' + Date.now(), { redirect: 'follow' });
      const data = await getRes.json();

      if (data && data.ok) {
        // Merge WeighingLogs for active session date
        const latestWState = readJSON(WEIGH_KEY, null);
        if (latestWState && Array.isArray(data.weighing)) {
          const activeDate = latestWState.session?.date;
          const stillDeletedW = new Set(readJSON(DEL_WEIGH_KEY, []));
          const localUnsyncedW = (latestWState.logs || []).filter(i => !i.synced);
          const localUnsyncedIds = new Set(localUnsyncedW.map(i => i.id));

          const remoteForDate = data.weighing
            .filter(r => String(r.date) === String(activeDate) && !stillDeletedW.has(String(r.id)) && !localUnsyncedIds.has(String(r.id)))
            .map(r => ({
              ...r,
              crateNo: Number(r.crateNo) || 0,
              weight: Number(r.weight) || 0,
              createdAt: Number(r.createdAt) || Date.now(),
              bagging: r.bagging || null,
              synced: true
            }));

          latestWState.logs = [...remoteForDate, ...localUnsyncedW].sort((a, b) => (a.crateNo || 0) - (b.crateNo || 0));
          writeJSON(WEIGH_KEY, latestWState);
        }

        // Merge FinanceEntries
        if (Array.isArray(data.finance)) {
          const currentFin = readJSON(FIN_KEY, []);
          const stillDeletedF = new Set(readJSON(DEL_FIN_KEY, []));
          const localUnsyncedF = currentFin.filter(i => !i.synced);
          const localUnsyncedFIds = new Set(localUnsyncedF.map(i => i.id));

          const remoteFin = data.finance
            .filter(r => !stillDeletedF.has(String(r.id)) && !localUnsyncedFIds.has(String(r.id)))
            .map(r => ({
              ...r,
              amount: Number(r.amount) || 0,
              createdAt: Number(r.createdAt) || Date.now(),
              synced: true
            }));

          writeJSON(FIN_KEY, [...remoteFin, ...localUnsyncedF]);
        }

        window.dispatchEvent(new CustomEvent('suwan:synced'));
        setStatusUI('● ออนไลน์ • ซิงค์แล้ว', 'online');
      }
    } catch (err) {
      console.error('Sync error:', err);
      setStatusUI('⚠️ ซิงค์ไม่สำเร็จ (เก็บในเครื่องแล้ว)', 'offline');
    } finally {
      isSyncing = false;
    }
  }

  function schedulePush() {
    if (pushTimer) clearTimeout(pushTimer);
    pushTimer = setTimeout(() => {
      syncNow();
    }, 800);
  }

  window.SuwanSync = { syncNow, schedulePush, trackDelete };

  window.addEventListener('online', () => syncNow());
  window.addEventListener('offline', () => setStatusUI('● ออฟไลน์ (เก็บลงเครื่อง)', 'offline'));
  window.addEventListener('DOMContentLoaded', () => {
    syncNow();
    setInterval(() => {
      if (navigator.onLine && !document.hidden) syncNow();
    }, 20000);
  });
})();
