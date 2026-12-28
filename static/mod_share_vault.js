// === JC_V22_VAULT_HIGHLIGHTS_AND_CLOCKS ===
window.__jcReadVaultMeta = function() {
    try { return JSON.parse(localStorage.getItem('jc_vault_meta_v2') || '{}') || {}; } catch (e) { return {}; }
};
window.__jcWriteVaultMeta = function(map) {
    try {
        var keys = Object.keys(map || {});
        if (keys.length > 140) {
            keys.slice(0, keys.length - 140).forEach(function(k) { delete map[k]; });
        }
        localStorage.setItem('jc_vault_meta_v2', JSON.stringify(map));
    } catch (e) {}
};
window.__jcVaultPgnSig = function(pgn) {
    var raw = String(pgn || '')
        .replace(/\[[^\]]*\]/g, ' ')
        .replace(/\{[^}]*\}/g, ' ')
        .replace(/\([^)]*\)/g, ' ')
        .replace(/\$\d+/g, ' ')
        .replace(/\d+\.+/g, ' ')
        .replace(/(1-0|0-1|1\/2-1\/2|\*)/g, ' ')
        .replace(/[!?]+/g, ' ');
    var toks = raw.match(/(?:O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|[a-h][1-8](?:=[QRBN])?[+#]?)/g);
    if (!toks || toks.length < 2) return '';
    var norm = toks.join(' ');
    var h = 2166136261;
    for (var i = 0; i < norm.length; i++) {
        h ^= norm.charCodeAt(i);
        h = (h * 16777619) >>> 0;
    }
    return 'pgn_' + toks.length + '_' + h.toString(16);
};
window.__jcHasRealEngineAnalysis = function(summaryObj) {
    try {
        if (typeof gameHistory !== 'undefined' && Array.isArray(gameHistory) && gameHistory.length > 2) {
            var analyzedCount = 0;
            for (var i = 1; i < gameHistory.length; i++) {
                var r = gameHistory[i];
                if (r && ((r.evalDepth && r.evalDepth >= 6) || (r.bestMoveUci && r.bestMoveUci.length >= 4))) analyzedCount++;
            }
            if (analyzedCount >= Math.min(3, gameHistory.length - 1)) return true;
        }
        if (summaryObj && summaryObj.white && summaryObj.black) {
            if (Number(summaryObj.white.acpl || summaryObj.white.avg_cpl || 0) > 0 || Number(summaryObj.black.acpl || summaryObj.black.avg_cpl || 0) > 0) return true;
        }
    } catch (e) {}
    return false;
};
window.__jcSaveCurrentVaultHighlights = function(matchId, pgnStr, summaryObj, forceReal) {
    try {
        var sig = window.__jcVaultPgnSig(pgnStr);
        if (!sig && typeof gameHistory !== 'undefined' && Array.isArray(gameHistory) && gameHistory.length > 2) {
            sig = window.__jcVaultPgnSig(gameHistory.slice(1).map(function(r){ return (r && r.moveObj && r.moveObj.san) || ''; }).join(' '));
        }
        if (!sig) return;
        var isReal = Boolean(forceReal) || window.__jcHasRealEngineAnalysis(summaryObj);
        var map = window.__jcReadVaultMeta();
        var counts = { brilliant: 0, great: 0, blunder: 0 };
        var hasData = false;
        if (isReal && summaryObj && (summaryObj.white || summaryObj.black)) {
            var wc = (summaryObj.white && summaryObj.white.counts) || {};
            var bc = (summaryObj.black && summaryObj.black.counts) || {};
            var gm = (typeof gameMode !== 'undefined') ? String(gameMode) : 'pvb';
            var wName = (typeof getWhiteDisplayName === 'function') ? String(getWhiteDisplayName() || '') : '';
            var bName = (typeof getBlackDisplayName === 'function') ? String(getBlackDisplayName() || '') : '';
            var myProf = '';
            try { myProf = String(localStorage.getItem('jc_player_name') || localStorage.getItem('player_name') || 'Player'); } catch (e) {}
            var wIsUser = (wName.toLowerCase() === 'player' || (myProf && wName.toLowerCase() === myProf.toLowerCase()));
            var bIsUser = (bName.toLowerCase() === 'player' || (myProf && bName.toLowerCase() === myProf.toLowerCase()));
            var isHumanMatch = (gm === 'pvb' || gm === 'pvb_unrated') && (wIsUser !== bIsUser);
            if (isHumanMatch) {
                var mc = wIsUser ? wc : bc;
                counts.brilliant = (mc.brilliant || 0) + (mc.genius || 0);
                counts.great = mc.great || 0;
                counts.blunder = mc.blunder || 0;
            } else {
                counts.brilliant = (wc.brilliant || 0) + (bc.brilliant || 0) + (wc.genius || 0) + (bc.genius || 0);
                counts.great = (wc.great || 0) + (bc.great || 0);
                counts.blunder = (wc.blunder || 0) + (bc.blunder || 0);
            }
            hasData = true;
        }
        var clocks = [];
        if (typeof gameHistory !== 'undefined' && Array.isArray(gameHistory)) {
            for (var j = 0; j < gameHistory.length; j++) {
                var r = gameHistory[j];
                clocks.push((r && typeof r.wTime === 'number' && typeof r.bTime === 'number') ? [r.wTime, r.bTime] : null);
            }
        }
        var prev = map[sig] || {};
        map[sig] = {
            counts: hasData ? counts : (prev.verified ? prev.counts : null),
            verified: Boolean(hasData || prev.verified),
            clocks: clocks.some(Boolean) ? clocks : (prev.clocks || null),
            ts: Date.now()
        };
        window.__jcWriteVaultMeta(map);
    } catch (e) {}
};
window.__jcRenderVaultBadgeStrip = function(m) {
    try {
        var resL = String((m && m.result) || '').toLowerCase();
        if (resL.indexOf('progress') !== -1) return '';
        if (String(m && m.w_acc) === '100%' && String(m && m.b_acc) === '100%') return '';

        var sig = window.__jcVaultPgnSig(m && m.pgn);
        var map = window.__jcReadVaultMeta();
        var meta = (sig && map[sig]) || null;
        var c = (meta && meta.verified && meta.counts) ? meta.counts : null;
        if (!c && m && m.analysis && m.analysis.summary) {
            var sw = (m.analysis.summary.white && m.analysis.summary.white.counts) || {};
            var sb = (m.analysis.summary.black && m.analysis.summary.black.counts) || {};
            c = {
                brilliant: (sw.brilliant || 0) + (sb.brilliant || 0),
                great: (sw.great || 0) + (sb.great || 0),
                blunder: (sw.blunder || 0) + (sb.blunder || 0)
            };
        }
        if (!c) return '';

        var pills = [];
        if ((c.brilliant || 0) > 0) {
            pills.push('<span style="display:inline-flex;align-items:center;gap:4px;background:#162827;border:1px solid #1baca6;color:#7ef2ec;padding:2px 7px;border-radius:99px;font-size:11px;font-weight:800;"><span style="display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#1baca6;color:#fff;font-size:9.5px;font-weight:900;">!!</span> ' + c.brilliant + ' Brilliant</span>');
        }
        if ((c.great || 0) > 0) {
            pills.push('<span style="display:inline-flex;align-items:center;gap:4px;background:#192531;border:1px solid #5c8bb0;color:#9fd0fa;padding:2px 7px;border-radius:99px;font-size:11px;font-weight:800;"><span style="display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#5c8bb0;color:#fff;font-size:10px;font-weight:900;">!</span> ' + c.great + ' Great</span>');
        }
        if ((c.blunder || 0) > 0) {
            pills.push('<span style="display:inline-flex;align-items:center;gap:4px;background:#2e1717;border:1px solid #ca3431;color:#ff9b99;padding:2px 7px;border-radius:99px;font-size:11px;font-weight:800;"><span style="display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;border-radius:50%;background:#ca3431;color:#fff;font-size:9.5px;font-weight:900;">??</span> ' + c.blunder + ' Blunder</span>');
        }
        if (!pills.length) return '';
        return '<div class="jc-vault-hi-strip" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:5px 0 8px 0;">' + pills.join('') + '</div>';
    } catch (e) { return ''; }
};
window.__jcCleanVaultDisplayResult = function(m) {
    var raw = String((m && m.result) || 'Saved Match').trim();
    if (raw.toLowerCase() !== 'analyzed match') return raw;
    try {
        if (m && m.fen && typeof Chess === 'function') {
            var g = new Chess(m.fen);
            if (g.in_checkmate && g.in_checkmate()) return 'Checkmate!';
            if (g.in_stalemate && g.in_stalemate()) return 'Stalemate';
            if (g.in_draw && g.in_draw()) return 'Draw';
        }
        if (m && m.pgn) {
            if (/#/.test(m.pgn)) return 'Checkmate!';
            if (/1\/2-1\/2/.test(m.pgn)) return 'Draw';
        }
    } catch (e) {}
    return 'Finished';
};
window.__jcDedupeVaultMatches = function(list) {
    if (!Array.isArray(list)) return [];
    var seenPgns = new Set();
    var out = [];
    for (var i = 0; i < list.length; i++) {
        var x = list[i];
        if (!x) continue;
        var resL = String(x.result || '').toLowerCase();
        if (resL === 'analyzed match' && String(x.w_acc) === '100%' && String(x.b_acc) === '100%') continue;
        var sig = window.__jcVaultPgnSig(x.pgn);
        if (sig) {
            if (seenPgns.has(sig)) continue;
            seenPgns.add(sig);
        }
        out.push(x);
    }
    return out;
};
// === END_JC_V22_VAULT_HIGHLIGHTS_AND_CLOCKS ===







/* ============================================================================
   static/mod_share_vault.js (v431 - 32-bit PC & Older Browser Safe Vault)
   - Fixed older 32-bit browser CSS compatibility (replaced inset:0 with top/right/bottom/left)
   - Safe Clipboard Fallback when navigator.clipboard is unavailable (Pale Moon / Mypal / HTTP)
   - Full PGN Move History Replay & Clean Device-Scoped Vault
   - Direct PC PGN Saver (saves to saved_pgn_matches/ or Browser Downloads)
   ============================================================================ */

window.isSavingToCloud = false;
window.pendingCloudSave = null;
window.vaultMatchesById = {};

function vaultSafeCopy(text, successMsg) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        navigator.clipboard.writeText(text).then(function() {
            showAndroidToast(successMsg);
        }).catch(function() {
            vaultFallbackCopy(text, successMsg);
        });
    } else {
        vaultFallbackCopy(text, successMsg);
    }
}

function vaultFallbackCopy(text, successMsg) {
    try {
        let ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        showAndroidToast(successMsg);
    } catch (e) {
        prompt("Copy text:", text);
    }
}

let archiveRuntimeDeviceId = null;
function getOrCreateDeviceId() {
    if (archiveRuntimeDeviceId) return archiveRuntimeDeviceId;
    let id = null;
    try { id = localStorage.getItem('chess_device_id'); } catch (e) {}
    if (!id || !/^[A-Za-z0-9_-]{8,128}$/.test(id)) {
        if (window.crypto && typeof window.crypto.getRandomValues === 'function') {
            let bytes = new Uint8Array(16);
            window.crypto.getRandomValues(bytes);
            id = 'dev_' + Array.from(bytes, b => ('0' + b.toString(16)).slice(-2)).join('');
        } else {
            id = 'dev_' + Math.random().toString(36).slice(2) + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2);
        }
        try { localStorage.setItem('chess_device_id', id); } catch (e) {
            console.warn('Archive device identity cannot persist while browser storage is disabled.');
        }
    }
    archiveRuntimeDeviceId = id;
    return id;
}

