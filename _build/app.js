(function () {
  'use strict';

  /* ============================================================
     데일리 인스타무드 필터 — 100% 로컬(오프라인) 사진 색감 보정
     외부 요청 0건. 사진은 이 브라우저 안에서만 처리됩니다.
     ============================================================ */

  var MAX_WORK = 1400;      // 편집 화면 작업 해상도 상한
  var MAX_EXPORT = 3000;    // 저장 해상도 상한 (아이폰 메모리 안전 범위)
  var MAX_HISTORY = 60;     // 되돌리기 단계 수
  var CHIP_PX = 84;         // 필터 칩 미리보기 기준 크기

  function $(id) { return document.getElementById(id); }
  function clamp(v, lo, hi) { return v < lo ? lo : (v > hi ? hi : v); }
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  function mkCanvas(w, h) {
    var c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(w));
    c.height = Math.max(1, Math.round(h));
    return c;
  }
  function snapRect(r) { return { x: r.x, y: r.y, w: r.w, h: r.h }; }
  function snapGeom(g) { return { rot: (g && g.rot) || 0, flip: !!(g && g.flip) }; }
  function snapCfg(c) {
    return {
      fid: c.fid, strength: c.strength, bright: c.bright, warm: c.warm,
      contrast: (c.contrast == null ? 0 : c.contrast)
    };
  }

  /* ============================================================
     필터 정의
     wb   : 채널별 화이트밸런스 게인 (R,G,B)
     con  : 콘트라스트(0.5 기준)
     bri  : 프리셋 자체의 밝기 배율(생략 시 1)
     tint : 채널별 덧셈 틴트 (R,G,B · 0~1 단위, 생략 가능)
     sat  : 채도 배율
     lift : 암부 리프트(매트한 느낌)
     hp   : 하이라이트 보호(뽀용한 화이트) 0~1
     glow : 하이라이트 번짐(블룸) 0~1
     sharp: 미세 대비(언샤프) 0~1
     ============================================================ */
  var FILTERS = [
    {
      id: 'none', name: '원본', sub: '필터 없음',
      wb: [1, 1, 1], con: 1, sat: 1, lift: 0, hp: 0, glow: 0, sharp: 0
    },
    {
      id: 'ep01', ep: '01', name: '꾸안꾸의 정석', sub: '톤 다운 · 차분한 고급',
      wb: [0.982, 1.000, 1.026], con: 0.978, sat: 0.862, vib: 0.93,
      lift: 0.038, hp: 0.36, glow: 0.07, sharp: 0.12,
      split: [1.2, 1.8, 4.8, 2.6, 1.4, 0]
    },
    {
      id: 'ep02', ep: '02', name: '햇살 아래 고양이', sub: '아침 햇살 · 화사한 자연광',
      wb: [1.062, 1.018, 0.936], con: 1.004, sat: 1.045, vib: 1.06,
      lift: 0.044, hp: 0.56, glow: 0.30, sharp: 0.05,
      split: [-1.0, -0.5, 1.5, 5.6, 3.4, 0.6]
    },
    {
      id: 'ep03', ep: '03', name: '품절대란 톤업크림', sub: '노란기 제거 · 맑고 투명',
      wb: [0.928, 1.014, 1.112], con: 1.008, sat: 0.965, vib: 1.03,
      lift: 0.026, hp: 0.60, glow: 0.15, sharp: 0.10, bri: 1.032,
      tint: [0.008, 0.000, 0.004], adapt: true,
      split: [0.5, 0.8, 2.4, 2.0, 1.0, 0]
    },
    {
      id: 'ep04', ep: '04', name: '웨이팅 맛집', sub: '음식 색감 · 먹음직하게',
      wb: [1.038, 1.008, 0.958], con: 1.062, sat: 1.058, vib: 1.10,
      selWarm: 1.08, lift: 0.004, hp: 0.20, glow: 0.05, sharp: 0.34,
      split: [0.8, 0.4, -0.4, 2.2, 1.2, 0]
    },
    {
      id: 'ep05', ep: '05', name: '소프트 렌더리', sub: '하얀 건 더 하얗게 · 색은 선명하게',
      wb: [0.992, 1.004, 1.048], con: 1.078, sat: 1.092, vib: 1.05, bri: 1.048,
      lift: 0.012, hp: 0.74, glow: 0.18, sharp: 0.18,
      split: [0, 0, 0, 2.4, 1.8, 1.0]
    },
    {
      id: 'ep06', ep: '06', name: '심폐소생술', sub: '비비드 · 생동감 리셋',
      wb: [1.004, 1.000, 1.002], con: 1.128, sat: 1.155, vib: 1.14,
      lift: 0, hp: 0.10, glow: 0.03, sharp: 0.26,
      split: [0, 0, 0, 0, 0, 0]
    },
    {
      id: 'ep07', ep: '07', name: '선사인 가든', sub: '봄여름 · 청량한 그린',
      wb: [1.028, 1.020, 0.988], con: 1.020, sat: 1.060, vib: 1.08,
      selGreen: 1.20, lift: 0.020, hp: 0.44, glow: 0.19, sharp: 0.08, bri: 1.012,
      split: [-1.0, 0.4, -0.4, 4.4, 3.2, 0.6]
    },
    {
      id: 'ep08', ep: '08', name: '비치리조트', sub: '바다·하늘 · 이국적 블루',
      wb: [0.984, 1.004, 1.054], con: 1.056, sat: 1.095, vib: 1.10,
      selBlue: 1.30, skyLift: 0.022, lift: 0.008, hp: 0.34, glow: 0.09, sharp: 0.16,
      split: [-0.6, 0.6, 2.6, 1.2, 1.0, 1.4]
    },
    {
      id: 'ep09', ep: '09', name: 'Party in The USA', sub: '생기 비비드 · 균형 잡힌 대비',
      wb: [1.018, 1.000, 1.006], con: 1.088, sat: 1.135, vib: 1.12,
      selWarm: 1.10, selBlue: 1.10, lift: 0.004, hp: 0.14, glow: 0.05, sharp: 0.22,
      split: [0.6, 0, -0.4, 1.4, 0.6, -0.6]
    },
    {
      id: 'ep10', ep: '10', name: 'PM 17:30', sub: '노을 골든 · 빈티지 매트',
      wb: [1.092, 1.016, 0.902], con: 0.984, sat: 0.940, vib: 1.00,
      lift: 0.062, hp: 0.50, glow: 0.22, sharp: 0.05,
      tint: [0.014, 0.004, -0.006],
      split: [1.4, 0.2, 3.4, 9.0, 5.0, 0.4]
    }
  ];
  var FILTER_BY_ID = {};
  for (var fi = 0; fi < FILTERS.length; fi++) FILTER_BY_ID[FILTERS[fi].id] = FILTERS[fi];

  var DEFAULT_CFG = { fid: 'ep01', strength: 50, bright: 0, warm: 0, contrast: 0 };

  /* ============================================================
     상태
     ============================================================ */
  var docs = [];              // [{id, img, name, rect, geom, cfg, thumb}]
  var cur = -1;
  var docSeq = 0;
  var sessionCfg = snapCfg(DEFAULT_CFG);   // 웹을 닫기 전까지 새 사진의 기본 셋팅
  var history = [];
  var hIdx = -1;
  var ed = null;              // {W,H,photo,out}
  var comparing = false;
  var loadingNew = false;

  /* ---------- DOM ---------- */
  var view = $('view');
  var startScreen = $('start');
  var editorScreen = $('editor');
  var fileInput = $('file');
  var busyEl = $('busy');
  var busyText = $('busyText');
  var toastEl = $('toast');
  var hintEl = $('hint');
  var strengthInput = $('strength');
  var strengthVal = $('strengthVal');
  var brightInput = $('bright');
  var brightVal = $('brightVal');
  var warmInput = $('warm');
  var warmVal = $('warmVal');
  var contrastInput = $('contrast');
  var contrastVal = $('contrastVal');
  var filterBar = $('filterBar');
  var tweakToggle = $('tweakToggle');
  var tweakPanel = $('tweakPanel');
  var applyAllBtn = $('applyAll');
  var cfgResetBtn = $('cfgReset');
  var undoBtn = $('undo');
  var redoBtn = $('redo');
  var resetBtn = $('reset');
  var cropBtn = $('cropBtn');
  var cropBar = $('cropBar');
  var cropLayer = $('cropLayer');
  var cropBox = $('cropBox');
  var shadeT = $('shadeT');
  var shadeB = $('shadeB');
  var shadeL = $('shadeL');
  var shadeR = $('shadeR');
  var compareBadge = $('compareBadge');
  var sheet = $('sheet');
  var previewImg = $('previewImg');
  var dlPng = $('dlPng');
  var dlJpg = $('dlJpg');
  var shareOneBtn = $('shareOne');
  var shareAllBtn = $('shareAll');
  var sheetTabs = $('sheetTabs');
  var tabAll = $('tabAll');
  var helpPanel = $('helpPanel');
  var saveOverlay = $('saveOverlay');
  var saveImg = $('saveImg');
  var thumbBar = $('thumbBar');
  var thumbsWrap = $('thumbs');
  var zoomBtn = $('zoomBtn');
  var zoomBox = $('zoomBox');
  var zoomStage = $('zoomStage');
  var zoomImg = $('zoomImg');
  var zoomBadge = $('zoomBadge');
  var zoomPanel = $('zoomPanel');
  var zoomBody = $('zoomBody');
  var zoomFold = $('zoomFold');
  var zoomFoldTxt = $('zoomFoldTxt');
  var zoomFilterName = $('zoomFilterName');
  var zStrengthInput = $('zStrength');
  var zStrengthVal = $('zStrengthVal');
  var zBrightInput = $('zBright');
  var zBrightVal = $('zBrightVal');
  var zWarmInput = $('zWarm');
  var zWarmVal = $('zWarmVal');
  var zContrastInput = $('zContrast');
  var zContrastVal = $('zContrastVal');
  var stageEl = document.querySelector('.stage');
  var savedEl = $('savedToast');
  var savedMsgEl = savedEl ? savedEl.querySelector('.msg') : null;

  /* ============================================================
     사진 기하 (회전 · 좌우반전 · 자르기)
     ============================================================ */
  function imgDims(img) {
    return {
      w: (img && (img.naturalWidth || img.width)) || 1,
      h: (img && (img.naturalHeight || img.height)) || 1
    };
  }

  function orientDimsFor(img, g) {
    var s = imgDims(img);
    return ((g.rot % 180) ? { w: s.h, h: s.w } : { w: s.w, h: s.h });
  }

  function dimsFor(img, rect, g, maxSide) {
    var o = orientDimsFor(img, g);
    var pw = rect.w * o.w, ph = rect.h * o.h;
    var k = Math.min(1, maxSide / Math.max(pw, ph));
    return { w: Math.max(1, Math.round(pw * k)), h: Math.max(1, Math.round(ph * k)) };
  }

  /* 원본 → 방향 공간 변환행렬 [a,b,c,d,e,f] */
  function orientMatrixFor(img, g) {
    var s = imgDims(img);
    var sw = s.w, sh = s.h;
    var a, b, c, d, e, f;
    if (g.rot === 90) { a = 0; b = 1; c = -1; d = 0; e = sh; f = 0; }
    else if (g.rot === 180) { a = -1; b = 0; c = 0; d = -1; e = sw; f = sh; }
    else if (g.rot === 270) { a = 0; b = -1; c = 1; d = 0; e = 0; f = sw; }
    else { a = 1; b = 0; c = 0; d = 1; e = 0; f = 0; }
    if (g.flip) {
      var ow = (g.rot % 180) ? sh : sw;
      a = -a; c = -c; e = ow - e;
    }
    return [a, b, c, d, e, f];
  }

  function drawPhoto(ctx, W, H, img, rect, g) {
    if (!img) return;
    ctx.save();
    ctx.globalCompositeOperation = 'source-over';
    ctx.clearRect(0, 0, W, H);
    if (!rect || rect.w <= 0 || rect.h <= 0) { ctx.restore(); return; }
    var o = orientDimsFor(img, g);
    var m = orientMatrixFor(img, g);
    var kx = W / Math.max(1e-6, rect.w * o.w);
    var ky = H / Math.max(1e-6, rect.h * o.h);
    var A = m[0] * kx, B = m[1] * ky, C = m[2] * kx, D = m[3] * ky;
    var E = (m[4] - rect.x * o.w) * kx, F = (m[5] - rect.y * o.h) * ky;
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.beginPath();
    ctx.rect(0, 0, W, H);
    ctx.clip();
    ctx.setTransform(A, B, C, D, E, F);
    ctx.drawImage(img, 0, 0);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.restore();
  }

  /* ============================================================
     색감 처리 — 채널 LUT + 채도 + 강도 블렌드 + 밝기/따뜻함
     ============================================================ */
  function buildLUT(f, wbScale) {
    var lut = { r: new Float32Array(256), g: new Float32Array(256), b: new Float32Array(256) };
    var chans = [lut.r, lut.g, lut.b];
    var ws = (wbScale == null) ? 1 : wbScale;
    var tint = f.tint || null;
    for (var c = 0; c < 3; c++) {
      var gain = 1 + (f.wb[c] - 1) * ws;
      var tc = tint ? tint[c] : 0;
      var out = chans[c];
      for (var i = 0; i < 256; i++) {
        var v = (i / 255) * gain;
        if (f.con !== 1) v = 0.5 + (v - 0.5) * f.con;         // 콘트라스트
        if (f.lift) v = f.lift + v * (1 - f.lift);            // 암부 리프트
        if (f.hp && v > 0.84) {                               // 하이라이트 보호(뽀용)
          var t = (v - 0.84) / 0.16;
          if (t > 1) t = 1;
          v = 0.84 + 0.16 * (t * (1 - 0.30 * f.hp * t));
        }
        out[i] = clamp(v + tc, 0, 1) * 255;
      }
    }
    return lut;
  }

  /* 사진이 이미 노란기가 강한지 측정 (0=중성, 1=강한 노란기)
     실내 텅스텐 사진은 화이트밸런스 보정을 꽉 넣고, 이미 중성인 사진은 살짝만 넣는다. */
  function castOf(canvas) {
    if (canvas.__cast != null) return canvas.__cast;
    var W = canvas.width, H = canvas.height;
    var d;
    if (canvas.__data) d = canvas.__data.data;
    else d = canvas.getContext('2d').getImageData(0, 0, W, H).data;
    var step = Math.max(1, Math.round(Math.sqrt((W * H) / 9000)));
    var sr = 0, sb = 0, n = 0;
    for (var y = 0; y < H; y += step) {
      var row = y * W;
      for (var x = 0; x < W; x += step) {
        var i = (row + x) << 2;
        sr += d[i]; sb += d[i + 2]; n++;
      }
    }
    var warm = n ? ((sr - sb) / n) / 255 : 0;
    canvas.__cast = clamp(warm / 0.10, 0, 1);
    return canvas.__cast;
  }

  /* 1/8 축소본 블러 데이터 (언샤프용) — 캔버스에 캐시 */
  function getBlurMap(canvas) {
    if (canvas.__blur) return canvas.__blur;
    var W = canvas.width, H = canvas.height;
    var bw = Math.max(8, Math.round(W / 12));
    var bh = Math.max(8, Math.round(H / 12));
    var c = mkCanvas(bw, bh);
    var x = c.getContext('2d');
    x.imageSmoothingEnabled = true;
    x.imageSmoothingQuality = 'high';
    x.drawImage(canvas, 0, 0, bw, bh);
    var data = x.getImageData(0, 0, bw, bh).data;
    var xmap = new Int32Array(W), ymap = new Int32Array(H);
    for (var i = 0; i < W; i++) xmap[i] = Math.min(bw - 1, (i * bw / W) | 0);
    for (var j = 0; j < H; j++) ymap[j] = Math.min(bh - 1, (j * bh / H) | 0);
    var o = { bw: bw, bh: bh, data: data, xmap: xmap, ymap: ymap };
    canvas.__blur = o;
    return o;
  }

  /* 하이라이트 번짐(블룸) — 1/10 축소본에서 밝은 곳만 골라 screen 합성 */
  function addGlow(canvas, amount) {
    var W = canvas.width, H = canvas.height;
    if (W < 8 || H < 8) return;
    var bw = Math.max(4, Math.round(W / 10));
    var bh = Math.max(4, Math.round(H / 10));
    var c = mkCanvas(bw, bh);
    var x = c.getContext('2d');
    x.imageSmoothingEnabled = true;
    x.imageSmoothingQuality = 'high';
    x.drawImage(canvas, 0, 0, bw, bh);
    var id = x.getImageData(0, 0, bw, bh);
    var d = id.data;
    for (var i = 0; i < d.length; i += 4) {
      var r = d[i], g = d[i + 1], b = d[i + 2];
      var m = r > g ? (r > b ? r : b) : (g > b ? g : b);
      var t = (m - 170) / 85;
      if (t <= 0) { d[i] = 0; d[i + 1] = 0; d[i + 2] = 0; d[i + 3] = 0; continue; }
      if (t > 1) t = 1;
      t = t * t;
      d[i] = r * t; d[i + 1] = g * t; d[i + 2] = b * t; d[i + 3] = 255 * t;
    }
    x.putImageData(id, 0, 0);
    try { id = null; } catch (_) { }
    var g2 = canvas.getContext('2d');
    g2.save();
    g2.globalCompositeOperation = 'screen';
    g2.globalAlpha = clamp(amount, 0, 1);
    g2.imageSmoothingEnabled = true;
    g2.imageSmoothingQuality = 'high';
    g2.drawImage(c, 0, 0, bw, bh, 0, 0, W, H);
    g2.restore();
    try { c.width = 1; c.height = 1; } catch (_) { }
  }

  /* photoCanvas → outCanvas 에 현재 셋팅의 색감을 입힌다 */
  function applyLook(photoCanvas, outCanvas, cfg) {
    var f = FILTER_BY_ID[cfg.fid] || FILTERS[0];
    var W = photoCanvas.width, H = photoCanvas.height;
    var octx = outCanvas.getContext('2d');
    if (outCanvas.width !== W || outCanvas.height !== H) {
      outCanvas.width = W; outCanvas.height = H;
      outCanvas.__id = null;
    }

    var sMix = clamp((cfg.strength == null ? 50 : cfg.strength) / 100, 0, 1);
    var fBri = f.bri || 1;                                   // 프리셋 자체 밝기
    var bright = (1 + (fBri - 1) * sMix) * (1 + (cfg.bright || 0) * 0.010);  // 프리셋 밝기(강도 반영) + 미세보정
    var conMul = 1 + (cfg.contrast || 0) * 0.011;             // 미세보정 대비
    var wR = (cfg.warm || 0) * 0.42;
    var wG = (cfg.warm || 0) * 0.05;
    var wB = -(cfg.warm || 0) * 0.42;
    var plain = (f.id === 'none') && Math.abs(bright - 1) < 1e-6 && Math.abs(wR) < 1e-6 &&
      Math.abs(conMul - 1) < 1e-6;

    /* 필터도 미세보정도 없으면 그대로 복사 */
    if (plain) {
      octx.globalCompositeOperation = 'source-over';
      octx.clearRect(0, 0, W, H);
      octx.drawImage(photoCanvas, 0, 0);
      return;
    }
    if (W < 1 || H < 1) return;

    var data = photoCanvas.__data;
    if (!data || data.width !== W || data.height !== H) {
      data = photoCanvas.getContext('2d').getImageData(0, 0, W, H);
      photoCanvas.__data = data;
    }
    var src = data.data;
    var outId = outCanvas.__id;
    if (!outId || outId.width !== W || outId.height !== H) {
      outId = octx.createImageData(W, H);
      outCanvas.__id = outId;
    }
    var dst = outId.data;

    var wbScale = 1;
    if (f.adapt) wbScale = 0.3 + 0.7 * castOf(photoCanvas);
    var lut = buildLUT(f, wbScale);
    var LR = lut.r, LG = lut.g, LB = lut.b;
    var sat = f.sat;
    var vib = (f.vib == null ? 1 : f.vib);
    var selW = (f.selWarm == null ? 1 : f.selWarm);
    var selB = (f.selBlue == null ? 1 : f.selBlue);
    var selG = (f.selGreen == null ? 1 : f.selGreen);
    var selAny = (selW !== 1 || selB !== 1 || selG !== 1);
    var sky = f.skyLift || 0;
    var split = f.split || null;
    var hueNeeded = selAny || sky > 0;
    var sharpAmt = f.sharp * sMix * 0.6;
    var bl = sharpAmt > 0.004 ? getBlurMap(photoCanvas) : null;
    var bd = bl ? bl.data : null;

    var p = 0;
    for (var y = 0; y < H; y++) {
      var brow = bl ? (bl.ymap[y] * bl.bw) : 0;
      for (var x = 0; x < W; x++, p += 4) {
        var r0 = src[p], g0 = src[p + 1], b0 = src[p + 2];
        if (bl) {
          var q = (brow + bl.xmap[x]) << 2;
          r0 = r0 + (r0 - bd[q]) * sharpAmt;
          g0 = g0 + (g0 - bd[q + 1]) * sharpAmt;
          b0 = b0 + (b0 - bd[q + 2]) * sharpAmt;
        }
        var ri = r0 | 0, gi = g0 | 0, bi = b0 | 0;
        if (ri < 0) ri = 0; else if (ri > 255) ri = 255;
        if (gi < 0) gi = 0; else if (gi > 255) gi = 255;
        if (bi < 0) bi = 0; else if (bi > 255) bi = 255;

        var fr = LR[ri], fg = LG[gi], fb = LB[bi];
        if (sat !== 1 || vib !== 1 || hueNeeded) {
          var hR = 0, hB = 0, hG = 0;
          if (hueNeeded) {
            var hiC = fg > fb ? fg : fb, maxC = fr > hiC ? fr : hiC;
            var loC = fg < fb ? fg : fb, minC = fr < loC ? fr : loC;
            var chan = maxC - minC;
            if (chan > 4) {
              var cnf = chan / 60; if (cnf > 1) cnf = 1;
              var tR = (fr - (fg > fb ? fg : fb)) / 46;
              var tG = (fg - (fr > fb ? fr : fb)) / 46;
              var tB = (fb - (fr > fg ? fr : fg)) / 46;
              if (tR > 0) hR = (tR > 1 ? 1 : tR) * cnf;
              if (tG > 0) hG = (tG > 1 ? 1 : tG) * cnf;
              if (tB > 0) hB = (tB > 1 ? 1 : tB) * cnf;
            }
          }
          var sf = sat;
          if (selAny) {
            sf = sat * (1 + (selW - 1) * hR + (selB - 1) * hB + (selG - 1) * hG);
          }
          if (vib !== 1) {
            var vh = fr > fg ? (fr > fb ? fr : fb) : (fg > fb ? fg : fb);
            var vl = fr < fg ? (fr < fb ? fr : fb) : (fg < fb ? fg : fb);
            var chv = vh - vl;
            var tv = 1 - chv / 170; if (tv < 0) tv = 0;
            sf = sf * (1 + (vib - 1) * tv);
          }
          if (sf !== 1) {
            var lum = 0.299 * fr + 0.587 * fg + 0.114 * fb;
            fr = lum + (fr - lum) * sf;
            fg = lum + (fg - lum) * sf;
            fb = lum + (fb - lum) * sf;
          }
          if (sky > 0 && hB > 0) {
            var kl = sky * 255 * hB;
            fb += kl; fg += kl * 0.42;
          }
        }
        if (split) {
          var Lp = (0.299 * fr + 0.587 * fg + 0.114 * fb) / 255;
          var shW = 0.5 - Lp; if (shW > 0) { shW *= 2; if (shW > 1) shW = 1; } else shW = 0;
          var hiW = Lp - 0.5; if (hiW > 0) { hiW *= 2; if (hiW > 1) hiW = 1; } else hiW = 0;
          if (shW !== 0) { fr += split[0] * shW; fg += split[1] * shW; fb += split[2] * shW; }
          if (hiW !== 0) { fr += split[3] * hiW; fg += split[4] * hiW; fb += split[5] * hiW; }
        }
        if (sMix !== 1) {
          fr = r0 + (fr - r0) * sMix;
          fg = g0 + (fg - g0) * sMix;
          fb = b0 + (fb - b0) * sMix;
        }
        if (conMul !== 1) {
          fr = 127.5 + (fr - 127.5) * conMul;
          fg = 127.5 + (fg - 127.5) * conMul;
          fb = 127.5 + (fb - 127.5) * conMul;
        }
        if (bright !== 1) { fr *= bright; fg *= bright; fb *= bright; }
        if (wR !== 0) { fr += wR; fg += wG; fb += wB; }
        dst[p] = fr;
        dst[p + 1] = fg;
        dst[p + 2] = fb;
        dst[p + 3] = src[p + 3];
      }
    }
    octx.putImageData(outId, 0, 0);

    if (f.glow > 0 && sMix > 0.02) addGlow(outCanvas, f.glow * sMix);
  }

  /* ============================================================
     편집 화면 그리기
     ============================================================ */
  function curDoc() { return docs[cur] || null; }

  function paintView(original) {
    if (!ed) return;
    var cx = view.getContext('2d');
    cx.globalCompositeOperation = 'source-over';
    cx.clearRect(0, 0, ed.W, ed.H);
    cx.imageSmoothingEnabled = true;
    cx.drawImage(original ? ed.photo : ed.out, 0, 0);
  }

  function renderLook() {
    if (!ed) return;
    var d = curDoc();
    if (!d) return;
    applyLook(ed.photo, ed.out, d.cfg);
  }

  function releaseEd() {
    if (!ed) return;
    try { ed.photo.width = 1; ed.photo.height = 1; } catch (_) { }
    try { ed.out.width = 1; ed.out.height = 1; } catch (_) { }
    if (ed.__chipBase) { try { ed.__chipBase.width = 1; ed.__chipBase.height = 1; } catch (_) { } }
    ed = null;
  }

  function rebuildEditor() {
    var d = curDoc();
    if (!d) return;
    var dim = dimsFor(d.img, d.rect, d.geom, MAX_WORK);
    if (!ed || ed.W !== dim.w || ed.H !== dim.h) {
      releaseEd();
      ed = { W: dim.w, H: dim.h, photo: mkCanvas(dim.w, dim.h), out: mkCanvas(dim.w, dim.h) };
      view.width = dim.w;
      view.height = dim.h;
    }
    drawPhoto(ed.photo.getContext('2d'), ed.W, ed.H, d.img, d.rect, d.geom);
    ed.photo.__data = null;
    ed.photo.__blur = null;
    ed.photo.__cast = null;
    renderLook();
    paintView(false);
    buildChips();
    if (cropping) { layoutCropLayer(); drawCropBox(); }
    positionZoomBtn();
  }

  /* ============================================================
     필터 칩 + 미리보기
     ============================================================ */
  var chipEls = [];

  function buildChipDom() {
    filterBar.innerHTML = '';
    chipEls = [];
    for (var i = 0; i < FILTERS.length; i++) {
      var f = FILTERS[i];
      var b = document.createElement('button');
      b.className = 'chip' + (f.id === 'none' ? ' none' : '');
      b.setAttribute('data-fid', f.id);
      b.setAttribute('aria-label', f.name);
      b.title = f.sub || f.name;
      var ph = document.createElement('span');
      ph.className = 'ph';
      var im = document.createElement('img');
      im.alt = f.name;
      ph.appendChild(im);
      if (f.id === 'none') {
        var sl = document.createElement('span');
        sl.className = 'slash';
        sl.textContent = '원본';
        ph.appendChild(sl);
        im.style.display = 'none';
      }
      var nm = document.createElement('span');
      nm.className = 'nm';
      nm.textContent = f.name;
      b.appendChild(ph);
      b.appendChild(nm);
      b.addEventListener('click', (function (fid) {
        return function () { pickFilter(fid); };
      })(f.id));
      filterBar.appendChild(b);
      chipEls.push({ el: b, img: im, fid: f.id });
    }
  }

  function chipBase() {
    if (!ed) return null;
    if (ed.__chipBase) return ed.__chipBase;
    var k = Math.min(1, CHIP_PX / Math.max(ed.W, ed.H));
    var c = mkCanvas(ed.W * k, ed.H * k);
    var x = c.getContext('2d');
    x.imageSmoothingEnabled = true;
    x.imageSmoothingQuality = 'high';
    x.drawImage(ed.photo, 0, 0, c.width, c.height);
    ed.__chipBase = c;
    return c;
  }

  var chipBuildToken = 0;
  function buildChips() {
    if (!chipEls.length) return;
    var d = curDoc();
    if (!d || !ed) return;
    var base = chipBase();
    if (!base) return;
    var token = ++chipBuildToken;
    var i = 0;
    /* 칩 미리보기는 한 번에 2개씩만 그린다 — 아이폰에서도 긴 작업으로 멈추지 않게 */
    function step() {
      if (token !== chipBuildToken || !ed || base.width < 2 || base.height < 2) return;
      var n = 0;
      try {
        while (i < chipEls.length && n < 2) {
          var fid = chipEls[i].fid;
          var target = chipEls[i].img;
          i++;
          if (fid === 'none') continue;
          n++;
          try {
            var out = mkCanvas(base.width, base.height);
            applyLook(base, out, {
              fid: fid, strength: 100, bright: d.cfg.bright, warm: d.cfg.warm, contrast: d.cfg.contrast
            });
            target.src = out.toDataURL('image/jpeg', 0.8);
            try { out.width = 1; out.height = 1; } catch (_) { }
          } catch (_) { }
        }
      } catch (_) { return; }
      if (i < chipEls.length) setTimeout(step, 0);
    }
    step();
  }

  var chipTimer = 0;
  function scheduleChips() {
    if (chipTimer) clearTimeout(chipTimer);
    chipTimer = setTimeout(function () { chipTimer = 0; buildChips(); }, 180);
  }

  function setActiveChip(fid) {
    for (var i = 0; i < chipEls.length; i++) {
      chipEls[i].el.classList.toggle('active', chipEls[i].fid === fid);
    }
  }

  /* ============================================================
     썸네일
     ============================================================ */
  function docThumb(d) {
    try {
      var dim = dimsFor(d.img, d.rect, d.geom, 96);
      var c = mkCanvas(dim.w, dim.h);
      drawPhoto(c.getContext('2d'), dim.w, dim.h, d.img, d.rect, d.geom);
      var out = mkCanvas(dim.w, dim.h);
      applyLook(c, out, d.cfg);
      var url = out.toDataURL('image/jpeg', 0.78);
      try { c.width = 1; c.height = 1; out.width = 1; out.height = 1; } catch (_) { }
      return url;
    } catch (_) { return ''; }
  }

  function renderThumbs() {
    if (!thumbBar || !thumbsWrap) return;
    thumbBar.hidden = docs.length < 2;
    document.body.classList.toggle('multi', docs.length >= 2);
    thumbsWrap.innerHTML = '';
    for (var i = 0; i < docs.length; i++) {
      var d = docs[i];
      if (!d.thumb) d.thumb = docThumb(d);
      var b = document.createElement('button');
      b.className = 'thumb' + (i === cur ? ' active' : '');
      b.setAttribute('data-i', String(i));
      b.setAttribute('aria-label', '사진 ' + (i + 1));
      var im = document.createElement('img');
      im.alt = '사진 ' + (i + 1);
      if (d.thumb) im.src = d.thumb;
      b.appendChild(im);
      var n = document.createElement('span');
      n.className = 'n';
      n.textContent = String(i + 1);
      b.appendChild(n);
      b.addEventListener('click', (function (idx) {
        return function () { openDoc(idx); };
      })(i));
      thumbsWrap.appendChild(b);
    }
    if (applyAllBtn) applyAllBtn.hidden = docs.length < 2;
    if (tabAll) {
      tabAll.textContent = '전체 사진 (' + docs.length + '장)';
      tabAll.disabled = docs.length < 2;
    }
  }

  function refreshActiveThumb() {
    var d = curDoc();
    if (!d) return;
    d.thumb = docThumb(d);
    if (!thumbsWrap || !thumbsWrap.children[cur]) return;
    var im = thumbsWrap.children[cur].querySelector('img');
    if (im) im.src = d.thumb;
  }

  /* ============================================================
     히스토리 (사진 전체 상태 스냅샷 — 전체 적용도 한 번에 되돌린다)
     ============================================================ */
  function snapshotState() {
    var states = [];
    for (var i = 0; i < docs.length; i++) {
      var d = docs[i];
      states.push({ id: d.id, rect: snapRect(d.rect), geom: snapGeom(d.geom), cfg: snapCfg(d.cfg) });
    }
    return { states: states };
  }

  function pushHistory() {
    if (hIdx < history.length - 1) history = history.slice(0, hIdx + 1);
    history.push(snapshotState());
    if (history.length > MAX_HISTORY) history.shift();
    hIdx = history.length - 1;
    refreshHistoryUI();
  }

  function applySnapshot(st) {
    if (!st) return;
    var map = {};
    for (var i = 0; i < st.states.length; i++) map[st.states[i].id] = st.states[i];
    for (var j = 0; j < docs.length; j++) {
      var s = map[docs[j].id];
      if (!s) continue;
      docs[j].rect = snapRect(s.rect);
      docs[j].geom = snapGeom(s.geom);
      docs[j].cfg = snapCfg(s.cfg);
      docs[j].thumb = '';
    }
    syncSessionFromCurrent();
    syncControls();
    rebuildEditor();
    renderThumbs();
  }

  function undo() {
    if (hIdx <= 0) { toast('되돌릴 작업이 없어요'); return; }
    hIdx--;
    applySnapshot(history[hIdx]);
    refreshHistoryUI();
    toast('한 단계 되돌렸어요');
  }

  function redo() {
    if (hIdx >= history.length - 1) { toast('다시 살릴 작업이 없어요'); return; }
    hIdx++;
    applySnapshot(history[hIdx]);
    refreshHistoryUI();
    toast('다시 적용했어요');
  }

  function refreshHistoryUI() {
    undoBtn.disabled = hIdx <= 0;
    redoBtn.disabled = hIdx >= history.length - 1;
    var d = curDoc();
    resetBtn.disabled = !d || (d.rect.x === 0 && d.rect.y === 0 && d.rect.w === 1 && d.rect.h === 1 &&
      !d.geom.rot && !d.geom.flip && d.cfg.fid === 'none' &&
      d.cfg.bright === 0 && d.cfg.warm === 0 && (d.cfg.contrast || 0) === 0);
  }

  /* ============================================================
     설정 변경
     ============================================================ */
  function syncSessionFromCurrent() {
    var d = curDoc();
    if (!d) return;
    sessionCfg = snapCfg(d.cfg);
  }

  function paintRange(input) {
    if (!input) return;
    var min = parseFloat(input.min), max = parseFloat(input.max), v = parseFloat(input.value);
    var span = max - min;
    var pc = span > 0 ? ((v - min) / span) * 100 : 0;
    var zero = (min < 0 && max > 0) ? ((0 - min) / span) * 100 : 0;
    var a = Math.min(pc, zero), b = Math.max(pc, zero);
    input.style.setProperty('--p', pc.toFixed(2) + '%');
    input.style.setProperty('--a', a.toFixed(2) + '%');
    input.style.setProperty('--b', b.toFixed(2) + '%');
  }

  function paintRanges() {
    paintRange(strengthInput);
    paintRange(brightInput);
    paintRange(warmInput);
    paintRange(contrastInput);
  }

  function syncControls() {
    var d = curDoc();
    if (!d) return;
    var c = d.cfg;
    strengthInput.value = String(c.strength);
    strengthVal.textContent = c.strength + '%';
    brightInput.value = String(c.bright);
    brightVal.textContent = (c.bright > 0 ? '+' : '') + c.bright;
    warmInput.value = String(c.warm);
    warmVal.textContent = (c.warm > 0 ? '+' : '') + c.warm;
    var ct = c.contrast || 0;
    contrastInput.value = String(ct);
    contrastVal.textContent = (ct > 0 ? '+' : '') + ct;
    setActiveChip(c.fid);
    paintRanges();
    syncZoomControls();
  }

  var thumbTimer = 0;
  function scheduleThumb() {
    if (thumbTimer) clearTimeout(thumbTimer);
    thumbTimer = setTimeout(function () {
      thumbTimer = 0;
      refreshActiveThumb();
    }, 260);
  }

  /* cfg 변경 반영: 화면 다시 그리기 (+ 필요하면 히스토리) */
  function afterCfgChange(push) {
    var d = curDoc();
    if (!d) return;
    renderLook();
    paintView(false);
    syncControls();
    syncSessionFromCurrent();
    refreshHistoryUI();
    scheduleChips();
    scheduleThumb();
    if (push) pushHistory();
  }

  function pickFilter(fid) {
    var d = curDoc();
    if (!d || cropping) return;
    if (!FILTER_BY_ID[fid]) return;
    if (d.cfg.fid === fid) return;
    d.cfg.fid = fid;
    afterCfgChange(true);
    var f = FILTER_BY_ID[fid];
    toast(fid === 'none' ? '필터를 껐어요' : f.name + ' 적용');
  }

  function resetCfg() {
    var d = curDoc();
    if (!d) return;
    d.cfg.strength = 50;
    d.cfg.bright = 0;
    d.cfg.warm = 0;
    d.cfg.contrast = 0;
    afterCfgChange(true);
    toast('강도 50% · 밝기 0 · 따뜻함 0 · 대비 0으로 되돌렸어요');
  }

  function applyAllDocs() {
    var d = curDoc();
    if (!d || docs.length < 2) return;
    var cfg = snapCfg(d.cfg);
    for (var i = 0; i < docs.length; i++) {
      if (i === cur) continue;
      docs[i].cfg = snapCfg(cfg);
      docs[i].thumb = '';
    }
    renderThumbs();
    pushHistory();
    toast('사진 ' + docs.length + '장에 같은 셋팅을 넣었어요');
  }

  /* ============================================================
     원본 비교 (꾹 누르는 동안만)
     ============================================================ */
  function startCompare(e) {
    if (cropping || !ed || !curDoc()) return;
    if (e && e.cancelable) e.preventDefault();
    comparing = true;
    paintView(true);
    compareBadge.hidden = false;
  }

  function endCompare() {
    if (!comparing) return;
    comparing = false;
    compareBadge.hidden = true;
    paintView(false);
  }

  /* ============================================================
     크게 보기 (전체화면 미리보기 · 꾹 눌러 원본 비교)
     지금 적용된 필터·미세보정·자르기가 모두 반영된 결과를 화면 가득 보여 준다.
     ============================================================ */
  var zoomOpen = false;
  var zoomShowingOrig = false;
  var zoomFilteredUrl = '';
  var zoomOrigUrl = '';

  function zoomUrl(canvas) {
    try { return canvas.toDataURL('image/jpeg', 0.94); } catch (_) { return ''; }
  }

  function signed(v) { return (v > 0 ? '+' : '') + v; }

  /* 크게 보기 안 조절 바를 지금 설정값에 맞춘다 */
  function syncZoomControls() {
    var d = curDoc();
    if (!d || !zStrengthInput) return;
    var c = d.cfg;
    zStrengthInput.value = String(c.strength);
    zStrengthVal.textContent = c.strength + '%';
    zBrightInput.value = String(c.bright);
    zBrightVal.textContent = signed(c.bright);
    zWarmInput.value = String(c.warm);
    zWarmVal.textContent = signed(c.warm);
    var ct = c.contrast || 0;
    zContrastInput.value = String(ct);
    zContrastVal.textContent = signed(ct);
    paintRange(zStrengthInput);
    paintRange(zBrightInput);
    paintRange(zWarmInput);
    paintRange(zContrastInput);
    var f = FILTER_BY_ID[c.fid];
    zoomFilterName.textContent = f
      ? ((f.ep ? 'EP' + f.ep + ' ' : '') + f.name)
      : '원본';
  }

  /* 크게 보기 안에서 값을 바꾸면 큰 사진에 바로 반영 (프레임당 1번) */
  var zoomLiveRaf = 0;
  function zoomLive() {
    if (zoomLiveRaf) return;
    var run = function () {
      zoomLiveRaf = 0;
      if (!zoomOpen || !ed) return;
      renderLook();
      paintView(false);
      var url = zoomUrl(ed.out);
      if (!url) return;
      zoomFilteredUrl = url;
      zoomOrigUrl = '';
      if (zoomShowingOrig) { zoomShowingOrig = false; zoomBadge.hidden = true; }
      zoomImg.src = url;
      scheduleThumb();
    };
    try { zoomLiveRaf = requestAnimationFrame(run); }
    catch (_) { zoomLiveRaf = 0; setTimeout(run, 16); }
  }

  /* 슬라이더를 만지는 동안: 값만 바꾸고 큰 사진에 바로 반영 */
  function zoomCfgInput(input, key, valEl) {
    var d = curDoc();
    if (!d || !zoomOpen) return;
    var v = parseInt(input.value, 10);
    if (isNaN(v)) return;
    d.cfg[key] = v;
    valEl.textContent = (key === 'strength') ? v + '%' : signed(v);
    paintRange(input);
    syncSessionFromCurrent();
    refreshHistoryUI();
    zoomLive();
  }

  /* 손을 떼면 메인 편집 화면·첩·히스토리까지 한 번에 동기화 (히스토리 1단계) */
  function zoomCfgCommit() {
    if (!curDoc()) return;
    afterCfgChange(true);
  }

  function bindZoomSlider(input, key, valEl) {
    if (!input) return;
    input.addEventListener('input', function () { zoomCfgInput(input, key, valEl); });
    input.addEventListener('change', zoomCfgCommit);
  }

  /* 버튼을 사진 우상단 모서리에 붙인다 (사진이 작아도 사진 옆에 붙어 있게) */
  function positionZoomBtn() {
    if (!zoomBtn || !stageEl || !ed) return;
    var sr = stageEl.getBoundingClientRect();
    var r = view.getBoundingClientRect();
    if (!sr.width || !r.width || !r.height) return;
    var right = sr.right - r.right + 8;
    var top = r.top - sr.top + 8;
    zoomBtn.style.right = Math.round(Math.max(6, right)) + 'px';
    zoomBtn.style.top = Math.round(Math.max(6, top)) + 'px';
  }

  function openZoom() {
    var d = curDoc();
    if (!ed || !d || cropping || zoomOpen) return;
    endCompare();                                  // 비교 중이면 필터본으로 돌린 뒤 연다
    var url = zoomUrl(ed.out);
    if (!url) url = zoomUrl(view);
    if (!url) { toast('크게 볼 사진을 만들 수 없어요'); return; }
    zoomFilteredUrl = url;
    zoomOrigUrl = '';
    zoomShowingOrig = false;
    zoomBadge.hidden = true;
    zoomImg.src = url;
    syncZoomControls();                            // 조절 바를 지금 값으로
    zoomBox.hidden = false;
    zoomOpen = true;
    document.body.classList.add('zooming');
  }

  function closeZoom() {
    if (!zoomOpen) return;
    zoomOpen = false;
    zoomShowingOrig = false;
    zoomBox.hidden = true;
    zoomBadge.hidden = true;
    zoomImg.removeAttribute('src');
    zoomFilteredUrl = '';
    zoomOrigUrl = '';
    document.body.classList.remove('zooming');
  }

  function zoomShowOriginal() {
    if (!zoomOpen || !ed || zoomShowingOrig) return;
    if (!zoomOrigUrl) zoomOrigUrl = zoomUrl(ed.photo);
    if (!zoomOrigUrl) return;
    zoomShowingOrig = true;
    zoomImg.src = zoomOrigUrl;
    zoomBadge.hidden = false;
  }

  function zoomShowFiltered() {
    if (!zoomOpen || !zoomShowingOrig) return;
    zoomShowingOrig = false;
    zoomBadge.hidden = true;
    if (zoomFilteredUrl) zoomImg.src = zoomFilteredUrl;
  }

  /* ============================================================
     자르기 · 회전 · 좌우반전
     ============================================================ */
  var cropping = false;
  var cropRect = { x: 0, y: 0, w: 1, h: 1 };
  var cropRatio = 'free';
  var cropDrag = null;
  var cropLayerW = 1, cropLayerH = 1;

  function ratioValue(name) {
    if (name === '1:1') return 1;
    if (name === '4:5') return 4 / 5;
    if (name === '9:16') return 9 / 16;
    if (name === '16:9') return 16 / 9;
    return 0;
  }

  function setRatioUI(name) {
    var btns = document.querySelectorAll('.ratio');
    for (var i = 0; i < btns.length; i++) {
      btns[i].classList.toggle('active', btns[i].getAttribute('data-ratio') === name);
    }
  }

  function layoutCropLayer() {
    var r = view.getBoundingClientRect();
    cropLayerW = Math.max(1, r.width);
    cropLayerH = Math.max(1, r.height);
    cropLayer.style.left = r.left + 'px';
    cropLayer.style.top = r.top + 'px';
    cropLayer.style.width = r.width + 'px';
    cropLayer.style.height = r.height + 'px';
  }

  function drawCropBox() {
    var x = cropRect.x * cropLayerW;
    var y = cropRect.y * cropLayerH;
    var w = cropRect.w * cropLayerW;
    var h = cropRect.h * cropLayerH;
    cropBox.style.left = x + 'px';
    cropBox.style.top = y + 'px';
    cropBox.style.width = w + 'px';
    cropBox.style.height = h + 'px';
    shadeT.style.cssText = 'left:0;top:0;width:' + cropLayerW + 'px;height:' + Math.max(0, y) + 'px';
    shadeB.style.cssText = 'left:0;top:' + (y + h) + 'px;width:' + cropLayerW + 'px;height:' + Math.max(0, cropLayerH - y - h) + 'px';
    shadeL.style.cssText = 'left:0;top:' + Math.max(0, y) + 'px;width:' + Math.max(0, x) + 'px;height:' + h + 'px';
    shadeR.style.cssText = 'left:' + (x + w) + 'px;top:' + Math.max(0, y) + 'px;width:' + Math.max(0, cropLayerW - x - w) + 'px;height:' + h + 'px';
  }

  function openCrop() {
    if (!ed || cropping) return;
    cropping = true;
    cropRatio = 'free';
    cropRect = { x: 0, y: 0, w: 1, h: 1 };
    setRatioUI('free');
    document.body.classList.add('cropping');
    cropBar.hidden = false;
    cropLayer.hidden = false;
    layoutCropLayer();
    drawCropBox();
  }

  function closeCropUI() {
    cropping = false;
    cropDrag = null;
    document.body.classList.remove('cropping');
    cropBar.hidden = true;
    cropLayer.hidden = true;
    cropBox.classList.remove('dragging');
  }

  function cancelCrop() {
    if (!cropping) return;
    closeCropUI();
  }

  function setCropRatio(name) {
    cropRatio = name;
    setRatioUI(name);
    var A = ratioValue(name);
    if (!A) { drawCropBox(); return; }
    var dw = cropLayerW, dh = cropLayerH;
    var cx = (cropRect.x + cropRect.w / 2) * dw;
    var cy = (cropRect.y + cropRect.h / 2) * dh;
    var W0 = cropRect.w * dw;
    var fitW = Math.min(dw, dh * A);
    var W = Math.min(fitW, Math.max(W0, Math.min(dw, dh) * 0.4) * 1.15);
    var H = W / A;
    if (H > dh) { H = dh; W = H * A; }
    var x = clamp(cx - W / 2, 0, Math.max(0, dw - W));
    var y = clamp(cy - H / 2, 0, Math.max(0, dh - H));
    cropRect = { x: x / dw, y: y / dh, w: W / dw, h: H / dh };
    drawCropBox();
  }

  function cropLocal(e) {
    var r = cropLayer.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function lockBox(L, T, R, B, hstr, dw, dh, A) {
    var W = R - L, H = B - T;
    if (W <= 1 || H <= 1) return { L: L, T: T, R: R, B: B };
    if (W / H > A) H = W / A; else W = H * A;
    var L2, T2;
    if (hstr.indexOf('l') >= 0) L2 = R - W;
    else if (hstr.indexOf('r') >= 0) L2 = L;
    else L2 = (L + R) / 2 - W / 2;
    if (hstr.indexOf('t') >= 0) T2 = B - H;
    else if (hstr.indexOf('b') >= 0) T2 = T;
    else T2 = (T + B) / 2 - H / 2;
    if (W > dw) { W = dw; H = W / A; L2 = 0; }
    if (H > dh) { H = dh; W = H * A; T2 = 0; }
    if (L2 < 0) L2 = 0;
    if (T2 < 0) T2 = 0;
    if (L2 + W > dw) L2 = Math.max(0, dw - W);
    if (T2 + H > dh) T2 = Math.max(0, dh - H);
    return { L: L2, T: T2, R: L2 + W, B: T2 + H };
  }

  function onCropDown(e) {
    if (!cropping) return;
    var h = (e.target && e.target.getAttribute) ? e.target.getAttribute('data-h') : null;
    var b = cropBox.getBoundingClientRect();
    var inside = e.clientX >= b.left && e.clientX <= b.right &&
                 e.clientY >= b.top && e.clientY <= b.bottom;
    if (!h && !inside) return;
    e.preventDefault();
    cropDrag = {
      mode: h ? 'resize' : 'move',
      h: h || '',
      startX: e.clientX,
      startY: e.clientY,
      r0: { x: cropRect.x, y: cropRect.y, w: cropRect.w, h: cropRect.h }
    };
    try { cropLayer.setPointerCapture(e.pointerId); } catch (_) { }
    cropBox.classList.add('dragging');
  }

  function onCropMove(e) {
    if (!cropping || !cropDrag) return;
    e.preventDefault();
    var dw = cropLayerW, dh = cropLayerH;
    var r0 = cropDrag.r0;

    if (cropDrag.mode === 'move') {
      var dx = (e.clientX - cropDrag.startX) / dw;
      var dy = (e.clientY - cropDrag.startY) / dh;
      cropRect = {
        x: clamp(r0.x + dx, 0, Math.max(0, 1 - r0.w)),
        y: clamp(r0.y + dy, 0, Math.max(0, 1 - r0.h)),
        w: r0.w, h: r0.h
      };
      drawCropBox();
      return;
    }

    var p = cropLocal(e);
    var px = clamp(p.x, 0, dw), py = clamp(p.y, 0, dh);
    var L = r0.x * dw, T = r0.y * dh, R = (r0.x + r0.w) * dw, B = (r0.y + r0.h) * dh;
    var minS = Math.min(dw, dh) * 0.10;
    var hs = cropDrag.h;
    if (hs.indexOf('l') >= 0) L = clamp(px, 0, R - minS);
    if (hs.indexOf('r') >= 0) R = clamp(px, L + minS, dw);
    if (hs.indexOf('t') >= 0) T = clamp(py, 0, B - minS);
    if (hs.indexOf('b') >= 0) B = clamp(py, T + minS, dh);

    var A = ratioValue(cropRatio);
    if (A) {
      var box = lockBox(L, T, R, B, hs, dw, dh, A);
      L = box.L; T = box.T; R = box.R; B = box.B;
    }
    cropRect = {
      x: L / dw, y: T / dh,
      w: Math.max(0.02, (R - L) / dw),
      h: Math.max(0.02, (B - T) / dh)
    };
    drawCropBox();
  }

  function onCropUp(e) {
    if (!cropDrag) return;
    cropDrag = null;
    cropBox.classList.remove('dragging');
    if (e && e.pointerId != null) {
      try { cropLayer.releasePointerCapture(e.pointerId); } catch (_) { }
    }
  }

  function applyCrop() {
    var d = curDoc();
    if (!cropping || !d) return;
    var c = { x: cropRect.x, y: cropRect.y, w: cropRect.w, h: cropRect.h };
    var nb = {
      x: d.rect.x + c.x * d.rect.w,
      y: d.rect.y + c.y * d.rect.h,
      w: c.w * d.rect.w,
      h: c.h * d.rect.h
    };
    if (nb.w < 0.02 || nb.h < 0.02) { toast('자르기 영역이 너무 작아요. 다시 조절해 주세요.'); return; }
    closeCropUI();
    d.rect = nb;
    d.thumb = '';
    ed.__chipBase = null;
    rebuildEditor();
    pushHistory();
    refreshActiveThumb();
    toast('사진을 잘랐어요 — < 로 되돌릴 수 있어요');
  }

  /* 정규화 좌표 변환 (회전/반전) */
  function mapNorm(pt, tf) {
    var x = pt.x, y = pt.y;
    if (tf === 'rot90') return { x: 1 - y, y: x };
    if (tf === 'rot270') return { x: y, y: 1 - x };
    if (tf === 'rot180') return { x: 1 - x, y: 1 - y };
    return { x: 1 - x, y: y };
  }

  function mapRectNorm(r, tf) {
    var a = mapNorm({ x: r.x, y: r.y }, tf);
    var b = mapNorm({ x: r.x + r.w, y: r.y + r.h }, tf);
    return {
      x: Math.min(a.x, b.x), y: Math.min(a.y, b.y),
      w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y)
    };
  }

  function applyOrientation(tf) {
    var d = curDoc();
    if (!cropping || !d) return;
    var bNew = mapRectNorm(d.rect, tf);
    var g = { rot: d.geom.rot || 0, flip: !!d.geom.flip };
    if (tf === 'rot90') g.rot = (g.rot + 90) % 360;
    else if (tf === 'rot270') g.rot = (g.rot + 270) % 360;
    else if (tf === 'rot180') g.rot = (g.rot + 180) % 360;
    else g.flip = !g.flip;
    d.geom = g;
    d.rect = bNew;
    d.thumb = '';
    ed.__chipBase = null;
    rebuildEditor();
    pushHistory();
    refreshHistoryUI();

    /* 바뀐 캔버스 기준으로 자르기 상자를 다시 맞춘다 */
    cropRect = { x: 0, y: 0, w: 1, h: 1 };
    layoutCropLayer();
    if (ratioValue(cropRatio)) setCropRatio(cropRatio);
    drawCropBox();
    toast(tf === 'flipH' ? '좌우로 뒤집었어요 — < 로 되돌릴 수 있어요'
                         : '오른쪽으로 90° 돌렸어요 — < 로 되돌릴 수 있어요');
  }

  /* ============================================================
     초기화 (자르기·회전·반전 + 필터를 처음 상태로)
     ============================================================ */
  function resetDoc() {
    var d = curDoc();
    if (!d || !ed) return;
    if (cropping) closeCropUI();
    d.rect = { x: 0, y: 0, w: 1, h: 1 };
    d.geom = { rot: 0, flip: false };
    d.cfg = { fid: 'none', strength: 50, bright: 0, warm: 0, contrast: 0 };
    d.thumb = '';
    ed.__chipBase = null;
    syncControls();
    syncSessionFromCurrent();
    rebuildEditor();
    pushHistory();
    refreshActiveThumb();
    refreshHistoryUI();
    toast('처음 상태로 되돌렸어요 — < 로 되돌릴 수 있어요');
  }

  /* ============================================================
     저장
     ============================================================ */
  function exportCanvasFor(d) {
    var dim = dimsFor(d.img, d.rect, d.geom, MAX_EXPORT);
    var photo = mkCanvas(dim.w, dim.h);
    drawPhoto(photo.getContext('2d'), dim.w, dim.h, d.img, d.rect, d.geom);
    var out = mkCanvas(dim.w, dim.h);
    applyLook(photo, out, d.cfg);
    try { photo.width = 1; photo.height = 1; } catch (_) { }
    return out;
  }

  function dataUrlBlob(canvas, type, q) {
    try {
      var u = q != null ? canvas.toDataURL(type, q) : canvas.toDataURL(type);
      var bin = atob(u.split(',')[1]);
      var arr = new Uint8Array(bin.length);
      for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
      return new Blob([arr], { type: type });
    } catch (e) { return null; }
  }

  function toBlob(canvas, type, q, cb) {
    var done = false;
    function fin(b) {
      if (done) return;
      done = true;
      cb(b || dataUrlBlob(canvas, type, q));
    }
    try {
      if (canvas.toBlob) {
        if (q != null) canvas.toBlob(function (b) { fin(b); }, type, q);
        else canvas.toBlob(function (b) { fin(b); }, type);
      } else fin(dataUrlBlob(canvas, type, q));
    } catch (e) { fin(dataUrlBlob(canvas, type, q)); }
  }

  function stampName() {
    var d = new Date();
    function p(n) { return (n < 10 ? '0' : '') + n; }
    return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
  }

  function baseName(i) {
    var base = 'daily-instamood-' + stampName();
    if (docs.length > 1) base += '-' + (i + 1);
    return base;
  }

  function makePreview(canvas) {
    try {
      var k = Math.min(1, 1400 / Math.max(canvas.width, canvas.height));
      var pv = mkCanvas(canvas.width * k, canvas.height * k);
      var x = pv.getContext('2d');
      x.imageSmoothingEnabled = true;
      x.imageSmoothingQuality = 'high';
      x.drawImage(canvas, 0, 0, pv.width, pv.height);
      var url = pv.toDataURL('image/jpeg', 0.9);
      pv.width = 1; pv.height = 1;
      return url;
    } catch (_) { return null; }
  }

  var outUrls = [];
  var lastPngBlob = null, lastJpgBlob = null, lastName = '';

  function revokeUrls() {
    for (var i = 0; i < outUrls.length; i++) { try { URL.revokeObjectURL(outUrls[i]); } catch (_) { } }
    outUrls = [];
  }

  function openSheet() {
    var d = curDoc();
    if (!d) return;
    if (busyEl.classList.contains('open')) return;   // 저장 중 중복 클릭 방지
    busy(true, '저장 중…');
    sleep(40).then(function () {
      var canvas = exportCanvasFor(d);
      var pvUrl = makePreview(canvas);
      var name = baseName(cur);
      toBlob(canvas, 'image/png', null, function (pngBlob) {
        toBlob(canvas, 'image/jpeg', 0.94, function (jpgBlob) {
          try { canvas.width = 1; canvas.height = 1; } catch (_) { }
          busy(false);
          if (!pngBlob && !jpgBlob) {
            revokeUrls(); lastPngBlob = lastJpgBlob = null;
            showSavedFail();
            return;
          }
          revokeUrls();
          lastPngBlob = pngBlob || null;
          lastJpgBlob = jpgBlob || null;
          lastName = name;
          if (pvUrl) previewImg.src = pvUrl;
          if (lastPngBlob) {
            var u1 = URL.createObjectURL(lastPngBlob); outUrls.push(u1);
            dlPng.href = u1; dlPng.download = name + '.png'; dlPng.hidden = false;
          } else dlPng.hidden = true;
          if (lastJpgBlob) {
            var u2 = URL.createObjectURL(lastJpgBlob); outUrls.push(u2);
            dlJpg.href = u2; dlJpg.download = name + '.jpg'; dlJpg.hidden = false;
          } else dlJpg.hidden = true;
          setSheetScope('one');
          sheet.classList.add('open');
        });
      });
    }).catch(function (err) {
      busy(false);
      try { console.error(err); } catch (_) { }
      showSavedFail();
    });
  }

  function setSheetScope(scope) {
    if (scope === 'all' && docs.length < 2) scope = 'one';
    var tabs = sheetTabs.querySelectorAll('.stab');
    for (var i = 0; i < tabs.length; i++) {
      tabs[i].classList.toggle('active', tabs[i].getAttribute('data-scope') === scope);
    }
    var scopes = sheet.querySelectorAll('.sheet-scope');
    for (var j = 0; j < scopes.length; j++) {
      scopes[j].hidden = scopes[j].getAttribute('data-scope') !== scope;
    }
    var note = $('sheetNote');
    if (note) {
      note.innerHTML = scope === 'all'
        ? '사진 <b>' + docs.length + '장</b>을 한 번에 저장합니다. 아이폰은 <b>📱 전체 사진 앱 저장</b> 후 공유 시트에서 <b>이미지 저장</b>을 고르세요.'
        : '아이폰은 <b>📱 사진 앱 저장</b>을 누른 뒤 공유 시트에서 <b>이미지 저장</b>을 고르면 사진 앱에 바로 들어갑니다.';
    }
  }

  function shareCurrent() {
    var blob = lastJpgBlob || lastPngBlob;
    if (!blob) { openLongPress(); return; }
    var fname = lastName + (blob === lastJpgBlob ? '.jpg' : '.png');
    var ftype = blob.type || (blob === lastJpgBlob ? 'image/jpeg' : 'image/png');
    var file = null;
    try { file = new File([blob], fname, { type: ftype }); } catch (_) { file = null; }
    if (!file || !navigator.share) { openLongPress(); return; }
    if (navigator.canShare) {
      var ok = false;
      try { ok = navigator.canShare({ files: [file] }); } catch (_) { ok = false; }
      if (!ok) { openLongPress(); return; }
    }
    try {
      var p = navigator.share({ files: [file], title: '데일리 인스타무드 필터' });
      if (p && p.then) {
        p.then(function () { showSaved(); }, function (err) {
          if (err && err.name === 'AbortError') return;
          showSavedFail();
        });
      }
    } catch (_) { showSavedFail(); }
  }

  /* 모든 사진을 한 장씩(메모리 보호) 렌더해서 blob 목록을 만든다 */
  function buildExportBlobs(type, q, done, onProgress) {
    var blobs = [], i = 0;
    function next() {
      if (i >= docs.length) { done(blobs); return; }
      if (onProgress) onProgress(i + 1, docs.length);
      var canvas = null;
      try { canvas = exportCanvasFor(docs[i]); } catch (_) { canvas = null; }
      if (!canvas) { blobs.push(null); i++; setTimeout(next, 0); return; }
      toBlob(canvas, type, q, function (b) {
        try { canvas.width = 1; canvas.height = 1; } catch (_) { }
        canvas = null;
        blobs.push(b || null);
        i++;
        setTimeout(next, 0);
      });
    }
    next();
  }

  function shareAllDocs() {
    if (docs.length < 2) return;
    if (busyEl.classList.contains('open')) return;
    busy(true, '저장 중…');
    buildExportBlobs('image/jpeg', 0.94, function (blobs) {
      busy(false);
      var files = [];
      for (var i = 0; i < blobs.length; i++) {
        if (!blobs[i]) continue;
        try { files.push(new File([blobs[i]], baseName(i) + '.jpg', { type: 'image/jpeg' })); } catch (_) { }
      }
      if (!files.length || !navigator.share) { showSavedFail(); return; }
      if (navigator.canShare) {
        var ok = false;
        try { ok = navigator.canShare({ files: files }); } catch (_) { ok = false; }
        if (!ok) { showSavedFail(); return; }
      }
      try {
        var p = navigator.share({ files: files, title: '데일리 인스타무드 필터' });
        if (p && p.then) {
          p.then(function () { showSaved(); }, function (err) {
            if (err && err.name === 'AbortError') return;
            showSavedFail();
          });
        }
      } catch (_) { showSavedFail(); }
    }, function (n, total) {
      busy(true, '저장 중… (' + n + '/' + total + ')');
    });
  }

  function downloadAllDocs(type, q) {
    if (docs.length < 2) return;
    if (busyEl.classList.contains('open')) return;
    busy(true, '저장 중…');
    buildExportBlobs(type, q, function (blobs) {
      var i = 0, ok = 0;
      function step() {
        if (i >= blobs.length) {
          busy(false);
          if (ok) showSaved(); else showSavedFail();
          return;
        }
        var b = blobs[i];
        if (!b) { i++; setTimeout(step, 120); return; }
        var url = URL.createObjectURL(b);
        var a = document.createElement('a');
        a.href = url;
        a.download = baseName(i) + '.' + (type === 'image/png' ? 'png' : 'jpg');
        a.rel = 'noopener';
        a.style.display = 'none';
        document.body.appendChild(a);
        a.click();
        ok++;
        (function (u, el) {
          setTimeout(function () {
            try { URL.revokeObjectURL(u); } catch (_) { }
            try { el.remove(); } catch (_) { }
          }, 10000);
        })(url, a);
        i++;
        setTimeout(step, 400);
      }
      step();
    }, function (n, total) {
      busy(true, '저장 중… (' + n + '/' + total + ')');
    });
  }

  function openLongPress() {
    if (previewImg.src) saveImg.src = previewImg.src;
    saveOverlay.hidden = false;
  }

  /* ---------- 저장 알림 (2초, 가운데 정렬) ---------- */
  var savedTimer = null;
  function showNotice(text, fail) {
    if (!savedEl) return;
    if (savedMsgEl) savedMsgEl.textContent = text;
    if (fail) savedEl.classList.add('fail'); else savedEl.classList.remove('fail');
    savedEl.classList.add('open');
    if (savedTimer) clearTimeout(savedTimer);
    savedTimer = setTimeout(function () {
      savedTimer = null;
      savedEl.classList.remove('open');
    }, 2000);
  }
  function showSaved() { showNotice('저장이 완료되었어요', false); }
  function showSavedFail() { showNotice('저장 실패\n잠시후 다시 시도해주세요', true); }

  /* ============================================================
     화면 · 알림
     ============================================================ */
  function setScreen(name) {
    startScreen.hidden = (name !== 'start');
    editorScreen.hidden = (name !== 'editor');
    document.body.classList.toggle('editing', name === 'editor');
  }

  function busy(on, text) {
    if (on) {
      busyText.textContent = text || '처리 중…';
      busyEl.classList.add('open');
    } else busyEl.classList.remove('open');
  }

  var toastTimer = null;
  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('open');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove('open'); }, 2400);
  }

  function setTweakOpen(open) {
    tweakPanel.hidden = !open;
    tweakToggle.classList.toggle('open', open);
    tweakToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    positionZoomBtn();
  }

  /* ============================================================
     사진 열기 · 전환
     ============================================================ */
  function isImageFile(f) {
    return /^image\//.test(f.type || '') || /\.(jpe?g|png|heic|heif|webp|gif|bmp)$/i.test(f.name || '');
  }

  function readImageFile(file) {
    return new Promise(function (resolve) {
      var fr = new FileReader();
      fr.onload = function () {
        var img = new Image();
        img.onload = function () { resolve(img); };
        img.onerror = function () { resolve(null); };
        img.src = fr.result;
      };
      fr.onerror = function () { resolve(null); };
      fr.readAsDataURL(file);
    });
  }

  function newDoc(img, name) {
    return {
      id: ++docSeq,
      img: img,
      name: name || ('photo-' + docSeq),
      rect: { x: 0, y: 0, w: 1, h: 1 },
      geom: { rot: 0, flip: false },
      cfg: snapCfg(sessionCfg),
      thumb: ''
    };
  }

  function addFiles(fileList) {
    var list = Array.prototype.slice.call(fileList || []);
    if (!list.length || loadingNew) return;
    var imgs = [];
    for (var i = 0; i < list.length; i++) if (isImageFile(list[i])) imgs.push(list[i]);
    if (!imgs.length) { toast('이미지 파일을 선택해 주세요.'); return; }

    var startEmpty = docs.length === 0;
    var i = 0, made = 0;
    loadingNew = true;
    busy(true, imgs.length > 1 ? '사진 ' + imgs.length + '장을 여는 중…' : '사진을 여는 중…');

    function next() {
      if (i >= imgs.length) {
        loadingNew = false;
        busy(false);
        if (startEmpty && docs.length) {
          setScreen('editor');
          openDoc(0);
        } else {
          renderThumbs();
        }
        if (!made) toast('이 사진을 열 수 없어요. 다른 사진으로 시도해 주세요.');
        return;
      }
      var f = imgs[i];
      busy(true, imgs.length > 1 ? '사진 ' + (i + 1) + '/' + imgs.length + ' 여는 중…' : '사진을 여는 중…');
      readImageFile(f).then(function (img) {
        if (img && (img.naturalWidth || img.width)) {
          docs.push(newDoc(img, f.name));
          made++;
        }
        i++;
        setTimeout(next, 0);
      });
    }
    next();
  }

  function openDoc(idx) {
    if (idx < 0 || idx >= docs.length) return;
    if (cropping) closeCropUI();
    if (idx === cur && ed) return;
    cur = idx;
    var d = docs[cur];
    releaseEd();                     // 이전 사진의 캔버스를 즉시 해지
    syncControls();
    rebuildEditor();
    renderThumbs();
    setScreen('editor');
    syncSessionFromCurrent();
    if (hIdx < 0) { history = [snapshotState()]; hIdx = 0; }
    refreshHistoryUI();
  }

  function backToStart() {
    if (cropping) closeCropUI();
    closeZoom();
    sheet.classList.remove('open');
    saveOverlay.hidden = true;
    setScreen('start');
    releaseEd();
    docs = [];
    cur = -1;
    history = [];
    hIdx = -1;
    revokeUrls();
    renderThumbs();
    refreshHistoryUI();
  }

  /* ============================================================
     이벤트
     ============================================================ */
  fileInput.addEventListener('change', function (e) {
    var files = e.target.files ? Array.prototype.slice.call(e.target.files) : [];
    fileInput.value = '';
    if (files.length) addFiles(files);
  });

  $('pick').addEventListener('click', function () { fileInput.click(); });
  $('addPhotos').addEventListener('click', function () { fileInput.click(); });
  $('addTop').addEventListener('click', function () { fileInput.click(); });
  $('back').addEventListener('click', backToStart);

  $('helpBtn').addEventListener('click', function () {
    helpPanel.hidden = !helpPanel.hidden;
    $('helpBtn').classList.toggle('active', !helpPanel.hidden);
    positionZoomBtn();
  });

  /* 필터 강도 — 끄는 동안 바로 반영, 손을 떼면 히스토리 한 단계 */
  var liveRaf = 0;
  function liveLook() {
    if (liveRaf) return;
    liveRaf = requestAnimationFrame(function () {
      liveRaf = 0;
      renderLook();
      paintView(false);
      scheduleThumb();
    });
  }

  strengthInput.addEventListener('input', function () {
    var d = curDoc();
    if (!d) return;
    d.cfg.strength = parseInt(strengthInput.value, 10);
    strengthVal.textContent = d.cfg.strength + '%';
    paintRange(strengthInput);
    syncSessionFromCurrent();
    refreshHistoryUI();
    liveLook();
  });
  strengthInput.addEventListener('change', function () {
    var d = curDoc();
    if (!d) return;
    afterCfgChange(true);
  });

  brightInput.addEventListener('input', function () {
    var d = curDoc();
    if (!d) return;
    d.cfg.bright = parseInt(brightInput.value, 10);
    brightVal.textContent = (d.cfg.bright > 0 ? '+' : '') + d.cfg.bright;
    paintRange(brightInput);
    syncSessionFromCurrent();
    refreshHistoryUI();
    liveLook();
  });
  brightInput.addEventListener('change', function () {
    if (!curDoc()) return;
    afterCfgChange(true);
  });

  warmInput.addEventListener('input', function () {
    var d = curDoc();
    if (!d) return;
    d.cfg.warm = parseInt(warmInput.value, 10);
    warmVal.textContent = (d.cfg.warm > 0 ? '+' : '') + d.cfg.warm;
    paintRange(warmInput);
    syncSessionFromCurrent();
    refreshHistoryUI();
    liveLook();
  });
  warmInput.addEventListener('change', function () {
    if (!curDoc()) return;
    afterCfgChange(true);
  });

  contrastInput.addEventListener('input', function () {
    var d = curDoc();
    if (!d) return;
    d.cfg.contrast = parseInt(contrastInput.value, 10);
    contrastVal.textContent = (d.cfg.contrast > 0 ? '+' : '') + d.cfg.contrast;
    paintRange(contrastInput);
    syncSessionFromCurrent();
    refreshHistoryUI();
    liveLook();
  });
  contrastInput.addEventListener('change', function () {
    if (!curDoc()) return;
    afterCfgChange(true);
  });

  tweakToggle.addEventListener('click', function () {
    setTweakOpen(tweakPanel.hidden);
  });
  cfgResetBtn.addEventListener('click', resetCfg);
  applyAllBtn.addEventListener('click', applyAllDocs);

  undoBtn.addEventListener('click', undo);
  redoBtn.addEventListener('click', redo);
  resetBtn.addEventListener('click', resetDoc);
  $('save').addEventListener('click', openSheet);

  /* 비교: 누르고 있는 동안만 원본 */
  view.addEventListener('pointerdown', startCompare);
  window.addEventListener('pointerup', endCompare);
  window.addEventListener('pointercancel', endCompare);
  view.addEventListener('contextmenu', function (e) { e.preventDefault(); });

  /* 크게 보기 */
  zoomBtn.addEventListener('click', openZoom);
  $('zoomClose').addEventListener('click', closeZoom);
  zoomBox.addEventListener('click', function (e) { if (e.target === zoomBox) closeZoom(); });
  zoomStage.addEventListener('click', function (e) { if (e.target === zoomStage) closeZoom(); });
  zoomImg.addEventListener('pointerdown', function (e) {
    if (e && e.cancelable) e.preventDefault();
    zoomShowOriginal();
  });
  window.addEventListener('pointerup', zoomShowFiltered);
  window.addEventListener('pointercancel', zoomShowFiltered);
  zoomImg.addEventListener('contextmenu', function (e) { e.preventDefault(); });
  /* 크게 보기 안 조절 바 — 강도·밝기·따뜻함·대비 / 접기·펼치기 */
  bindZoomSlider(zStrengthInput, 'strength', zStrengthVal);
  bindZoomSlider(zBrightInput, 'bright', zBrightVal);
  bindZoomSlider(zWarmInput, 'warm', zWarmVal);
  bindZoomSlider(zContrastInput, 'contrast', zContrastVal);
  zoomFold.addEventListener('click', function () {
    var folded = !zoomPanel.classList.contains('folded');
    zoomPanel.classList.toggle('folded', folded);
    zoomFold.setAttribute('aria-expanded', folded ? 'false' : 'true');
    zoomFoldTxt.textContent = folded ? '펼치기' : '접기';
  });
  window.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' || e.key === 'Esc') closeZoom();
  });

  /* 자르기 */
  cropBtn.addEventListener('click', openCrop);
  $('cropApply').addEventListener('click', applyCrop);
  $('cropCancel').addEventListener('click', cancelCrop);
  $('cropRotate').addEventListener('click', function () { applyOrientation('rot90'); });
  $('cropFlip').addEventListener('click', function () { applyOrientation('flipH'); });

  var ratioBtns = document.querySelectorAll('.ratio');
  for (var ri = 0; ri < ratioBtns.length; ri++) {
    (function (b) {
      b.addEventListener('click', function () { setCropRatio(b.getAttribute('data-ratio')); });
    })(ratioBtns[ri]);
  }

  cropLayer.addEventListener('pointerdown', onCropDown);
  cropLayer.addEventListener('pointermove', onCropMove);
  cropLayer.addEventListener('pointerup', onCropUp);
  cropLayer.addEventListener('pointercancel', onCropUp);

  /* 저장 시트 */
  $('closeSheet').addEventListener('click', function () { sheet.classList.remove('open'); });
  $('closeSheet2').addEventListener('click', function () { sheet.classList.remove('open'); });
  sheet.addEventListener('click', function (e) { if (e.target === sheet) sheet.classList.remove('open'); });
  sheetTabs.addEventListener('click', function (e) {
    var t = e.target && e.target.closest ? e.target.closest('.stab') : null;
    if (!t) return;
    setSheetScope(t.getAttribute('data-scope'));
  });
  shareOneBtn.addEventListener('click', shareCurrent);
  shareAllBtn.addEventListener('click', shareAllDocs);
  dlPng.addEventListener('click', function () { showSaved(); });
  dlJpg.addEventListener('click', function () { showSaved(); });
  $('dlAllPng').addEventListener('click', function () { downloadAllDocs('image/png', null); });
  $('dlAllJpg').addEventListener('click', function () { downloadAllDocs('image/jpeg', 0.94); });

  $('closeSaveOverlay').addEventListener('click', function () { saveOverlay.hidden = true; });
  saveOverlay.addEventListener('click', function (e) { if (e.target === saveOverlay) saveOverlay.hidden = true; });

  window.addEventListener('resize', function () {
    if (cropping) { layoutCropLayer(); drawCropBox(); }
    positionZoomBtn();
  });
  window.addEventListener('orientationchange', function () {
    if (cropping) setTimeout(function () { layoutCropLayer(); drawCropBox(); }, 250);
    setTimeout(positionZoomBtn, 260);
  });
  /* 패널 높이·사진 크기가 바뀌면 버튼도 사진 모서리를 따라간다 */
  if (window.ResizeObserver) {
    try {
      var zoomRO = new ResizeObserver(function () { positionZoomBtn(); });
      zoomRO.observe(view);
      if (stageEl) zoomRO.observe(stageEl);
    } catch (_) { }
  }

  /* ============================================================
     초기화
     ============================================================ */
  buildChipDom();
  strengthInput.value = String(DEFAULT_CFG.strength);
  strengthVal.textContent = DEFAULT_CFG.strength + '%';
  brightInput.value = '0';
  warmInput.value = '0';
  contrastInput.value = '0';
  paintRanges();
  refreshHistoryUI();
  setScreen('start');

  /* 테스트/디버그용 읽기 전용 상태 (앱 동작에는 쓰이지 않음) */
  window.__insta = {
    get state() {
      return {
        cur: cur,
        docs: docs.map(function (d) {
          return {
            id: d.id, name: d.name,
            rect: snapRect(d.rect), geom: snapGeom(d.geom), cfg: snapCfg(d.cfg)
          };
        }),
        session: snapCfg(sessionCfg),
        filters: FILTERS.map(function (f) {
          return {
            id: f.id, ep: f.ep || '', name: f.name, sub: f.sub,
            con: f.con, bri: (f.bri == null ? 1 : f.bri), wb: f.wb.slice()
          };
        }),
        canvas: ed ? { w: ed.W, h: ed.H } : null,
        cropping: cropping,
        comparing: comparing,
        zooming: zoomOpen,
        zoomOriginal: zoomShowingOrig,
        history: { len: history.length, idx: hIdx }
      };
    }
  };
})();
