// === JC_V32_SCAN_CANCEL_GUARD ===
window.__jcScanToken = window.__jcScanToken || 0;
window.__jcAbortActiveScan = function() {
    window.__jcScanToken = (window.__jcScanToken || 0) + 1;
    window._jcScanInProgress = false;
    window._jcGameOverAwaitScan = false;
    try { if (window._jcActiveScanXhr && typeof window._jcActiveScanXhr.abort === 'function') window._jcActiveScanXhr.abort(); } catch (e) {}
    window._jcActiveScanXhr = null;
};
// === END_JC_V32_SCAN_CANCEL_GUARD ===
/* JC_P3_PHASE3_UI */
/* ============================================================================
   static/mod_analysis.js (v132 - Chess.com / Open-Brilly-Finder / Lichess / Chessis Engine)
   - Full 11-Class Move Classification via Backend /classify_move & /classify_game:
       Book (📖), Brilliant (!!), Great (!), Best (★), Excellent (✓), Good (○),
       Forced (➡), Inaccuracy (?!), Mistake (?), Miss (✕), Blunder (??)
   - Crisp Inline SVG Badges on Board Squares, 2-Column Move History & Kundli Report
   - Transposition-Safe Opening Book Icon Fix (FEN-indexed Book detection)
   - Chess.com Eval Graph with Red 0.0 Baseline + Teal/Blue/Brown/Coral/Red/Orange/Yellow Dots
   - Lichess Volatility-Weighted Accuracy + Phase Grades + Clickable Key Moments
   - 100% Backwards-Compatible with existing mod_core.js, mod_extras.js & Puzzle Engine
   ============================================================================ */

var matchAccuracyData = { wAcc: 100, bAcc: 100, wAcpl: 12, bAcpl: 15, counts: {} };

window.activePuzzle = {
    isRunning: false,
    id: "",
    rating: 0,
    solution: [],
    plyIndex: 0,
    playerColor: 'w',
    initialFen: "",
    theme: "",
    currentTier: "1600"
};

// ============================================================================
// CHESS.COM-STYLE BADGE REGISTRY (COLORS, SYMBOLS & CRISP INLINE SVGs)
// ============================================================================
window.JC_BADGE_META = {
    book: {
        key: "book", label: "Book", symbol: "📖", color: "#a88865", text: "#ffffff",
        img: "/static/img/badges/book.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H12v16H4.5A2.5 2.5 0 0 0 2 21V5.5z"/><path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H12v16h7.5A2.5 2.5 0 0 1 22 21V5.5z"/></svg>'
    },
    brilliant: {
        key: "brilliant", label: "Brilliant", symbol: "!!", color: "#1baca6", text: "#ffffff",
        img: "/static/img/badges/brilliant.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="16">!!</text></svg>'
    },
    great: {
        key: "great", label: "Great", symbol: "!", color: "#5c8bb0", text: "#ffffff",
        img: "/static/img/badges/great.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="18">!</text></svg>'
    },
    best: {
        key: "best", label: "Best", symbol: "★", color: "#96bc4b", text: "#ffffff",
        img: "/static/img/badges/best.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="#fff"><polygon points="12,2.5 14.9,8.7 21.7,9.5 16.6,14.2 18,20.9 12,17.5 6,20.9 7.4,14.2 2.3,9.5 9.1,8.7"/></svg>'
    },
    excellent: {
        key: "excellent", label: "Excellent", symbol: "👍", color: "#81b64c", text: "#ffffff",
        img: "/static/img/badges/excellent.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="#fff"><path d="M2 20h4V10H2v10zm20-9c0-1.1-.9-2-2-2h-6.3l.95-4.57.03-.32c0-.41-.17-.79-.44-1.06L13.17 2 7.59 7.59C7.22 7.95 7 8.45 7 9v9c0 1.1.9 2 2 2h9c.83 0 1.54-.5 1.84-1.22l2.02-4.72c.09-.23.14-.47.14-.73v-2.33z"/></svg>'
    },
    good: {
        key: "good", label: "Good", symbol: "✓", color: "#96af8b", text: "#ffffff",
        img: "/static/img/badges/good.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 13 9.5 18.5 20 6.5"/></svg>'
    },
    forced: {
        key: "forced", label: "Forced", symbol: "➡", color: "#7b8a74", text: "#ffffff",
        img: "/static/img/badges/forced.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="12" x2="19" y2="12"/><polyline points="13 6 19 12 13 18"/></svg>'
    },
    inaccuracy: {
        key: "inaccuracy", label: "Inaccuracy", symbol: "?!", color: "#f0c15c", text: "#ffffff",
        img: "/static/img/badges/inaccuracy.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="14">?!</text></svg>'
    },
    mistake: {
        key: "mistake", label: "Mistake", symbol: "?", color: "#e6912c", text: "#ffffff",
        img: "/static/img/badges/mistake.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13"><text x="12" y="18" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="17">?</text></svg>'
    },
    miss: {
        key: "miss", label: "Miss", symbol: "✕", color: "#ee6b5b", text: "#ffffff",
        img: "/static/img/badges/miss.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"><line x1="6" y1="6" x2="18" y2="18"/><line x1="18" y1="6" x2="6" y2="18"/></svg>'
    },
    blunder: {
        key: "blunder", label: "Blunder", symbol: "??", color: "#ca3431", text: "#ffffff",
        img: "/static/img/badges/blunder.png",
        svg: '<svg viewBox="0 0 24 24" width="13" height="13"><text x="12" y="17.5" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-weight="900" font-size="15">??</text></svg>'
    }
};

// Track missing PNGs so fallback to crisp inline SVG is instant & zero-lag
window._jcMissingBadgePng = {};

window.jcBuildBadgeInnerHtml = function(key, clsObj) {
    var meta = (key && window.JC_BADGE_META[key]) ? window.JC_BADGE_META[key] : (clsObj || {});
    var fallback = meta.svg || ('<span style="font-size:10px;font-weight:900;color:' + (meta.text || '#fff') + ';">' + (meta.symbol || '') + '</span>');
    if (meta.img && !window._jcMissingBadgePng[key]) {
        return '<img class="jc-badge-img" src="' + meta.img + '" alt="' + (meta.label || key) + '" ' +
               'onerror="window._jcMissingBadgePng[\'' + key + '\']=1; var p=this.parentNode; if(p && window.JC_BADGE_META[\'' + key + '\']){ p.innerHTML=window.JC_BADGE_META[\'' + key + '\'].svg; }">';
    }
    return fallback;
};

// Inject lightweight CSS for SVG Board Badges, Move History Chips & Kundli Table Icons
(function injectClassifierStyles() {
    if (document.getElementById('jc-classifier-styles')) return;
    var style = document.createElement('style');
    style.id = 'jc-classifier-styles';
    style.textContent = [
        '#board .square, .square { overflow: visible !important; }',
        '.jc-chesscom-badge {',
        '  position: absolute !important; top: -10% !important; right: -9% !important;',
        '  width: 35% !important; height: 35% !important;',
        '  min-width: 14px !important; min-height: 14px !important;',
        '  max-width: 26px !important; max-height: 26px !important;',
        '  border-radius: 50% !important; border: none !important; padding: 0 !important;',
        '  display: flex !important; align-items: center !important; justify-content: center !important;',
        '  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.42) !important;',
        '  z-index: 15 !important; pointer-events: none !important; line-height: 1 !important;',
        '  overflow: hidden !important;',
        '}',
        '.jc-chesscom-badge svg { width: 64% !important; height: 64% !important; display: block !important; }',
        '.jc-chesscom-badge.jc-badge-brilliant {',
        '  box-shadow: 0 0 6px rgba(27, 172, 166, 0.58), 0 1px 3px rgba(0, 0, 0, 0.42) !important;',
        '}',
        '.jc-move-pill {',
        '  display: inline-flex !important; align-items: center !important; justify-content: center !important;',
        '  min-width: 16px !important; height: 16px !important; padding: 0 !important;',
        '  border-radius: 50% !important; border: none !important; font-size: 9px !important; font-weight: 800 !important;',
        '  margin-left: 4px !important; vertical-align: middle !important; line-height: 1 !important; overflow: hidden !important;',
        '}',
        '.jc-move-pill svg { width: 10px !important; height: 10px !important; }',
        '.jc-k-icon {',
        '  display: inline-flex !important; align-items: center !important; justify-content: center !important;',
        '  width: 18px !important; height: 18px !important; border-radius: 50% !important; border: none !important;',
        '  margin-right: 6px !important; vertical-align: middle !important; flex-shrink: 0 !important; overflow: hidden !important;',
        '}',
        '.jc-k-icon svg { width: 11px !important; height: 11px !important; }',
        '.jc-k-label-cell { display: flex !important; align-items: center !important; justify-content: flex-start !important; }',
        '.jc-badge-img {',
        '  width: 100% !important; height: 100% !important; display: block !important;',
        '  object-fit: cover !important; transform: scale(1.04) !important;',
        '  border-radius: 50% !important; pointer-events: none !important;',
        '}',
        '.jc-live-prog-track {',
        '  width: 100% !important; height: 9px !important; background: #262421 !important;',
        '  border: 1px solid #3a3732 !important; border-radius: 5px !important;',
        '  overflow: hidden !important; margin-top: 5px !important; margin-bottom: 6px !important;',
        '  display: block !important; box-sizing: border-box !important;',
        '}',
        '.jc-live-prog-fill {',
        '  display: block !important; height: 100% !important; width: 0%;',
        '  background: linear-gradient(90deg, #1baca6 0%, #81b64c 100%) !important;',
        '  border-radius: 4px !important; transition: width 0.2s ease !important;',
        '  box-shadow: 0 0 8px rgba(27, 172, 166, 0.45) !important;',
        '}'
    ].join('\n');
    document.head.appendChild(style);
})();

// ============================================================================
// INTERNAL HELPERS
// ============================================================================
function _jcCpToWinProb(cpWhite) {
    var cp = Number(cpWhite);
    if (isNaN(cp)) return 50.0;
    cp = Math.max(-10000, Math.min(10000, cp));
    return 50.0 + 50.0 * (2.0 / (1.0 + Math.exp(-0.00368208 * cp)) - 1.0);
}

function _jcMoveToUci(moveObj) {
    if (!moveObj) return '';
    if (typeof moveObj === 'string') return moveObj;
    var uci = (moveObj.from || '') + (moveObj.to || '');
    if (moveObj.promotion) uci += String(moveObj.promotion).toLowerCase();
    return uci;
}

function _jcFenKey(fen) {
    if (!fen || typeof fen !== 'string') return '';
    return fen.trim().split(/\s+/).slice(0, 4).join(' ');
}

function _jcGetPlayerElo() {
    try {
        var v = parseInt(localStorage.getItem('chess_player_elo') || '1200', 10);
        return isNaN(v) ? 1200 : v;
    } catch (e) {
        return 1200;
    }
}

function _jcExtractFormParam(data, key) {
    if (!data) return '';
    if (typeof data === 'object') return data[key] || '';
    if (typeof data === 'string') {
        var parts = data.split('&');
        for (var i = 0; i < parts.length; i++) {
            var kv = parts[i].split('=');
            if (decodeURIComponent(kv[0] || '') === key) {
                return decodeURIComponent((kv[1] || '').replace(/\+/g, ' '));
            }
        }
    }
    return '';
}

function _jcIsBookChainUpTo(idx) {
    if (idx <= 1) return true;
    for (var i = 1; i < idx; i++) {
        var r = gameHistory[i];
        if (!r) return false;
        if (r.in_book === true) continue;
        if (r.classification && (r.classification.key === 'book' || r.classification.label === 'Book')) continue;
        return false;
    }
    return true;
}

