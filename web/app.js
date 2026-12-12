const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const ownerId =
  localStorage.getItem("model-experience-owner") ||
  `browser_${crypto.randomUUID?.() || Math.random().toString(36).slice(2)}`;
localStorage.setItem("model-experience-owner", ownerId);

const state = {
  mode: "text",
  models: [],
  modelsByMode: {},
  model: null,
  params: {},
  messages: [],
  conversationId: null,
  attachments: [],
  fileById: new Map(),
  voices: [],
  providerStatus: {},
  busy: false,
  recorder: null,
  recordStream: null,
  recordChunks: [],
  recordStartedAt: 0,
  recordTimer: null,
  recordLimitTimer: null,
  ttsObjectUrl: null,
};

const modeMeta = {
  text: {
    lead: "调整系统提示词与采样参数，观察每一次输入如何影响模型输出。",
    placeholder: "给文本模型发送一条消息…",
  },
  vision: {
    lead: "上传一张或多张图片，让视觉模型完成描述、OCR 与图像问答。",
    placeholder: "描述图片内容，或提出一个视觉问题…",
  },
  omni: {
    lead: "在同一个会话里组合文本、图片、音频和视频，比较跨模态理解结果。",
    placeholder: "描述任务，并添加需要理解的本地文件…",
  },
};