function filterVaultMatchesForDevice(matches, deviceId = getOrCreateDeviceId()) {
    return Array.isArray(matches) ? matches.filter(m => m && typeof m === 'object' && m.device_id === deviceId) : [];
}

function writeDeviceVaultCache(matches) {
    let own = filterVaultMatchesForDevice(matches);
    try { localStorage.setItem('chess_vault_offline_matches', JSON.stringify(own)); } catch (e) {}
    return own;
}

function readDeviceVaultCache() {
    let raw, rows;
    try {
        raw = localStorage.getItem('chess_vault_offline_matches');
        rows = JSON.parse(raw || '[]');
    } catch (e) {
        try {
            if (raw) localStorage.setItem('chess_vault_corrupt_quarantine_v1', raw);
            writeDeviceVaultCache([]);
        } catch (ignored) {}
        return [];
    }
    let own = filterVaultMatchesForDevice(rows);
    let unowned = Array.isArray(rows) ? rows.filter(m => !m || m.device_id !== getOrCreateDeviceId()) : [rows];
    if (unowned.length) {
        try {
            let backup = JSON.parse(localStorage.getItem('chess_vault_legacy_quarantine_v1') || '[]');
            if (!Array.isArray(backup)) backup = [backup];
            let seen = new Set(backup.map(m => JSON.stringify(m)));
            unowned.forEach(m => { let sig = JSON.stringify(m); if (!seen.has(sig)) { backup.push(m); seen.add(sig); } });
            localStorage.setItem('chess_vault_legacy_quarantine_v1', JSON.stringify(backup));
        } catch (e) {}
        writeDeviceVaultCache(own);
    }
    return own;
}

function cacheDeviceVaultResponse(matches) {
    let remote = filterVaultMatchesForDevice(matches);
    let pending = readDeviceVaultCache().filter(m => m._vault_pending_sync || String(m.id || '').startsWith('offline_'));
    let ids = new Set(pending.map(m => String(m.id)));
    let pgns = new Set(pending.map(m => (m.pgn || '').trim()).filter(pgn => pgn.length > 10));
    return writeDeviceVaultCache(pending.concat(remote.filter(m => !ids.has(String(m.id)) && !pgns.has((m.pgn || '').trim()))));
}

function getDeviceOwnedActiveMatchId() {
    let devId = getOrCreateDeviceId();
    try {
        let id = localStorage.getItem('chess_current_db_id');
        let owner = localStorage.getItem('chess_current_db_device_id');
        if (id && (owner === devId || readDeviceVaultCache().some(m => String(m.id) === String(id)))) {
            localStorage.setItem('chess_current_db_device_id', devId);
            return id;
        }
        localStorage.removeItem('chess_current_db_id');
        localStorage.removeItem('chess_current_db_device_id');
    } catch (e) {}
    return null;
}

getOrCreateDeviceId();
readDeviceVaultCache();

$.ajaxPrefilter(function(options) {
    let url;
    try { url = new URL(options.url, window.location.href); } catch (e) { return; }
    if (url.origin !== window.location.origin || ![
        '/get_matches', '/save_match', '/delete_match', '/delete_all_matches', '/api/export_all_pgn'
    ].includes(url.pathname)) return;
    let deviceId = getOrCreateDeviceId();
    url.searchParams.delete('device_id');
    options.url = url.href;
    if (typeof FormData !== 'undefined' && options.data instanceof FormData) {
        options.data.set('device_id', deviceId);
    } else if (typeof options.data === 'object' && options.data !== null) {
        options.data.device_id = deviceId;
    } else {
        let fields = new URLSearchParams(options.data || '');
        fields.set('device_id', deviceId);
        options.data = fields.toString();
    }
});

window.currentActiveMatchDbId = getDeviceOwnedActiveMatchId();

function getUserDeviceFormattedDate() {
    let now = new Date();
    let datePart = now.toLocaleDateString(undefined, {
        day: '2-digit',
        month: 'short',
        year: 'numeric'
    });
    let timePart = now.toLocaleTimeString(undefined, {
        hour: '2-digit',
        minute: '2-digit',
        hour12: true
    });
    return `${datePart} • ${timePart}`;
}