// ============================================================================
// MOVE EVALUATION & CLASSIFICATION ENGINE (INSTANT FALLBACK + SERVER SEE/BOOK)
// ============================================================================
window.classifyMoveByEval = function(idx) {
    if (idx <= 0 || typeof gameHistory === 'undefined' || !gameHistory || idx >= gameHistory.length) return null;
    var curr = gameHistory[idx];
    var prev = gameHistory[idx - 1];
    if (!curr || !prev) return null;

    // Preserve authoritative server classification (Brilliant / Great / Book / Miss / Forced)
    if (curr.classification && curr.classification._fromServer) {
        return curr.classification;
    }

    // Immediate Book hit if server /eval flagged this FEN in book
    if ((curr.in_book === true) && (_jcIsBookChainUpTo(idx) || idx <= 4) && idx <= 24) {
        var bk = Object.assign({}, window.JC_BADGE_META.book, {
            in_book: true,
            move_acc: 100.0,
            win_drop: 0.0,
            opening: curr.opening_book || '',
            reason: curr.opening_book ? ('Opening theory: ' + curr.opening_book) : 'Opening book move'
        });
        curr.classification = bk;
        return bk;
    }

    var side = (curr.moveObj && curr.moveObj.color) ? curr.moveObj.color : (idx % 2 === 1 ? 'w' : 'b');
    var prevCp = (prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0;
    var currCp = (curr.cp !== undefined && !isNaN(curr.cp)) ? Number(curr.cp) : prevCp;

    var wpBeforeW = (prev.evalScore !== undefined && !isNaN(prev.evalScore)) ? Number(prev.evalScore) : _jcCpToWinProb(prevCp);
    var wpAfterW = (curr.evalScore !== undefined && !isNaN(curr.evalScore)) ? Number(curr.evalScore) : _jcCpToWinProb(currCp);
    var wpBefore = (side === 'w') ? wpBeforeW : (100.0 - wpBeforeW);
    var wpAfter = (side === 'w') ? wpAfterW : (100.0 - wpAfterW);
    var winDrop = Math.max(0.0, wpBefore - wpAfter);

    var bestUci = prev.nextBestUci || curr.bestMoveUci || '';
    var bestSan = prev.nextBestSan || curr.bestMoveSan || '';
    var moveUci = _jcMoveToUci(curr.moveObj);
    var isExactBest = (bestUci && moveUci === bestUci) || (bestSan && curr.moveObj && curr.moveObj.san === bestSan);

    var key = 'good';
    if (isExactBest || winDrop <= 1.0) key = 'best';
    else if (winDrop <= 3.0) key = 'excellent';
    else if (winDrop <= 6.5) key = 'good';
    else if (winDrop <= 11.5) key = 'inaccuracy';
    else if (winDrop <= 20.0) key = 'mistake';
    else key = 'blunder';

    var moveAcc = Math.round(Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * winDrop) - 3.1669)) * 10) / 10;
    var cls = Object.assign({}, window.JC_BADGE_META[key], {
        win_drop: Math.round(winDrop * 10) / 10,
        move_acc: moveAcc
    });
    curr.classification = cls;
    return cls;
};

// Server-side 90-95% Chess.com + Open-Brilly-Finder + Book Classification for a single move
var _jcClassifyInFlight = {};