function headers(extra = {}) {
  return {
    "X-Owner-ID": ownerId,
    ...extra,
  };
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: headers(options.headers || {}),
  });
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`;
    try {
      const body = await response.json();
      message = body.detail || message;
    } catch {
      // Keep the HTTP fallback when the body is not JSON.
    }
    throw new Error(message);
  }
  return response;
}

function toast(message, kind = "info", duration = 3800) {
  const element = document.createElement("div");
  element.className = `toast ${kind}`;
  element.textContent = message;
  $("#toastStack").append(element);
  window.setTimeout(() => {
    element.style.opacity = "0";
    element.style.transform = "translateY(6px)";
    window.setTimeout(() => element.remove(), 180);
  }, duration);
}

function setBusy(value) {
  state.busy = value;
  $("#sendButton").disabled = value;
  $("#messageInput").disabled = value;
}

async function loadInitialData() {
  const [healthResponse, modelsResponse, voicesResponse] = await Promise.all([
    api("/api/health"),
    api("/api/models"),
    api("/api/voices"),
  ]);
  const health = await healthResponse.json();
  const modelData = await modelsResponse.json();
  const voiceData = await voicesResponse.json();

  state.models = modelData.models;
  state.providerStatus = modelData.provider_status;
  state.modelsByMode = {
    text: state.models.filter((item) => item.category === "text"),
    vision: state.models.filter((item) => item.category === "vision"),
    omni: state.models.filter((item) => item.category === "omni"),
  };
  state.voices = voiceData.voices;

  renderProviderStatus();
  renderVoices();
  const providerCount = [
    state.providerStatus.dashscope,
    state.providerStatus.iflytek,
    state.providerStatus.oss,
  ].filter(Boolean).length;
  $("#statusText").textContent =
    providerCount === 3 ? "全部服务已连接" : `${providerCount}/3 云端服务就绪`;
  $("#storageLabel").textContent =
    health.storage === "oss" ? "OSS 文件存储已启用" : "本地开发存储（未配置 OSS）";
  selectMode("text");
}

function renderProviderStatus() {
  const labels = {
    dashscope: ["百炼", "模型"],
    iflytek: ["讯飞", "语音"],
    oss: ["对象存储", "文件"],
  };
  for (const [provider, [, label]] of Object.entries(labels)) {
    const item = $(`[data-provider="${provider}"]`);
    if (!item) continue;
    const ready = Boolean(state.providerStatus[provider]);
    item.classList.toggle("ready", ready);
    $("small", item).textContent = ready ? `${label}已连接` : "待配置";
  }
  $("#storageLabel").textContent = state.providerStatus.oss
    ? "OSS 文件存储已启用"
    : "本地开发存储（未配置 OSS）";
  updateGuideStatus();
}

function updateGuideStatus() {
  const names = {
    dashscope: "百炼模型",
    iflytek: "讯飞语音",
    oss: "OSS 文件",
  };
  for (const [provider, label] of Object.entries(names)) {
    const item = $(`[data-guide-provider="${provider}"]`);
    if (!item) continue;
    const ready = Boolean(state.providerStatus[provider]);
    item.classList.toggle("ready", ready);
    $("span", item).textContent = ready ? "已连接" : "待配置";
    item.title = label;
  }
}

function openGuide() {
  updateGuideStatus();
  $("#guideDialog").showModal();
}

function handleGuideAction(mode) {
  $("#guideDialog").close();
  if (mode === "speech") {
    selectMode("speech");
    toast("点击“开始录音”，或上传 WAV / MP3；右侧可以试听并生成语音。", "info", 6500);
    return;
  }
  newConversation();
  selectMode(mode);
  const preferred = {
    text: "qwen-plus",
    vision: "qwen3-vl-plus",
    omni: "qwen3.5-omni-plus",
  }[mode];
  if ((state.modelsByMode[mode] || []).some((model) => model.id === preferred)) {
    setModel(preferred);
  }
  const prompts = {
    text: "请只回复：文本模型测试正常。",
    vision: "请描述我上传图片的主要颜色和内容。",
    omni: "请直接总结或转写我上传的音频内容。",
  };
  $("#messageInput").value = prompts[mode] || "";
  resizeComposer();
  $("#messageInput").focus();
  const hint =
    mode === "vision"
      ? "请通过左侧“添加本地文件”上传图片，然后发送。"
      : mode === "omni"
        ? "请上传图片、WAV 音频或视频，然后发送。"
        : "输入内容已准备，点击发送即可。";
  toast(hint, "info", 5200);
}

function renderVoices() {
  const select = $("#voiceSelect");
  select.innerHTML = "";
  for (const voice of state.voices) {
    const option = document.createElement("option");
    option.value = voice.id;
    option.textContent = `${voice.name} · ${voice.language || "zh-CN"}`;
    select.append(option);
  }
  updateVoiceMeta();
  select.addEventListener("change", updateVoiceMeta, { once: false });
}

function updateVoiceMeta() {
  const voice = state.voices.find((item) => item.id === $("#voiceSelect").value);
  if (!voice) return;
  const tags = (voice.tags || []).join(" / ");
  $("#voiceMeta").textContent = `${voice.gender === "male" ? "男声" : voice.gender === "female" ? "女声" : "通用"} · ${tags || "标准音色"}`;
  $("#ttsVoiceSummary").textContent = `${voice.name} · ${voice.language || "zh-CN"}`;
}

function selectMode(mode) {
  state.mode = mode;
  $$(".mode-tab").forEach((button) => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });
  const isSpeech = mode === "speech";
  $("#chatWorkspace").hidden = isSpeech;
  $("#speechWorkspace").hidden = !isSpeech;
  $$(".chat-only").forEach((element) => {
    element.hidden = isSpeech;
  });
  $$(".speech-only").forEach((element) => {
    element.hidden = !isSpeech;
  });

  if (isSpeech) {
    $("#modelBadge").textContent = "讯飞";
    $("#modelBadge").classList.add("warm");
    $("#modelSelect").closest(".model-section").hidden = true;
    return;
  }

  $("#modelSelect").closest(".model-section").hidden = false;
  $("#modelBadge").classList.remove("warm");
  const meta = modeMeta[mode];
  $("#emptyLead").textContent = meta.lead;
  $("#messageInput").placeholder = meta.placeholder;
  renderModelOptions();
  const preferred =
    state.modelsByMode[mode]?.find((item) => item.configured) ||
    state.modelsByMode[mode]?.[0];
  if (preferred) setModel(preferred.id);
}

function renderModelOptions() {
  const select = $("#modelSelect");
  select.innerHTML = "";
  const models = state.modelsByMode[state.mode] || [];
  for (const model of models) {
    const option = document.createElement("option");
    option.value = model.id;
    option.textContent = `${model.name}${model.configured ? "" : "（待配置）"}`;
    select.append(option);
  }
}

function setModel(modelId) {
  const model = (state.modelsByMode[state.mode] || []).find(
    (item) => item.id === modelId
  );
  if (!model) return;
  state.model = model;
  state.params = { ...model.default_params };
  $("#modelSelect").value = model.id;
  $("#modelDescription").textContent = model.description;
  $("#modelBadge").textContent = model.configured
    ? model.provider === "demo"
      ? "DEMO"
      : "云端"
    : "待配置";
  $("#modelBadge").classList.toggle("warm", !model.configured);
  renderParameters();
}

function renderParameters() {
  const container = $("#parameterControls");
  container.innerHTML = "";
  for (const field of state.model.parameter_schema || []) {
    const row = document.createElement("div");
    row.className = "parameter-row";
    const value = state.params[field.key] ?? field.default;
    const head = document.createElement("div");
    head.className = "parameter-head";
    head.innerHTML = `<label for="param-${field.key}">${escapeHtml(field.label)}</label><output>${formatParamValue(value)}</output>`;
    row.append(head);

    if (field.type === "boolean") {
      const label = document.createElement("label");
      label.className = "compact-toggle";
      label.innerHTML = `<input id="param-${field.key}" type="checkbox" ${value ? "checked" : ""}> ${escapeHtml(field.description || "")}`;
      $("input", label).addEventListener("change", (event) => {
        state.params[field.key] = event.target.checked;
      });
      row.append(label);
    } else if (field.type === "select") {
      const select = document.createElement("select");
      select.id = `param-${field.key}`;
      select.className = "parameter-select";
      for (const option of field.options || []) {
        const element = document.createElement("option");
        element.value = option.value;
        element.textContent = option.label;
        element.selected = option.value === value;
        select.append(element);
      }
      row.append(select);
    } else {
      const input = document.createElement("input");
      input.id = `param-${field.key}`;
      input.type = "range";
      input.min = field.minimum ?? 0;
      input.max = field.maximum ?? 1;
      input.step = field.step ?? 0.1;
      input.value = value;
      input.addEventListener("input", () => {
        const parsed =
          field.type === "integer" ? Number.parseInt(input.value, 10) : Number(input.value);
        state.params[field.key] = parsed;
        $("output", head).textContent = formatParamValue(parsed);
      });
      row.append(input);
    }
    if (field.description && field.type !== "boolean") {
      const hint = document.createElement("span");
      hint.className = "parameter-hint";
      hint.textContent = field.description;
      row.append(hint);
    }
    container.append(row);
  }
}

function formatParamValue(value) {
  if (typeof value === "number" && !Number.isInteger(value)) return value.toFixed(2);
  return String(value);
}

function inferMime(file) {
  if (file.type) return file.type;
  const extension = file.name.split(".").pop()?.toLowerCase();
  return (
    {
      wav: "audio/wav",
      mp3: "audio/mpeg",
      m4a: "audio/mp4",
      ogg: "audio/ogg",
      webm: file.name.includes("audio") ? "audio/webm" : "video/webm",
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      png: "image/png",
      webp: "image/webp",
      gif: "image/gif",
      txt: "text/plain",
      md: "text/markdown",
      csv: "text/csv",
      json: "application/json",
      pdf: "application/pdf",
      mp4: "video/mp4",
      mov: "video/quicktime",
    }[extension] || "application/octet-stream"
  );
}

async function uploadFile(file, purpose = state.mode) {
  const mimeType = inferMime(file);
  if (mimeType === "application/octet-stream") {
    throw new Error("无法识别文件类型，请转换为常用格式后重试");
  }
  const presignResponse = await api("/api/uploads/presign", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: file.name,
      mime_type: mimeType,
      size: file.size,
      purpose,
    }),
  });
  const presign = await presignResponse.json();
  const placeholder = addUploadPlaceholder(file);
  const reportProgress = (progress) => {
    const bar = $(".upload-progress", placeholder);
    if (bar) bar.style.width = `${progress}%`;
  };
  try {
    await putWithProgress(presign, file, reportProgress);
  } catch (directError) {
    if (!presign.proxy_url) throw directError;
    reportProgress(12);
    await uploadViaBackend(presign, file, reportProgress);
  }
  const completeResponse = await api(presign.complete_url, {
    method: "POST",
  });
  const info = await completeResponse.json();
  placeholder.remove();
  state.fileById.set(info.id, info);
  return info;
}

function putWithProgress(presign, file, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open(presign.upload_method, presign.upload_url);
    for (const [name, value] of Object.entries(presign.upload_headers || {})) {
      request.setRequestHeader(name, value);
    }
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    });
    request.addEventListener("load", () => {
      if (request.status >= 200 && request.status < 300) {
        onProgress(100);
        resolve();
      } else {
        const hint =
          presign.storage === "oss"
            ? "对象存储直传失败，请检查 Bucket CORS 是否允许当前域名 PUT。"
            : "文件上传失败。";
        reject(new Error(`${hint} 服务返回 HTTP ${request.status}`));
      }
    });
    request.addEventListener("error", () => {
      reject(
        new Error(
          presign.storage === "oss"
            ? "无法直传 OSS，请检查 Bucket CORS、签名和网络。"
            : "文件上传网络错误。"
        )
      );
    });
    request.send(file);
  });
}

function uploadViaBackend(presign, file, onProgress) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", presign.proxy_url);
    request.setRequestHeader("X-Owner-ID", ownerId);
    request.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        onProgress(Math.max(12, Math.round((event.loaded / event.total) * 85)));
      }
    });
    request.addEventListener("load", () => {
      if (request.status >= 200 && request.status < 300) {
        onProgress(100);
        resolve();
        return;
      }
      let message = `OSS 中转上传失败（HTTP ${request.status}）`;
      try {
        message = JSON.parse(request.responseText).detail || message;
      } catch {
        // Keep the status-only message when OSS returns a non-JSON body.
      }
      reject(new Error(message));
    });
    request.addEventListener("error", () => reject(new Error("OSS 中转上传网络错误")));
    request.send(file);
  });
}

function addUploadPlaceholder(file, callback) {
  const item = document.createElement("div");
  item.className = "upload-item";
  item.innerHTML = `
    <span class="upload-thumb">···</span>
    <span class="upload-file-copy">
      <strong>${escapeHtml(file.name)}</strong>
      <small>正在上传 <span class="upload-progress-wrap"><span class="upload-progress"></span></span></small>
    </span>
  `;
  callback?.(item);
  $("#uploadList").append(item);
  return item;
}

function renderUploadItems() {
  const list = $("#uploadList");
  list.innerHTML = "";
  for (const info of state.attachments) {
    const item = document.createElement("div");
    item.className = "upload-item";
    const preview = info.mime_type.startsWith("image/")
      ? `<img class="upload-thumb" src="${escapeAttribute(info.preview_url)}" alt="">`
      : `<span class="upload-thumb">${fileTypeLabel(info.mime_type)}</span>`;
    item.innerHTML = `
      ${preview}
      <span class="upload-file-copy">
        <strong title="${escapeAttribute(info.filename)}">${escapeHtml(info.filename)}</strong>
        <small>${formatBytes(info.size)} · ${info.storage.toUpperCase()}</small>
      </span>
      <button class="upload-remove" type="button" aria-label="移除附件">×</button>
    `;
    $(".upload-remove", item).addEventListener("click", () => {
      state.attachments = state.attachments.filter((entry) => entry.id !== info.id);
      renderUploadItems();
      renderAttachmentStrip();
    });
    list.append(item);
  }
}

function renderAttachmentStrip() {
  const strip = $("#attachmentStrip");
  strip.innerHTML = "";
  for (const info of state.attachments) {
    const chip = document.createElement("div");
    chip.className = "attachment-chip";
    chip.innerHTML = info.mime_type.startsWith("image/")
      ? `<img src="${escapeAttribute(info.preview_url)}" alt=""><span>${escapeHtml(info.filename)}</span><button type="button" aria-label="移除">×</button>`
      : `<span>${fileTypeLabel(info.mime_type)} · ${escapeHtml(info.filename)}</span><button type="button" aria-label="移除">×</button>`;
    $("button", chip).addEventListener("click", () => {
      state.attachments = state.attachments.filter((entry) => entry.id !== info.id);
      renderAttachmentStrip();
      renderUploadItems();
    });
    strip.append(chip);
  }
}

async function handleFiles(files) {
  if (!files?.length) return;
  for (const file of files) {
    try {
      const info = await uploadFile(file, state.mode);
      state.attachments.push(info);
      renderUploadItems();
      renderAttachmentStrip();
    } catch (error) {
      $$(".upload-item").forEach((item) => {
        if (item.textContent.includes(file.name)) item.remove();
      });
      toast(error.message, "error", 6000);
    }
  }
}

function fileTypeLabel(mimeType) {
  if (mimeType.startsWith("image/")) return "IMG";
  if (mimeType.startsWith("audio/")) return "AUD";
  if (mimeType.startsWith("video/")) return "VID";
  if (mimeType === "application/pdf") return "PDF";
  return "TXT";
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function escapeAttribute(value) {
  return escapeHtml(value).replaceAll("`", "&#096;");
}