// ============================================================================
// BOTTOM TOAST NOTIFICATION
// ============================================================================
function showAndroidToast(message) {
    if (window.AndroidBridge && window.AndroidBridge.savePgnNative) return;

    let existing = document.getElementById('android-toast-pill');
    if (existing) existing.remove();

    let toast = document.createElement('div');
    toast.id = 'android-toast-pill';
    toast.style.cssText = `
        position: fixed !important;
        bottom: 34px !important;
        left: 50% !important;
        transform: translateX(-50%) translateY(20px) !important;
        background: #232429 !important;
        color: #ffffff !important;
        padding: 10px 20px !important;
        border-radius: 28px !important;
        border: 1px solid #3e404a !important;
        box-shadow: 0 4px 12px rgba(0,0,0,0.6) !important;
        font-size: 13px !important;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif !important;
        font-weight: 500 !important;
        z-index: 99999999 !important;
        pointer-events: none !important;
        opacity: 0 !important;
        transition: opacity 0.2s ease-out, transform 0.2s ease-out !important;
        max-width: 86vw !important;
        text-align: center !important;
        white-space: nowrap !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
    `;
    toast.innerText = message;
    document.body.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '1';
        toast.style.transform = 'translateX(-50%) translateY(0)';
    }, 20);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(-50%) translateY(16px)';
        setTimeout(() => toast.remove(), 220);
    }, 2600);
}

window.buildBrandedPGN = function() {
    let wName = (typeof getWhiteDisplayName === 'function') ? getWhiteDisplayName() : 'White';
    let bName = (typeof getBlackDisplayName === 'function') ? getBlackDisplayName() : 'Black';
    let wAcc = (typeof getTextSafe === 'function') ? getTextSafe('white-acc-text', '100%') : '100%';
    let bAcc = (typeof getTextSafe === 'function') ? getTextSafe('black-acc-text', '100%') : '100%';
    let opening = (typeof getTextSafe === 'function') ? getTextSafe('opening-bar', 'Standard Opening') : 'Standard Opening';
    let dateStr = new Date().toISOString().slice(0, 10).replace(/-/g, '.');

    let resCode = "*";
    if (typeof game !== 'undefined' && game.in_checkmate && game.in_checkmate()) {
        resCode = (game.turn() === 'w') ? "0-1" : "1-0";
    } else if (typeof game !== 'undefined' && game.in_draw && game.in_draw()) {
        resCode = "1/2-1/2";
    } else if (typeof matchEnded !== 'undefined' && matchEnded && typeof gameEndEffect !== 'undefined' && gameEndEffect) {
        if (gameEndEffect.winner === 'w') resCode = "1-0";
        else if (gameEndEffect.winner === 'b') resCode = "0-1";
        else if (gameEndEffect.winner === 'draw') resCode = "1/2-1/2";
    }

    let movesText = "";
    if (typeof gameHistory !== 'undefined' && Array.isArray(gameHistory)) {
        for (let i = 1; i < gameHistory.length; i++) {
            let rec = gameHistory[i];
            if (!rec || !rec.moveObj) continue;
            if (i % 2 === 1) movesText += `${Math.ceil(i / 2)}. ${rec.moveObj.san} `;
            else movesText += `${rec.moveObj.san} `;
        }
    }
    if (!movesText.trim() && typeof game !== 'undefined' && game.pgn) {
        movesText = game.pgn() || "";
    }

    let startFen = (typeof gameHistory !== 'undefined' && gameHistory[0]) ? gameHistory[0].fen : (typeof game !== 'undefined' ? game.fen() : "");
    let headers = [
        `[Event "Chess AI Pro Match"]`,
        `[Site "Chess AI Pro • Offline PC"]`,
        `[Date "${dateStr}"]`,
        `[White "${wName}"]`,
        `[Black "${bName}"]`,
        `[Result "${resCode}"]`,
        `[Opening "${opening}"]`,
        `[WhiteAccuracy "${wAcc}"]`,
        `[BlackAccuracy "${bAcc}"]`,
        `[FEN "${startFen}"]`
    ].join('\n');

    return `${headers}\n\n${movesText.trim()} ${resCode}`.trim();
};

// ============================================================================
// 1. DIRECT PC / DEVICE STORAGE SINGLE PGN SAVER
// ============================================================================
window.saveSingleMatchPGN = function() {
    let pgnText = window.buildBrandedPGN ? window.buildBrandedPGN() : (typeof game !== 'undefined' ? game.pgn() : "");
    if (!pgnText || !pgnText.trim()) {
        showAndroidToast("⚠ No PGN moves recorded to save!");
        return;
    }

    let w = ((typeof getWhiteDisplayName === 'function') ? getWhiteDisplayName() : 'White').replace(/[^a-zA-Z0-9]/g, '_');
    let b = ((typeof getBlackDisplayName === 'function') ? getBlackDisplayName() : 'Black').replace(/[^a-zA-Z0-9]/g, '_');
    let timeStamp = new Date().toISOString().slice(0, 10).replace(/-/g, '') + "_" + Date.now().toString().slice(-4);
    let fileName = `Match_${w}_vs_${b}_${timeStamp}.pgn`;

    if (window.AndroidBridge && window.AndroidBridge.savePgnNative) {
        window.AndroidBridge.savePgnNative(pgnText, fileName, false);
        return;
    }
    if (window.Android && window.Android.savePgnNative) {
        window.Android.savePgnNative(pgnText, fileName, false);
        return;
    }

    $.post('/save_to_device_storage', { pgn: pgnText, filename: fileName }, function(res) {
        if (res && res.status === 'success') {
            showAndroidToast(`💾 Saved: ${fileName}`);
        } else {
            triggerBrowserFileDownload(pgnText, fileName);
            showAndroidToast(`💾 Downloaded: ${fileName}`);
        }
    }).fail(function() {
        triggerBrowserFileDownload(pgnText, fileName);
        showAndroidToast(`💾 Downloaded: ${fileName}`);
    });
};

window.saveVaultMatchPGN = function(id) {
    let match = (window.vaultMatchesById && window.vaultMatchesById[id]) ? window.vaultMatchesById[id] : null;
    window.currentActiveMatchDbId = id || window.currentActiveMatchDbId;
    window.currentLoadedVaultResult = (match && match.result && String(match.result).toLowerCase() !== 'analyzed match') ? match.result : '';
    let pgnText = (match && match.pgn) ? match.pgn : "";
    if (!pgnText) {
        window.saveSingleMatchPGN();
        return;
    }

    let w = (match.white || 'White').replace(/[^a-zA-Z0-9]/g, '_');
    let b = (match.black || 'Black').replace(/[^a-zA-Z0-9]/g, '_');
    let timeStamp = new Date().toISOString().slice(0, 10).replace(/-/g, '') + "_" + Date.now().toString().slice(-4);
    let fileName = `Match_${w}_vs_${b}_${timeStamp}.pgn`;

    if (window.AndroidBridge && window.AndroidBridge.savePgnNative) {
        window.AndroidBridge.savePgnNative(pgnText, fileName, false);
        return;
    }
    if (window.Android && window.Android.savePgnNative) {
        window.Android.savePgnNative(pgnText, fileName, false);
        return;
    }

    $.post('/save_to_device_storage', { pgn: pgnText, filename: fileName }, function(res) {
        if (res && res.status === 'success') {
            showAndroidToast(`💾 Saved: ${fileName}`);
        } else {
            triggerBrowserFileDownload(pgnText, fileName);
            showAndroidToast(`💾 Downloaded: ${fileName}`);
        }
    }).fail(function() {
        triggerBrowserFileDownload(pgnText, fileName);
        showAndroidToast(`💾 Downloaded: ${fileName}`);
    });
};

window.downloadCurrentPGN = window.saveSingleMatchPGN;
window.downloadCurrentMatchPGN = window.saveSingleMatchPGN;
window.downloadMatchPGN = window.saveSingleMatchPGN;
window.downloadPGN = window.saveSingleMatchPGN;
window.saveMatchPGN = window.saveSingleMatchPGN;

