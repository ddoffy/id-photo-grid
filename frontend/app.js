(() => {
  "use strict";

  const DEFAULT_STANDARDS = {
    passport_icao: {
      id: "passport_icao",
      label: "Passport / ID (70–75%)",
      head_ratio_default: 0.725,
      head_ratio_min: 0.7,
      head_ratio_max: 0.75,
      top_margin_ratio: 0.11,
      eye_from_top_ratio: 0.4,
      default_pad_color: "#ffffff",
    },
    vn_4x6: {
      id: "vn_4x6",
      label: "ID 4×6 / 3×4 cm (70–75%)",
      head_ratio_default: 0.725,
      head_ratio_min: 0.7,
      head_ratio_max: 0.75,
      top_margin_ratio: 0.11,
      eye_from_top_ratio: 0.4,
      default_pad_color: "#ffffff",
    },
    us_passport: {
      id: "us_passport",
      label: "US Passport 2×2 in (50–69%)",
      head_ratio_default: 0.6,
      head_ratio_min: 0.5,
      head_ratio_max: 0.69,
      top_margin_ratio: 0.13,
      eye_from_top_ratio: 0.38,
      default_pad_color: "#ffffff",
    },
    profile: {
      id: "profile",
      label: "Profile / Avatar (50–60%)",
      head_ratio_default: 0.55,
      head_ratio_min: 0.45,
      head_ratio_max: 0.62,
      top_margin_ratio: 0.14,
      eye_from_top_ratio: 0.36,
      default_pad_color: "#f8fafc",
    },
    custom: {
      id: "custom",
      label: "Custom Framing",
      head_ratio_default: 0.725,
      head_ratio_min: 0.35,
      head_ratio_max: 0.85,
      top_margin_ratio: 0.11,
      eye_from_top_ratio: 0.4,
      default_pad_color: "#ffffff",
    },
  };

  const DEFAULT_TONE = {
    brightness: 1.0,
    contrast: 1.0,
    saturation: 1.0,
    sharpness: 1.0,
    warmth: 0.0,
    shadow_lift: 1.0,
  };

  const DEFAULT_CLOTHING_PROMPTS = {
    keep: "",
    white_shirt: "a crisp, neatly pressed white collared button-up dress shirt",
    light_blue_shirt: "a neat light blue collared button-up dress shirt",
    dark_suit_white_shirt: "a well-fitted dark navy suit jacket over a crisp white collared shirt",
    dark_suit_tie: "a formal dark charcoal suit jacket, crisp white collared dress shirt, and dark navy necktie",
    smart_blazer: "a neat dark tailored blazer over a clean crew-neck shirt",
    custom: "",
  };

  const state = {
    file: null,
    originalFile: null,
    editedFile: null,
    sourceThumbUrl: null,
    sourceImg: null,
    sampledEdgeHex: "#ffffff",
    previewUrl: null,
    format: "jpg",
    actualSize: false,
    viewMode: "grid",
    standard: "passport_icao",
    standards: { ...DEFAULT_STANDARDS },
    clothingPrompts: { ...DEFAULT_CLOTHING_PROMPTS },
    analysis: null,
    crop: null,
    baseCrop: null,
    detectedHeadHNorm: null,
    rotationDeg: 0,
    padColor: "auto",
    tone: { ...DEFAULT_TONE },
    recommendedTone: null,
    lightingNote: "",
    aiBgMode: "keep",
    aiBgColor: "#ffffff",
    dragState: null,
    gridController: null,
    layoutController: null,
    analyzeController: null,
    singleController: null,
    aiEditController: null,
  };

  function getActiveFile() {
    return state.editedFile || state.originalFile || state.file;
  }

  const els = {
    dropzone: document.getElementById("dropzone"),
    dropzonePrompt: document.getElementById("dropzonePrompt"),
    fileInput: document.getElementById("fileInput"),
    sourceInfo: document.getElementById("sourceInfo"),
    sourceThumb: document.getElementById("sourceThumb"),
    sourceName: document.getElementById("sourceName"),
    sourceDims: document.getElementById("sourceDims"),
    clearFileBtn: document.getElementById("clearFileBtn"),
    standardSelect: document.getElementById("standardSelect"),
    framingControls: document.getElementById("framingControls"),
    headRatioRange: document.getElementById("headRatioRange"),
    headRatioVal: document.getElementById("headRatioVal"),
    headRatioRangeHint: document.getElementById("headRatioRangeHint"),
    zoomRange: document.getElementById("zoomRange"),
    zoomVal: document.getElementById("zoomVal"),
    rotationRange: document.getElementById("rotationRange"),
    rotationVal: document.getElementById("rotationVal"),
    padColorBtns: document.getElementById("padColorBtns"),
    padColorPicker: document.getElementById("padColorPicker"),
    autoAlignBtn: document.getElementById("autoAlignBtn"),
    resetFramingBtn: document.getElementById("resetFramingBtn"),
    complianceBadges: document.getElementById("complianceBadges"),
    framingWarnings: document.getElementById("framingWarnings"),
    aiEditStatus: document.getElementById("aiEditStatus"),
    aiBgBtns: document.getElementById("aiBgBtns"),
    aiBgColorPicker: document.getElementById("aiBgColorPicker"),
    clothingSelect: document.getElementById("clothingSelect"),
    clothingPromptInput: document.getElementById("clothingPromptInput"),
    studioLightingCheck: document.getElementById("studioLightingCheck"),
    applyAiEditBtn: document.getElementById("applyAiEditBtn"),
    revertAiEditBtn: document.getElementById("revertAiEditBtn"),
    lightingNote: document.getElementById("lightingNote"),
    applyAiToneBtn: document.getElementById("applyAiToneBtn"),
    resetToneBtn: document.getElementById("resetToneBtn"),
    brightnessRange: document.getElementById("brightnessRange"),
    brightnessVal: document.getElementById("brightnessVal"),
    contrastRange: document.getElementById("contrastRange"),
    contrastVal: document.getElementById("contrastVal"),
    shadowLiftRange: document.getElementById("shadowLiftRange"),
    shadowLiftVal: document.getElementById("shadowLiftVal"),
    warmthRange: document.getElementById("warmthRange"),
    warmthVal: document.getElementById("warmthVal"),
    saturationRange: document.getElementById("saturationRange"),
    saturationVal: document.getElementById("saturationVal"),
    sharpnessRange: document.getElementById("sharpnessRange"),
    sharpnessVal: document.getElementById("sharpnessVal"),
    quickPresets: document.getElementById("quickPresets"),
    sheetSelect: document.getElementById("sheetSelect"),
    sheetCustom: document.getElementById("sheetCustom"),
    photoSelect: document.getElementById("photoSelect"),
    photoCustom: document.getElementById("photoCustom"),
    dpiInput: document.getElementById("dpiInput"),
    dpiPills: document.querySelectorAll(".pill[data-dpi]"),
    formatBtns: document.querySelectorAll(".seg-btn[data-format]"),
    jpgOptions: document.getElementById("jpgOptions"),
    pngOptions: document.getElementById("pngOptions"),
    qualityRange: document.getElementById("qualityRange"),
    qualityVal: document.getElementById("qualityVal"),
    noSubsamplingCheck: document.getElementById("noSubsamplingCheck"),
    pngCompressRange: document.getElementById("pngCompressRange"),
    pngCompressVal: document.getElementById("pngCompressVal"),
    gapInput: document.getElementById("gapInput"),
    marginInput: document.getElementById("marginInput"),
    guidesCheck: document.getElementById("guidesCheck"),
    autoPreviewCheck: document.getElementById("autoPreviewCheck"),
    generateBtn: document.getElementById("generateBtn"),
    errorBanner: document.getElementById("errorBanner"),
    statGrid: document.getElementById("statGrid"),
    statSheet: document.getElementById("statSheet"),
    statPhoto: document.getElementById("statPhoto"),
    statBytes: document.getElementById("statBytes"),
    tabAdjustBtn: document.getElementById("tabAdjustBtn"),
    tabGridBtn: document.getElementById("tabGridBtn"),
    previewStage: document.getElementById("previewStage"),
    emptyState: document.getElementById("emptyState"),
    loadingOverlay: document.getElementById("loadingOverlay"),
    loadingText: document.getElementById("loadingText"),
    adjustStage: document.getElementById("adjustStage"),
    adjustCanvas: document.getElementById("adjustCanvas"),
    guidesOverlayCheck: document.getElementById("guidesOverlayCheck"),
    sheetFrame: document.getElementById("sheetFrame"),
    previewImage: document.getElementById("previewImage"),
    zoomToggleBtn: document.getElementById("zoomToggleBtn"),
    openTabLink: document.getElementById("openTabLink"),
    downloadSingleBtn: document.getElementById("downloadSingleBtn"),
    downloadBtn: document.getElementById("downloadBtn"),
  };

  function getSheetValue() {
    return els.sheetSelect.value === "custom"
      ? els.sheetCustom.value.trim()
      : els.sheetSelect.value;
  }

  function getPhotoValue() {
    return els.photoSelect.value === "custom"
      ? els.photoCustom.value.trim()
      : els.photoSelect.value;
  }

  function getPhotoAspect() {
    const raw = getPhotoValue().toLowerCase().replace(/\s+/g, "");
    const m = /^(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(cm|in|mm)?$/.exec(raw);
    if (m) {
      const w = parseFloat(m[1]);
      const h = parseFloat(m[2]);
      if (w > 0 && h > 0) return w / h;
    }
    return 4 / 6;
  }

  function getStandardSpec(stdId = state.standard) {
    return state.standards[stdId] || state.standards.passport_icao;
  }

  function formatBytes(bytes) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function showError(message) {
    if (!message) {
      els.errorBanner.textContent = "";
      els.errorBanner.classList.add("hidden");
      return;
    }
    els.errorBanner.textContent = message;
    els.errorBanner.classList.remove("hidden");
  }

  function setLoading(visible, text = "Rendering print grid…") {
    els.loadingText.textContent = text;
    els.loadingOverlay.classList.toggle("hidden", !visible);
  }

  function syncPresetChips() {
    const sheet = getSheetValue().toLowerCase();
    const photo = getPhotoValue().toLowerCase();
    els.quickPresets.querySelectorAll(".chip").forEach((chip) => {
      const match =
        chip.dataset.sheet.toLowerCase() === sheet &&
        chip.dataset.photo.toLowerCase() === photo;
      chip.classList.toggle("active", match);
    });
  }

  function syncDpiPills() {
    const current = String(els.dpiInput.value).trim();
    els.dpiPills.forEach((pill) => {
      pill.classList.toggle("active", pill.dataset.dpi === current);
    });
  }

  function syncCustomInputs() {
    els.sheetCustom.classList.toggle("hidden", els.sheetSelect.value !== "custom");
    els.photoCustom.classList.toggle("hidden", els.photoSelect.value !== "custom");
  }

  function syncStandardControls() {
    const enabled = state.standard !== "none";
    els.framingControls.classList.toggle("hidden", !enabled);
    if (!enabled) return;

    const spec = getStandardSpec();
    const minPct = Math.round(spec.head_ratio_min * 100);
    const maxPct = Math.round(spec.head_ratio_max * 100);
    if (state.standard === "custom") {
      els.headRatioRangeHint.textContent = "Custom range: 40–82% of photo height";
    } else {
      els.headRatioRangeHint.textContent = `Recommended band: ${minPct}–${maxPct}% of photo height`;
    }
    els.headRatioVal.textContent = `${parseFloat(els.headRatioRange.value).toFixed(1)}%`;
    els.zoomVal.textContent = `${els.zoomRange.value}%`;
    els.rotationVal.textContent = `${parseFloat(els.rotationRange.value).toFixed(1)}°`;
  }

  function syncViewStage() {
    const hasFile = Boolean(state.file);
    const isAdjust = state.viewMode === "adjust";
    els.tabAdjustBtn.classList.toggle("active", isAdjust);
    els.tabAdjustBtn.setAttribute("aria-selected", String(isAdjust));
    els.tabGridBtn.classList.toggle("active", !isAdjust);
    els.tabGridBtn.setAttribute("aria-selected", String(!isAdjust));

    if (!hasFile) {
      els.emptyState.classList.remove("hidden");
      els.adjustStage.classList.add("hidden");
      els.sheetFrame.classList.add("hidden");
      els.zoomToggleBtn.disabled = true;
      return;
    }

    els.emptyState.classList.add("hidden");
    if (isAdjust) {
      els.adjustStage.classList.remove("hidden");
      els.sheetFrame.classList.add("hidden");
      els.previewStage.classList.remove("actual-size");
      els.zoomToggleBtn.disabled = true;
      renderAdjustCanvas();
    } else {
      els.adjustStage.classList.add("hidden");
      els.previewStage.classList.toggle("actual-size", state.actualSize);
      const hasPreview = Boolean(state.previewUrl);
      els.sheetFrame.classList.toggle("hidden", !hasPreview);
      els.zoomToggleBtn.disabled = !hasPreview;
    }
  }

  function sampleTopEdgeHex(img) {
    try {
      const c = document.createElement("canvas");
      const w = Math.min(64, img.naturalWidth || 64);
      const h = Math.min(4, img.naturalHeight || 4);
      c.width = w;
      c.height = h;
      const ctx = c.getContext("2d");
      ctx.drawImage(img, 0, 0, img.naturalWidth, h, 0, 0, w, h);
      const data = ctx.getImageData(0, 0, w, h).data;
      const rs = [];
      const gs = [];
      const bs = [];
      for (let i = 0; i < data.length; i += 4) {
        rs.push(data[i]);
        gs.push(data[i + 1]);
        bs.push(data[i + 2]);
      }
      rs.sort((a, b) => a - b);
      gs.sort((a, b) => a - b);
      bs.sort((a, b) => a - b);
      const mid = Math.floor(rs.length / 2);
      const toHex = (n) => n.toString(16).padStart(2, "0");
      return `#${toHex(rs[mid])}${toHex(gs[mid])}${toHex(bs[mid])}`;
    } catch (_) {
      return "#ffffff";
    }
  }

  function resolveCanvasFillHex() {
    return state.padColor === "auto" ? state.sampledEdgeHex : state.padColor;
  }

  function rotatePointCw(px, py, cx, cy, angleDeg) {
    const theta = (angleDeg * Math.PI) / 180;
    const cosT = Math.cos(theta);
    const sinT = Math.sin(theta);
    const dx = px - cx;
    const dy = py - cy;
    return [cx + dx * cosT - dy * sinT, cy + dx * sinT + dy * cosT];
  }

  function computeCropFromAnalysis(analysis, photoAspect, stdSpec, targetRatio, rotationDeg) {
    const iw = analysis.image_width;
    const ih = analysis.image_height;
    const box = analysis.head_box;
    const cx = iw / 2;
    const cy = ih / 2;
    const midX = ((box.x1 + box.x2) / 2) * iw;
    const midY = ((box.y1 + box.y2) / 2) * ih;

    const [crownX, crownY] = rotatePointCw(midX, box.y1 * ih, cx, cy, rotationDeg);
    const [chinX, chinY] = rotatePointCw(midX, box.y2 * ih, cx, cy, rotationDeg);
    const [leftX] = rotatePointCw(box.x1 * iw, midY, cx, cy, rotationDeg);
    const [rightX] = rotatePointCw(box.x2 * iw, midY, cx, cy, rotationDeg);

    const headH = Math.max(1, chinY - crownY);
    const headCx = (crownX + chinX + leftX + rightX) / 4;

    const cropH = headH / targetRatio;
    const cropW = cropH * photoAspect;
    const cropX = headCx - cropW / 2;
    const cropY = crownY - stdSpec.top_margin_ratio * cropH;

    return {
      crop: {
        x: cropX / iw,
        y: cropY / ih,
        w: cropW / iw,
        h: cropH / ih,
      },
      headHNorm: headH / ih,
    };
  }

  function createCenteredDefaultCrop(imgW, imgH, photoAspect) {
    const imgAspect = imgW / imgH;
    let w;
    let h;
    if (imgAspect > photoAspect) {
      h = 1;
      w = photoAspect / imgAspect;
    } else {
      w = 1;
      h = imgAspect / photoAspect;
    }
    return {
      x: (1 - w) / 2,
      y: (1 - h) / 2,
      w,
      h,
    };
  }

  function computeLiveHeadRatio() {
    if (!state.crop || !state.detectedHeadHNorm) return null;
    return state.detectedHeadHNorm / state.crop.h;
  }

  function updateComplianceBadges() {
    els.complianceBadges.innerHTML = "";
    els.framingWarnings.innerHTML = "";
    els.framingWarnings.classList.add("hidden");

    if (state.standard === "none" || !state.file) return;

    const badges = [];
    const spec = getStandardSpec();
    const liveRatio = computeLiveHeadRatio();

    if (liveRatio !== null) {
      const pct = (liveRatio * 100).toFixed(1);
      const inBand =
        liveRatio >= spec.head_ratio_min - 0.005 &&
        liveRatio <= spec.head_ratio_max + 0.005;
      if (state.standard === "custom") {
        badges.push({ cls: "badge-info", text: `Face: ${pct}%` });
      } else if (inBand) {
        badges.push({ cls: "badge-ok", text: `Face: ${pct}% ✓` });
      } else {
        const minP = Math.round(spec.head_ratio_min * 100);
        const maxP = Math.round(spec.head_ratio_max * 100);
        badges.push({ cls: "badge-warn", text: `Face: ${pct}% (${minP}–${maxP}%)` });
      }
    }

    if (state.crop) {
      const eps = 1e-3;
      const padded =
        state.crop.x < -eps ||
        state.crop.y < -eps ||
        state.crop.x + state.crop.w > 1 + eps ||
        state.crop.y + state.crop.h > 1 + eps;
      badges.push(
        padded
          ? { cls: "badge-warn", text: "Edge Pad Active" }
          : { cls: "badge-ok", text: "Full Crop ✓" }
      );
    }

    if (state.analysis) {
      const isAi = state.analysis.detection_method === "gemini_vision";
      badges.push({
        cls: isAi ? "badge-info" : "badge-warn",
        text: isAi ? "AI Face Detect" : "Heuristic Framing",
      });
    }

    badges.forEach((b) => {
      const span = document.createElement("span");
      span.className = `comp-badge ${b.cls}`;
      span.textContent = b.text;
      els.complianceBadges.appendChild(span);
    });

    if (state.analysis && Array.isArray(state.analysis.warnings) && state.analysis.warnings.length) {
      els.framingWarnings.textContent = state.analysis.warnings.join(" • ");
      els.framingWarnings.classList.remove("hidden");
    }
  }

  function renderAdjustCanvas() {
    if (!state.sourceImg || !state.crop) return;

    const canvas = els.adjustCanvas;
    const aspect = getPhotoAspect();
    const maxDim = 440;
    let cssW;
    let cssH;
    if (aspect >= 1) {
      cssW = maxDim;
      cssH = Math.round(maxDim / aspect);
    } else {
      cssH = maxDim;
      cssW = Math.round(maxDim * aspect);
    }

    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.max(1, Math.round(cssW * dpr));
    canvas.height = Math.max(1, Math.round(cssH * dpr));
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;

    const ctx = canvas.getContext("2d");
    ctx.save();
    ctx.scale(dpr, dpr);

    // Background / padding fill
    ctx.fillStyle = resolveCanvasFillHex();
    ctx.fillRect(0, 0, cssW, cssH);

    // Draw image with identical transform to backend render_standardized_portrait
    const img = state.sourceImg;
    const iw = img.naturalWidth;
    const ih = img.naturalHeight;
    const crop = state.crop;

    ctx.save();
    const effBrightness = state.tone.brightness * (1 + (state.tone.shadow_lift - 1) * 0.45);
    if ("filter" in ctx) {
      ctx.filter = `brightness(${effBrightness.toFixed(3)}) contrast(${state.tone.contrast.toFixed(3)}) saturate(${state.tone.saturation.toFixed(3)})`;
    }
    ctx.scale(cssW / (crop.w * iw), cssH / (crop.h * ih));
    ctx.translate(-crop.x * iw, -crop.y * ih);
    ctx.translate(iw / 2, ih / 2);
    ctx.rotate((state.rotationDeg * Math.PI) / 180);
    ctx.translate(-iw / 2, -ih / 2);
    ctx.drawImage(img, 0, 0, iw, ih);
    if ("filter" in ctx) {
      ctx.filter = "none";
    }
    if (Math.abs(state.tone.warmth) > 0.5) {
      const alpha = Math.min(0.18, (Math.abs(state.tone.warmth) / 30) * 0.14);
      ctx.fillStyle = state.tone.warmth > 0 ? `rgba(255, 165, 60, ${alpha})` : `rgba(80, 150, 255, ${alpha})`;
      ctx.fillRect(0, 0, iw, ih);
    }
    ctx.restore();

    // Biometric guides overlay
    if (els.guidesOverlayCheck.checked && state.standard !== "none") {
      const spec = getStandardSpec();
      const targetRatio = parseFloat(els.headRatioRange.value) / 100;
      const topY = spec.top_margin_ratio * cssH;
      const chinY = (spec.top_margin_ratio + targetRatio) * cssH;
      const eyeY = spec.eye_from_top_ratio * cssH;
      const centerX = cssW / 2;

      // Translucent head oval matching target height
      const ovalH = Math.max(20, chinY - topY);
      const ovalW = Math.min(cssW * 0.72, ovalH * 0.72);
      ctx.save();
      ctx.strokeStyle = "rgba(37, 99, 235, 0.75)";
      ctx.fillStyle = "rgba(37, 99, 235, 0.06)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.ellipse(centerX, topY + ovalH / 2, ovalW / 2, ovalH / 2, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Center vertical guide
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(255, 255, 255, 0.7)";
      ctx.beginPath();
      ctx.moveTo(centerX, 0);
      ctx.lineTo(centerX, cssH);
      ctx.stroke();

      // Horizontal guide lines (Crown, Eye Line, Chin)
      const guides = [
        { y: topY, label: "Crown", color: "#2563eb" },
        { y: eyeY, label: "Eyes", color: "#10b981" },
        { y: chinY, label: "Chin", color: "#2563eb" },
      ];
      guides.forEach((g) => {
        ctx.strokeStyle = g.color;
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        ctx.moveTo(0, g.y);
        ctx.lineTo(cssW, g.y);
        ctx.stroke();

        ctx.setLineDash([]);
        ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
        ctx.fillRect(6, Math.max(2, g.y - 14), 40, 13);
        ctx.fillStyle = "#ffffff";
        ctx.font = "600 9px sans-serif";
        ctx.fillText(g.label, 10, Math.max(11, g.y - 4));
        ctx.setLineDash([4, 4]);
      });

      ctx.restore();
    }

    ctx.restore();
  }

  function applyStandardToAnalysis(resetRotation = true) {
    if (!state.sourceImg) return;
    const spec = getStandardSpec();
    const targetRatio = parseFloat(els.headRatioRange.value) / 100;
    const photoAspect = getPhotoAspect();

    if (resetRotation && state.analysis) {
      state.rotationDeg = Number(state.analysis.rotation_deg || 0);
      els.rotationRange.value = String(state.rotationDeg.toFixed(1));
    }

    if (state.analysis) {
      const res = computeCropFromAnalysis(
        state.analysis,
        photoAspect,
        spec,
        targetRatio,
        state.rotationDeg
      );
      state.crop = res.crop;
      state.baseCrop = { ...res.crop };
      state.detectedHeadHNorm = res.headHNorm;
    } else {
      const centered = createCenteredDefaultCrop(
        state.sourceImg.naturalWidth,
        state.sourceImg.naturalHeight,
        photoAspect
      );
      state.crop = centered;
      state.baseCrop = { ...centered };
      state.detectedHeadHNorm = null;
    }

    els.zoomRange.value = "100";
    syncStandardControls();
    updateComplianceBadges();
    renderAdjustCanvas();
  }

  function clearPreviewOutput() {
    if (state.previewUrl) {
      URL.revokeObjectURL(state.previewUrl);
      state.previewUrl = null;
    }
    els.previewImage.removeAttribute("src");
    els.sheetFrame.classList.add("hidden");
    els.statBytes.textContent = "—";
    els.zoomToggleBtn.disabled = true;
    els.openTabLink.classList.add("disabled-link");
    els.openTabLink.setAttribute("aria-disabled", "true");
    els.openTabLink.href = "#";
    els.downloadBtn.classList.add("disabled-link");
    els.downloadBtn.setAttribute("aria-disabled", "true");
    els.downloadBtn.href = "#";
    syncViewStage();
  }

  function isToneNeutral(tone = state.tone) {
    return (
      Math.abs(tone.brightness - 1.0) <= 0.005 &&
      Math.abs(tone.contrast - 1.0) <= 0.005 &&
      Math.abs(tone.saturation - 1.0) <= 0.005 &&
      Math.abs(tone.sharpness - 1.0) <= 0.005 &&
      Math.abs(tone.warmth) <= 0.5 &&
      Math.abs(tone.shadow_lift - 1.0) <= 0.005
    );
  }

  function syncToneControls() {
    els.brightnessRange.value = state.tone.brightness.toFixed(2);
    els.brightnessVal.textContent = state.tone.brightness.toFixed(2);
    els.contrastRange.value = state.tone.contrast.toFixed(2);
    els.contrastVal.textContent = state.tone.contrast.toFixed(2);
    els.shadowLiftRange.value = state.tone.shadow_lift.toFixed(2);
    els.shadowLiftVal.textContent = state.tone.shadow_lift.toFixed(2);
    els.warmthRange.value = String(Math.round(state.tone.warmth));
    els.warmthVal.textContent = String(Math.round(state.tone.warmth));
    els.saturationRange.value = state.tone.saturation.toFixed(2);
    els.saturationVal.textContent = state.tone.saturation.toFixed(2);
    els.sharpnessRange.value = state.tone.sharpness.toFixed(2);
    els.sharpnessVal.textContent = state.tone.sharpness.toFixed(2);

    const hasFile = Boolean(getActiveFile());
    els.resetToneBtn.disabled = !hasFile || isToneNeutral();
    els.applyAiToneBtn.disabled = !hasFile || !state.recommendedTone;

    if (state.lightingNote) {
      els.lightingNote.textContent = `AI Note: ${state.lightingNote}`;
      els.lightingNote.classList.remove("hidden");
    } else {
      els.lightingNote.textContent = "";
      els.lightingNote.classList.add("hidden");
    }
  }

  function resetTone(triggerGrid = true) {
    state.tone = { ...DEFAULT_TONE };
    syncToneControls();
    if (state.sourceImg) {
      renderAdjustCanvas();
      if (triggerGrid) scheduleAutoGrid();
    }
  }

  function appendToneFormFields(formData) {
    formData.append("brightness", state.tone.brightness.toFixed(3));
    formData.append("contrast", state.tone.contrast.toFixed(3));
    formData.append("saturation", state.tone.saturation.toFixed(3));
    formData.append("sharpness", state.tone.sharpness.toFixed(3));
    formData.append("warmth", state.tone.warmth.toFixed(1));
    formData.append("shadow_lift", state.tone.shadow_lift.toFixed(3));
  }

  function loadImageFromFile(file, resetAiState) {
    if (!file) return;
    if (state.sourceThumbUrl) {
      URL.revokeObjectURL(state.sourceThumbUrl);
      state.sourceThumbUrl = null;
    }

    state.file = file;
    if (resetAiState) {
      state.originalFile = file;
      state.editedFile = null;
      els.revertAiEditBtn.classList.add("hidden");
      els.aiEditStatus.classList.add("hidden");
    }

    state.analysis = null;
    state.recommendedTone = null;
    state.lightingNote = "";
    state.crop = null;
    state.baseCrop = null;
    state.detectedHeadHNorm = null;
    state.rotationDeg = 0;
    els.rotationRange.value = "0";
    els.zoomRange.value = "100";
    state.tone = { ...DEFAULT_TONE };
    syncToneControls();

    state.sourceThumbUrl = URL.createObjectURL(file);
    els.sourceThumb.src = state.sourceThumbUrl;
    els.sourceName.textContent = file.name || "pasted_image.png";
    els.sourceDims.textContent = formatBytes(file.size);

    els.dropzonePrompt.classList.add("hidden");
    els.sourceInfo.classList.remove("hidden");
    els.generateBtn.disabled = false;
    els.autoAlignBtn.disabled = false;
    els.resetFramingBtn.disabled = false;
    els.downloadSingleBtn.disabled = false;
    els.applyAiEditBtn.disabled = false;
    showError("");

    const probe = new Image();
    probe.onload = async () => {
      state.sourceImg = probe;
      state.sampledEdgeHex = sampleTopEdgeHex(probe);
      els.sourceDims.textContent = `${probe.naturalWidth}×${probe.naturalHeight} px · ${formatBytes(file.size)}`;
      if (state.standard !== "none") {
        await analyzePortrait();
      }
      syncViewStage();
      await generateGrid();
    };
    probe.src = state.sourceThumbUrl;
  }

  async function analyzePortrait() {
    const activeFile = getActiveFile();
    if (!activeFile || state.standard === "none") return;

    if (state.analyzeController) {
      state.analyzeController.abort();
    }
    state.analyzeController = new AbortController();

    const formData = new FormData();
    formData.append("file", activeFile);
    formData.append("photo", getPhotoValue());
    formData.append("standard", state.standard);
    formData.append(
      "head_ratio",
      String(parseFloat(els.headRatioRange.value) / 100)
    );

    setLoading(true, "Analyzing portrait framing…");
    try {
      const resp = await fetch("/api/portrait/analyze", {
        method: "POST",
        body: formData,
        signal: state.analyzeController.signal,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showError(err.detail || "Portrait analysis failed.");
        return;
      }
      const data = await resp.json();
      state.analysis = data;
      state.recommendedTone = data.recommended_adjustments || null;
      state.lightingNote = data.lighting_note || "";
      syncToneControls();
      applyStandardToAnalysis(true);
    } catch (err) {
      if (err.name === "AbortError") return;
      // Fall back to centered crop if analyze fails transiently
      applyStandardToAnalysis(false);
    } finally {
      setLoading(false);
    }
  }

  function setUploadedFile(file) {
    loadImageFromFile(file, true);
  }

  async function applyAiStudioEdit() {
    const srcFile = state.originalFile || getActiveFile();
    if (!srcFile) return;

    const bgMode = state.aiBgMode;
    const clothingPreset = els.clothingSelect.value;
    const clothingPrompt = els.clothingPromptInput.value.trim();
    const studioLighting = els.studioLightingCheck.checked;

    if (bgMode === "keep" && !clothingPrompt && clothingPreset === "keep" && !studioLighting) {
      showError("Choose a background, clothes option, or studio lighting before applying AI Studio Edit.");
      return;
    }

    if (state.aiEditController) {
      state.aiEditController.abort();
    }
    state.aiEditController = new AbortController();

    const formData = new FormData();
    formData.append("file", srcFile);
    formData.append("bg_mode", bgMode);
    if (bgMode === "custom") {
      formData.append("bg_color", state.aiBgColor);
    }
    formData.append("clothing_preset", clothingPreset);
    formData.append("clothing_prompt", clothingPrompt);
    formData.append("studio_lighting", String(studioLighting));
    if (state.crop) {
      formData.append("crop_x", String(state.crop.x));
      formData.append("crop_y", String(state.crop.y));
      formData.append("crop_w", String(state.crop.w));
      formData.append("crop_h", String(state.crop.h));
    }

    setLoading(true, "Applying AI Studio edit (background & attire)…");
    showError("");
    els.applyAiEditBtn.disabled = true;

    try {
      const resp = await fetch("/api/portrait/ai-edit", {
        method: "POST",
        body: formData,
        signal: state.aiEditController.signal,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showError(err.detail || `AI Studio edit failed (HTTP ${resp.status}).`);
        return;
      }
      const blob = await resp.blob();
      const baseName = (srcFile.name || "portrait").replace(/\.[^.]+$/, "");
      const editedFile = new File([blob], `${baseName}_ai_studio.jpg`, {
        type: blob.type || "image/jpeg",
      });
      state.editedFile = editedFile;
      els.revertAiEditBtn.classList.remove("hidden");
      els.aiEditStatus.classList.remove("hidden");
      loadImageFromFile(editedFile, false);
    } catch (err) {
      if (err.name === "AbortError") return;
      showError("Network error while running AI Studio edit.");
    } finally {
      els.applyAiEditBtn.disabled = !Boolean(getActiveFile());
      setLoading(false);
    }
  }

  function revertAiStudioEdit() {
    if (!state.originalFile) return;
    state.editedFile = null;
    els.revertAiEditBtn.classList.add("hidden");
    els.aiEditStatus.classList.add("hidden");
    loadImageFromFile(state.originalFile, false);
  }

  function clearUploadedFile(event) {
    if (event) event.stopPropagation();
    if (state.gridController) {
      state.gridController.abort();
      state.gridController = null;
    }
    if (state.analyzeController) {
      state.analyzeController.abort();
      state.analyzeController = null;
    }
    if (state.singleController) {
      state.singleController.abort();
      state.singleController = null;
    }
    if (state.aiEditController) {
      state.aiEditController.abort();
      state.aiEditController = null;
    }
    if (state.sourceThumbUrl) {
      URL.revokeObjectURL(state.sourceThumbUrl);
      state.sourceThumbUrl = null;
    }
    state.file = null;
    state.originalFile = null;
    state.editedFile = null;
    state.sourceImg = null;
    state.analysis = null;
    state.recommendedTone = null;
    state.lightingNote = "";
    state.crop = null;
    state.baseCrop = null;
    state.detectedHeadHNorm = null;
    state.rotationDeg = 0;
    state.tone = { ...DEFAULT_TONE };
    els.fileInput.value = "";
    els.sourceThumb.removeAttribute("src");
    els.sourceInfo.classList.add("hidden");
    els.dropzonePrompt.classList.remove("hidden");
    els.generateBtn.disabled = true;
    els.autoAlignBtn.disabled = true;
    els.resetFramingBtn.disabled = true;
    els.downloadSingleBtn.disabled = true;
    els.applyAiEditBtn.disabled = true;
    els.revertAiEditBtn.classList.add("hidden");
    els.aiEditStatus.classList.add("hidden");
    els.complianceBadges.innerHTML = "";
    els.framingWarnings.classList.add("hidden");
    syncToneControls();
    setLoading(false);
    clearPreviewOutput();
  }

  async function refreshLayout() {
    if (state.layoutController) {
      state.layoutController.abort();
    }
    state.layoutController = new AbortController();

    const params = new URLSearchParams({
      sheet: getSheetValue(),
      photo: getPhotoValue(),
      dpi: els.dpiInput.value || "600",
      gap_mm: els.gapInput.value || "1.7",
      min_margin_mm: els.marginInput.value || "3.0",
    });

    try {
      const resp = await fetch(`/api/layout?${params.toString()}`, {
        signal: state.layoutController.signal,
      });
      const payload = await resp.json();
      if (!resp.ok) {
        showError(payload.detail || "Invalid grid parameters.");
        els.statGrid.textContent = "—";
        els.statSheet.textContent = "—";
        els.statPhoto.textContent = "—";
        return false;
      }

      showError("");
      els.statGrid.textContent = `${payload.cols} × ${payload.rows} (${payload.total_photos} photos)`;
      els.statSheet.textContent = `${payload.sheet_width_px}×${payload.sheet_height_px} px @ ${payload.dpi} DPI`;
      els.statPhoto.textContent = `${payload.photo_width_px}×${payload.photo_height_px} px`;
      return true;
    } catch (err) {
      if (err.name === "AbortError") return false;
      showError("Unable to reach backend API.");
      return false;
    }
  }

  function extractFilename(headerValue, fallbackExt) {
    if (headerValue) {
      const match = /filename="?([^";]+)"?/i.exec(headerValue);
      if (match && match[1]) return match[1];
    }
    return `id_photo_grid.${fallbackExt}`;
  }

  function appendFramingFormFields(formData) {
    if (state.standard === "none") return;
    formData.append("standard", state.standard);
    formData.append(
      "head_ratio",
      String(parseFloat(els.headRatioRange.value) / 100)
    );
    formData.append("pad_color", state.padColor);
    if (state.crop) {
      formData.append("crop_x", String(state.crop.x));
      formData.append("crop_y", String(state.crop.y));
      formData.append("crop_w", String(state.crop.w));
      formData.append("crop_h", String(state.crop.h));
      formData.append("rotation_deg", String(state.rotationDeg));
    } else {
      formData.append("auto_standardize", "true");
    }
  }

  async function generateGrid() {
    const activeFile = getActiveFile();
    if (!activeFile) return;

    if (state.gridController) {
      state.gridController.abort();
    }
    state.gridController = new AbortController();

    const formData = new FormData();
    formData.append("file", activeFile);
    formData.append("sheet", getSheetValue());
    formData.append("photo", getPhotoValue());
    formData.append("dpi", els.dpiInput.value || "600");
    formData.append("format", state.format);
    formData.append("quality", els.qualityRange.value);
    formData.append("no_subsampling", String(els.noSubsamplingCheck.checked));
    formData.append("png_compress", els.pngCompressRange.value);
    formData.append("gap_mm", els.gapInput.value || "1.7");
    formData.append("min_margin_mm", els.marginInput.value || "3.0");
    formData.append("no_guides", String(!els.guidesCheck.checked));
    appendFramingFormFields(formData);
    appendToneFormFields(formData);

    setLoading(true, "Rendering print grid…");
    showError("");

    try {
      const resp = await fetch("/api/grid", {
        method: "POST",
        body: formData,
        signal: state.gridController.signal,
      });

      if (!resp.ok) {
        let detail = `Generation failed (HTTP ${resp.status}).`;
        try {
          const errJson = await resp.json();
          if (errJson.detail) detail = errJson.detail;
        } catch (_) {
          // Ignore non-JSON error body
        }
        showError(detail);
        return;
      }

      const blob = await resp.blob();
      const nextUrl = URL.createObjectURL(blob);
      if (state.previewUrl) {
        URL.revokeObjectURL(state.previewUrl);
      }
      state.previewUrl = nextUrl;

      const cols = resp.headers.get("X-Grid-Cols");
      const rows = resp.headers.get("X-Grid-Rows");
      const total = resp.headers.get("X-Grid-Total");
      const sw = resp.headers.get("X-Image-Width");
      const sh = resp.headers.get("X-Image-Height");
      const pw = resp.headers.get("X-Photo-Width");
      const ph = resp.headers.get("X-Photo-Height");
      const dpi = resp.headers.get("X-Image-DPI");

      if (cols && rows && total) {
        els.statGrid.textContent = `${cols} × ${rows} (${total} photos)`;
      }
      if (sw && sh && dpi) {
        els.statSheet.textContent = `${sw}×${sh} px @ ${dpi} DPI`;
      }
      if (pw && ph) {
        els.statPhoto.textContent = `${pw}×${ph} px`;
      }
      els.statBytes.textContent = formatBytes(blob.size);

      const downloadName = extractFilename(
        resp.headers.get("Content-Disposition"),
        state.format === "png" ? "png" : "jpg"
      );

      els.previewImage.src = nextUrl;
      els.openTabLink.href = nextUrl;
      els.openTabLink.classList.remove("disabled-link");
      els.openTabLink.setAttribute("aria-disabled", "false");

      els.downloadBtn.href = nextUrl;
      els.downloadBtn.download = downloadName;
      els.downloadBtn.classList.remove("disabled-link");
      els.downloadBtn.setAttribute("aria-disabled", "false");

      syncViewStage();
    } catch (err) {
      if (err.name === "AbortError") return;
      showError("Network error while generating grid.");
    } finally {
      setLoading(false);
    }
  }

  async function downloadSinglePhoto() {
    const activeFile = getActiveFile();
    if (!activeFile) return;
    if (state.singleController) {
      state.singleController.abort();
    }
    state.singleController = new AbortController();

    const formData = new FormData();
    formData.append("file", activeFile);
    formData.append("photo", getPhotoValue());
    formData.append("dpi", els.dpiInput.value || "600");
    formData.append("format", state.format);
    formData.append("quality", els.qualityRange.value);
    formData.append("no_subsampling", String(els.noSubsamplingCheck.checked));
    formData.append("png_compress", els.pngCompressRange.value);
    appendToneFormFields(formData);
    if (state.standard === "none") {
      formData.append("standard", "custom");
      if (state.sourceImg) {
        const fallback = createCenteredDefaultCrop(
          state.sourceImg.naturalWidth,
          state.sourceImg.naturalHeight,
          getPhotoAspect()
        );
        formData.append("crop_x", String(fallback.x));
        formData.append("crop_y", String(fallback.y));
        formData.append("crop_w", String(fallback.w));
        formData.append("crop_h", String(fallback.h));
      }
    } else {
      appendFramingFormFields(formData);
    }

    setLoading(true, "Preparing single standardized photo…");
    showError("");
    try {
      const resp = await fetch("/api/portrait/standardize", {
        method: "POST",
        body: formData,
        signal: state.singleController.signal,
      });
      if (!resp.ok) {
        const errJson = await resp.json().catch(() => ({}));
        showError(errJson.detail || `Single photo export failed (HTTP ${resp.status}).`);
        return;
      }
      const blob = await resp.blob();
      const filename = extractFilename(
        resp.headers.get("Content-Disposition"),
        state.format === "png" ? "png" : "jpg"
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      if (err.name === "AbortError") return;
      showError("Network error while exporting single photo.");
    } finally {
      setLoading(false);
    }
  }

  function debounce(fn, delayMs) {
    let timerId = null;
    return (...args) => {
      clearTimeout(timerId);
      timerId = setTimeout(() => fn(...args), delayMs);
    };
  }

  const scheduleAutoGrid = debounce(() => {
    if (state.file && els.autoPreviewCheck.checked) {
      generateGrid();
    }
  }, 260);

  const onSettingsChanged = debounce(async () => {
    syncPresetChips();
    syncDpiPills();
    const valid = await refreshLayout();
    if (state.file && state.standard !== "none") {
      applyStandardToAnalysis(false);
    }
    if (valid && state.file && els.autoPreviewCheck.checked) {
      generateGrid();
    }
  }, 260);

  function applyZoomPercent(zoomPct) {
    if (!state.crop || !state.baseCrop) return;
    const scale = 100 / Math.max(25, zoomPct);
    const centerX = state.crop.x + state.crop.w / 2;
    const centerY = state.crop.y + state.crop.h / 2;
    const nextW = state.baseCrop.w * scale;
    const nextH = state.baseCrop.h * scale;
    state.crop = {
      x: centerX - nextW / 2,
      y: centerY - nextH / 2,
      w: nextW,
      h: nextH,
    };
    els.zoomVal.textContent = `${Math.round(zoomPct)}%`;
    updateComplianceBadges();
    renderAdjustCanvas();
    scheduleAutoGrid();
  }

  function selectPadColor(color) {
    state.padColor = color;
    els.padColorBtns.querySelectorAll(".swatch-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.color === color);
    });
    if (color !== "auto" && /^#[0-9a-f]{6}$/i.test(color)) {
      els.padColorPicker.value = color;
    }
    if (state.file) {
      renderAdjustCanvas();
      scheduleAutoGrid();
    }
  }

  function selectAiBackground(bgMode, customHex = null) {
    state.aiBgMode = bgMode;
    els.aiBgBtns.querySelectorAll(".swatch-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.bg === bgMode);
    });
    if (customHex && /^#[0-9a-f]{6}$/i.test(customHex)) {
      state.aiBgColor = customHex;
      els.aiBgColorPicker.value = customHex;
    }
  }

  async function loadStandardsFromServer() {
    try {
      const resp = await fetch("/api/presets");
      if (!resp.ok) return;
      const data = await resp.json();
      if (Array.isArray(data.standards)) {
        data.standards.forEach((std) => {
          state.standards[std.id] = std;
        });
        syncStandardControls();
      }
      if (data.ai_edit_options && Array.isArray(data.ai_edit_options.clothing_presets)) {
        data.ai_edit_options.clothing_presets.forEach((cp) => {
          state.clothingPrompts[cp.id] = cp.prompt || "";
        });
      }
    } catch (_) {
      // Keep inline DEFAULT_STANDARDS fallback
    }
  }

  // Dropzone events
  els.dropzone.addEventListener("click", () => els.fileInput.click());
  els.dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      els.fileInput.click();
    }
  });
  els.fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      setUploadedFile(e.target.files[0]);
    }
  });

  els.dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropzone.classList.add("dragover");
  });
  els.dropzone.addEventListener("dragleave", () => {
    els.dropzone.classList.remove("dragover");
  });
  els.dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("dragover");
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) setUploadedFile(file);
  });

  window.addEventListener("paste", (e) => {
    const items = e.clipboardData && e.clipboardData.items;
    if (!items) return;
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          setUploadedFile(blob);
          break;
        }
      }
    }
  });

  els.clearFileBtn.addEventListener("click", clearUploadedFile);

  // Portrait Standard & Framing controls
  els.standardSelect.addEventListener("change", async () => {
    state.standard = els.standardSelect.value;
    if (state.standard !== "none") {
      const spec = getStandardSpec();
      els.headRatioRange.value = String((spec.head_ratio_default * 100).toFixed(1));
    }
    syncStandardControls();
    if (state.file) {
      if (state.standard === "none") {
        els.complianceBadges.innerHTML = "";
        els.framingWarnings.classList.add("hidden");
        scheduleAutoGrid();
      } else if (!state.analysis) {
        await analyzePortrait();
        scheduleAutoGrid();
      } else {
        applyStandardToAnalysis(false);
        scheduleAutoGrid();
      }
    }
  });

  els.headRatioRange.addEventListener("input", () => {
    syncStandardControls();
    if (!state.file || state.standard === "none") return;
    if (state.analysis) {
      applyStandardToAnalysis(false);
    } else if (state.crop && state.baseCrop) {
      const ratio = parseFloat(els.headRatioRange.value) / 72.5;
      applyZoomPercent(ratio * 100);
      return;
    }
    scheduleAutoGrid();
  });

  els.zoomRange.addEventListener("input", () => {
    applyZoomPercent(parseFloat(els.zoomRange.value));
  });

  els.rotationRange.addEventListener("input", () => {
    state.rotationDeg = parseFloat(els.rotationRange.value) || 0;
    syncStandardControls();
    if (state.file && state.standard !== "none") {
      if (state.analysis) {
        applyStandardToAnalysis(false);
      } else {
        renderAdjustCanvas();
      }
      scheduleAutoGrid();
    }
  });

  els.padColorBtns.addEventListener("click", (e) => {
    const btn = e.target.closest(".swatch-btn");
    if (!btn) return;
    selectPadColor(btn.dataset.color);
  });

  els.padColorPicker.addEventListener("input", () => {
    selectPadColor(els.padColorPicker.value);
  });

  els.autoAlignBtn.addEventListener("click", async () => {
    if (!state.file || state.standard === "none") return;
    await analyzePortrait();
    if (els.autoPreviewCheck.checked) {
      generateGrid();
    }
  });

  els.resetFramingBtn.addEventListener("click", () => {
    if (!state.file || state.standard === "none") return;
    const spec = getStandardSpec();
    els.headRatioRange.value = String((spec.head_ratio_default * 100).toFixed(1));
    applyStandardToAnalysis(true);
    scheduleAutoGrid();
  });

  // AI Studio (Background & Clothes) events
  els.aiBgBtns.addEventListener("click", (e) => {
    const btn = e.target.closest(".swatch-btn");
    if (!btn) return;
    selectAiBackground(btn.dataset.bg, btn.dataset.color || null);
  });

  els.aiBgColorPicker.addEventListener("input", () => {
    selectAiBackground("custom", els.aiBgColorPicker.value);
  });

  els.clothingSelect.addEventListener("change", () => {
    const presetId = els.clothingSelect.value;
    if (presetId === "keep") {
      els.clothingPromptInput.value = "";
    } else if (presetId === "custom") {
      els.clothingPromptInput.focus();
    } else {
      els.clothingPromptInput.value = state.clothingPrompts[presetId] || "";
    }
  });

  els.applyAiEditBtn.addEventListener("click", applyAiStudioEdit);
  els.revertAiEditBtn.addEventListener("click", revertAiStudioEdit);

  // Color & Lighting (AI Assisted) events
  const toneSliderPairs = [
    ["brightness", els.brightnessRange],
    ["contrast", els.contrastRange],
    ["shadow_lift", els.shadowLiftRange],
    ["warmth", els.warmthRange],
    ["saturation", els.saturationRange],
    ["sharpness", els.sharpnessRange],
  ];
  toneSliderPairs.forEach(([key, input]) => {
    input.addEventListener("input", () => {
      state.tone[key] = parseFloat(input.value);
      syncToneControls();
      if (state.sourceImg) {
        renderAdjustCanvas();
        scheduleAutoGrid();
      }
    });
  });

  els.applyAiToneBtn.addEventListener("click", () => {
    if (!state.recommendedTone) return;
    state.tone = {
      brightness: Number(state.recommendedTone.brightness ?? 1.0),
      contrast: Number(state.recommendedTone.contrast ?? 1.0),
      saturation: Number(state.recommendedTone.saturation ?? 1.0),
      sharpness: Number(state.recommendedTone.sharpness ?? 1.0),
      warmth: Number(state.recommendedTone.warmth ?? 0.0),
      shadow_lift: Number(state.recommendedTone.shadow_lift ?? 1.0),
    };
    syncToneControls();
    if (state.sourceImg) {
      renderAdjustCanvas();
      scheduleAutoGrid();
    }
  });

  els.resetToneBtn.addEventListener("click", () => resetTone(true));

  // Preview Tabs & Interactive Adjust Canvas
  [els.tabAdjustBtn, els.tabGridBtn].forEach((tab) => {
    tab.addEventListener("click", () => {
      state.viewMode = tab.dataset.view;
      syncViewStage();
    });
  });

  els.guidesOverlayCheck.addEventListener("change", () => {
    renderAdjustCanvas();
  });

  els.adjustCanvas.addEventListener("pointerdown", (e) => {
    if (!state.crop || !state.sourceImg) return;
    els.adjustCanvas.setPointerCapture(e.pointerId);
    state.dragState = {
      pointerId: e.pointerId,
      startX: e.clientX,
      startY: e.clientY,
      startCropX: state.crop.x,
      startCropY: state.crop.y,
    };
  });

  els.adjustCanvas.addEventListener("pointermove", (e) => {
    if (!state.dragState || e.pointerId !== state.dragState.pointerId || !state.crop) return;
    const rect = els.adjustCanvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const dx = e.clientX - state.dragState.startX;
    const dy = e.clientY - state.dragState.startY;
    state.crop.x = state.dragState.startCropX - (dx / rect.width) * state.crop.w;
    state.crop.y = state.dragState.startCropY - (dy / rect.height) * state.crop.h;
    updateComplianceBadges();
    renderAdjustCanvas();
  });

  const endDrag = (e) => {
    if (!state.dragState || e.pointerId !== state.dragState.pointerId) return;
    state.dragState = null;
    scheduleAutoGrid();
  };
  els.adjustCanvas.addEventListener("pointerup", endDrag);
  els.adjustCanvas.addEventListener("pointercancel", endDrag);

  els.adjustCanvas.addEventListener(
    "wheel",
    (e) => {
      if (!state.crop || !state.baseCrop) return;
      e.preventDefault();
      const curZoom = parseFloat(els.zoomRange.value) || 100;
      const delta = e.deltaY < 0 ? 5 : -5;
      const nextZoom = Math.max(50, Math.min(250, curZoom + delta));
      els.zoomRange.value = String(nextZoom);
      applyZoomPercent(nextZoom);
    },
    { passive: false }
  );

  // Quick presets
  els.quickPresets.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    els.sheetSelect.value = btn.dataset.sheet;
    els.photoSelect.value = btn.dataset.photo;
    syncCustomInputs();
    onSettingsChanged();
  });

  // Dimension & DPI controls
  els.sheetSelect.addEventListener("change", () => {
    syncCustomInputs();
    onSettingsChanged();
  });
  els.photoSelect.addEventListener("change", () => {
    syncCustomInputs();
    onSettingsChanged();
  });
  els.sheetCustom.addEventListener("input", onSettingsChanged);
  els.photoCustom.addEventListener("input", onSettingsChanged);
  els.dpiInput.addEventListener("input", onSettingsChanged);
  els.dpiPills.forEach((pill) => {
    pill.addEventListener("click", () => {
      els.dpiInput.value = pill.dataset.dpi;
      onSettingsChanged();
    });
  });

  // Format controls
  els.formatBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.format = btn.dataset.format;
      els.formatBtns.forEach((b) => b.classList.toggle("active", b === btn));
      els.jpgOptions.classList.toggle("hidden", state.format !== "jpg");
      els.pngOptions.classList.toggle("hidden", state.format !== "png");
      if (state.file && els.autoPreviewCheck.checked) generateGrid();
    });
  });

  els.qualityRange.addEventListener("input", () => {
    els.qualityVal.textContent = els.qualityRange.value;
    onSettingsChanged();
  });
  els.pngCompressRange.addEventListener("input", () => {
    els.pngCompressVal.textContent = els.pngCompressRange.value;
    onSettingsChanged();
  });
  els.noSubsamplingCheck.addEventListener("change", onSettingsChanged);
  els.gapInput.addEventListener("input", onSettingsChanged);
  els.marginInput.addEventListener("input", onSettingsChanged);
  els.guidesCheck.addEventListener("change", onSettingsChanged);

  els.generateBtn.addEventListener("click", generateGrid);
  els.downloadSingleBtn.addEventListener("click", downloadSinglePhoto);

  els.zoomToggleBtn.addEventListener("click", () => {
    state.actualSize = !state.actualSize;
    els.previewStage.classList.toggle("actual-size", state.actualSize);
    els.zoomToggleBtn.textContent = state.actualSize ? "Fit to Screen" : "Actual Size";
  });

  // Initial layout calculation
  syncCustomInputs();
  syncPresetChips();
  syncDpiPills();
  syncStandardControls();
  syncToneControls();
  syncViewStage();
  loadStandardsFromServer();
  refreshLayout();
})();