function renderMarkdown(text) {
  const escaped = escapeHtml(text || "");
  const codeBlocks = [];
  let html = escaped.replace(/```([\w-]*)\n?([\s\S]*?)```/g, (_, language, code) => {
    const index = codeBlocks.length;
    codeBlocks.push(
      `<pre><code data-language="${escapeAttribute(language)}">${code.trim()}</code></pre>`
    );
    return `\n@@CODE_BLOCK_${index}@@\n`;
  });
  html = html
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  html = html
    .split(/\n{2,}/)
    .map((block) => {
      if (/^@@CODE_BLOCK_\d+@@$/.test(block.trim())) {
        return codeBlocks[Number(block.match(/\d+/)[0])];
      }
      return `<p>${block.replaceAll("\n", "<br>")}</p>`;
    })
    .join("");
  return html.replace(/@@CODE_BLOCK_(\d+)@@/g, (_, index) => codeBlocks[Number(index)]);
}

function createMessageElement(message) {
  const row = document.createElement("article");
  row.className = `message-row ${message.role}`;
  const avatar = document.createElement("span");
  avatar.className = "message-avatar";
  avatar.textContent = message.role === "user" ? "你" : "R";

  const body = document.createElement("div");
  body.className = "message-body";
  const meta = document.createElement("div");
  meta.className = "message-meta";
  meta.innerHTML =
    message.role === "assistant"
      ? `<strong>${escapeHtml(state.model?.name || "Refact AI")}</strong><span>${message.provider || ""}</span>`
      : `<strong>你</strong><span>${message.createdLabel || ""}</span>`;
  body.append(meta);

  const content = document.createElement("div");
  content.className = "message-content";
  content.innerHTML = renderMarkdown(message.content || "");
  if (message.streaming) content.classList.add("typing-cursor");
  body.append(content);

  const files = (message.file_ids || [])
    .map((id) => state.fileById.get(id))
    .filter(Boolean);
  if (files.length) {
    const fileRow = document.createElement("div");
    fileRow.className = "message-files";
    for (const info of files) {
      const element = document.createElement("a");
      element.className = "message-file";
      element.href = info.preview_url;
      element.target = "_blank";
      element.rel = "noopener";
      element.innerHTML = info.mime_type.startsWith("image/")
        ? `<img src="${escapeAttribute(info.preview_url)}" alt=""><span>${escapeHtml(info.filename)}</span>`
        : `<span>${fileTypeLabel(info.mime_type)} · ${escapeHtml(info.filename)}</span>`;
      fileRow.append(element);
    }
    body.append(fileRow);
  }

  if (message.error) {
    const error = document.createElement("div");
    error.className = "message-error";
    error.textContent = message.error;
    body.append(error);
  }
  if (message.run_id) {
    const button = document.createElement("button");
    button.className = "inspect-run";
    button.type = "button";
    button.textContent = `查看调用详情 · ${message.duration_ms || "-"} ms`;
    button.addEventListener("click", () => openInspector(message.run_id));
    body.append(button);
  }
  row.append(avatar, body);
  return row;
}