// ============================================================================
// 2. MASTER MULTI-PGN EXPORTER (ALL GAMES IN 1 FILE)
// ============================================================================
window.exportAllMatchesMultiPGN = function() {
    let devId = getOrCreateDeviceId();
    $.get('/get_matches', { device_id: devId }, function(data) {
        let matches = filterVaultMatchesForDevice(data && data.matches, devId);
        let pgnCollection = [];

        if (matches.length > 0) {
            matches.forEach((m, idx) => {
                let mPgn = (m && m.pgn) ? m.pgn.trim() : "";
                if (mPgn) {
                    if (!mPgn.includes("[Event ")) {
                        mPgn = `[Event "Match ${idx + 1}"]\n[Site "Chess AI Pro Archive"]\n[White "${m.white || 'Player'}"]\n[Black "${m.black || 'Stockfish'}"]\n[Result "${m.result || '*'}"]\n\n${mPgn}`;
                    }
                    if (!pgnCollection.includes(mPgn)) {
                        pgnCollection.push(mPgn);
                    }
                }
            });
        }

        let currentPgn = window.buildBrandedPGN ? window.buildBrandedPGN() : "";
        if (currentPgn && currentPgn.trim() && !pgnCollection.includes(currentPgn.trim())) {
            pgnCollection.push(currentPgn.trim());
        }

        let fullMasterPgn = pgnCollection.join('\n\n\n');
        if (!fullMasterPgn.trim()) {
            fullMasterPgn = currentPgn || "[Event \"Casual Match\"]\n\n1. e4 *";
        }

        let timeStamp = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        let fileName = `Master_All_Matches_${timeStamp}.pgn`;

        if (window.AndroidBridge && window.AndroidBridge.savePgnNative) {
            window.AndroidBridge.savePgnNative(fullMasterPgn, fileName, true);
            return;
        }
        if (window.Android && window.Android.savePgnNative) {
            window.Android.savePgnNative(fullMasterPgn, fileName, true);
            return;
        }

        $.post('/save_to_device_storage', { pgn: fullMasterPgn, filename: fileName }, function(res) {
            if (res && res.status === 'success') {
                showAndroidToast(`📚 Master PGN saved (${pgnCollection.length} matches)`);
            } else {
                triggerBrowserFileDownload(fullMasterPgn, fileName);
                showAndroidToast(`📚 Master PGN downloaded (${pgnCollection.length} matches)`);
            }
        }).fail(function() {
            triggerBrowserFileDownload(fullMasterPgn, fileName);
            showAndroidToast(`📚 Master PGN downloaded (${pgnCollection.length} matches)`);
        });
    }).fail(function() {
        let cur = window.buildBrandedPGN ? window.buildBrandedPGN() : "";
        let timeStamp = new Date().toISOString().slice(0, 10).replace(/-/g, '');
        let fileName = `Master_All_Matches_${timeStamp}.pgn`;
        if (window.AndroidBridge && window.AndroidBridge.savePgnNative) {
            window.AndroidBridge.savePgnNative(cur, fileName, true);
        } else {
            triggerBrowserFileDownload(cur, fileName);
        }
    });
};

function triggerBrowserFileDownload(text, filename) {
    try {
        let blob = new Blob([text], { type: 'application/x-chess-pgn;charset=utf-8' });
        let link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        setTimeout(() => {
            document.body.removeChild(link);
            URL.revokeObjectURL(link.href);
        }, 500);
    } catch (e) {
        let link = document.createElement('a');
        link.href = 'data:text/plain;charset=utf-8,' + encodeURIComponent(text);
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        setTimeout(() => document.body.removeChild(link), 500);
    }
}

$(document).on('click', '#btn-download-pgn, #modal-download-pgn-btn, [id*="download-pgn"], button:contains("Download Current Match PGN"), button:contains("💾 Download Current Match PGN")', function(e) {
    e.preventDefault();
    e.stopPropagation();
    window.saveSingleMatchPGN();
});

window.openShareModal = function() {
    try { window.history.pushState({ modalOpen: true }, ""); } catch (e) {}
    if (window.updateAccuracySummary) window.updateAccuracySummary();
    let box = (typeof safeEl === 'function') ? safeEl('branded-pgn-box') : document.getElementById('branded-pgn-box');
    if (box) box.value = window.buildBrandedPGN();
    if (typeof safeDisplay === 'function') safeDisplay('share-modal', 'flex');
    else $('#share-modal').css('display', 'flex');
};

window.copyBrandedPGN = function() {
    let box = (typeof safeEl === 'function') ? safeEl('branded-pgn-box') : document.getElementById('branded-pgn-box');
    if (!box) return;
    box.select();
    vaultSafeCopy(box.value, "📋 PGN copied to clipboard");
};

window.shareBrandedGameNative = function() {
    let pgn = window.buildBrandedPGN();
    if (navigator.share) {
        navigator.share({ title: 'Chess AI Pro Match PGN', text: pgn }).catch(() => {});
    } else {
        copyBrandedPGN();
    }
};

window.copyCurrentFEN = function() {
    let fen = (typeof historyIndex !== 'undefined' && historyIndex >= 0 && typeof gameHistory !== 'undefined' && gameHistory[historyIndex]) ? gameHistory[historyIndex].fen : (typeof game !== 'undefined' ? game.fen() : "");
    vaultSafeCopy(fen, "📋 FEN copied to clipboard");
};

window.openMatchVaultModal = function() {
    try { window.history.pushState({ modalOpen: true }, ""); } catch (e) {}
    setupVaultThreeDotMenu();
    window.refreshMatchVaultList();
    if (typeof safeDisplay === 'function') safeDisplay('vault-modal', 'flex');
    else $('#vault-modal').css('display', 'flex');
};

// ============================================================================
// IN-APP CONFIRMATION DIALOG (OLDER 32-BIT BROWSER SAFE: NO inset:0)
// ============================================================================
function showInAppConfirmDialog(title, message, onConfirm) {
    let existing = document.getElementById('vault-custom-confirm-modal');
    if (existing) existing.remove();

    let overlay = document.createElement('div');
    overlay.id = 'vault-custom-confirm-modal';
    overlay.style.cssText = 'position:fixed;top:0;right:0;bottom:0;left:0;background:rgba(0,0,0,0.85);z-index:99999999;display:flex;align-items:center;justify-content:center;padding:18px;';
    overlay.innerHTML = `
        <div style="background:#1b1c20;border:1px solid #da3633;border-radius:12px;padding:22px;max-width:320px;width:100%;text-align:center;box-shadow:0 6px 20px rgba(0,0,0,0.85);">
            <div style="font-size:16px;font-weight:bold;color:#ff6b6b;margin-bottom:8px;">${title}</div>
            <div style="font-size:13px;color:#ccc;margin-bottom:20px;line-height:1.5;">${message}</div>
            <div style="display:flex;gap:10px;justify-content:center;">
                <button id="v-confirm-cancel" style="flex:1;background:#33343a;color:#eee;border:none;padding:10px;border-radius:6px;font-weight:bold;cursor:pointer;">Cancel</button>
                <button id="v-confirm-ok" style="flex:1;background:#da3633;color:#fff;border:none;padding:10px;border-radius:6px;font-weight:bold;cursor:pointer;">Delete</button>
            </div>
        </div>
    `;
    document.body.appendChild(overlay);

    overlay.querySelector('#v-confirm-cancel').onclick = () => overlay.remove();
    overlay.querySelector('#v-confirm-ok').onclick = () => {
        overlay.remove();
        onConfirm();
    };
}

