const WEB_APP_URL = 'https://script.google.com/macros/s/AKfycbwPgVqeBPUwyd_DcvSPw5psclzNBRv2jbB-FTQD7hpS1Z4yLr4nxagBMifgvVtzSzsU/exec';

(function () {
  const WEIGH_KEY = 'suwan_orchard_weighing_v2';
  const FIN_KEY = 'suwan_orchard_finance_v1';
  const DEL_WEIGH_KEY = 'suwan_deleted_weighing_ids';
  const DEL_FIN_KEY = 'suwan_deleted_finance_ids';
  const URL_FALLBACK_KEY = 'suwan_webapp_url';

  let isSyncing = false;
  let pushTimer = null;

  function getActiveUrl() {
    if (WEB_APP_URL && WEB_APP_URL.startsWith('https://')) return WEB_APP_URL.trim();
    const saved = localStorage.getItem(URL_FALLBACK_KEY) || '';
    return saved.startsWith('https://') ? saved.trim() : '';
  }

  function promptUrlIfMissing() {
    const current = getActiveUrl();
    const input = window.prompt('วางลิงก์ Google Apps Script Web App URL (ลงท้ายด้วย /exec):', current);
    if (input && input.trim().startsWith('https://')) {
      localStorage.setItem(URL_FALLBACK_KEY, input.trim());
      syncNow(true);
    }
  }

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
        ? 'shrink-0 cursor-pointer text-[11px] font-bold px-3 py-1.5 rounded-full bg-amber-500 text-slate-950'
        : 'shrink-0 cursor-pointer text-[11px] font-bold px-3 py-1.5 rounded-full bg-emerald-900/80 text-emerald-200 border border-emerald-600/60';
    }
    if (pill) {
      pill.textContent = text;
      pill.className = mode === 'offline'
        ? 'shrink-0 cursor-pointer text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 border border-amber-500/40'
        : 'shrink-0 cursor-pointer text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40';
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

  async function postPayload(url, payload) {
    const res = await fetch(url, {
      method: 'POST',
      redirect: 'follow',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(payload)
    });
    return res.json();
  }

  async function syncNow(showBusy = false) {
    const url = getActiveUrl();
    if (!url) {
      setStatusUI('⚠️ แตะใส่ลิงก์ชีต', 'offline');
      return;
    }
    if (!navigator.onLine) {
      setStatusUI('● ออฟไลน์ (เก็บลงเครื่อง)', 'offline');
      return;
    }
    if (isSyncing) return;
    isSyncing = true;
    window.SuwanSync.isSyncing = true;
    if (showBusy) setStatusUI('🔄 กำลังซิงค์...', 'online');

    let shouldNotifyUI = false;

    try {
      // 1. ส่งรายการชั่งที่ค้างอยู่ขึ้น Google Sheets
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
        setStatusUI('🔄 กำลังซิงค์...', 'online');
        const pRes = await postPayload(url, {
          type: 'weighing',
          items: unsyncedWeigh,
          deletedIds: delWeigh
        });
        if (pRes && pRes.ok) {
          const freshW = readJSON(WEIGH_KEY, null);
          if (freshW && Array.isArray(freshW.logs)) {
            const pushedIds = new Set(unsyncedWeigh.map(i => String(i.id)));
            freshW.logs = freshW.logs.map(i => pushedIds.has(String(i.id)) ? { ...i, synced: true } : i);
            writeJSON(WEIGH_KEY, freshW);
          }
          writeJSON(DEL_WEIGH_KEY, []);
          shouldNotifyUI = true;
        }
      }

      // 2. ส่งรายการบัญชีที่ค้างอยู่ขึ้น Google Sheets
      const fList = readJSON(FIN_KEY, []);
      const delFin = readJSON(DEL_FIN_KEY, []);
      const unsyncedFin = Array.isArray(fList) ? fList.filter(i => !i.synced) : [];

      if (unsyncedFin.length > 0 || delFin.length > 0) {
        setStatusUI('🔄 กำลังซิงค์...', 'online');
        const fRes = await postPayload(url, {
          type: 'finance',
          items: unsyncedFin,
          deletedIds: delFin
        });
        if (fRes && fRes.ok) {
          const freshF = readJSON(FIN_KEY, []);
          const pushedIds = new Set(unsyncedFin.map(i => String(i.id)));
          const updatedFin = freshF.map(i => pushedIds.has(String(i.id)) ? { ...i, synced: true } : i);
          writeJSON(FIN_KEY, updatedFin);
          writeJSON(DEL_FIN_KEY, []);
          shouldNotifyUI = true;
        }
      }

      // 3. ดึงรายการใหม่จากเครื่องอื่นมาต่อท้าย
      const getRes = await fetch(url + '?t=' + Date.now(), { redirect: 'follow' });
      const data = await getRes.json();

      if (data && data.ok) {
        const latestWState = readJSON(WEIGH_KEY, null);
        if (latestWState && Array.isArray(data.weighing)) {
          const activeDate = String(latestWState.session?.date || '').slice(0, 10);
          const activeOrchard = String(latestWState.session?.orchardName || '').trim();
          const stillDeletedW = new Set(readJSON(DEL_WEIGH_KEY, []).map(String));

          const existingLocalLogs = Array.isArray(latestWState.logs)
            ? latestWState.logs.filter(i => !stillDeletedW.has(String(i.id)))
            : [];
          const existingIds = new Set(existingLocalLogs.map(i => String(i.id)));

          const newFromServer = data.weighing
            .filter(r => {
              const rId = String(r.id || '');
              if (!rId || existingIds.has(rId) || stillDeletedW.has(rId)) return false;
              const rDate = String(r.date || '').slice(0, 10);
              const rOrchard = String(r.orchardName || '').trim();
              const sameDate = !activeDate || !rDate || rDate === activeDate;
              const sameOrchard = !activeOrchard || !rOrchard || rOrchard === activeOrchard;
              return sameDate && sameOrchard;
            })
            .map(r => ({
              ...r,
              crateNo: Number(r.crateNo) || 0,
              weight: Number(r.weight) || 0,
              createdAt: Number(r.createdAt) || Date.now(),
              bagging: r.bagging || null,
              synced: true
            }));

          if (newFromServer.length > 0) {
            latestWState.logs = [...existingLocalLogs, ...newFromServer].sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0));
            writeJSON(WEIGH_KEY, latestWState);
            shouldNotifyUI = true;
          }
        }

        if (Array.isArray(data.finance)) {
          const currentFin = readJSON(FIN_KEY, []);
          const stillDeletedF = new Set(readJSON(DEL_FIN_KEY, []).map(String));
          const existingFinIds = new Set(currentFin.map(i => String(i.id)));

          const newFinFromServer = data.finance
            .filter(r => r.id && !existingFinIds.has(String(r.id)) && !stillDeletedF.has(String(r.id)))
            .map(r => ({
              ...r,
              amount: Number(r.amount) || 0,
              createdAt: Number(r.createdAt) || Date.now(),
              synced: true
            }));

          if (newFinFromServer.length > 0) {
            writeJSON(FIN_KEY, [...currentFin, ...newFinFromServer]);
            shouldNotifyUI = true;
          }
        }

        if (shouldNotifyUI) {
          window.dispatchEvent(new CustomEvent('suwan:synced'));
        }
        setStatusUI('● ออนไลน์ • ซิงค์แล้ว', 'online');
      }
    } catch (err) {
      console.error('Sync error:', err);
      setStatusUI('⚠️ ซิงค์ไม่สำเร็จ (แตะลองใหม่)', 'offline');
    } finally {
      isSyncing = false;
      window.SuwanSync.isSyncing = false;
    }
  }

  function schedulePush() {
    if (pushTimer) clearTimeout(pushTimer);
    pushTimer = setTimeout(() => {
      syncNow(true);
    }, 800);
  }

  window.SuwanSync = { isSyncing: false, syncNow, schedulePush, trackDelete };

  document.addEventListener('click', e => {
    if (e.target.closest('#syncStatusPill') || e.target.closest('#netBadge')) {
      if (!getActiveUrl()) promptUrlIfMissing();
      else syncNow(true);
    }
  });

  window.addEventListener('online', () => syncNow(true));
  window.addEventListener('offline', () => setStatusUI('● ออฟไลน์ (เก็บลงเครื่อง)', 'offline'));
  window.addEventListener('DOMContentLoaded', () => {
    syncNow(true);
    setInterval(() => {
      if (navigator.onLine && !document.hidden) syncNow(false);
    }, 45000);
  });
})();