function appendOptimisticMessage(message) {
  if (state.messages.length === 0) $("#messages").innerHTML = "";
  state.messages.push(message);
  $("#messages").append(createMessageElement(message));
  scrollToBottom();
}

function appendAssistantMessage(message) {
  state.messages.push(message);
  $("#messages").append(createMessageElement(message));
  scrollToBottom();
}

function scrollToBottom() {
  const messages = $("#messages");
  messages.scrollTop = messages.scrollHeight;
}

function bindSuggestionButtons(root = document) {
  $$(".suggestion-grid button", root).forEach((button) => {
    button.addEventListener("click", () => {
      $("#messageInput").value = button.dataset.prompt;
      resizeComposer();
      $("#messageInput").focus();
    });
  });
}

async function sendMessage() {
  if (state.busy || !state.model) return;
  const input = $("#messageInput");
  const text = input.value.trim();
  if (!text && !state.attachments.length) {
    toast("请输入消息或添加附件", "error");
    return;
  }

  const fileIds = state.attachments.map((item) => item.id);
  const userMessage = {
    role: "user",
    content: text,
    file_ids: fileIds,
    createdLabel: new Date().toLocaleTimeString("zh-CN", {
      hour: "2-digit",
      minute: "2-digit",
    }),
  };
  appendOptimisticMessage(userMessage);
  input.value = "";
  state.attachments = [];
  renderUploadItems();
  renderAttachmentStrip();
  resizeComposer();

  const assistant = {
    role: "assistant",
    content: "",
    file_ids: [],
    streaming: true,
    provider: state.model.provider,
  };
  appendAssistantMessage(assistant);
  setBusy(true);

  const history = state.messages
    .filter((message) => !message.streaming && !message.error)
    .map((message) => ({
      role: message.role,
      content: message.content,
      file_ids: message.file_ids || [],
    }));

  try {
    const response = await api("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        conversation_id: state.conversationId,
        model: state.model.id,
        category: state.mode,
        system_prompt: $("#systemPrompt").value,
        messages: history,
        parameters: state.params,
      }),
    });
    await consumeEventStream(response, (event, data) => {
      if (event === "meta") {
        state.conversationId = data.conversation_id;
        assistant.provider = data.provider;
      } else if (event === "delta") {
        assistant.content += data.text;
        refreshLastAssistant(assistant);
      } else if (event === "done") {
        assistant.streaming = false;
        assistant.run_id = data.run_id;
        assistant.duration_ms = data.duration_ms;
        assistant.usage = data.usage;
        refreshLastAssistant(assistant);
      } else if (event === "error") {
        assistant.streaming = false;
        assistant.error = data.detail;
        refreshLastAssistant(assistant);
      }
    });
  } catch (error) {
    assistant.streaming = false;
    assistant.error = error.message;
    refreshLastAssistant(assistant);
    toast(error.message, "error", 6000);
  } finally {
    setBusy(false);
    assistant.streaming = false;
    refreshLastAssistant(assistant);
  }
}