// ============================================================================
// THREE-DOT (⋮) MENU INJECTION
// ============================================================================
function setupVaultThreeDotMenu() {
    if ($('#vault-threedot-wrap').length) return;

    let refreshBtn = $('#vault-modal button:contains("↻"), .vault-refresh-btn');
    if (!refreshBtn.length) {
        refreshBtn = $('#vault-modal').find('button').filter(function() {
            return $(this).text().trim() === '↻';
        });
    }

    let targetContainer = null;
    if (refreshBtn.length) {
        targetContainer = refreshBtn.parent();
    } else {
        let saveBtn = $('button:contains("Save Current Game")');
        if (saveBtn.length) targetContainer = saveBtn.parent();
    }

    if (targetContainer && targetContainer.length) {
        let menuHtml = `
        <div id="vault-threedot-wrap" style="position:relative; display:inline-block; margin-left:6px; vertical-align:middle;">
            <button id="vault-threedot-btn" onclick="window.toggleVaultDropdown(event)" style="background:#2a2b2e; color:#eee; border:1px solid #444; border-radius:6px; width:40px; height:40px; font-size:20px; cursor:pointer; font-weight:bold; display:flex; align-items:center; justify-content:center;">
                ⋮
            </button>
            <div id="vault-dropdown-menu" style="display:none; position:absolute; right:0; top:46px; background:#1c1d21; border:1px solid #da3633; border-radius:8px; box-shadow:0 6px 16px rgba(0,0,0,0.85); z-index:999999; min-width:220px; overflow:hidden;">
                <div onclick="window.triggerDeleteAllHistoryAction()" style="color:#ff6b6b; padding:12px 16px; font-size:13px; font-weight:bold; cursor:pointer; display:flex; align-items:center; gap:8px;" onmouseover="this.style.background='#2d1517'" onmouseout="this.style.background='transparent'">
                    🗑 Delete All Game History
                </div>
            </div>
        </div>`;
        targetContainer.append(menuHtml);

        document.addEventListener('click', function(e) {
            if (!$(e.target).closest('#vault-threedot-wrap').length) {
                $('#vault-dropdown-menu').hide();
            }
        });
    }
}

window.toggleVaultDropdown = function(e) {
    if (e) e.stopPropagation();
    $('#vault-dropdown-menu').toggle();
};

window.triggerDeleteAllHistoryAction = function() {
    $('#vault-dropdown-menu').hide();
    let devId = getOrCreateDeviceId();
    showInAppConfirmDialog(
        "Delete All Games?",
        "Are you sure you want to permanently clear your entire game history on this device?",
        function() {
            $.post('/delete_all_matches', { device_id: devId }, function() {
                window.currentActiveMatchDbId = null;
                localStorage.removeItem('chess_current_db_id');
                localStorage.removeItem('chess_current_db_device_id');
                localStorage.removeItem('chess_active_match');
                localStorage.removeItem('chess_vault_offline_matches');
                localStorage.removeItem('saved_games_list');
                window.refreshMatchVaultList();
                showAndroidToast("🗑 Game history deleted for this device");
            });
        }
    );
};

// ============================================================================
// ARCHIVE MATCH LIST RENDERER (WITH FULL PGN REPLAY SUPPORT)
// ============================================================================
function renderVaultCards(matches, container) {
    matches = filterVaultMatchesForDevice(matches);
    container.empty();
    window.vaultMatchesById = {};

    if (!matches || matches.length === 0) {
        container.html('<div style="text-align:center;padding:34px;color:#777;">No saved games in your archive yet.</div>');
        return;
    }

    let finishedSignatures = new Set();
    matches.forEach(m => {
        if (m && m.id) window.vaultMatchesById[m.id] = m;
        let res = (m.result || "").toString().toLowerCase();
        if (!res.includes("progress")) {
            finishedSignatures.add(`${m.white}_${m.black}`);
        }
    });

    let cleanList = matches.filter(m => {
        let res = (m.result || "").toString().toLowerCase();
        let sig = `${m.white}_${m.black}`;
        return !(res.includes("progress") && finishedSignatures.has(sig));
    });

    cleanList = window.__jcDedupeVaultMatches(cleanList);
    cleanList.forEach(m => {
        let resultLower = (m.result || "").toString().toLowerCase();
        let isExplicitOver = resultLower.includes("checkmate") || resultLower.includes("resign") || resultLower.includes("time") || resultLower.includes("draw") || resultLower.includes("stalemate") || resultLower.includes("repetition") || resultLower.includes("1-0") || resultLower.includes("0-1") || resultLower.includes("1/2") || resultLower.includes("finished") || resultLower.includes("saved") || resultLower.includes("analyzed");
        let isFenGameOver = false;
        try {
            if (m.fen && typeof Chess === 'function') {
                let _chkG = new Chess(m.fen);
                isFenGameOver = Boolean(_chkG.game_over && _chkG.game_over());
            }
        } catch (e) {}
        let isInProgress = resultLower.includes("in progress") || resultLower.includes("progress") || (!isExplicitOver && !isFenGameOver);
        let actionBtnText = isInProgress ? "▶ Resume" : "▶ Replay";
        let actionBtnColor = isInProgress ? "#2ea043" : "#81b64c";

        let moveCount = "1 move";
        if (m.pgn) {
            let moveTokens = m.pgn.replace(/\[.*?\]/g, '').replace(/\{.*?\}/g, '').trim().split(/\s+/).filter(Boolean);
            let turns = moveTokens.filter(t => !t.includes('.') && !t.includes('-') && t !== '*');
            if (turns.length > 0) moveCount = `${Math.ceil(turns.length / 2)} moves`;
        } else if (m.fen) {
            let parts = m.fen.split(' ');
            if (parts.length >= 6) {
                let fullMoves = parseInt(parts[5]);
                if (!isNaN(fullMoves) && fullMoves > 0) moveCount = `${fullMoves} moves`;
            }
        }

        let itemHtml = `
        <div class="vault-card" style="background:#1e1e1e;border:1px solid #333;border-radius:8px;padding:12px;margin-bottom:10px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <div style="font-weight:bold;color:#eee;">♔ ${m.white} <span style="color:#777;font-size:12px;">vs</span> ♚ ${m.black}</div>
                <span style="font-size:11px;background:#2a2b2e;padding:2px 8px;border-radius:4px;color:${isInProgress ? '#e3b341' : '#81b64c'};">${window.__jcCleanVaultDisplayResult(m)}</span>
            </div>
            <div style="font-size:11px;color:#888;margin:5px 0;">
                <span style="color:#81b64c;">${m.opening || 'Standard'}</span> • ${moveCount} • ${m.date}
            </div>
            <div style="display:flex;gap:6px;margin-bottom:8px;">
                <span style="font-size:11px;background:#26272b;color:#ccc;padding:2px 6px;border-radius:4px;">White Acc: <b>${m.w_acc || '--%'}</b></span>
                <span style="font-size:11px;background:#26272b;color:#ccc;padding:2px 6px;border-radius:4px;">Black Acc: <b>${m.b_acc || '--%'}</b></span>
            </div>
            ${window.__jcRenderVaultBadgeStrip(m)}
            <div style="display:flex;gap:6px;">
                <button onclick="window.loadVaultMatch('${m.id}', '${m.fen || ''}', ${isInProgress}, '${m.white || ''}', '${m.black || ''}')" style="flex:1.2;background:${actionBtnColor};color:#fff;border:none;padding:7px;border-radius:4px;font-weight:bold;cursor:pointer;">${actionBtnText}</button>
                <button onclick="window.viewVaultMatchReport('${m.id}')" style="flex:1;background:#2b5278;color:#fff;border:none;padding:7px;border-radius:4px;font-weight:bold;cursor:pointer;">📊 Report</button>
                <button onclick="window.saveVaultMatchPGN('${m.id}')" style="flex:1;background:#3a3b40;color:#ddd;border:none;padding:7px;border-radius:4px;font-weight:bold;cursor:pointer;">💾 PGN</button>
                <button onclick="window.deleteSingleMatch('${m.id}')" style="background:#da3633;color:#fff;border:none;padding:7px 12px;border-radius:4px;cursor:pointer;font-weight:bold;">✕</button>
            </div>
        </div>`;
        container.append(itemHtml);
    });
}

window.refreshMatchVaultList = function() {
    let container = $('#vault-matches-list');
    if (!container.length) container = $('#vault-list');
    if (!container.length) {
        container = $('#vault-modal .modal-body, .vault-modal-content, .archive-container');
    }
    if (!container.length) return;

    let cachedNow = [];
    try { cachedNow = readDeviceVaultCache(); } catch (e) {}
    if (cachedNow && cachedNow.length > 0) {
        renderVaultCards(cachedNow, container);
    } else {
        container.html('<div style="text-align:center;padding:24px;color:#aaa;">Loading Games Archive...</div>');
    }

    let devId = getOrCreateDeviceId();
    $.ajax({
        url: '/get_matches',
        method: 'GET',
        data: { device_id: devId, _t: Date.now() },
        timeout: 5000,
        success: function(data) {
            let matches = cacheDeviceVaultResponse(data && data.matches);
            try { writeDeviceVaultCache(matches); } catch(e) {}
            renderVaultCards(matches, container);
        },
        error: function() {
            let localMatches = [];
            try { localMatches = readDeviceVaultCache(); } catch(e) {}
            renderVaultCards(localMatches, container);
        }
    });
};