window.classifyMoveFromServer = function(idx, force) {
    if (window._jcScanInProgress && !force) return;
    if (idx <= 0 || typeof gameHistory === 'undefined' || !gameHistory || idx >= gameHistory.length) return;
    var curr = gameHistory[idx];
    var prev = gameHistory[idx - 1];
    if (!curr || !prev || !curr.moveObj || !prev.fen) return;

    var moveUci = _jcMoveToUci(curr.moveObj);
    if (!moveUci || moveUci.length < 4) return;

    var cpBefore = (prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0;
    var cpAfter = (curr.cp !== undefined && !isNaN(curr.cp)) ? Number(curr.cp) : cpBefore;
    var bestUci = prev.nextBestUci || curr.bestMoveUci || '';
    var secCp = (prev.nextSecondCp !== undefined && prev.nextSecondCp !== null) ? prev.nextSecondCp : ((curr.prevSecondCp !== undefined && curr.prevSecondCp !== null) ? curr.prevSecondCp : '');
    var sig = idx + '|' + moveUci + '|' + cpBefore + '|' + cpAfter + '|' + bestUci + '|' + secCp;

    if (!force && (curr._classifiedSig === sig || _jcClassifyInFlight[idx] === sig)) return;
    _jcClassifyInFlight[idx] = sig;

    var prevCls = prev.classification;
    var prevWasMistake = !!(prevCls && (prevCls.key === 'mistake' || prevCls.key === 'blunder' || prevCls.key === 'miss'));
    var inBookSoFar = _jcIsBookChainUpTo(idx);

    $.post('/classify_move', {
        fen_before: prev.fen,
        move_uci: moveUci,
        cp_before: cpBefore,
        cp_after: cpAfter,
        best_uci: bestUci,
        second_cp: secCp,
        prev_was_mistake: prevWasMistake ? 'true' : 'false',
        in_book_so_far: inBookSoFar ? 'true' : 'false',
        player_elo: _jcGetPlayerElo(),
        ply: idx
    }, function(resp) {
        if (_jcClassifyInFlight[idx] === sig) delete _jcClassifyInFlight[idx];
        if (!resp || resp.status !== 'ok' || !resp.classification) return;
        if (!gameHistory[idx] || _jcMoveToUci(gameHistory[idx].moveObj) !== moveUci) return;

        var cls = resp.classification;
        cls._fromServer = true;
        gameHistory[idx].classification = cls;
        gameHistory[idx]._classifiedSig = sig;
        if (cls.key === 'book') {
            gameHistory[idx].in_book = true;
            if (cls.opening) gameHistory[idx].opening_book = cls.opening;
        }

        // Keep top #opening-bar locked to the played game's deepest detected opening during navigation/What-If
        if (cls.opening && typeof historyIndex !== 'undefined' && historyIndex === idx) {
            var isLiveEnd = (historyIndex === gameHistory.length - 1) && !(typeof isAnalysisBranchMode !== 'undefined' && isAnalysisBranchMode) && !window._jcMainlineBackup;
            if (isLiveEnd || !window._jcLockedGameOpening) {
                window._jcLockedGameOpening = cls.opening;
                var opBar = document.getElementById('opening-bar');
                if (opBar) opBar.innerText = cls.opening;
            }
        }

        window.renderBoardMoveBadge();
        window.updateCoachReasoningBanner();
        window.syncMoveHistoryBadges();
        window.updateAccuracySummary();
        window.drawAllEvalGraphs();
    }).fail(function() {
        if (_jcClassifyInFlight[idx] === sig) delete _jcClassifyInFlight[idx];
    });
};

// Full-game Server Classification + Kundli Report Sync (/classify_game)
var _jcFullScanTimer = null;

window.scheduleFullGameClassify = function(delayMs) {
    if (_jcFullScanTimer) clearTimeout(_jcFullScanTimer);
    _jcFullScanTimer = setTimeout(function() {
        _jcFullScanTimer = null;
        window.runFullGameClassifierSync();
    }, delayMs !== undefined ? delayMs : 220);
};

window._jcGetGameEloContext = function() {
    var pgnMeta = (window._jcPgnMeta && typeof window._jcPgnMeta === 'object') ? window._jcPgnMeta : null;
    var playerBase = 1200;
    try {
        var stored = Number(localStorage.getItem('chess_player_elo') || '1200');
        if (Number.isFinite(stored) && stored >= 100 && stored <= 3300) playerBase = stored;
    } catch (e) {}

    var curW = Number((typeof window.currentWhiteElo !== 'undefined' && window.currentWhiteElo) ? window.currentWhiteElo : (typeof currentWhiteElo !== 'undefined' && currentWhiteElo ? currentWhiteElo : NaN));
    var curB = Number((typeof window.currentBlackElo !== 'undefined' && window.currentBlackElo) ? window.currentBlackElo : (typeof currentBlackElo !== 'undefined' && currentBlackElo ? currentBlackElo : NaN));
    var botBase = Number.isFinite(curB) && curB >= 100 ? curB : 1600;

    var wBase = playerBase, bBase = botBase;
    var gm = (typeof gameMode !== 'undefined') ? String(gameMode) : 'pvb';
    if (gm === 'bvb' || gm === 'bve') {
        wBase = (Number.isFinite(curW) && curW >= 100) ? curW : 1600;
        bBase = (Number.isFinite(curB) && curB >= 100) ? curB : 1600;
    } else if (gm === 'eve') {
        wBase = 3000; bBase = 3000;
    } else if ((gm === 'pvb' || gm === 'pvb_unrated') && typeof playerColor !== 'undefined' && playerColor === 'b') {
        wBase = (Number.isFinite(curW) && curW >= 100) ? curW : botBase;
        bBase = playerBase;
    } else if (gm === 'pvp') {
        wBase = playerBase; bBase = playerBase;
    }

    if (pgnMeta) {
        if (Number.isFinite(pgnMeta.white_elo) && pgnMeta.white_elo >= 100) wBase = pgnMeta.white_elo;
        if (Number.isFinite(pgnMeta.black_elo) && pgnMeta.black_elo >= 100) bBase = pgnMeta.black_elo;
    }

    var wRes = null, bRes = null, resStr = null;
    if (pgnMeta && pgnMeta.result) {
        resStr = pgnMeta.result;
    } else {
        try {
            if (typeof game !== 'undefined' && game) {
                if (typeof gameEndEffect !== 'undefined' && gameEndEffect && gameEndEffect.winner) {
                    if (gameEndEffect.winner === 'w') resStr = '1-0';
                    else if (gameEndEffect.winner === 'b') resStr = '0-1';
                    else if (gameEndEffect.winner === 'draw') resStr = '1/2-1/2';
                }
                if (!resStr && game.in_checkmate && game.in_checkmate()) {
                    var loser = game.turn();
                    resStr = (loser === 'b') ? '1-0' : '0-1';
                } else if (!resStr && game.in_draw && game.in_draw()) {
                    resStr = '1/2-1/2';
                }
            }
        } catch (e) {}
    }
    if (resStr === '1-0') { wRes = 1.0; bRes = 0.0; }
    else if (resStr === '0-1') { wRes = 0.0; bRes = 1.0; }
    else if (resStr === '1/2-1/2') { wRes = 0.5; bRes = 0.5; }

    return { wBase: wBase, bBase: bBase, wRes: wRes, bRes: bRes, result: resStr };
};

// ---- JC_P3_PHASE3_UI: Serious-mode post-match feedback context + Game Report note -------------
window._jcSeriousLogContext = function(isFinal) {
    var out = { log_serious: false };
    try {
        var gm = (typeof gameMode !== 'undefined') ? String(gameMode) : '';
        var humanVsBot = (gm === 'pvb' || gm === 'pvb_unrated');
        var pc = (typeof playerColor !== 'undefined') ? playerColor : null;
        if (pc === 'w' || pc === 'white') out.player_color = 'white';
        else if (pc === 'b' || pc === 'black') out.player_color = 'black';
        var over = (typeof isMatchOver === 'function') ? !!isMatchOver() : false;
        var branch = (typeof isAnalysisBranchMode !== 'undefined') && !!isAnalysisBranchMode;
        // Only a finished human-vs-bot game is ever logged (never imports, archives, what-if lines or partial scans)
        out.log_serious = !!(isFinal && humanVsBot && out.player_color && over && !branch);
        if (humanVsBot && out.player_color) {
            var ctx = window._jcGetGameEloContext();
            var opp = (out.player_color === 'white') ? ctx.bBase : ctx.wBase;
            if (opp) out.opponent_elo = opp;
            try {
                var _nmEl = document.querySelector('#top-player-name, .bot-name, #bot-name-label, .player-name-top');
                var _nm = (_nmEl && _nmEl.textContent) ? _nmEl.textContent.replace(/\s+/g, ' ').trim() : '';
                if (_nm) out.opponent_name = _nm.replace(/^(White|Black)\s+/i, '').slice(0, 32);
            } catch (e) {}
        }
    } catch (e) {}
    return out;
};

window._jcMergeSeriousContext = function(payload, isFinal) {
    var x = window._jcSeriousLogContext(isFinal);
    for (var k in x) {
        if (x.hasOwnProperty(k)) payload[k] = x[k];
    }
    return payload;
};

window._jcAlgoMotifLabel = function(k) {
    var map = {
        fork: 'Forks', pin: 'Pins', skewer: 'Skewers', backRankMate: 'Back-rank mates', smotheredMate: 'Smothered mates',
        discoveredAttack: 'Discovered attacks', deflection: 'Deflection', attraction: 'Attraction', sacrifice: 'Sacrifices',
        hangingPiece: 'Hanging pieces', trappedPiece: 'Trapped pieces', mateIn1: 'Mate in 1', mateIn2: 'Mate in 2',
        mateIn3: 'Mate in 3', promotion: 'Promotion', zugzwang: 'Zugzwang', xRayAttack: 'X-ray attacks'
    };
    return map[k] || String(k || '');
};

window._jcAlgoLogText = function(log) {
    if (!log || typeof log !== 'object') return null;
    if (log.skipped) {
        if (log.skipped === 'guest_mode') return '🕊️ Guest mode: this game was not added to your weakness profile.';
        if (log.skipped === 'already_logged') return window._jcLastAlgoText || '🧠 This game is already in your weakness profile.';
        return '';
    }
    if (log.recorded === false) return '';
    var s = log.sent || {};
    var parts = [];
    if (s.blunder_phase) parts.push(String(s.blunder_phase).charAt(0).toUpperCase() + String(s.blunder_phase).slice(1));
    var motifs = (s.missed_motifs && s.missed_motifs.length) ? s.missed_motifs : [];
    for (var i = 0; i < motifs.length; i++) parts.push(window._jcAlgoMotifLabel(motifs[i]));
    var n = parseInt(s.blunders, 10) || 0;
    var txt;
    if (!parts.length && n === 0 && !(log.weak_moves > 0)) {
        txt = '🧠 Clean game: no weak areas to log for your puzzle sessions.';
    } else {
        txt = '🧠 Weak areas logged for your next puzzle sessions: ' + (parts.length ? parts.join(' · ') : 'general tactics') +
              (n > 0 ? (' (' + n + ' blunder' + (n === 1 ? '' : 's') + ')') : '') + '.';
    }
    window._jcLastAlgoText = txt;
    return txt;
};

window.showAlgoLogNote = function(log) {
    var txt = window._jcAlgoLogText(log);
    if (txt === null) return;                      // older server: leave the report untouched
    var host = document.getElementById('kundli-verdict-text');
    if (!host || !host.parentNode) return;
    var note = document.getElementById('jc-algo-log-note');
    if (!note) {
        note = document.createElement('div');
        note.id = 'jc-algo-log-note';
        note.style.cssText = 'font-size:10.5px;color:#9ecbff;line-height:1.4;margin-top:6px;padding-top:5px;border-top:1px dashed #2e2c29;text-align:left;';
        host.parentNode.appendChild(note);
    }
    note.textContent = txt;
    note.style.display = txt ? 'block' : 'none';
};

window.runFullGameClassifierSync = function(onDone) {
    if (typeof gameHistory === 'undefined' || !Array.isArray(gameHistory) || gameHistory.length <= 1) {
        if (typeof onDone === 'function') onDone(null);
        return;
    }

    var movesPayload = [];
    for (var i = 1; i < gameHistory.length; i++) {
        var prev = gameHistory[i - 1];
        var curr = gameHistory[i];
        if (!prev || !curr || !prev.fen || !curr.moveObj) continue;
        var mvUci = _jcMoveToUci(curr.moveObj);
        if (!mvUci || mvUci.length < 4) continue;
        movesPayload.push({
            fen_before: prev.fen,
            move_uci: mvUci,
            cp_before: (prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0,
            cp_after: (curr.cp !== undefined && !isNaN(curr.cp)) ? Number(curr.cp) : ((prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0),
            best_uci: prev.nextBestUci || curr.bestMoveUci || '',
            second_cp: (prev.nextSecondCp !== undefined && prev.nextSecondCp !== null) ? Number(prev.nextSecondCp) : ((curr.prevSecondCp !== undefined && curr.prevSecondCp !== null) ? Number(curr.prevSecondCp) : null),
            shallow_cp: (curr.shallow_cp !== undefined && curr.shallow_cp !== null) ? Number(curr.shallow_cp) : null,
            shallow_best_uci: prev.shallow_best_uci || null
        });
    }

    if (movesPayload.length === 0) {
        if (typeof onDone === 'function') onDone(null);
        return;
    }

    $.ajax({
        url: '/classify_game',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify((function() {
            var _c = window._jcGetGameEloContext();
            return window._jcMergeSeriousContext({
                moves: movesPayload,
                player_elo: _jcGetPlayerElo(),
                white_elo: _c.wBase,
                black_elo: _c.bBase,
                result: _c.result
            }, true);
        })()),
        success: function(resp) {
            if (!resp || resp.status !== 'ok' || !Array.isArray(resp.moves)) return;

            for (var i = 0; i < resp.moves.length; i++) {
                var plyIdx = i + 1;
                if (gameHistory[plyIdx]) {
                    var c = resp.moves[i];
                    c._fromServer = true;
                    gameHistory[plyIdx].classification = c;
                    if (c.key === 'book') {
                        gameHistory[plyIdx].in_book = true;
                        if (c.opening) gameHistory[plyIdx].opening_book = c.opening;
                    }
                }
            }

            if (resp.summary) {
                window.applyKundliClassifierSummary(resp.summary);
            }
            try { window.showAlgoLogNote(resp.algo_log); } catch (e) {}
            window.renderBoardMoveBadge();
            window.updateCoachReasoningBanner();
            window.syncMoveHistoryBadges();
            window.drawAllEvalGraphs();
            if (typeof onDone === 'function') onDone(resp);
        }
    });
};

// Render ALL 11 Chess.com rows + Lichess Accuracy + Key Moments inside Kundli Report Modal
window.applyKundliClassifierSummary = function(summary) {
    if (!summary || !summary.white || !summary.black) return;
    var w = summary.white;
    var b = summary.black;

    matchAccuracyData.wAcc = w.accuracy;
    matchAccuracyData.bAcc = b.accuracy;
    matchAccuracyData.wAcpl = w.acpl;
    matchAccuracyData.bAcpl = b.acpl;
    matchAccuracyData.counts = { white: w.counts, black: b.counts };

    var setT = function(id, val) {
        var el = document.getElementById(id);
        if (el) el.innerText = val;
    };

    setT('white-acc-text', w.accuracy + '%');
    setT('black-acc-text', b.accuracy + '%');
    setT('k-w-acc', w.accuracy + '%');
    setT('k-b-acc', b.accuracy + '%');
    setT('modal-p1-acc', w.accuracy + '%');
    setT('modal-p2-acc', b.accuracy + '%');
    setT('k-w-acpl', String(w.acpl));
    setT('k-b-acpl', String(b.acpl));
    setT('k-w-elo', String(w.est_elo));
    setT('k-b-elo', String(b.est_elo));
    setT('k-w-open', w.opening_grade || '--');
    setT('k-b-open', b.opening_grade || '--');
    setT('k-w-mid', w.middle_grade || '--');
    setT('k-b-mid', b.middle_grade || '--');
    setT('k-w-end', w.endgame_grade || '--');
    setT('k-b-end', b.endgame_grade || '--');
    if (typeof gameHistory !== 'undefined' && gameHistory) {
        window._jcServerSummaryMoveCount = gameHistory.length;
    }
    if (typeof window.jcRenderReportHeroRings === 'function') {
        window.jcRenderReportHeroRings(w, b);
    }

    // Populate Move Quality Table with ALL Chess.com Classes + Colored SVG Icons
    var tbody = document.getElementById('kundli-counts-body');
    if (tbody) {
        var rowsOrder = ['brilliant', 'great', 'best', 'excellent', 'good', 'book', 'inaccuracy', 'mistake', 'miss', 'blunder'];
        var html = '';
        for (var i = 0; i < rowsOrder.length; i++) {
            var k = rowsOrder[i];
            var meta = window.JC_BADGE_META[k];
            var wc = (w.counts && w.counts[k]) ? w.counts[k] : 0;
            var bc = (b.counts && b.counts[k]) ? b.counts[k] : 0;
            html += '<tr>';
            html += '<td><div class="jc-k-label-cell"><span class="jc-k-icon" style="background:' + meta.color + ';color:' + meta.text + ';">' + window.jcBuildBadgeInnerHtml(k, meta) + '</span><span style="color:' + meta.color + ';font-weight:700;">' + meta.label + '</span></div></td>';
            html += '<td style="font-weight:' + (wc > 0 ? '800' : '400') + ';color:' + (wc > 0 ? '#fff' : '#666') + ';">' + wc + '</td>';
            html += '<td style="font-weight:' + (bc > 0 ? '800' : '400') + ';color:' + (bc > 0 ? '#fff' : '#666') + ';">' + bc + '</td>';
            html += '</tr>';
        }
        tbody.innerHTML = html;
    }

    // Populate Key Moments (Brilliants, Greats, Misses, Mistakes & Blunders)
    var listEl = document.getElementById('kundli-blunder-list');
    if (listEl && typeof gameHistory !== 'undefined' && Array.isArray(gameHistory)) {
        var itemsHtml = '';
        var highlightKeys = { brilliant: 1, great: 1, miss: 1, mistake: 1, blunder: 1 };
        var biggestSwing = 0;
        var turningTxt = 'None';

        for (var j = 1; j < gameHistory.length; j++) {
            var rec = gameHistory[j];
            var prev = gameHistory[j - 1];
            if (!rec || !rec.classification || !rec.moveObj) continue;
            var c = rec.classification;
            var drop = Number(c.win_drop || 0);
            if (drop > biggestSwing) {
                biggestSwing = drop;
                turningTxt = Math.ceil(j / 2) + (j % 2 === 1 ? '. ' : '... ') + rec.moveObj.san + ' (' + c.label + ')';
            }
            if (!highlightKeys[c.key]) continue;

            var moveNo = Math.ceil(j / 2) + (j % 2 === 1 ? '. ' : '... ');
            var bestSan = (prev && prev.nextBestSan) ? prev.nextBestSan : (rec.bestMoveSan || '');
            var sub = (c.key === 'brilliant' || c.key === 'great')
                ? (c.reason || c.label)
                : (bestSan ? ('Best: ' + bestSan) : (c.reason || c.label));

            itemsHtml += '<div class="blunder-item" style="border-left-color:' + c.color + ' !important;" onclick="window.jumpToClassifiedMoment(' + j + ')">';
            itemsHtml += '<div style="display:flex;align-items:center;gap:6px;min-width:0;">';
            itemsHtml += '<span class="jc-k-icon" style="background:' + c.color + ';color:' + c.text + ';">' + window.jcBuildBadgeInnerHtml(c.key, c) + '</span>';
            itemsHtml += '<span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"><b>' + moveNo + rec.moveObj.san + '</b> <span style="color:' + c.color + ';font-weight:700;">' + c.label + '</span></span>';
            itemsHtml += '</div>';
            itemsHtml += '<span style="color:#aaa;font-size:10px;margin-left:6px;white-space:nowrap;">' + sub + '</span>';
            itemsHtml += '</div>';
        }

        if (!itemsHtml) {
            itemsHtml = '<div style="color:#888;font-size:11px;padding:6px;">Clean game — no major mistakes or blunders detected yet!</div>';
        }
        listEl.innerHTML = itemsHtml;
        setT('k-turning-point', turningTxt);
    }

    // Sync bottom Coach Summary bar inside #kundli-modal so stale numbers never appear!
    try {
        var wNameEl = document.getElementById('kundli-w-name') || document.getElementById('bottom-player-name');
        var bNameEl = document.getElementById('kundli-b-name') || document.getElementById('top-player-name');
        var wNm = (wNameEl && wNameEl.innerText) ? wNameEl.innerText.trim() : 'White';
        var bNm = (bNameEl && bNameEl.innerText) ? bNameEl.innerText.trim() : 'Black';
        var summaryHtml = '<b>Coach Summary:</b> ' + wNm + ' played at <b>' + w.accuracy + '%</b> accuracy (Est. ' + w.est_elo +
                          ' ELO) while ' + bNm + ' played at <b>' + b.accuracy + '%</b> accuracy (Est. ' + b.est_elo + ' ELO).';
        var csById = document.getElementById('kundli-verdict-text') || document.getElementById('kundli-coach-summary') || document.getElementById('k-coach-summary') || document.getElementById('coach-summary-text');
        if (csById) {
            csById.innerHTML = summaryHtml;
        } else {
            var km = document.getElementById('kundli-modal');
            if (km) {
                var nodes = km.querySelectorAll('div, p');
                for (var ci = 0; ci < nodes.length; ci++) {
                    var txt = nodes[ci].innerText || '';
                    if (txt.indexOf('Coach Summary:') === 0 && nodes[ci].children.length <= 2) {
                        nodes[ci].innerHTML = summaryHtml;
                        break;
                    }
                }
            }
        }
    } catch (e) {}
};

window.jumpToClassifiedMoment = function(plyIdx) {
    if (typeof closeModal === 'function') closeModal('kundli-modal');
    if (typeof gameHistory === 'undefined' || !gameHistory || plyIdx < 1 || plyIdx >= gameHistory.length) return;

    historyIndex = plyIdx;
    if (typeof selectedSquare !== 'undefined') selectedSquare = null;
    if (typeof currentLegalMoves !== 'undefined') currentLegalMoves = [];
    if (typeof renderBoard === 'function') renderBoard();
    if (typeof drawAllEvalGraphs === 'function') drawAllEvalGraphs();

    var rec = gameHistory[plyIdx];
    var prev = gameHistory[plyIdx - 1];
    var cls = rec.classification;

    // Draw comparison arrow on board
    if (cls && (cls.key === 'brilliant' || cls.key === 'great')) {
        if (rec.moveObj && rec.moveObj.from && rec.moveObj.to) {
            window.drawArrow(rec.moveObj.from, rec.moveObj.to, cls.color);
        }
    } else if ((prev && prev.nextBestUci && prev.nextBestUci.length >= 4) || (rec.bestMoveUci && rec.bestMoveUci.length >= 4)) {
        var bUci = (prev && prev.nextBestUci && prev.nextBestUci.length >= 4) ? prev.nextBestUci : rec.bestMoveUci;
        window.drawArrow(bUci.slice(0, 2), bUci.slice(2, 4), 'rgba(129, 182, 76, 0.92)');
    }

    if (cls && rec.moveObj) {
        var st = document.getElementById('status');
        if (st) {
            st.innerText = Math.ceil(plyIdx / 2) + (plyIdx % 2 === 1 ? '. ' : '... ') +
                rec.moveObj.san + ' — ' + cls.label + (cls.reason ? (' (' + cls.reason + ')') : '');
        }
    }
};

window.updateAccuracySummary = function() {
    if (window._jcServerSummaryMoveCount && typeof gameHistory !== 'undefined' && gameHistory && gameHistory.length === window._jcServerSummaryMoveCount) {
        return;
    }
    var wTotal = 0, bTotal = 0, wCount = 0, bCount = 0;
    if (typeof gameHistory === 'undefined' || !Array.isArray(gameHistory)) return;

    gameHistory.forEach(function(rec, idx) {
        if (idx === 0 || !rec.moveObj) return;
        var acc;
        if (rec.classification && typeof rec.classification.move_acc === 'number') {
            acc = rec.classification.move_acc;
        } else {
            var prevCp = gameHistory[idx - 1].cp || 0;
            var currCp = rec.cp !== undefined ? rec.cp : prevCp;
            var isW = (rec.moveObj.color === 'w');
            var wpB = isW ? _jcCpToWinProb(prevCp) : (100.0 - _jcCpToWinProb(prevCp));
            var wpA = isW ? _jcCpToWinProb(currCp) : (100.0 - _jcCpToWinProb(currCp));
            var drop = Math.max(0, wpB - wpA);
            acc = Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * drop) - 3.1669));
        }
        if (rec.moveObj.color === 'w') { wTotal += acc; wCount++; }
        else { bTotal += acc; bCount++; }
    });

    var wAvg = wCount > 0 ? (Math.round((wTotal / wCount) * 10) / 10) : 100.0;
    var bAvg = bCount > 0 ? (Math.round((bTotal / bCount) * 10) / 10) : 100.0;
    matchAccuracyData.wAcc = wAvg;
    matchAccuracyData.bAcc = bAvg;

    if (typeof safeText === 'function') {
        safeText(['white-acc-text', 'k-w-acc', 'modal-p1-acc'], wAvg + '%');
        safeText(['black-acc-text', 'k-b-acc', 'modal-p2-acc'], bAvg + '%');
    }
};