function refreshLastAssistant(message) {
  const rows = $$(".message-row.assistant", $("#messages"));
  const row = rows.at(-1);
  if (!row) return;
  const replacement = createMessageElement(message);
  row.replaceWith(replacement);
  scrollToBottom();
}

async function consumeEventStream(response, callback) {
  if (!response.body) throw new Error("浏览器不支持流式响应");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const blocks = buffer.split(/\r?\n\r?\n/);
    buffer = blocks.pop() || "";
    for (const block of blocks) {
      let eventName = "message";
      const dataLines = [];
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      try {
        callback(eventName, JSON.parse(dataLines.join("\n")));
      } catch (error) {
        console.warn("Unable to parse SSE event", error);
      }
    }
    if (done) break;
  }
}

async function openInspector(runId) {
  $("#inspector").classList.add("open");
  try {
    const response = await api(`/api/runs/${encodeURIComponent(runId)}`);
    const run = await response.json();
    $("#inspectorEmpty").hidden = true;
    $("#inspectorContent").hidden = false;
    const tokens = run.usage?.total_tokens;
    $("#inspectorContent").innerHTML = `
      <div class="inspect-metrics">
        <div class="inspect-metric"><small>状态</small><strong>${escapeHtml(run.status)}</strong></div>
        <div class="inspect-metric"><small>耗时</small><strong>${run.duration_ms ?? "-"} ms</strong></div>
        <div class="inspect-metric"><small>输入 / 输出</small><strong>${run.usage?.prompt_tokens ?? "-"} / ${run.usage?.completion_tokens ?? "-"}</strong></div>
        <div class="inspect-metric"><small>总 Token</small><strong>${tokens ?? "-"}</strong></div>
      </div>
      <pre class="json-view">${escapeHtml(JSON.stringify(run, null, 2))}</pre>
    `;
  } catch (error) {
    toast(error.message, "error");
  }
}