window.viewVaultMatchReport = function(idOrPgn) {
    let match = (window.vaultMatchesById && window.vaultMatchesById[idOrPgn]) ? window.vaultMatchesById[idOrPgn] : null;
    if (match) {
        window.loadVaultMatch(match.id, match.fen || '', false, match.white || 'White', match.black || 'Black');
        setTimeout(function() {
            if (typeof window.openDeepReport === 'function') window.openDeepReport();
            else {
                let km = document.getElementById('kundli-modal');
                if (km) km.style.display = 'flex';
            }
        }, 120);
        return;
    }
    let rawPgn = decodeURIComponent(idOrPgn || "");
    if (!rawPgn) return;
    if (typeof window.injectPgnAnalyzerBox === 'function') window.injectPgnAnalyzerBox();
    let km = document.getElementById('kundli-modal');
    if (km) km.style.display = 'flex';
    let inp = document.getElementById('jc-pgn-import-input');
    if (inp) { inp.value = rawPgn; if (typeof window.loadAndAnalyzePastedPGN === 'function') window.loadAndAnalyzePastedPGN(); }
};

window.copySingleVaultPgn = function(encodedPgn) {
    let rawPgn = decodeURIComponent(encodedPgn || "");
    if (!rawPgn) return;
    vaultSafeCopy(rawPgn, "📋 PGN copied to clipboard");
};