// ============================================================================
// BOARD SQUARE SVG BADGE & DESKTOP MOVE HISTORY BADGE OVERLAYS
// ============================================================================
window.renderBoardMoveBadge = function() {
    if (typeof gameHistory === 'undefined' || !gameHistory || typeof historyIndex === 'undefined') return;
    $('.jc-chesscom-badge').remove();

    if (historyIndex <= 0 || historyIndex >= gameHistory.length) return;
    var rec = gameHistory[historyIndex];
    if (!rec || !rec.moveObj || !rec.moveObj.to) return;

    var cls = rec.classification || window.classifyMoveByEval(historyIndex);
    if (!cls) return;

    // Show badges ONLY after game ends, during analysis/review, or if Live Move Badges is explicitly ON
    var liveSel = document.getElementById('setting-live-feedback');
    var liveOn = liveSel ? (liveSel.value === 'on') : (localStorage.getItem('chess_live_feedback') === 'on');
    var isReviewing = (typeof isAnalysisBranchMode !== 'undefined' && isAnalysisBranchMode) ||
                      (typeof isMatchOver === 'function' && isMatchOver());

    if (!liveOn && !isReviewing) return;

    var $sq = $('#board [data-square="' + rec.moveObj.to + '"]');
    if (!$sq.length) return;

    // Remove older plain-text badge from mod_core.js so there's never a duplicate badge
    $sq.find('.move-badge, .eval-badge, .classification-badge').remove();

    var meta = window.JC_BADGE_META[cls.key] || cls;
    var innerHtml = window.jcBuildBadgeInnerHtml(cls.key, cls);
    var extraCls = (cls.key === 'brilliant') ? ' jc-badge-brilliant' : '';
    var titleTxt = (cls.label || '') + (cls.reason ? (' — ' + cls.reason) : '');

    $sq.append(
        '<div class="jc-chesscom-badge' + extraCls + '" title="' + titleTxt.replace(/"/g, '&quot;') + '" ' +
        'style="background:' + (meta.color || '#81b64c') + ';color:' + (meta.text || '#fff') + ';">' +
        innerHtml + '</div>'
    );
};


window.updateCoachReasoningBanner = function() {
    var bubble = document.getElementById('coach-bubble');
    if (!bubble || typeof gameHistory === 'undefined' || !gameHistory || typeof historyIndex === 'undefined') return;

    var isReviewing = (typeof isAnalysisBranchMode !== 'undefined' && isAnalysisBranchMode) ||
                      (typeof isMatchOver === 'function' && isMatchOver());
    var liveSel = document.getElementById('setting-live-feedback');
    var liveOn = liveSel ? (liveSel.value === 'on') : (localStorage.getItem('chess_live_feedback') === 'on');

    if (historyIndex <= 0 || historyIndex >= gameHistory.length || (!isReviewing && !liveOn)) {
        bubble.style.display = 'none';
        return;
    }

    var rec = gameHistory[historyIndex];
    if (!rec || !rec.moveObj) return;
    var cls = rec.classification || window.classifyMoveByEval(historyIndex);
    if (!cls) return;

    var meta = window.JC_BADGE_META[cls.key] || cls;
    var iconHtml = '<span class="jc-k-icon" style="width:18px;height:18px;margin-right:6px;background:' + (meta.color || '#81b64c') + ';color:' + (meta.text || '#fff') + ';">' +
                   window.jcBuildBadgeInnerHtml(cls.key, cls) + '</span>';
    var smartTag = (rec.smartTier === 'sharp') ? ' ⚡Sharp' : '';
    var depthTag = rec.evalDepth ? (' <span style="color:#888;font-size:10px;">(D' + rec.evalDepth + smartTag + ')</span>') : '';
    var reasonText = cls.reason || cls.label || '';
    var moveBookVar = cls.opening || rec.opening_book || '';
    if (moveBookVar && reasonText.indexOf(moveBookVar) === -1 && cls.key === 'book') {
        reasonText = 'Book: ' + moveBookVar + (reasonText && reasonText !== 'Book' ? (' • ' + reasonText) : '');
    }

    bubble.style.display = 'flex';
    bubble.style.borderLeftColor = meta.color || '#81b64c';
    bubble.innerHTML = iconHtml +
        '<div style="line-height:1.35;min-width:0;">' +
        '<b style="color:' + (meta.color || '#fff') + ';">' + (cls.label || '') + '</b>' +
        ' <span style="color:#aaa;">(' + rec.moveObj.san + ')</span>' + depthTag +
        ' <span style="color:#e4e4e4;">· ' + reasonText + '</span>' +
        '</div>';
};

window.syncMoveHistoryBadges = function() {
    var box = document.getElementById('desktop-moves-list');
    if (!box || box.offsetParent === null || typeof gameHistory === 'undefined') return;
    var liveSel = document.getElementById('setting-live-feedback');
    var liveOn = liveSel ? (liveSel.value === 'on') : (localStorage.getItem('chess_live_feedback') === 'on');
    var isReviewing = (typeof isAnalysisBranchMode !== 'undefined' && isAnalysisBranchMode) ||
                      (typeof isMatchOver === 'function' && isMatchOver());
    var chips = box.querySelectorAll('.d-move-chip');
    if (!liveOn && !isReviewing) {
        for (var r = 0; r < chips.length; r++) {
            var op = chips[r].querySelector('.jc-move-pill');
            if (op) op.parentNode.removeChild(op);
        }
        return;
    }
    for (var i = 0; i < chips.length; i++) {
        var chip = chips[i];
        var oldPill = chip.querySelector('.jc-move-pill');
        if (oldPill) oldPill.parentNode.removeChild(oldPill);

        var oc = chip.getAttribute('onclick') || '';
        var m = oc.match(/jumpToHistoryPly\((\d+)\)/);
        if (!m) continue;
        var ply = parseInt(m[1], 10);
        var rec = gameHistory[ply];
        if (!rec || !rec.classification) continue;
        var cls = rec.classification;

        // Show clean pill in Move History for Book, Brilliant, Great, Inaccuracy, Mistake, Miss, Blunder
        if (cls.key === 'book' || cls.key === 'brilliant' || cls.key === 'great' ||
            cls.key === 'inaccuracy' || cls.key === 'mistake' || cls.key === 'miss' || cls.key === 'blunder') {
            var meta = window.JC_BADGE_META[cls.key] || cls;
            var span = document.createElement('span');
            span.className = 'jc-move-pill';
            span.style.background = meta.color;
            span.style.color = meta.text || '#fff';
            span.title = cls.label;
            span.style.width = '16px'; span.style.padding = '0'; span.style.borderRadius = '50%';
            span.innerHTML = window.jcBuildBadgeInnerHtml(cls.key, cls);
            chip.appendChild(span);
        }
    }
};

// ============================================================================
// CHESS.COM EVALUATION GRAPH WITH RED BASELINE & ALL CLASSIFICATION DOTS
// ============================================================================
function renderChessComGraphOnCanvas(canvasId, isInteractive) {
    var canvas = document.getElementById(canvasId);
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    if (!ctx) return;

    var parentEl = canvas.parentElement;
    var parentInnerW = parentEl ? Math.max(120, parentEl.clientWidth - 14) : 300;
    var rect = canvas.getBoundingClientRect();
    var w = Math.min(parentInnerW, Math.round(rect.width || parentInnerW));
    var h = (canvasId === 'kundli-eval-graph') ? 96 : 42;
    if (w < 100) w = Math.max(100, parentInnerW);

    var dpr = Math.max(1, Math.min(window.devicePixelRatio || 1, 3));
    var targetW = Math.round(w * dpr);
    var targetH = Math.round(h * dpr);
    if (canvas.width !== targetW) canvas.width = targetW;
    if (canvas.height !== targetH) canvas.height = targetH;
    canvas.style.width = '100%';
    canvas.style.maxWidth = '100%';
    canvas.style.height = h + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;

    var len = (typeof gameHistory !== 'undefined' && gameHistory) ? gameHistory.length : 0;
    if (len === 0) {
        ctx.fillStyle = '#181715';
        ctx.fillRect(0, 0, w, h);
        return;
    }

    // 1. Dark Background
    ctx.fillStyle = '#1e1d1a';
    ctx.fillRect(0, 0, w, h);

    var midY = h / 2;
    var step = (len <= 1) ? w : (w / (len - 1));

    function getNormalizedEvalScore(rec) {
        if (!rec) return 50.0;
        if (rec.evalScore !== undefined && !isNaN(rec.evalScore)) {
            return Number(rec.evalScore);
        }
        if (rec.cp !== undefined && !isNaN(rec.cp)) {
            return Math.max(2.0, Math.min(98.0, _jcCpToWinProb(rec.cp)));
        }
        return 50.0;
    }

    // Support LIVE move-by-move graph drawing while deep scan is running!
    var drawLimit = len;
    var isLiveScanning = (typeof window._jcScanAnalyzedUpTo === 'number' && window._jcScanAnalyzedUpTo >= 0 && window._jcScanAnalyzedUpTo < len);
    if (isLiveScanning) {
        drawLimit = Math.max(1, Math.min(len, window._jcScanAnalyzedUpTo + 1));
    }

    // 2. White Advantage Fill (Under the curve up to drawLimit)
    ctx.beginPath();
    ctx.moveTo(0, h);
    for (var i = 0; i < drawLimit; i++) {
        var sc = getNormalizedEvalScore(gameHistory[i]);
        var clamped = Math.max(3, Math.min(97, sc));
        var x = (len === 1) ? w : (i * step);
        var y = h - (clamped / 100.0) * h;
        ctx.lineTo(x, y);
    }
    var lastX = (len === 1) ? w : ((drawLimit - 1) * step);
    ctx.lineTo(lastX, h);
    ctx.closePath();
    ctx.fillStyle = 'rgba(244, 242, 236, 0.94)';
    ctx.fill();

    // 3. CLEAN NEUTRAL SOLID CENTER LINE
    ctx.beginPath();
    ctx.strokeStyle = 'rgba(160, 158, 150, 0.38)';
    ctx.lineWidth = 1.0;
    ctx.setLineDash([]);
    ctx.moveTo(0, midY);
    ctx.lineTo(w, midY);
    ctx.stroke();

    // 4. Green Trendline on Top (draws progressively live!)
    ctx.beginPath();
    ctx.strokeStyle = '#81b64c';
    ctx.lineWidth = 2.2;
    for (var j = 0; j < drawLimit; j++) {
        var sc2 = getNormalizedEvalScore(gameHistory[j]);
        var cl2 = Math.max(3, Math.min(97, sc2));
        var x2 = (len === 1) ? w : (j * step);
        var y2 = h - (cl2 / 100.0) * h;
        if (j === 0) ctx.moveTo(x2, y2);
        else ctx.lineTo(x2, y2);
    }
    ctx.stroke();

    // 5. Active Move Scrubber Line (or Glowing Live Scanner Beam while analyzing)
    if (isLiveScanning && len > 1) {
        var scanX = (drawLimit - 1) * step;
        ctx.beginPath();
        ctx.strokeStyle = '#1baca6';
        ctx.lineWidth = 2.2;
        ctx.moveTo(scanX, 0);
        ctx.lineTo(scanX, h);
        ctx.stroke();
    } else {
        var activeIdx = (typeof historyIndex !== 'undefined') ? historyIndex : (len - 1);
        if (activeIdx >= 0 && activeIdx < len && len > 1) {
            var cx = activeIdx * step;
            ctx.beginPath();
            ctx.strokeStyle = '#f0c15c';
            ctx.lineWidth = 1.6;
            ctx.moveTo(cx, 0);
            ctx.lineTo(cx, h);
            ctx.stroke();
        }
    }

    // 6. Clean Graph Mode (no white-ring dots)
    // 7. Interactive Scrubber Tap (Jump to Move)
    if (!canvas.dataset.graphBound) {
        canvas.dataset.graphBound = "1";
        canvas.style.cursor = "pointer";

        function onGraphTap(e) {
            var crect = canvas.getBoundingClientRect();
            var clientX = (e.touches && e.touches[0]) ? e.touches[0].clientX : e.clientX;
            var clickX = clientX - crect.left;
            var ratio = Math.max(0, Math.min(1, clickX / crect.width));
            var targetPly = Math.round(ratio * (gameHistory.length - 1));

            if (targetPly >= 0 && targetPly < gameHistory.length) {
                historyIndex = targetPly;
                if (typeof renderBoard === 'function') renderBoard();
                if (typeof updateStatus === 'function') updateStatus();
                if (typeof showAnalysisStatus === 'function') showAnalysisStatus();
                if (typeof playSoundForHistoryRec === 'function') playSoundForHistoryRec(gameHistory[historyIndex]);
                if (window.drawAllEvalGraphs) window.drawAllEvalGraphs();
            }
        }

        canvas.addEventListener('click', onGraphTap);
        canvas.addEventListener('touchstart', onGraphTap, { passive: true });
    }
}

window.renderChessComGraphOnCanvas = renderChessComGraphOnCanvas;
window.renderEvaluationGraphWithBaseline = function(canvasId) { renderChessComGraphOnCanvas(canvasId); };

window.drawAllEvalGraphs = function() {
    var ids = [
        'kundli-eval-graph',
        'main-eval-graph',
        'report-eval-canvas',
        'main-eval-canvas',
        'eval-graph-canvas'
    ];
    ids.forEach(function(id) {
        var el = document.getElementById(id);
        if (el) renderChessComGraphOnCanvas(id);
    });
};

window.drawKundliGraph = function() {
    renderChessComGraphOnCanvas('kundli-eval-graph');
};

// ============================================================================
// AUTOMATIC LIVE-EVAL & KUNDLI HOOKS (NO CHANGES NEEDED IN mod_core / mod_extras)
// ============================================================================
$(document).ajaxSuccess(function(event, xhr, settings) {
    if (!settings || !settings.url || settings.url.indexOf('/eval') === -1) return;
    if (typeof gameHistory === 'undefined' || !Array.isArray(gameHistory)) return;

    var data = null;
    try { data = JSON.parse(xhr.responseText); } catch (e) { return; }
    if (!data) return;

    var reqFen = _jcExtractFormParam(settings.data, 'fen');
    if (!reqFen) return;
    var reqKey = _jcFenKey(reqFen);

    // Attach MultiPV-2 (`second_cp`) + FEN Book status onto matching gameHistory entry
    var matchedIndices = [];
    for (var i = 0; i < gameHistory.length; i++) {
        var rec = gameHistory[i];
        if (!rec || !rec.fen) continue;
        if (rec.fen === reqFen || _jcFenKey(rec.fen) === reqKey) {
            if (data.cp !== undefined) rec.cp = Number(data.cp);
            if (data.score !== undefined) rec.evalScore = Number(data.score);
            if (data.best_uci) rec.nextBestUci = data.best_uci;
            if (data.best_san) rec.nextBestSan = data.best_san;
            if (data.second_cp !== undefined && data.second_cp !== null) rec.nextSecondCp = Number(data.second_cp);
            if (data.second_uci) rec.nextSecondUci = data.second_uci;
            if (gameHistory[i + 1]) {
                if (data.best_uci) gameHistory[i + 1].bestMoveUci = data.best_uci;
                if (data.best_san) gameHistory[i + 1].bestMoveSan = data.best_san;
                if (data.second_cp !== undefined && data.second_cp !== null) gameHistory[i + 1].prevSecondCp = Number(data.second_cp);
            }
            if (data.in_book !== undefined) rec.in_book = !!data.in_book;
            if (data.opening) rec.opening_book = data.opening;
            matchedIndices.push(i);
        }
    }

    for (var m = 0; m < matchedIndices.length; m++) {
        var idx = matchedIndices[m];
        if (idx > 0) window.classifyMoveFromServer(idx);
        if (idx + 1 < gameHistory.length) window.classifyMoveFromServer(idx + 1);
    }

    // If Kundli Report modal is currently open, refresh the full 11-class summary automatically
    var kModal = document.getElementById('kundli-modal');
    if (kModal && kModal.style.display && kModal.style.display !== 'none') {
        window.scheduleFullGameClassify(350);
    }
});

// Auto-trigger graph + full Chess.com 11-class classification when Report Modal is opened

// ============================================================================
// DRAG & DROP .PGN FILE + LOAD .PGN FILE + CLOUD/LOCAL SF18 DEEP ANALYZER (v127)
// ============================================================================
window.handlePgnFileObject = function(file) {
    if (!file) return;
    var reader = new FileReader();
    reader.onload = function(ev) {
        var text = String((ev && ev.target && ev.target.result) ? ev.target.result : '').trim();
        if (!text) {
            alert('The selected PGN file is empty.');
            return;
        }
        window.injectPgnAnalyzerBox();
        var kModal = document.getElementById('kundli-modal');
        if (kModal && kModal.style.display === 'none') {
            kModal.style.display = 'flex';
        }
        var inp = document.getElementById('jc-pgn-import-input');
        if (inp) inp.value = text;
        var dropLbl = document.getElementById('jc-pgn-drop-label');
        if (dropLbl) dropLbl.innerText = 'Loaded: ' + (file.name || 'game.pgn');
        window.loadAndAnalyzePastedPGN();
    };
    reader.readAsText(file);
};

window.injectPgnAnalyzerBox = function() {
    window._jcEnsureLiveProgressBar();
    if (document.getElementById('jc-pgn-analyzer-box')) return;
    var kModal = document.getElementById('kundli-modal');
    if (!kModal) return;
    var progWrap = document.getElementById('kundli-progress-wrap');
    if (!progWrap || !progWrap.parentNode) return;

    var box = document.createElement('div');
    box.id = 'jc-pgn-analyzer-box';
    box.style.cssText = 'background:#181715;border:1px solid #312f2c;border-radius:6px;padding:8px;margin-bottom:8px;text-align:left;';
    box.innerHTML = '' +
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;gap:6px;flex-wrap:wrap;">' +
            '<span style="font-size:10.5px;color:#1baca6;font-weight:700;text-transform:uppercase;">PGN File & Smart Analysis</span>' +
            '<select id="jc-deep-engine-mode" style="width:auto;max-width:190px;background:#121110;color:#f0c15c;border:1px solid #3a3732;padding:3px 6px;border-radius:4px;font-size:10px;font-weight:bold;">' +
                '<option value="cloud" selected>☁ Cloud SF18 + Auto Offline</option>' +
                '<option value="local_deep">🧠 Local SF18 NNUE (Offline)</option>' +
                '<option value="local_fast">⚡ Local SF11 (Ultra Fast)</option>' +
            '</select>' +
        '</div>' +
        '<div style="display:flex;justify-content:space-between;align-items:center;background:#121110;border:1px solid #2b2926;border-radius:5px;padding:6px 8px;margin-bottom:6px;gap:8px;">' +
            '<div style="min-width:0;">' +
                '<div style="font-size:11px;color:#8cc8ff;font-weight:700;">✨ Smart Analysis (Adaptive Depth)</div>' +
                '<div style="font-size:9.5px;color:#888;">Boosts depth (+2/+3) on sharp tactics & king attacks; faster on book/simple moves.</div>' +
            '</div>' +
            '<label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;white-space:nowrap;font-size:11px;font-weight:bold;color:#81b64c;">' +
                '<input type="checkbox" id="jc-smart-analysis-toggle" checked style="width:16px;height:16px;accent-color:#1baca6;cursor:pointer;"> ON' +
            '</label>' +
        '</div>' +
        '<div id="jc-pgn-dropzone" style="border:1.5px dashed #4a5568;border-radius:5px;padding:8px;text-align:center;background:#131210;cursor:pointer;margin-bottom:6px;transition:border-color 0.15s;">' +
            '<div id="jc-pgn-drop-label" style="font-size:11px;color:#90c2ff;font-weight:700;">📂 Drag & Drop .PGN File Here (or Click to Browse)</div>' +
            '<div style="font-size:9.5px;color:#777;margin-top:2px;">Works with Chess.com, Chessis & Lichess .pgn files</div>' +
            '<input type="file" id="jc-pgn-file-input" accept=".pgn,.txt" style="display:none;">' +
        '</div>' +
        '<textarea id="jc-pgn-import-input" placeholder="...or paste PGN text here (1. e4 c5 2. Nf3 ...)" ' +
        'style="width:100%;height:50px;background:#121110;color:#e0e0e0;border:1px solid #3a3732;border-radius:4px;padding:6px;font-family:monospace;font-size:10.5px;box-sizing:border-box;resize:vertical;"></textarea>' +
        '<div style="display:flex;gap:5px;margin-top:5px;">' +
            '<button type="button" id="jc-btn-browse-pgn" style="background:#252c36;color:#90c2ff;border:1px solid #5c9ded;padding:7px 9px;border-radius:4px;font-size:11px;font-weight:bold;cursor:pointer;">📂 Load PGN File</button>' +
            '<button type="button" onclick="window.loadAndAnalyzePastedPGN()" style="flex:1;background:#1baca6;color:#fff;border:none;padding:7px 10px;border-radius:4px;font-size:11px;font-weight:bold;cursor:pointer;">Analyze PGN</button>' +
            '<button type="button" onclick="document.getElementById(\'jc-pgn-import-input\').value=\'\';" style="background:#2c2a27;color:#ccc;border:1px solid #444;padding:7px 8px;border-radius:4px;font-size:11px;cursor:pointer;">Clear</button>' +
        '</div>';
    progWrap.parentNode.insertBefore(box, progWrap);
    var dSel = document.getElementById('report-depth-select');
    if (dSel) {
        var extraDepths = [['15', 'Depth 15 (Sharp)'], ['16', 'Depth 16 (Pro NNUE)'], ['18', 'Depth 18 (Master)']];
        for (var di = 0; di < extraDepths.length; di++) {
            if (!dSel.querySelector('option[value="' + extraDepths[di][0] + '"]')) {
                var optD = document.createElement('option');
                optD.value = extraDepths[di][0];
                optD.text = extraDepths[di][1];
                dSel.appendChild(optD);
            }
        }
        dSel.value = '14';
    }

    var fileInput = document.getElementById('jc-pgn-file-input');
    var dropZone = document.getElementById('jc-pgn-dropzone');
    var browseBtn = document.getElementById('jc-btn-browse-pgn');

    if (browseBtn && fileInput) {
        browseBtn.addEventListener('click', function() { fileInput.click(); });
    }
    if (dropZone && fileInput) {
        dropZone.addEventListener('click', function() { fileInput.click(); });
        dropZone.addEventListener('dragover', function(e) {
            e.preventDefault();
            e.stopPropagation();
            dropZone.style.borderColor = '#1baca6';
            dropZone.style.background = '#172624';
        });
        dropZone.addEventListener('dragleave', function(e) {
            e.preventDefault();
            e.stopPropagation();
            dropZone.style.borderColor = '#4a5568';
            dropZone.style.background = '#131210';
        });
        dropZone.addEventListener('drop', function(e) {
            e.preventDefault();
            e.stopPropagation();
            dropZone.style.borderColor = '#4a5568';
            dropZone.style.background = '#131210';
            var files = e.dataTransfer ? e.dataTransfer.files : null;
            if (files && files.length > 0) {
                window.handlePgnFileObject(files[0]);
            }
        });
    }
    if (fileInput) {
        fileInput.addEventListener('change', function(e) {
            var files = e.target ? e.target.files : null;
            if (files && files.length > 0) {
                window.handlePgnFileObject(files[0]);
                fileInput.value = '';
            }
        });
    }
};

// Also allow Drag & Drop of any .pgn file ANYWHERE on the main window!
(function bindGlobalPgnDrop() {
    if (window._jcGlobalPgnDropBound) return;
    window._jcGlobalPgnDropBound = true;
    window.addEventListener('dragover', function(e) {
        if (e.dataTransfer && e.dataTransfer.types && e.dataTransfer.types.indexOf('Files') !== -1) {
            e.preventDefault();
        }
    });
    window.addEventListener('drop', function(e) {
        var files = e.dataTransfer ? e.dataTransfer.files : null;
        if (files && files.length > 0) {
            var fn = String(files[0].name || '').toLowerCase();
            if (fn.indexOf('.pgn') !== -1 || fn.indexOf('.txt') !== -1) {
                e.preventDefault();
                window.handlePgnFileObject(files[0]);
            }
        }
    });
})();

window.loadAndAnalyzePastedPGN = function() {
    var inp = document.getElementById('jc-pgn-import-input');
    var rawPgn = inp ? inp.value.trim() : '';
    if (!rawPgn) {
        alert('Please drop/load a .pgn file or paste PGN text first.');
        return;
    }

    var tempChess = new Chess();
    var loaded = tempChess.load_pgn(rawPgn, { sloppy: true });
    try {
        var _wM = rawPgn.match(/\[WhiteElo\s+"(\d+)"\]/i);
        var _bM = rawPgn.match(/\[BlackElo\s+"(\d+)"\]/i);
        var _rM = rawPgn.match(/\[Result\s+"([^"]+)"\]/i);
        window._jcPgnMeta = {
            white_elo: _wM ? parseInt(_wM[1], 10) : null,
            black_elo: _bM ? parseInt(_bM[1], 10) : null,
            result: (_rM && _rM[1] !== '*') ? _rM[1].trim() : null
        };
    } catch (e) {}
    if (!loaded) {
        alert('Invalid PGN format. Please check the moves and try again.');
        return;
    }

    var verboseMoves = tempChess.history({ verbose: true });
    if (!verboseMoves || verboseMoves.length === 0) {
        alert('No moves found in this PGN.');
        return;
    }

    if (typeof stopAllActiveMatchProcesses === 'function') stopAllActiveMatchProcesses();
    isAnalysisBranchMode = true;
    matchEnded = true;

    window.gameMode = 'archive';
    try { gameMode = 'archive'; } catch (e) {}
    window._jcLockedGameOpening = '';
    var headers = (typeof tempChess.header === 'function') ? tempChess.header() : {};
    var wHdr = (headers && headers.White) ? headers.White : 'White';
    var bHdr = (headers && headers.Black) ? headers.Black : 'Black';
    window.activeWhiteDisplayName = wHdr;
    window.activeBlackDisplayName = bHdr;
    if (typeof safeText === 'function') {
        safeText(['bottom-player-name', 'kundli-w-name'], wHdr);
        safeText('bottom-player-label', 'White');
        safeText(['top-player-name', 'kundli-b-name'], bHdr);
        safeText('top-player-label', 'Black');
    }
    ['top-bot-pills', 'bottom-bot-pills', 'live-player-elo-pill', 'top-bot-avatar', 'bottom-bot-avatar'].forEach(function(id) {
        var el = document.getElementById(id); if (el) el.style.display = 'none';
    });
    if (headers && (headers.ECO || headers.Opening)) {
        var opStr = [headers.ECO, headers.Opening].filter(Boolean).join(': ');
        var opBar = document.getElementById('opening-bar');
        if (opBar && opStr) opBar.innerText = opStr;
    }

    var startFen = (headers && headers.FEN) ? String(headers.FEN).trim() : '';
    if (startFen) {
        game.load(startFen);
    } else {
        game.reset();
    }
    gameHistory = [{
        fen: game.fen(), move: null, moveObj: null, soundType: 'move',
        evalScore: startFen ? 50.0 : 51.8, evalText: startFen ? '0.0' : '+0.2', cp: startFen ? 0 : 20,
        bestMoveUci: '', bestMoveSan: '',
        nextBestUci: startFen ? '' : 'e2e4', nextBestSan: startFen ? '' : 'e4', nextSecondCp: startFen ? null : 15,
        in_book: !startFen
    }];

    for (var i = 0; i < verboseMoves.length; i++) {
        var mv = game.move({
            from: verboseMoves[i].from,
            to: verboseMoves[i].to,
            promotion: verboseMoves[i].promotion || 'q'
        });
        if (!mv) break;
        var _sType = (typeof detectMoveSoundType === 'function') ? detectMoveSoundType(game, mv) : (mv.captured ? 'capture' : ((mv.san && mv.san.indexOf('+') !== -1) ? 'check' : 'move'));
        gameHistory.push({
            fen: game.fen(),
            move: { from: mv.from, to: mv.to },
            moveObj: mv,
            soundType: _sType,
            evalScore: 50.0,
            evalText: '0.0',
            cp: 0,
            bestMoveUci: '',
            bestMoveSan: ''
        });
    }

    if (typeof window.jcApplyPgnClocksToHistory === 'function') window.jcApplyPgnClocksToHistory(rawPgn);
    historyIndex = gameHistory.length - 1;
    if (typeof renderBoard === 'function') renderBoard();
    if (typeof window.syncDesktopMovesList === 'function') window.syncDesktopMovesList();

    window.runFullPgnStockfishScan();
};

var _jcPgnScanToken = 0;
window._jcScanAnalyzedUpTo = null;

// Guarantee a crisp, always-visible horizontal progress bar inside #kundli-progress-wrap
window._jcEnsureLiveProgressBar = function() {
    var wrap = document.getElementById('kundli-progress-wrap');
    if (wrap) {
        wrap.style.display = 'block';
        wrap.style.visibility = 'visible';
        var oldBg = wrap.querySelector('.progress-bar-bg, .jc-live-prog-track');
        if (oldBg) oldBg.style.display = 'none';
    }
    return {
        wrap: wrap,
        txt: document.getElementById('kundli-progress-text'),
        fill: null
    };
};

// Instant zero-lag client-side live metrics & Move Quality table updater (runs on EVERY move during scan!)
window._jcComputeLiveSummaryUpTo = function(maxPly) {
    if (typeof gameHistory === 'undefined' || !gameHistory || maxPly < 1) return null;
    var keysOrder = ['book', 'brilliant', 'great', 'best', 'excellent', 'good', 'forced', 'inaccuracy', 'mistake', 'miss', 'blunder'];
    var wCounts = {}, bCounts = {};
    for (var ki = 0; ki < keysOrder.length; ki++) {
        wCounts[keysOrder[ki]] = 0;
        bCounts[keysOrder[ki]] = 0;
    }
    var wAccs = [], bAccs = [], wCpls = [], bCpls = [];
    var phases = { wO: [], bO: [], wM: [], bM: [], wE: [], bE: [] };

    for (var i = 1; i <= maxPly && i < gameHistory.length; i++) {
        var prev = gameHistory[i - 1];
        var curr = gameHistory[i];
        if (!prev || !curr || !curr.moveObj) continue;
        var cls = curr.classification || window.classifyMoveByEval(i);
        var isW = (curr.moveObj.color === 'w');
        var side = isW ? 'w' : 'b';
        var cpB = Number(prev.cp || 0);
        var cpA = Number(curr.cp !== undefined ? curr.cp : cpB);
        var cpl = Math.min(800, Math.max(0, isW ? (cpB - cpA) : (cpA - cpB)));
        var acc = (cls && typeof cls.move_acc === 'number') ? cls.move_acc : 85.0;

        if (cls && cls.key) {
            if (isW && wCounts[cls.key] !== undefined) wCounts[cls.key]++;
            else if (!isW && bCounts[cls.key] !== undefined) bCounts[cls.key]++;
        }
        if (isW) { wAccs.push(acc); wCpls.push(cpl); }
        else { bAccs.push(acc); bCpls.push(cpl); }

        if (i <= 20) phases[side + 'O'].push(cpl);
        else if (i <= 56) phases[side + 'M'].push(cpl);
        else phases[side + 'E'].push(cpl);
    }

    function _avg(arr) { return arr.length ? (arr.reduce(function(a, b) { return a + b; }, 0) / arr.length) : 0; }
    function _grade(arr) {
        if (!arr.length) return '--';
        var a = _avg(arr);
        if (a <= 18) return 'A+';
        if (a <= 38) return 'A';
        if (a <= 68) return 'B';
        if (a <= 115) return 'C';
        return 'D';
    }
    var _ctxMeta = (typeof window._jcGetGameEloContext === 'function')
        ? window._jcGetGameEloContext()
        : { wBase: 1200, bBase: 1600, wRes: null, bRes: null, result: null };

    function _elo(acc, acpl, counts, side) {
        var a = Math.max(0, Math.min(100, Number(acc || 0)));
        var c = Math.max(0, Number(acpl || 0));
        var pts = [[25,300],[45,525],[55,725],[65,975],[72,1225],[78,1500],[84,1850],[88,2150],[91,2400],[94,2650],[97,2875],[100,3100]];
        var eAcc = pts[0][1];
        if (a >= 100) eAcc = 3100;
        else {
            for (var p = 0; p < pts.length - 1; p++) {
                if (a >= pts[p][0] && a <= pts[p + 1][0]) {
                    var t = (a - pts[p][0]) / (pts[p + 1][0] - pts[p][0]);
                    eAcc = pts[p][1] + t * (pts[p + 1][1] - pts[p][1]);
                    break;
                }
            }
        }
        var eKauf = Math.max(300, Math.min(3100, (a - 62) * 100));
        var effCpl = Math.min(c, Math.max(25, (100 - a) * 4.5));
        var eAcpl = 300 + 2750 * Math.exp(-effCpl / 95);
        var rawPerf = 0.68 * eAcc + 0.18 * eKauf + 0.14 * eAcpl;

        var nonBook = 0;
        if (counts) {
            var pen = Math.min(380,
                (counts.blunder || counts.Blunder || 0) * 50 +
                (counts.miss || counts.Miss || 0) * 22 +
                (counts.mistake || counts.Mistake || 0) * 14 +
                (counts.inaccuracy || counts.Inaccuracy || 0) * 4
            );
            rawPerf = Math.max(250, rawPerf - pen);
            Object.keys(counts).forEach(function(k) {
                var kl = String(k || '').toLowerCase();
                if (kl !== 'book' && kl !== 'forced') nonBook += (counts[k] || 0);
            });
        }

        var baseElo = (side === 'w') ? _ctxMeta.wBase : (side === 'b' ? _ctxMeta.bBase : null);
        var oppElo = (side === 'w') ? _ctxMeta.bBase : (side === 'b' ? _ctxMeta.wBase : null);
        var res = (side === 'w') ? _ctxMeta.wRes : (side === 'b' ? _ctxMeta.bRes : null);

        var est = (baseElo !== null) ? (0.65 * rawPerf + 0.35 * baseElo) : rawPerf;
        if (res !== null) {
            var oppDiff = (oppElo !== null && baseElo !== null) ? Math.max(-2000, Math.min(2000, oppElo - baseElo)) : 0;
            if (res >= 0.99) {
                if (oppDiff >= 0) est += 90 + 0.10 * Math.min(800, oppDiff);
                else if (oppDiff >= -1200) est += 90 + 0.08 * oppDiff;
                else est += Math.max(-320, 90 + 0.21 * oppDiff);
            } else if (res <= 0.01) {
                if (oppDiff <= 0) est -= 90 + 0.10 * Math.min(800, -oppDiff);
                else est -= Math.max(10, 90 - 0.075 * Math.min(1100, oppDiff));
            } else {
                est += Math.max(-75, Math.min(75, 0.06 * oppDiff));
            }
        }
        if (nonBook < 12 && baseElo !== null) {
            var wLen = Math.min(1.0, (nonBook + 2) / 14.0);
            est = baseElo + wLen * (est - baseElo);
        } else if (nonBook >= 24 && a >= 85) {
            est += Math.min(60, (nonBook - 22) * 2.5);
        }
        return Math.max(200, Math.min(3000, Math.round(est / 25) * 25));
    }
    var wAcc = wAccs.length ? Math.round(_avg(wAccs) * 10) / 10 : 0;
    var bAcc = bAccs.length ? Math.round(_avg(bAccs) * 10) / 10 : 0;
    var wAcpl = Math.round(_avg(wCpls));
    var bAcpl = Math.round(_avg(bCpls));

    return {
        white: {
            accuracy: wAcc, acpl: wAcpl, est_elo: _elo(wAcc, wAcpl, wCounts, 'w'),
            opening_grade: _grade(phases.wO), middle_grade: _grade(phases.wM), endgame_grade: _grade(phases.wE),
            counts: wCounts
        },
        black: {
            accuracy: bAcc, acpl: bAcpl, est_elo: _elo(bAcc, bAcpl, bCounts, 'b'),
            opening_grade: _grade(phases.bO), middle_grade: _grade(phases.bM), endgame_grade: _grade(phases.bE),
            counts: bCounts
        }
    };
};

// Partial server /classify_game sync during scan so Brilliant/Great/Book/Miss update LIVE!
window._jcLiveServerSyncBusy = false;
window._jcRunLivePartialClassifierSync = function(maxPly, scanToken) {
    if (window._jcLiveServerSyncBusy || maxPly < 1) return;
    if (typeof gameHistory === 'undefined' || !Array.isArray(gameHistory)) return;
    var movesPayload = [];
    for (var i = 1; i <= maxPly && i < gameHistory.length; i++) {
        var prev = gameHistory[i - 1];
        var curr = gameHistory[i];
        if (!prev || !curr || !prev.fen || !curr.moveObj) continue;
        var mvUci = _jcMoveToUci(curr.moveObj);
        if (!mvUci || mvUci.length < 4) continue;
        movesPayload.push({
            fen_before: prev.fen,
            move_uci: mvUci,
            cp_before: (prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0,
            cp_after: (curr.cp !== undefined && !isNaN(curr.cp)) ? Number(curr.cp) : ((prev.cp !== undefined && !isNaN(prev.cp)) ? Number(prev.cp) : 0),
            best_uci: prev.nextBestUci || curr.bestMoveUci || '',
            second_cp: (prev.nextSecondCp !== undefined && prev.nextSecondCp !== null) ? Number(prev.nextSecondCp) : ((curr.prevSecondCp !== undefined && curr.prevSecondCp !== null) ? Number(curr.prevSecondCp) : null),
            shallow_cp: (curr.shallow_cp !== undefined && curr.shallow_cp !== null) ? Number(curr.shallow_cp) : null,
            shallow_best_uci: prev.shallow_best_uci || null
        });
    }
    if (!movesPayload.length) return;
    window._jcLiveServerSyncBusy = true;
    $.ajax({
        url: '/classify_game',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify((function() {
            var _c = window._jcGetGameEloContext();
            return window._jcMergeSeriousContext({ moves: movesPayload, player_elo: _jcGetPlayerElo(), white_elo: _c.wBase, black_elo: _c.bBase, result: _c.result }, false);
        })()),
        success: function(resp) {
            window._jcLiveServerSyncBusy = false;
            if (scanToken !== _jcPgnScanToken) return;
            if (!resp || resp.status !== 'ok' || !Array.isArray(resp.moves)) return;
            for (var k = 0; k < resp.moves.length; k++) {
                var pIdx = k + 1;
                if (gameHistory[pIdx]) {
                    var c = resp.moves[k];
                    c._fromServer = true;
                    gameHistory[pIdx].classification = c;
                    if (c.key === 'book') {
                        gameHistory[pIdx].in_book = true;
                        if (c.opening) gameHistory[pIdx].opening_book = c.opening;
                    }
                }
            }
            if (resp.summary) {
                window.applyKundliClassifierSummary(resp.summary);
            }
            window.drawAllEvalGraphs();
            window.syncMoveHistoryBadges();
        },
        error: function() {
            window._jcLiveServerSyncBusy = false;
        }
    });
};

window.runFullPgnStockfishScan = function(opts) {
    var __jcMyScanTok = ++window.__jcScanToken;
    opts = opts || {};
    if (typeof gameHistory === 'undefined' || !gameHistory || gameHistory.length <= 1) return;
    _jcPgnScanToken++;
    var myToken = _jcPgnScanToken;
    window._jcScanInProgress = true;
    window._jcLiveServerSyncBusy = false;
    window._jcScanAnalyzedUpTo = 0;
    if (typeof window.cancelProgressiveEval === 'function') window.cancelProgressiveEval();
    if (window._activeEvalXhr && window._activeEvalXhr.abort) { try { window._activeEvalXhr.abort(); } catch (e) {} }
    $.post('/cancel_analysis', {});

    // Clear stale classifications from previous game so metrics stream cleanly from move 1!
    for (var ci = 1; ci < gameHistory.length; ci++) {
        if (gameHistory[ci]) {
            delete gameHistory[ci].classification;
            delete gameHistory[ci]._classifiedSig;
        }
    }

    var depthSel = document.getElementById('report-depth-select');
    if (depthSel && !depthSel.querySelector('option[value="16"]')) {
        var opt16 = document.createElement('option');
        opt16.value = '16';
        opt16.text = 'Depth 16 (Pro NNUE)';
        depthSel.appendChild(opt16);
    }
    var scanDepth = opts.depth ? parseInt(opts.depth, 10) : (depthSel ? parseInt(depthSel.value, 10) : 14);
    if (isNaN(scanDepth) || scanDepth < 8) scanDepth = 14;

    var modeSel = document.getElementById('jc-deep-engine-mode');
    var engMode = opts.forceMode ? opts.forceMode : (modeSel ? modeSel.value : 'cloud');
    var activeMode = engMode;
    var smartChk = document.getElementById('jc-smart-analysis-toggle');
    var smartOn = smartChk ? (smartChk.checked ? 1 : 0) : 1;

    var total = gameHistory.length;
    var ui = window._jcEnsureLiveProgressBar();
    var progTxt = ui.txt;
    var progFill = ui.fill;
    var lastSrc = (activeMode === 'cloud') ? 'Cloud SF18' : activeMode;
    var lastDepth = scanDepth;
    var lastTier = 'standard';

    if (progTxt) progTxt.innerText = 'Starting Live Analysis (0/' + total + ' • 0%)...';
    if (progFill) progFill.style.width = '2%';
    window.drawAllEvalGraphs();

    function scanStep(idx) {
        if (myToken !== _jcPgnScanToken) return;
        if (idx >= total) {
            window._jcScanAnalyzedUpTo = null;
            if (progTxt) progTxt.innerText = 'Finalizing Tactics, Sacrifices & Coach Reasoning (100%)...';
            if (progFill) progFill.style.width = '100%';
            $.post('/release_deep_engine', {});
            if (typeof window.jcUpdateGameOverScanProgress === 'function') window.jcUpdateGameOverScanProgress(96, total, total);
            window.runFullGameClassifierSync(function(clsResp) {
                window._jcScanInProgress = false;
                window._jcGameOverAwaitScan = false;
                if (typeof window.jcFinishGameOverOdometer === 'function' && clsResp && clsResp.summary) window.jcFinishGameOverOdometer(clsResp.summary);
                if (myToken !== _jcPgnScanToken) return;
                var smartLbl = smartOn ? ' • Smart ON' : '';
                if (progTxt) progTxt.innerText = 'Deep Analysis Complete (' + lastSrc + ' • Base D' + scanDepth + smartLbl + ')!';
                if (progFill) progFill.style.width = '100%';
                window.updateCoachReasoningBanner();
                if (typeof window.syncAnalysisToVaultArchive === 'function') {
                    window.syncAnalysisToVaultArchive(scanDepth, lastSrc, clsResp && clsResp.summary ? clsResp.summary : null);
                }
                if (typeof window.triggerSilentAutoBackup === 'function') {
                    window.triggerSilentAutoBackup('deep_analysis_complete');
                }
            });
            return;
        }

        var pct = Math.max(2, Math.round(((idx + 1) / total) * 100));
        var tierBadge = (smartOn && lastTier === 'sharp') ? ' 🔥Sharp' : ((smartOn && lastTier === 'book') ? ' 📖Book' : '');
        if (progTxt) progTxt.innerText = 'Live Analysis ' + (idx + 1) + '/' + total + ' (' + pct + '%) • ' + lastSrc + ' (D' + lastDepth + tierBadge + ')';
        if (progFill) progFill.style.width = pct + '%';
        if (typeof window.jcUpdateGameOverScanProgress === 'function') window.jcUpdateGameOverScanProgress(pct, idx + 1, total);

        var _jcSmartOn = (function(){ try { var km=document.getElementById('kundli-modal'); if (km) { var cbs=km.querySelectorAll('input[type="checkbox"]'); for (var ci=0;ci<cbs.length;ci++){ if (__jcMyScanTok !== window.__jcScanToken) { window._jcScanInProgress = false; return; } var pt=((cbs[ci].parentNode&&cbs[ci].parentNode.textContent)||'')+' '+((cbs[ci].parentNode&&cbs[ci].parentNode.parentNode&&cbs[ci].parentNode.parentNode.textContent)||''); if (/smart\s*analysis/i.test(pt)) return !!cbs[ci].checked; } } return localStorage.getItem('jc_smart_analysis') !== '0'; } catch(e){ return true; } })();
        var stepTime = opts.autoSilent ? 0.22 : (!_jcSmartOn ? (typeof targetDepth !== 'undefined' && targetDepth >= 18 ? 42.0 : (typeof targetDepth !== 'undefined' && targetDepth >= 16 ? 22.0 : 12.0)) : ((activeMode === 'local_fast') ? 0.35 : (typeof targetDepth !== 'undefined' && targetDepth >= 18 ? 14.0 : 7.5)));
        var prevCpParam = (idx > 0 && gameHistory[idx - 1] && gameHistory[idx - 1].cp !== undefined) ? gameHistory[idx - 1].cp : '';

        $.ajax({
            url: '/deep_eval',
            method: 'POST',
            timeout: 14000,
            data: {
                fen: gameHistory[idx].fen,
                depth: scanDepth,
                time: stepTime,
                mode: activeMode,
                smart: smartOn,
                ply: idx,
                prev_cp: prevCpParam
            },
            success: function(data) {
            if (myToken !== _jcPgnScanToken) return;
            if (data && gameHistory[idx]) {
                // Never overwrite real engine name with terminal labels like "Checkmate" or "Draw"
                if (data.source && data.source !== 'Checkmate' && data.source !== 'Draw' && data.source !== 'Error') {
                    lastSrc = data.source;
                }
                if (data.smart_tier) lastTier = data.smart_tier;
                if (data.depth) {
                    lastDepth = Number(data.depth);
                    gameHistory[idx].evalDepth = lastDepth;
                }
                if (data.smart_tier) gameHistory[idx].smartTier = data.smart_tier;
                if (data.cloud_offline && activeMode === 'cloud') {
                    activeMode = 'local_deep';
                }
                gameHistory[idx].cp = (data.cp !== undefined) ? Number(data.cp) : 0;
                gameHistory[idx].evalScore = (data.score !== undefined) ? Number(data.score) : 50.0;
                gameHistory[idx].evalText = data.text || '0.0';
                if (data.best_uci) gameHistory[idx].nextBestUci = data.best_uci;
                if (data.best_san) gameHistory[idx].nextBestSan = data.best_san;
                if (data.second_cp !== undefined && data.second_cp !== null) gameHistory[idx].nextSecondCp = Number(data.second_cp);
                if (data.shallow_cp !== undefined && data.shallow_cp !== null) gameHistory[idx].shallow_cp = Number(data.shallow_cp);
                if (data.shallow_best_uci) gameHistory[idx].shallow_best_uci = data.shallow_best_uci;
                if (data.in_book !== undefined) gameHistory[idx].in_book = !!data.in_book;
                if (data.opening) gameHistory[idx].opening_book = data.opening;
                if (gameHistory[idx + 1]) {
                    if (data.best_uci) gameHistory[idx + 1].bestMoveUci = data.best_uci;
                    if (data.best_san) gameHistory[idx + 1].bestMoveSan = data.best_san;
                    if (data.second_cp !== undefined && data.second_cp !== null) gameHistory[idx + 1].prevSecondCp = Number(data.second_cp);
                }

                // LIVE INSTANTANEOUS UI UPDATE ON EVERY SINGLE MOVE!
                window._jcScanAnalyzedUpTo = idx;
                if (idx >= 1) {
                    window.classifyMoveByEval(idx);
                    var liveSum = window._jcComputeLiveSummaryUpTo(idx);
                    if (liveSum) {
                        window.applyKundliClassifierSummary(liveSum);
                    }
                    // Every 4 moves (and on move 2), run live server classifier sync for Brilliant/Great/Book/Miss!
                    if (idx === 2 || (idx % 4 === 0)) {
                        window._jcRunLivePartialClassifierSync(idx, myToken);
                    }
                }
                window.drawAllEvalGraphs();
                window.syncMoveHistoryBadges();
            }
            setTimeout(function() { scanStep(idx + 1); }, 15);
            },
            error: function() {
                if (myToken !== _jcPgnScanToken) return;
                window._jcScanAnalyzedUpTo = idx;
                window.drawAllEvalGraphs();
                setTimeout(function() { scanStep(idx + 1); }, 30);
            }
        });
    }

    scanStep(0);
};

$(document).on('click', '#btn-deep-report, [onclick*="openDeepReport"]', function() {
    window.injectPgnAnalyzerBox();
    setTimeout(function() {
        renderChessComGraphOnCanvas('kundli-eval-graph');
        window.runFullGameClassifierSync();
    }, 150);
});

// Override / wrap runDeepKundliScan so clicking "Analyze" or "Re-Scan" always runs full 11-class Chess.com scan
$(document).ready(function() {
    window.injectPgnAnalyzerBox();
    window.runDeepKundliScan = function(forceRescan) {
        window.injectPgnAnalyzerBox();
        if (forceRescan) {
            window.runFullPgnStockfishScan();
        } else {
            renderChessComGraphOnCanvas('kundli-eval-graph');
            window.runFullGameClassifierSync();
        }
    };
});

// Safely wrap renderBoard & syncDesktopMovesList after all modules load
$(document).ready(function() {
    if (typeof window.renderBoard === 'function' && !window.renderBoard._jcBadgeWrapped) {
        var _prevRender = window.renderBoard;
        var _wrappedRender = function() {
            var out = _prevRender.apply(this, arguments);
            try {
                if (typeof historyIndex !== 'undefined' && historyIndex > 0) {
                    if (window._jcClassifyDeb) clearTimeout(window._jcClassifyDeb);
                    var _cIdx = historyIndex;
                    window._jcClassifyDeb = setTimeout(function() {
                        if (typeof historyIndex !== 'undefined' && historyIndex === _cIdx) {
                            window.classifyMoveFromServer(_cIdx);
                        }
                    }, 220);
                }
                window.renderBoardMoveBadge();
                window.updateCoachReasoningBanner();
                window.syncMoveHistoryBadges();
            } catch (e) {}
            return out;
        };
        _wrappedRender._jcBadgeWrapped = true;
        window.renderBoard = _wrappedRender;
    }

    if (typeof window.syncDesktopMovesList === 'function' && !window.syncDesktopMovesList._jcBadgeWrapped) {
        var _prevSync = window.syncDesktopMovesList;
        var _wrappedSync = function() {
            var out = _prevSync.apply(this, arguments);
            try { window.syncMoveHistoryBadges(); } catch (e) {}
            return out;
        };
        _wrappedSync._jcBadgeWrapped = true;
        window.syncDesktopMovesList = _wrappedSync;
    }
});

// ============================================================================
// HINTS, ARROWS & PUZZLE ENGINE (100% ORIGINAL FEATURES PRESERVED)
// ============================================================================
window.drawArrow = function(fromSq, toSq, color) {
    if (!color) color = 'rgba(74, 143, 240, 0.85)';
    var svg = (typeof safeEl === 'function') ? safeEl('arrow-overlay') : document.getElementById('arrow-overlay');
    if (!svg) return;

    if (typeof sqToSvgCoords !== 'function') return;
    var p1 = sqToSvgCoords(fromSq);
    var p2 = sqToSvgCoords(toSq);

    var angle = Math.atan2(p2.y - p1.y, p2.x - p1.x);
    var arrowLength = Math.hypot(p2.x - p1.x, p2.y - p1.y);

    var endX = p1.x + (arrowLength - 6) * Math.cos(angle);
    var endY = p1.y + (arrowLength - 6) * Math.sin(angle);

    var arrowSvg = '' +
        '<defs>' +
            '<marker id="hint-arrowhead" markerWidth="6" markerHeight="6" refX="4" refY="3" orient="auto">' +
                '<path d="M 0 0 L 6 3 L 0 6 z" fill="' + color + '" />' +
            '</marker>' +
        '</defs>' +
        '<line x1="' + p1.x + '" y1="' + p1.y + '" x2="' + endX + '" y2="' + endY + '" ' +
              'stroke="' + color + '" stroke-width="6" stroke-linecap="round" ' +
              'marker-end="url(#hint-arrowhead)" />';
    svg.innerHTML = arrowSvg;
};

window.requestHint = function() {
    if (window.activePuzzle && window.activePuzzle.isRunning) {
        var pz = window.activePuzzle;
        var expectedUci = pz.solution[pz.plyIndex];
        if (expectedUci && expectedUci.length >= 4) {
            var from = expectedUci.slice(0, 2);
            var to = expectedUci.slice(2, 4);
            window.drawArrow(from, to, 'rgba(129, 182, 76, 0.9)');
            if (typeof safeText === 'function') safeText('status', 'Hint: Move from ' + from.toUpperCase() + ' to ' + to.toUpperCase());
            return;
        }
    }
    if (typeof fetchEngineHint === 'function') fetchEngineHint();
};

window.triggerPuzzleVictory = function() {
    var pz = window.activePuzzle;
    pz.isRunning = false;

    if (typeof safeText === 'function') {
        safeText('status', '🏆 Brilliant! Puzzle Solved Successfully!');
        safeText('puzzle-modal-title', 'Brilliant! Puzzle Solved');
        safeText('puzzle-modal-rating', 'Rating: ' + pz.rating + ' ELO • Puzzle #' + pz.id);
        safeText('puzzle-modal-theme', pz.theme || 'Tactics, Endgame');
    }
    if (typeof playSound === 'function') playSound('game-end');

    setTimeout(function() {
        if (typeof safeDisplay === 'function') safeDisplay('puzzle-modal', 'flex');
    }, 400);
};

window.checkPuzzlePlayerMove = function(userMoveUci) {
    if (!window.activePuzzle || !window.activePuzzle.isRunning) return false;

    var pz = window.activePuzzle;
    var expectedUci = pz.solution[pz.plyIndex];

    if (userMoveUci.indexOf(expectedUci) === 0 || userMoveUci === expectedUci) {
        pz.plyIndex++;

        if (pz.plyIndex >= pz.solution.length) {
            window.triggerPuzzleVictory();
            return true;
        }

        if (typeof safeText === 'function') safeText('status', '✓ Best move! Opponent replying...');
        var oppUci = pz.solution[pz.plyIndex];
        pz.plyIndex++;

        setTimeout(function() {
            var from = oppUci.slice(0, 2);
            var to = oppUci.slice(2, 4);
            var promo = oppUci.length > 4 ? oppUci[4] : undefined;
            var mObj = game.move({ from: from, to: to, promotion: promo });

            if (mObj) {
                gameHistory.push({ fen: game.fen(), moveObj: mObj });
                historyIndex = gameHistory.length - 1;
                if (typeof renderBoard === 'function') renderBoard();
                if (typeof playSoundForMove === 'function') playSoundForMove(mObj);

                if (pz.plyIndex >= pz.solution.length) {
                    window.triggerPuzzleVictory();
                } else {
                    if (typeof safeText === 'function') safeText('status', 'Your turn! Find the next winning move.');
                }
            }
        }, 450);

        return true;
    } else {
        setTimeout(function() {
            game.undo();
            if (gameHistory.length > 1) {
                gameHistory.pop();
                historyIndex = gameHistory.length - 1;
            }
            if (typeof renderBoard === 'function') renderBoard();
            if (typeof playSound === 'function') playSound('illegal');
            if (typeof safeText === 'function') safeText('status', '✘ Not the best move! Try again.');
        }, 250);
        return true;
    }
};

window.fetchNextPuzzle = function() {
    if (typeof closeModal === 'function') closeModal('puzzle-modal');
    var pz = window.activePuzzle;
    if (pz && pz.currentTier && typeof window.loadPuzzleByLevel === 'function') {
        window.loadPuzzleByLevel(pz.currentTier);
    } else if (typeof window.loadDailyPuzzle === 'function') {
        window.loadDailyPuzzle();
    }
};

window.retryCurrentPuzzle = function() {
    if (typeof closeModal === 'function') closeModal('puzzle-modal');
    var pz = window.activePuzzle;
    if (pz && pz.initialFen) {
        game.reset();
        game.load(pz.initialFen);
        gameHistory = [{ fen: pz.initialFen, moveObj: null }];
        historyIndex = 0;
        pz.plyIndex = 0;
        pz.isRunning = true;
        if (typeof clearArrows === 'function') clearArrows();
        if (typeof renderBoard === 'function') renderBoard();
        if (typeof safeText === 'function') safeText('status', '🧩 Puzzle Restarted! Find the winning move.');
    }
};

window.analyzeCurrentPuzzlePosition = function() {
    if (typeof closeModal === 'function') closeModal('puzzle-modal');
    window.activePuzzle.isRunning = false;
    isAnalysisBranchMode = true;
    if (typeof safeText === 'function') safeText('status', 'Analysis Free Play Mode — Move pieces freely or tap Hint.');
    if (typeof openDeepReport === 'function') openDeepReport();
};

// === JC_AUTO_DEEP_AND_SCAN_LOCK_V1 ===
window.addEventListener('load', function() {
    window.runDeepKundliScan = function(forceRescan) {
        if (typeof window.injectPgnAnalyzerBox === 'function') window.injectPgnAnalyzerBox();
        if (forceRescan) {
            window.runFullPgnStockfishScan();
        } else {
            if (typeof renderChessComGraphOnCanvas === 'function') renderChessComGraphOnCanvas('kundli-eval-graph');
            if (typeof window.runFullGameClassifierSync === 'function') window.runFullGameClassifierSync();
        }
    };
    if (typeof window.triggerGameOverSequence === 'function' && !window.triggerGameOverSequence._jcAutoDeepWrapped) {
        var _origTrigOver = window.triggerGameOverSequence;
        window.triggerGameOverSequence = function() {
            var out = _origTrigOver.apply(this, arguments);
            try {
                if (window.gameMode !== 'archive' && Array.isArray(window.gameHistory) && window.gameHistory.length > 2) {
                    window._jcGameOverAwaitScan = true;
                    setTimeout(function() {
                        if (!window._jcScanInProgress && window.gameMode !== 'archive' && typeof window.runFullPgnStockfishScan === 'function') {
                            window.runFullPgnStockfishScan({ autoSilent: true, depth: 10, forceMode: 'local_fast' });
                        }
                    }, 200);
                }
            } catch (e) {}
            return out;
        };
        window.triggerGameOverSequence._jcAutoDeepWrapped = true;
    }
});
// === END_JC_AUTO_DEEP_AND_SCAN_LOCK_V1 ===

// === JC_SHARP_REPORT_HERO_RINGS_V1 ===
window.jcRenderReportHeroRings = function(w, b) {
    var modal = document.getElementById('kundli-modal');
    var graphCanvas = document.getElementById('kundli-eval-graph');
    if (!modal || !graphCanvas) return;
    var graphBox = graphCanvas.parentNode;
    if (!graphBox || !graphBox.parentNode) return;

    var hero = document.getElementById('jc-report-hero');
    if (!hero) {
        hero = document.createElement('div');
        hero.id = 'jc-report-hero';
        graphBox.parentNode.insertBefore(hero, graphBox.nextSibling);
    }

    var wAcc = Math.max(0, Math.min(100, Number(w && w.accuracy || 0)));
    var bAcc = Math.max(0, Math.min(100, Number(b && b.accuracy || 0)));
    var wElo = (w && w.est_elo) ? w.est_elo : '--';
    var bElo = (b && b.est_elo) ? b.est_elo : '--';
    var wName = (document.getElementById('kundli-w-name') && document.getElementById('kundli-w-name').innerText.trim()) ||
                (typeof getWhiteDisplayName === 'function' ? getWhiteDisplayName() : 'White');
    var bName = (document.getElementById('kundli-b-name') && document.getElementById('kundli-b-name').innerText.trim()) ||
                (typeof getBlackDisplayName === 'function' ? getBlackDisplayName() : 'Black');

    var resScore = '&bull;';
    try {
        var ctx = window._jcGetGameEloContext ? window._jcGetGameEloContext() : null;
        if (ctx && ctx.result === '1-0') resScore = '<span style="color:#81b64c;">1</span> - <span style="color:#e05252;">0</span>';
        else if (ctx && ctx.result === '0-1') resScore = '<span style="color:#e05252;">0</span> - <span style="color:#81b64c;">1</span>';
        else if (ctx && ctx.result === '1/2-1/2') resScore = '<span style="color:#f0c15c;">1/2 - 1/2</span>';
    } catch (e) {}

    function ringSvg(pct, colorHex) {
        var r = 34;
        var circ = 2 * Math.PI * r;
        var dash = (pct / 100) * circ;
        return '' +
            '<svg viewBox="0 0 84 84" width="76" height="76" style="display:block;margin:0 auto;">' +
                '<circle cx="42" cy="42" r="' + r + '" fill="#191815" stroke="#2f2d29" stroke-width="5.5"/>' +
                '<circle cx="42" cy="42" r="' + r + '" fill="none" stroke="' + colorHex + '" stroke-width="5.5" ' +
                    'stroke-linecap="round" stroke-dasharray="' + dash.toFixed(1) + ' ' + circ.toFixed(1) + '" ' +
                    'transform="rotate(-90 42 42)"/>' +
                '<text x="42" y="47" text-anchor="middle" fill="#ffffff" font-family="system-ui,-apple-system,sans-serif" font-size="16" font-weight="800">' + pct.toFixed(1) + '</text>' +
            '</svg>';
    }

    var wCol = wAcc >= 80 ? '#81b64c' : (wAcc >= 60 ? '#f0c15c' : '#e6912c');
    var bCol = bAcc >= 80 ? '#81b64c' : (bAcc >= 60 ? '#f0c15c' : '#e6912c');

    hero.innerHTML = '' +
        '<div class="jc-rh-grid">' +
            '<div class="jc-rh-col">' +
                ringSvg(wAcc, wCol) +
                '<div class="jc-rh-name">' + wName + '</div>' +
                '<div class="jc-rh-elo">' + wElo + '</div>' +
            '</div>' +
            '<div class="jc-rh-mid">' +
                '<div class="jc-rh-lbl">Accuracy</div>' +
                '<div class="jc-rh-score">' + resScore + '</div>' +
                '<div class="jc-rh-lbl" style="margin-top:6px;">Game Rating</div>' +
            '</div>' +
            '<div class="jc-rh-col">' +
                ringSvg(bAcc, bCol) +
                '<div class="jc-rh-name">' + bName + '</div>' +
                '<div class="jc-rh-elo">' + bElo + '</div>' +
            '</div>' +
        '</div>' +
        '<button type="button" class="jc-rh-review-btn" onclick="window.jcStartStepReviewFromReport()">&#9654; Start Move-by-Move Review</button>';
};

window.jcStartStepReviewFromReport = function() {
    if (typeof closeModal === 'function') closeModal('kundli-modal');
    if (typeof gameHistory !== 'undefined' && gameHistory && gameHistory.length > 1) {
        historyIndex = 1;
        if (typeof renderBoard === 'function') renderBoard();
        if (typeof showAnalysisStatus === 'function') showAnalysisStatus();
        if (typeof drawAllEvalGraphs === 'function') drawAllEvalGraphs();
        if (typeof updateCoachReasoningBanner === 'function') updateCoachReasoningBanner();
    }
};
// === END_JC_SHARP_REPORT_HERO_RINGS_V1 ===