function newConversation() {
  state.messages = [];
  state.conversationId = null;
  state.attachments = [];
  $("#messages").innerHTML = `
    <div class="empty-state" id="emptyState">
      <div class="empty-orbit" aria-hidden="true"><span class="orbit orbit-one"></span><span class="orbit orbit-two"></span><span class="orbit orbit-core">R</span></div>
      <p class="eyebrow">MULTIMODAL MODEL LAB</p>
      <h1>把模型能力，<em>放到眼前比较。</em></h1>
      <p class="empty-lead" id="emptyLead">${escapeHtml(modeMeta[state.mode]?.lead || modeMeta.text.lead)}</p>
      <div class="suggestion-grid">
        <button type="button" data-prompt="用三条要点解释大语言模型中的 temperature 参数。"><span class="suggestion-index">01</span><strong>解释模型参数</strong><small>temperature 对生成结果有什么影响？</small></button>
        <button type="button" data-prompt="请给我一个面向高校教学的 AI 助手产品设计方案，包含三个核心场景。"><span class="suggestion-index">02</span><strong>设计一个教学助手</strong><small>从实际场景出发梳理产品边界</small></button>
        <button type="button" data-prompt="请比较文本、视觉和全模态模型在选型时最关键的三项指标。"><span class="suggestion-index">03</span><strong>比较多模态模型</strong><small>建立一张可执行的模型选型清单</small></button>
      </div>
    </div>`;
  bindSuggestionButtons();
  renderUploadItems();
  renderAttachmentStrip();
  $("#inspector").classList.remove("open");
}

function resizeComposer() {
  const input = $("#messageInput");
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    toast("当前浏览器不支持录音，请改用文件上传", "error");
    return;
  }
  try {
    state.recordStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.recordChunks = [];
    state.recorder = new MediaRecorder(state.recordStream);
    state.recorder.addEventListener("dataavailable", (event) => {
      if (event.data.size) state.recordChunks.push(event.data);
    });
    state.recorder.addEventListener("stop", finishRecording);
    state.recorder.start(250);
    state.recordStartedAt = Date.now();
    $("#recordingVisual").classList.add("recording");
    $("#recordLabel").textContent = "正在聆听…";
    $("#recordButton").innerHTML = `<span class="record-dot"></span>停止并识别`;
    updateRecordTimer();
    state.recordTimer = window.setInterval(updateRecordTimer, 250);
    state.recordLimitTimer = window.setTimeout(() => {
      if (state.recorder?.state === "recording") {
        stopRecording();
        toast("录音已自动停止，单次识别上限为 60 秒");
      }
    }, 60000);
  } catch (error) {
    toast(`无法访问麦克风：${error.message}`, "error");
  }
}

function stopRecording() {
  if (state.recorder?.state === "recording") {
    state.recorder.stop();
  }
  state.recordStream?.getTracks().forEach((track) => track.stop());
  clearInterval(state.recordTimer);
  clearTimeout(state.recordLimitTimer);
  state.recordTimer = null;
  state.recordLimitTimer = null;
  $("#recordingVisual").classList.remove("recording");
  $("#recordLabel").textContent = "正在转换音频…";
  $("#recordButton").innerHTML = `<span class="record-dot"></span>开始录音`;
}