// ============================================================================
// LOAD MATCH WITH FULL MOVE HISTORY
// ============================================================================
window.loadVaultMatch = function(id, fen, isResume, whiteName, blackName) {
    let match = (window.vaultMatchesById && window.vaultMatchesById[id]) ? window.vaultMatchesById[id] : null;
    if (!match) {
        try {
            let local = readDeviceVaultCache();
            match = local.find(m => String(m.id) === String(id));
        } catch(e) {}
    }

    if (typeof closeModal === 'function') closeModal('vault-modal');
    else $('#vault-modal').hide();

    let pgnData = (match && match.pgn) ? match.pgn : "";
    let finalFen = (match && match.fen) ? match.fen : (fen || "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
    let white = (match && match.white) ? match.white : (whiteName || "White");
    let black = (match && match.black) ? match.black : (blackName || "Black");

    if (typeof stopAllActiveMatchProcesses === 'function') stopAllActiveMatchProcesses();
    window.activeGameEndStatus = null;
    if (typeof window.clearKingEndEffects === 'function') window.clearKingEndEffects();

    let tempGame = new Chess();
    let pgnLoaded = false;
    if (pgnData && pgnData.trim().length > 0) {
        try {
            pgnLoaded = tempGame.load_pgn(pgnData);
        } catch(e) {
            pgnLoaded = false;
        }
        if (!pgnLoaded || tempGame.history().length === 0) {
            try {
                let movesOnly = pgnData.replace(/\[.*?\]/g, '').replace(/\{.*?\}/g, '').replace(/\d+\.+/g, '').replace(/(1-0|0-1|1\/2-1\/2|\*)/g, '').trim();
                let tokens = movesOnly.split(/\s+/).filter(Boolean);
                let fallbackG = new Chess();
                tokens.forEach(tok => fallbackG.move(tok, { sloppy: true }));
                if (fallbackG.history().length > 0) {
                    tempGame = fallbackG;
                    pgnLoaded = true;
                }
            } catch(e) {}
        }
    }

    if (pgnLoaded && tempGame.history().length > 0) {
        let moves = tempGame.history({ verbose: true });
        let replayG = new Chess();
        let newHistory = [{
            fen: replayG.fen(),
            move: null,
            moveObj: null,
            soundType: 'move',
            evalScore: 50.0,
            evalText: "0.0",
            cp: 0,
            bestMoveUci: "",
            bestMoveSan: ""
        }];

        moves.forEach(function(mv) {
            let res = replayG.move(mv);
            if (!res) return;
            let sType = (typeof detectMoveSoundType === 'function') ? detectMoveSoundType(replayG, res) : (res.captured ? 'capture' : (res.san && res.san.includes('+') ? 'check' : 'move'));
            newHistory.push({
                fen: replayG.fen(),
                move: { from: res.from, to: res.to },
                moveObj: res,
                soundType: sType,
                evalScore: 50.0,
                evalText: "0.0",
                cp: 0,
                bestMoveUci: "",
                bestMoveSan: ""
            });
        });

        game = replayG;
        gameHistory = newHistory;
        historyIndex = isResume ? (newHistory.length - 1) : 0;
    } else {
        game.load(finalFen);
        gameHistory = [{
            fen: game.fen(),
            move: null,
            moveObj: null,
            soundType: 'move',
            evalScore: 50.0,
            evalText: "0.0",
            cp: 0,
            bestMoveUci: "",
            bestMoveSan: ""
        }];
        historyIndex = 0;
    }

    window.activeWhiteDisplayName = white;
    window.activeBlackDisplayName = black;
    if (typeof safeText === 'function') {
        safeText('bottom-player-name', white);
        safeText('bottom-player-label', 'White');
        safeText('top-player-name', black);
        safeText('top-player-label', 'Black');
    }

    selectedSquare = null;
    currentLegalMoves = [];
    premoveQueue = [];

    if (isResume) {
        window.currentActiveMatchDbId = id;
        localStorage.setItem('chess_current_db_id', id);
        localStorage.setItem('chess_current_db_device_id', getOrCreateDeviceId());
        if (typeof matchEnded !== 'undefined') matchEnded = false;
        if (typeof isAnalysisBranchMode !== 'undefined') isAnalysisBranchMode = false;

        let detected = window._jcDetectMatchBotAndSide ? window._jcDetectMatchBotAndSide(white, black) : { mode: 'pvb', humanColor: 'w', bot: null };
        if (typeof gameMode !== 'undefined') gameMode = detected.mode;
        window.gameMode = detected.mode;
        if (detected.mode === 'pvb') {
            if (typeof playerColor !== 'undefined') playerColor = detected.humanColor;
            window.playerColor = detected.humanColor;
            if (typeof currentBoardOrientation !== 'undefined') currentBoardOrientation = detected.humanColor;
            window.currentBoardOrientation = detected.humanColor;
            if (detected.bot && window.ChessisState) {
                window.ChessisState.activeBotId = detected.bot.id;
                window.ChessisState.selectedBotId = detected.bot.id;
                try {
                    localStorage.setItem('chessis_v4_active_bot', detected.bot.id);
                    localStorage.setItem('chessis_v4_selected_bot', detected.bot.id);
                } catch (e) {}
                if (typeof currentBlackElo !== 'undefined') currentBlackElo = String(detected.bot.elo);
            }
        }

        if (typeof window.syncChessisOpponentBar === 'function') window.syncChessisOpponentBar();
        if (typeof renderBoard === 'function') renderBoard();
        if (typeof updateEvalBar === 'function') updateEvalBar(historyIndex);
        if (typeof updateMaterial === 'function') updateMaterial(game.fen());
        if (typeof updateStatus === 'function') updateStatus();
        if (typeof startTimer === 'function') startTimer();
        $('#status').text("Resumed match from archive.");

        if (detected.mode === 'pvb' && typeof game !== 'undefined' && !game.game_over() && game.turn() !== detected.humanColor) {
            if (typeof makeAiMove === 'function') setTimeout(makeAiMove, 350);
        }
    } else {
        window.lastSavedVaultMatchId = id;
        window.gameMode = 'archive';
        try { gameMode = 'archive'; } catch (e) {}
        window._jcLockedGameOpening = (match && match.opening) ? match.opening : '';
        if (typeof matchEnded !== 'undefined') matchEnded = true;
        if (typeof isAnalysisBranchMode !== 'undefined') isAnalysisBranchMode = true;
        if (typeof stopAllActiveMatchProcesses === 'function') stopAllActiveMatchProcesses();
        ['top-bot-pills', 'bottom-bot-pills', 'live-player-elo-pill', 'top-bot-avatar', 'bottom-bot-avatar'].forEach(function(pid) {
            let el = document.getElementById(pid); if (el) el.style.display = 'none';
        });
        if (match && match.opening) {
            let opEl = document.getElementById('opening-bar');
            if (opEl) opEl.innerText = match.opening;
        }
        if (pgnData && typeof window.jcApplyPgnClocksToHistory === 'function') {
            window.jcApplyPgnClocksToHistory(pgnData);
        }
        if (match && match.analysis_json) {
            try {
                let parsedAn = (typeof match.analysis_json === 'string') ? JSON.parse(match.analysis_json) : match.analysis_json;
                if (parsedAn && Array.isArray(parsedAn.moves)) {
                    for (let ai = 0; ai < parsedAn.moves.length && ai < gameHistory.length; ai++) {
                        let sm = parsedAn.moves[ai];
                        if (!sm) continue;
                        if (sm.cp !== undefined) gameHistory[ai].cp = sm.cp;
                        if (sm.evalScore !== undefined) gameHistory[ai].evalScore = sm.evalScore;
                        if (sm.evalText) gameHistory[ai].evalText = sm.evalText;
                        if (sm.bestMoveUci) gameHistory[ai].bestMoveUci = sm.bestMoveUci;
                        if (sm.bestMoveSan) gameHistory[ai].bestMoveSan = sm.bestMoveSan;
                        if (sm.in_book !== undefined) gameHistory[ai].in_book = sm.in_book;
                        if (sm.opening_book) gameHistory[ai].opening_book = sm.opening_book;
                        if (sm.classification) {
                            sm.classification._fromServer = true;
                            gameHistory[ai].classification = sm.classification;
                        }
                    }
                }
                if (parsedAn && parsedAn.summary && typeof window.applyKundliClassifierSummary === 'function') {
                    window.applyKundliClassifierSummary(parsedAn.summary);
                }
            } catch (e) {}
        }

        if (typeof renderBoard === 'function') renderBoard();
        if (typeof updateEvalBar === 'function') updateEvalBar(historyIndex);
        if (typeof updateMaterial === 'function') updateMaterial(gameHistory[historyIndex].fen);
        if (typeof showAnalysisStatus === 'function') showAnalysisStatus();
        if (typeof drawAllEvalGraphs === 'function') drawAllEvalGraphs();

        $('#status').text(`Replay: ${white} vs ${black} (Use > or >| to view moves)`);
    }
};

window.deleteSingleMatch = function(id) {
    showInAppConfirmDialog(
        "Delete Match?",
        "Are you sure you want to delete this match record?",
        function() {
            let devId = getOrCreateDeviceId();
            $.post('/delete_match', { id: id, device_id: devId }, function() {
                if (window.currentActiveMatchDbId == id) {
                    window.currentActiveMatchDbId = null;
                    localStorage.removeItem('chess_current_db_id');
                    localStorage.removeItem('chess_current_db_device_id');
                }
                try {
                    let local = readDeviceVaultCache();
                    local = local.filter(m => String(m.id) !== String(id));
                    writeDeviceVaultCache(local);
                } catch(e) {}
                window.refreshMatchVaultList();
                showAndroidToast("Match deleted");
            }).fail(function() {
                try {
                    let local = readDeviceVaultCache();
                    local = local.filter(m => String(m.id) !== String(id));
                    writeDeviceVaultCache(local);
                } catch(e) {}
                window.refreshMatchVaultList();
                showAndroidToast("Removed from offline cache; server deletion was not confirmed.");
            });
        }
    );
};

// ============================================================================
// SINGLE MATCH SAVER WITH DEVICE ISOLATION & IN-FLIGHT QUEUE
// ============================================================================
window.saveCurrentMatchToVault = function(resultTitle, onComplete) {
    let pgn = window.buildBrandedPGN ? window.buildBrandedPGN() : (typeof game !== 'undefined' ? game.pgn() : "");
    let fen = (typeof game !== 'undefined') ? game.fen() : "";
    let localDate = getUserDeviceFormattedDate();
    let devId = getOrCreateDeviceId();

    let payload = {
        id: window.currentActiveMatchDbId || "",
        device_id: devId,
        date: localDate,
        white: (typeof getWhiteDisplayName === 'function') ? getWhiteDisplayName() : 'White',
        black: (typeof getBlackDisplayName === 'function') ? getBlackDisplayName() : 'Black',
        result: resultTitle || "In Progress",
        w_acc: (typeof getTextSafe === 'function') ? getTextSafe('white-acc-text', '95%') : '95%',
        b_acc: (typeof getTextSafe === 'function') ? getTextSafe('black-acc-text', '95%') : '95%',
        opening: (typeof getTextSafe === 'function') ? getTextSafe('opening-bar', 'Standard Opening') : 'Standard Opening',
        pgn: pgn,
        fen: fen
    };

    if (window.isSavingToCloud) {
        window.pendingCloudSave = payload;
        return;
    }

    window.isSavingToCloud = true;

    $.post('/save_match', payload, function(data) {
        window.isSavingToCloud = false;
        writeDeviceVaultCache(readDeviceVaultCache().filter(m => !m._vault_pending_sync ||
            !((payload.id && String(m.id) === String(payload.id)) ||
              (data && data.id && String(m.id) === String(data.id)) ||
              (payload.pgn && m.pgn === payload.pgn))));
        if (data && data.id) {
            window.currentActiveMatchDbId = data.id;
            if (window.__jcSaveCurrentVaultHighlights) window.__jcSaveCurrentVaultHighlights(data.id, payload.pgn, null);
            window.lastSavedVaultMatchId = data.id;
            localStorage.setItem('chess_current_db_id', data.id);
            localStorage.setItem('chess_current_db_device_id', devId);
        }
        if (resultTitle && !resultTitle.toLowerCase().includes("in progress")) {
            localStorage.removeItem('chess_active_match');
            window.currentActiveMatchDbId = null;
            localStorage.removeItem('chess_current_db_id');
            localStorage.removeItem('chess_current_db_device_id');
            if (typeof window.triggerSilentAutoBackup === 'function') {
                window.triggerSilentAutoBackup('match_saved');
            }
        }

        if (typeof onComplete === 'function') onComplete(data);

        if (window.pendingCloudSave) {
            let next = window.pendingCloudSave;
            window.pendingCloudSave = null;
            next.id = window.currentActiveMatchDbId || "";
            window.saveCurrentMatchToVault(next.result);
        }
    }).fail(function() {
        window.isSavingToCloud = false;
        try {
            let offlineList = readDeviceVaultCache();
            payload.id = payload.id || ("offline_" + Date.now());
            payload._vault_pending_sync = true;
            let existingIdx = offlineList.findIndex(x => x.id === payload.id);
            if (existingIdx >= 0) offlineList[existingIdx] = payload;
            else offlineList.unshift(payload);
            writeDeviceVaultCache(offlineList);
        } catch(e) {}
        if (typeof onComplete === 'function') onComplete(null);
    });
};

window.manualSaveToVault = function() {
    window.saveCurrentMatchToVault("Saved Match", function() {
        showAndroidToast("💾 Match saved to Vault");
        window.refreshMatchVaultList();
    });
};

// === JC_ANALYSIS_ARCHIVE_SYNC_V1 ===
window.syncAnalysisToVaultArchive = function(depthVal, sourceLbl, summaryObj) {
    /* JC_V50_VAULT_GATE */
    if (window.__jcPgnWorkspaceActive && !window.__jcExplicitManualSync) return;
    let targetId = window.lastSavedVaultMatchId || window.currentActiveMatchDbId || "";
    if (!targetId || typeof gameHistory === 'undefined' || !Array.isArray(gameHistory) || gameHistory.length <= 1) return;
    let match = (window.vaultMatchesById && window.vaultMatchesById[targetId]) ? window.vaultMatchesById[targetId] : null;
    if (!match) {
        try {
            let cached = readDeviceVaultCache();
            match = cached.find(m => String(m.id) === String(targetId)) || null;
        } catch (e) {}
    }
    let compactMoves = gameHistory.map(function(r) {
        return {
            cp: r.cp || 0,
            evalScore: (r.evalScore !== undefined) ? r.evalScore : 50.0,
            evalText: r.evalText || '0.0',
            bestMoveUci: r.bestMoveUci || '',
            bestMoveSan: r.bestMoveSan || '',
            in_book: !!r.in_book,
            opening_book: r.opening_book || '',
            classification: r.classification ? {
                key: r.classification.key, label: r.classification.label, symbol: r.classification.symbol,
                color: r.classification.color, text: r.classification.text, reason: r.classification.reason || '',
                win_drop: r.classification.win_drop || 0, move_acc: r.classification.move_acc || 100
            } : null
        };
    });
    let wAccStr = (summaryObj && summaryObj.white) ? (summaryObj.white.accuracy + '%') : ((typeof getTextSafe === 'function') ? getTextSafe('k-w-acc', '--%') : '--%');
    let bAccStr = (summaryObj && summaryObj.black) ? (summaryObj.black.accuracy + '%') : ((typeof getTextSafe === 'function') ? getTextSafe('k-b-acc', '--%') : '--%');
    let opStr = (typeof getTextSafe === 'function') ? getTextSafe('opening-bar', (match && match.opening) || 'Standard') : ((match && match.opening) || 'Standard');
    let snap = JSON.stringify({ depth: depthVal || 14, source: sourceLbl || 'Stockfish', summary: summaryObj || null, moves: compactMoves });

    let payload = {
        id: targetId,
        device_id: getOrCreateDeviceId(),
        date: (match && match.date) || getUserDeviceFormattedDate(),
        white: (match && match.white) || ((typeof getWhiteDisplayName === 'function') ? getWhiteDisplayName() : 'White'),
        black: (match && match.black) || ((typeof getBlackDisplayName === 'function') ? getBlackDisplayName() : 'Black'),
        result: (match && match.result) || ((typeof game !== 'undefined' && game && game.game_over && game.game_over()) ? 'Checkmate!' : ((typeof matchEnded !== 'undefined' && matchEnded) ? 'Match Over' : 'In Progress')),
        w_acc: wAccStr,
        b_acc: bAccStr,
        opening: opStr,
        pgn: (match && match.pgn) || (window.buildBrandedPGN ? window.buildBrandedPGN() : ''),
        fen: (match && match.fen) || ((typeof game !== 'undefined') ? game.fen() : ''),
        analysis_json: snap
    };
    $.post('/save_match', payload, function(res) {
        if (res && res.id) {
            payload.id = res.id;
            window.lastSavedVaultMatchId = res.id;
            window.vaultMatchesById[res.id] = payload;
            try {
                let c = readDeviceVaultCache();
                let ix = c.findIndex(x => String(x.id) === String(res.id));
                if (ix >= 0) c[ix] = payload; else c.unshift(payload);
                writeDeviceVaultCache(c);
            } catch (e) {}
        }
    });
};
// === END_JC_ANALYSIS_ARCHIVE_SYNC_V1 ===

// === JC_BOT_RESUME_AND_PLAY_FROM_HERE_V1 ===
window._jcDetectMatchBotAndSide = function(whiteName, blackName) {
    let wClean = String(whiteName || '').replace(/\([^)]*\)/g, '').replace(/[^a-zA-Z0-9\s-]/g, ' ').trim().toLowerCase();
    let bClean = String(blackName || '').replace(/\([^)]*\)/g, '').replace(/[^a-zA-Z0-9\s-]/g, ' ').trim().toLowerCase();
    let savedUser = '';
    try { savedUser = (localStorage.getItem('chess_username') || 'player').trim().toLowerCase(); } catch (e) {}

    let bots = (window.ChessisState && Array.isArray(window.ChessisState.botsList)) ? window.ChessisState.botsList : [];
    function findBot(cleanName) {
        if (!cleanName) return null;
        for (let i = 0; i < bots.length; i++) {
            let bn = String(bots[i].name || '').trim().toLowerCase();
            if (bn && (cleanName === bn || cleanName.startsWith(bn + ' ') || cleanName.includes(bn))) {
                return bots[i];
            }
        }
        return null;
    }

    let bBot = findBot(bClean);
    let wBot = findBot(wClean);
    if (bBot && !wBot) return { mode: 'pvb', humanColor: 'w', bot: bBot };
    if (wBot && !bBot) return { mode: 'pvb', humanColor: 'b', bot: wBot };

    let isGenericBot = function(s) { return /stockfish|bot|engine|\bai\b|\bgm\b|master|rookie|novice|casual|club|maia/.test(s); };
    if (isGenericBot(bClean) && !isGenericBot(wClean)) return { mode: 'pvb', humanColor: 'w', bot: null };
    if (isGenericBot(wClean) && !isGenericBot(bClean)) return { mode: 'pvb', humanColor: 'b', bot: null };

    if (wClean === 'player' || (savedUser && wClean === savedUser)) return { mode: 'pvb', humanColor: 'w', bot: bBot };
    if (bClean === 'player' || (savedUser && bClean === savedUser)) return { mode: 'pvb', humanColor: 'b', bot: wBot };
    return { mode: 'pvp', humanColor: 'w', bot: null };
};

