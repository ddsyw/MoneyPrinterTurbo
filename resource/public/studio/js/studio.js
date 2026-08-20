/* Studio app logic */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const state = {
    lastVideo: null,
    taskId: null,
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

  function renderVideo(url) {
    const box = $("#video-box");
    if (!box) return;
    if (!url) {
      box.innerHTML = `<div class="empty">成片将显示在这里</div>`;
      return;
    }
    box.innerHTML = `<video controls src="${url}"></video>`;
  }

  async function pollTask(taskId, { onTick } = {}) {
    const max = 180;
    for (let i = 0; i < max; i++) {
      const task = await StudioAPI.getTask(taskId);
      if (onTick) onTick(task);
      // state: 1 complete, -1 fail, 0/4 processing
      const st = task.state ?? task.progress_state;
      if (st === 1) return task;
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

  function bind() {
    $("#btn-gen-script")?.addEventListener("click", onGenerateScript);
    $("#btn-classic-video")?.addEventListener("click", onCreateClassicVideo);

    if (window.lucide) lucide.createIcons();
    log("Studio 模块就绪", "ok");
  }

  document.addEventListener("DOMContentLoaded", bind);
})();