async function finishRecording() {
  if (!state.recordChunks.length) {
    toast("没有录到有效音频", "error");
    $("#recordLabel").textContent = "点击开始录音";
    return;
  }
  try {
    const blob = new Blob(state.recordChunks, {
      type: state.recorder.mimeType || "audio/webm",
    });
    const file = new File([blob], `recording-${Date.now()}.webm`, {
      type: blob.type,
    });
    await transcribeAudio(file);
  } catch (error) {
    toast(error.message, "error", 6000);
    $("#recordLabel").textContent = "点击开始录音";
  }
}

function updateRecordTimer() {
  const seconds = Math.floor((Date.now() - state.recordStartedAt) / 1000);
  $("#recordTimer").textContent = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")} / 01:00`;
}

async function transcribeAudio(file) {
  $("#recordLabel").textContent = "正在上传并识别…";
  const wavFile = await convertAudioToWav(file);
  const info = await uploadFile(wavFile, "speech");
  state.fileById.set(info.id, info);
  const response = await api("/api/asr", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ file_id: info.id }),
  });
  const data = await response.json();
  $("#transcript").value = data.text || "";
  if (!data.text) toast("识别完成，但没有得到文字内容");
  else toast("语音识别完成", "success");
  $("#recordLabel").textContent = "点击开始录音";
}

async function convertAudioToWav(file) {
  const arrayBuffer = await file.arrayBuffer();
  const context = new AudioContext();
  let decoded;
  try {
    decoded = await context.decodeAudioData(arrayBuffer.slice(0));
  } catch {
    context.close();
    throw new Error("浏览器无法解析该音频，请上传 WAV 或重新录音");
  }
  const sampleRate = 16000;
  const frameCount = Math.max(1, Math.ceil(decoded.duration * sampleRate));
  const offline = new OfflineAudioContext(1, frameCount, sampleRate);
  const mono = offline.createBuffer(1, decoded.length, decoded.sampleRate);
  const target = mono.getChannelData(0);
  for (let channel = 0; channel < decoded.numberOfChannels; channel += 1) {
    const source = decoded.getChannelData(channel);
    for (let index = 0; index < source.length; index += 1) {
      target[index] += source[index] / decoded.numberOfChannels;
    }
  }
  const source = offline.createBufferSource();
  source.buffer = mono;
  source.connect(offline.destination);
  source.start();
  const rendered = await offline.startRendering();
  context.close();
  return encodeWav(rendered.getChannelData(0), sampleRate);
}

function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeAscii(view, 36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (const sample of samples) {
    const value = Math.max(-1, Math.min(1, sample));
    view.setInt16(offset, value < 0 ? value * 0x8000 : value * 0x7fff, true);
    offset += 2;
  }
  return new File([buffer], `recording-${Date.now()}.wav`, {
    type: "audio/wav",
  });
}

function writeAscii(view, offset, value) {
  for (let index = 0; index < value.length; index += 1) {
    view.setUint8(offset + index, value.charCodeAt(index));
  }
}

async function synthesizeSpeech() {
  const text = $("#ttsText").value.trim();
  if (!text) {
    toast("请输入需要合成的文字", "error");
    return;
  }
  const button = $("#ttsButton");
  const spinner = $(".button-spinner", button);
  button.disabled = true;
  spinner.hidden = false;
  try {
    const response = await api("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice: $("#voiceSelect").value,
        speed: Number($("#speed").value),
        volume: Number($("#volume").value),
        pitch: Number($("#pitch").value),
      }),
    });
    applyAudioBlob(await response.blob());
    toast("语音合成完成", "success");
  } catch (error) {
    toast(error.message, "error", 6500);
  } finally {
    button.disabled = false;
    spinner.hidden = true;
  }
}

function applyAudioBlob(blob) {
  if (state.ttsObjectUrl) URL.revokeObjectURL(state.ttsObjectUrl);
  state.ttsObjectUrl = URL.createObjectURL(blob);
  const player = $("#audioPlayer");
  player.src = state.ttsObjectUrl;
  $("#ttsDownload").href = state.ttsObjectUrl;
  $("#ttsDownload").classList.remove("disabled");
  player.play().catch(() => {});
}

async function previewSelectedVoice() {
  const button = $("#voicePreviewButton");
  button.disabled = true;
  try {
    const response = await api(
      `/api/voices/${encodeURIComponent($("#voiceSelect").value)}/preview?speed=${$("#speed").value}`
    );
    applyAudioBlob(await response.blob());
  } catch (error) {
    toast(error.message, "error", 6500);
  } finally {
    button.disabled = false;
  }
}