window.playBotFromCurrentPosition = function() {
    if (typeof gameHistory === 'undefined' || !gameHistory || !gameHistory.length) return;
    let idx = (typeof historyIndex === 'number' && historyIndex >= 0 && historyIndex < gameHistory.length) ? historyIndex : (gameHistory.length - 1);
    let rec = gameHistory[idx];
    if (!rec || !rec.fen) return;

    let whiteNm = window.activeWhiteDisplayName || (typeof getWhiteDisplayName === 'function' ? getWhiteDisplayName() : 'White');
    let blackNm = window.activeBlackDisplayName || (typeof getBlackDisplayName === 'function' ? getBlackDisplayName() : 'Black');
    let detected = window._jcDetectMatchBotAndSide(whiteNm, blackNm);
    let humanCol = detected.humanColor || 'w';

    if (typeof stopAllActiveMatchProcesses === 'function') stopAllActiveMatchProcesses();
    window._jcMainlineBackup = null;
    if (typeof window.syncAnalysisBranchBar === 'function') window.syncAnalysisBranchBar();

    gameHistory = gameHistory.slice(0, idx + 1);
    historyIndex = gameHistory.length - 1;
    game.load(rec.fen);

    if (typeof matchEnded !== 'undefined') matchEnded = false;
    window.matchEnded = false;
    if (typeof isAnalysisBranchMode !== 'undefined') isAnalysisBranchMode = false;
    window.isAnalysisBranchMode = false;
    if (typeof gameMode !== 'undefined') gameMode = 'pvb';
    window.gameMode = 'pvb';
    if (typeof playerColor !== 'undefined') playerColor = humanCol;
    window.playerColor = humanCol;
    if (typeof currentBoardOrientation !== 'undefined') currentBoardOrientation = humanCol;
    window.currentBoardOrientation = humanCol;
    window.activeGameEndStatus = null;
    if (typeof window.clearKingEndEffects === 'function') window.clearKingEndEffects();

    if (detected.bot && window.ChessisState) {
        window.ChessisState.activeBotId = detected.bot.id;
        window.ChessisState.selectedBotId = detected.bot.id;
    }

    if (typeof window.syncChessisOpponentBar === 'function') window.syncChessisOpponentBar();
    if (typeof renderBoard === 'function') renderBoard();
    if (typeof updateStatus === 'function') updateStatus();
    if (typeof startTimer === 'function') startTimer();

    let botLbl = detected.bot ? detected.bot.name : 'Bot';
    if (game.turn() !== humanCol && !game.game_over()) {
        $('#status').text(botLbl + ' thinking from Move ' + Math.ceil(idx / 2) + '...');
        if (typeof makeAiMove === 'function') setTimeout(makeAiMove, 300);
    } else {
        $('#status').text('Playing vs ' + botLbl + ' — Your turn!');
    }
};
// === END_JC_BOT_RESUME_AND_PLAY_FROM_HERE_V1 ===
