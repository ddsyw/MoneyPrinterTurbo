/* Studio app logic */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    images: [],
    lastVideo: null,
    taskId: null,
    providers: [],
    selectedProvider: "grok",
  };

  function log(msg, level = "info") {
    const el = $("#activity-log");
    if (!el) return;
    const time = new Date().toLocaleTimeString();
    const line = document.createElement("div");
    line.className = level;
    line.textContent = `[${time}] ${msg}`;
    el.prepend(line);
  }

  function setBusy(btn, busy, labelIdle) {
    if (!btn) return;
    btn.disabled = !!busy;
    if (busy) {
      btn.dataset.label = btn.dataset.label || btn.innerHTML;
      btn.innerHTML = `<i data-lucide="loader-circle" class="spin"></i><span>处理中…</span>`;
    } else if (btn.dataset.label) {
      btn.innerHTML = btn.dataset.label;
    } else if (labelIdle) {
      btn.innerHTML = labelIdle;
    }
    if (window.lucide) lucide.createIcons();
  }

  function renderGallery(paths) {
    const box = $("#image-gallery");
    if (!box) return;
    box.innerHTML = "";
    (paths || []).forEach((p, i) => {
      const fig = document.createElement("figure");
      const img = document.createElement("img");
      img.src = p;
      img.alt = `scene ${i + 1}`;
      img.loading = "lazy";
      const cap = document.createElement("figcaption");
      cap.textContent = `Scene ${String(i + 1).padStart(2, "0")}`;
      fig.append(img, cap);
      box.append(fig);
    });
  }

  function renderVideo(url) {
    const box = $("#video-box");
    if (!box) return;
    if (!url) {
      box.innerHTML = `<div class="empty">成片将显示在这里</div>`;
      return;
    }
    box.innerHTML = `<video controls src="${url}"></video>`;
  }

  function switchTab(name) {
    $$(".tab").forEach((t) => t.classList.toggle("is-active", t.dataset.tab === name));
    $$(".panel").forEach((p) => p.classList.toggle("is-active", p.dataset.panel === name));
    if (name === "image") loadImageSettings();
    history.replaceState(null, "", `#${name === "image" ? "image-settings" : name}`);
  }

  async function pollTask(taskId, { onTick } = {}) {
    const max = 180;
    for (let i = 0; i < max; i++) {
      const task = await StudioAPI.getTask(taskId);
      if (onTick) onTick(task);
      // state: 1 complete, -1 fail, 0/4 processing
      const st = task.state ?? task.progress_state;
      if (st === 1 || task.pipeline_status === "completed") return task;
      if (st === -1 || task.error) throw new Error(task.error || "task failed");
      await new Promise((r) => setTimeout(r, 2000));
    }
    throw new Error("task polling timeout");
  }

  // -------- classic short video --------
  async function onGenerateScript() {
    const subject = $("#classic-subject").value.trim();
    if (!subject) return log("请填写视频主题", "err");
    const btn = $("#btn-gen-script");
    setBusy(btn, true);
    try {
      const data = await StudioAPI.generateScript({
        video_subject: subject,
        video_language: $("#classic-lang").value || "",
        paragraph_number: Number($("#classic-paragraphs").value || 1),
      });
      $("#classic-script").value = data.video_script || "";
      log("文案生成完成", "ok");
    } catch (e) {
      log(`文案失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  async function onCreateClassicVideo() {
    const subject = $("#classic-subject").value.trim();
    const script = $("#classic-script").value.trim();
    if (!subject && !script) return log("请填写主题或文案", "err");
    const btn = $("#btn-classic-video");
    setBusy(btn, true);
    try {
      const body = {
        video_subject: subject || script.slice(0, 40),
        video_script: script,
        video_aspect: $("#classic-aspect").value,
        video_concat_mode: "random",
        video_clip_duration: Number($("#classic-clip").value || 5),
        video_count: Number($("#classic-count").value || 1),
        video_source: $("#classic-source").value,
        voice_name: $("#classic-voice").value,
        voice_rate: Number($("#classic-rate").value || 1.0),
        bgm_type: "random",
        subtitle_enabled: $("#classic-subtitle").checked,
        font_name: "MicrosoftYaHeiBold.ttc",
        text_fore_color: "#FFFFFF",
        font_size: 60,
        stroke_color: "#000000",
        stroke_width: 1.5,
        n_threads: 2,
        paragraph_number: Number($("#classic-paragraphs").value || 1),
      };
      const task = await StudioAPI.createVideo(body);
      const taskId = task.task_id;
      state.taskId = taskId;
      log(`短视频任务已创建: ${taskId}`, "info");
      const done = await pollTask(taskId, {
        onTick: (t) => {
          if (typeof t.progress === "number") {
            log(`进度 ${t.progress}%`, "info");
          }
        },
      });
      const videos = done.videos || done.combined_videos || [];
      const url = videos[0];
      state.lastVideo = url;
      renderVideo(url);
      log("短视频生成完成", "ok");
    } catch (e) {
      log(`短视频失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  // -------- story pipeline --------
  async function onStoryToImages() {
    const story = $("#story-text").value.trim();
    if (!story) return log("请粘贴故事文本", "err");
    const btn = $("#btn-story-images");
    setBusy(btn, true);
    try {
      const data = await StudioAPI.storyToImages({
        story_text: story,
        num_scenes: Number($("#story-scenes").value || 6),
        async_mode: false,
      });
      state.images = data.images || [];
      renderGallery(state.images);
      log(`出图完成 · ${state.images.length} 张 · provider 见出图设置`, "ok");
    } catch (e) {
      log(`出图失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  async function onStoryToVideo() {
    const story = $("#story-text").value.trim();
    if (!story) return log("请粘贴故事文本", "err");
    const btn = $("#btn-story-video");
    setBusy(btn, true);
    try {
      const data = await StudioAPI.storyToVideo({
        story_text: story,
        num_scenes: Number($("#story-scenes").value || 6),
        voice_name: $("#story-voice").value,
        voice_rate: Number($("#story-rate").value || 1.0),
        enable_subtitle: $("#story-subtitle").checked,
        enable_effects: $("#story-effects").checked,
        async_mode: false,
      });
      state.images = data.images || state.images;
      state.lastVideo = data.final_video || (data.videos && data.videos[0]) || null;
      renderGallery(state.images);
      renderVideo(state.lastVideo);
      log("故事成片完成", "ok");
    } catch (e) {
      log(`故事成片失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  async function onImagesToVideo() {
    if (!state.images.length) return log("请先生成图片，或填写本地路径", "err");
    const story = $("#story-text").value.trim() || "故事短片";
    const btn = $("#btn-images-video");
    setBusy(btn, true);
    try {
      const data = await StudioAPI.imagesToVideo({
        story_text: story,
        image_paths: state.images,
        voice_name: $("#story-voice").value,
        voice_rate: Number($("#story-rate").value || 1.0),
        enable_subtitle: $("#story-subtitle").checked,
        enable_effects: $("#story-effects").checked,
        async_mode: false,
      });
      state.lastVideo = data.final_video || null;
      renderVideo(state.lastVideo);
      log("图片合成视频完成", "ok");
    } catch (e) {
      log(`合成失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  // -------- image settings --------
  function renderProviders(list, active) {
    const box = $("#provider-grid");
    if (!box) return;
    box.innerHTML = "";
    (list || []).forEach((p) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "provider-card" + (p.id === active ? " is-active" : "");
      btn.dataset.id = p.id;
      btn.innerHTML = `<strong>${p.name}</strong><small>${p.default_model || ""}</small>`;
      btn.addEventListener("click", () => {
        state.selectedProvider = p.id;
        $$(".provider-card").forEach((c) =>
          c.classList.toggle("is-active", c.dataset.id === p.id)
        );
        const models = p.models || [p.default_model];
        const sel = $("#img-model");
        sel.innerHTML = models
          .filter(Boolean)
          .map((m) => `<option value="${m}">${m}</option>`)
          .join("");
        if (p.default_base_url) $("#img-base-url").value = p.default_base_url;
        $("#img-provider").value = p.id;
      });
      box.append(btn);
    });
  }

  async function loadImageSettings() {
    try {
      const data = await StudioAPI.getImageSettings();
      state.providers = data.providers || [];
      state.selectedProvider = data.image_provider || "grok";
      renderProviders(state.providers, state.selectedProvider);
      $("#img-provider").value = state.selectedProvider;
      $("#img-model").value = data.image_model || "";
      // ensure model option exists
      const modelSel = $("#img-model");
      if (data.image_model && ![...modelSel.options].some((o) => o.value === data.image_model)) {
        const opt = document.createElement("option");
        opt.value = data.image_model;
        opt.textContent = data.image_model;
        modelSel.append(opt);
        modelSel.value = data.image_model;
      }
      $("#img-base-url").value = data.image_base_url || "";
      $("#img-size").value = data.image_size || "1024x1024";
      $("#img-quality").value = data.image_quality || "hd";
      $("#img-style").value = data.image_style || "";
      $("#img-negative").value = data.image_negative_prompt || "";
      $("#img-key-mask").textContent = data.image_api_key_set
        ? `已配置 · ${data.image_api_key_masked || "****"}`
        : "未配置 API Key";
      log(`出图配置: ${state.selectedProvider} / ${data.image_model}`, "info");
    } catch (e) {
      log(`读取出图配置失败: ${e.message}`, "err");
    }
  }

  async function saveImageSettings() {
    const btn = $("#btn-save-image");
    setBusy(btn, true);
    try {
      const body = {
        image_provider: $("#img-provider").value || state.selectedProvider || "grok",
        image_model: $("#img-model").value.trim(),
        image_base_url: $("#img-base-url").value.trim(),
        image_size: $("#img-size").value.trim(),
        image_quality: $("#img-quality").value.trim(),
        image_style: $("#img-style").value.trim(),
        image_negative_prompt: $("#img-negative").value.trim(),
      };
      const key = $("#img-api-key").value.trim();
      if (key) body.image_api_key = key;
      // also map grok keys when provider is grok
      if (body.image_provider === "grok") {
        if (key) body.grok_api_key = key;
        if (body.image_base_url) body.grok_base_url = body.image_base_url;
      }
      const data = await StudioAPI.updateImageSettings(body);
      $("#img-api-key").value = "";
      $("#img-key-mask").textContent = data.image_api_key_set
        ? `已配置 · ${data.image_api_key_masked || "****"}`
        : "未配置 API Key";
      log(`出图配置已保存 · ${data.image_provider}/${data.image_model}`, "ok");
    } catch (e) {
      log(`保存失败: ${e.message}`, "err");
    } finally {
      setBusy(btn, false);
    }
  }

  function bind() {
    $$(".tab").forEach((t) =>
      t.addEventListener("click", () => switchTab(t.dataset.tab))
    );
    $("#btn-gen-script")?.addEventListener("click", onGenerateScript);
    $("#btn-classic-video")?.addEventListener("click", onCreateClassicVideo);
    $("#btn-story-images")?.addEventListener("click", onStoryToImages);
    $("#btn-story-video")?.addEventListener("click", onStoryToVideo);
    $("#btn-images-video")?.addEventListener("click", onImagesToVideo);
    $("#btn-save-image")?.addEventListener("click", saveImageSettings);
    $("#btn-reload-image")?.addEventListener("click", loadImageSettings);

    // hash route
    const hash = (location.hash || "").replace("#", "");
    if (hash === "image-settings" || hash === "image") switchTab("image");
    else if (hash === "story") switchTab("story");
    else if (hash === "classic") switchTab("classic");
    else switchTab("classic");

    if (window.lucide) lucide.createIcons();
    log("Studio 模块就绪 · 出图默认 Grok", "ok");
  }

  document.addEventListener("DOMContentLoaded", bind);
})();