function bindSpeechEvents() {
  $("#recordButton").addEventListener("click", () => {
    if (state.recorder?.state === "recording") stopRecording();
    else startRecording();
  });
  $("#asrUploadButton").addEventListener("click", () => $("#asrFileInput").click());
  $("#asrFileInput").addEventListener("change", async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      await transcribeAudio(file);
    } catch (error) {
      toast(error.message, "error", 6000);
      $("#recordLabel").textContent = "点击开始录音";
    }
  });
  $("#copyTranscriptButton").addEventListener("click", async () => {
    if (!$("#transcript").value) return;
    await navigator.clipboard.writeText($("#transcript").value);
    toast("已复制转写内容", "success");
  });
  $("#ttsButton").addEventListener("click", synthesizeSpeech);
  $("#voicePreviewButton").addEventListener("click", previewSelectedVoice);
  for (const [id, outputId] of [
    ["speed", "speedValue"],
    ["volume", "volumeValue"],
    ["pitch", "pitchValue"],
  ]) {
    $(`#${id}`).addEventListener("input", (event) => {
      $(`#${outputId}`).textContent = event.target.value;
    });
  }
  $("#ttsText").addEventListener("input", () => {
    $("#ttsCount").textContent = `${$("#ttsText").value.length} 字`;
  });
  $("#ttsText").dispatchEvent(new Event("input"));

  const player = $("#audioPlayer");
  player.addEventListener("timeupdate", () => {
    const progress = player.duration ? player.currentTime / player.duration : 0;
    $("#audioProgress").style.width = `${progress * 100}%`;
    $("#audioThumb").style.left = `${progress * 100}%`;
  });
  $("#audioTrack").addEventListener("click", (event) => {
    if (!player.duration) return;
    const rect = event.currentTarget.getBoundingClientRect();
    player.currentTime = ((event.clientX - rect.left) / rect.width) * player.duration;
  });
  $("#ttsPlayButton").addEventListener("click", () => {
    if (!player.src) return;
    if (player.paused) player.play();
    else player.pause();
  });
}

function bindEvents() {
  $$(".mode-tab").forEach((button) => {
    button.addEventListener("click", () => {
      if (state.mode === button.dataset.mode) return;
      newConversation();
      selectMode(button.dataset.mode);
    });
  });
  $("#modelSelect").addEventListener("change", (event) => setModel(event.target.value));
  $("#sendButton").addEventListener("click", sendMessage);
  $("#messageInput").addEventListener("input", resizeComposer);
  $("#messageInput").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  });
  $("#attachButton").addEventListener("click", () => $("#fileInput").click());
  $("#fileInput").addEventListener("change", async (event) => {
    await handleFiles([...event.target.files]);
    event.target.value = "";
  });
  const drop = $("#uploadDrop");
  drop.addEventListener("dragover", (event) => {
    event.preventDefault();
    drop.classList.add("dragging");
  });
  drop.addEventListener("dragleave", () => drop.classList.remove("dragging"));
  drop.addEventListener("drop", async (event) => {
    event.preventDefault();
    drop.classList.remove("dragging");
    await handleFiles([...event.dataTransfer.files]);
  });
  $("#newChatButton").addEventListener("click", newConversation);
  $("#clearPromptButton").addEventListener("click", () => {
    $("#systemPrompt").value = "";
  });
  $$(".prompt-presets button").forEach((button) => {
    button.addEventListener("click", () => {
      $("#systemPrompt").value = button.dataset.prompt;
    });
  });
  $("#resetParamsButton").addEventListener("click", () => {
    if (!state.model) return;
    state.params = { ...state.model.default_params };
    renderParameters();
  });
  $("#statusButton").addEventListener("click", () => {
    const names = [
      ["百炼模型", state.providerStatus.dashscope],
      ["讯飞语音", state.providerStatus.iflytek],
      ["OSS 存储", state.providerStatus.oss],
    ];
    toast(names.map(([name, ok]) => `${name}：${ok ? "已连接" : "待配置"}`).join(" · "), "info", 6000);
  });
  $("#guideButton").addEventListener("click", openGuide);
  $("#closeGuideButton").addEventListener("click", () => $("#guideDialog").close());
  $("#guideDialog").addEventListener("click", (event) => {
    if (event.target === $("#guideDialog")) $("#guideDialog").close();
  });
  $$("[data-guide-action]").forEach((button) => {
    button.addEventListener("click", () => handleGuideAction(button.dataset.guideAction));
  });
  $("#closeInspectorButton").addEventListener("click", () => {
    $("#inspector").classList.remove("open");
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") $("#inspector").classList.remove("open");
  });
  bindSuggestionButtons();
}

async function initialize() {
  bindEvents();
  bindSpeechEvents();
  resizeComposer();
  try {
    await loadInitialData();
  } catch (error) {
    toast(`应用初始化失败：${error.message}`, "error", 10000);
    $("#statusText").textContent = "服务连接失败";
  }
}

document.addEventListener("DOMContentLoaded", initialize);

