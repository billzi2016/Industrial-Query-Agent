const state = { conversationId: null };
const activeProgressStreams = new Set();
const progressMessages = new Map();

const healthEl = document.querySelector("#health");
const documentsEl = document.querySelector("#documents");
const evidenceEl = document.querySelector("#evidence");
const historyEl = document.querySelector("#history");
const messagesEl = document.querySelector("#messages");
const fileInput = document.querySelector("#fileInput");
const dropzone = document.querySelector("#dropzone");
const chatForm = document.querySelector("#chatForm");
const questionEl = document.querySelector("#question");
const sidebarResizer = document.querySelector("#sidebarResizer");
const evidenceResizer = document.querySelector("#evidenceResizer");

async function api(path, options = {}) {
  const response = await fetch(`/api${path}`, options);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || response.statusText);
  }
  return response.json();
}

async function refreshHealth() {
  try {
    const data = await api("/health/providers");
    healthEl.innerHTML = renderHealth(data);
  } catch (error) {
    healthEl.textContent = error.message;
  }
}

function renderHealth(data) {
  const embedding = data.embedding || {};
  const chat = data.chat || {};
  return `
    <div class="health-row">
      <span class="dot ${data.ok ? "ok" : "bad"}"></span>
      <strong>${data.ok ? "Ready" : "Check required"}</strong>
    </div>
    <div class="health-item">
      <span>Embedding</span>
      <b>${embedding.status || "unknown"}</b>
      <small>${embedding.details?.model || ""}</small>
    </div>
    <div class="health-item">
      <span>Chat</span>
      <b>${chat.status || "unknown"}</b>
      <small>${chat.details?.model || ""}</small>
    </div>
  `;
}

async function refreshDocuments() {
  const docs = await api("/documents");
  documentsEl.innerHTML = docs.map(renderDocument).join("");

  document.querySelectorAll(".delete-doc").forEach((button) => {
    button.addEventListener("click", async () => {
      await api(`/documents/${Number(button.dataset.id)}`, { method: "DELETE" });
      await refreshDocuments();
    });
  });

  return docs;
}

function isProcessingDocument(doc) {
  return doc.status !== "ready" && doc.status !== "failed";
}

function resumeActiveDocumentStreams(docs) {
  docs.filter(isProcessingDocument).forEach((doc) => {
    if (activeProgressStreams.has(doc.id)) return;
    const message = getProgressMessage(doc, uploadProgressMarkdown(doc.original_filename, {
      stage: doc.status,
      progress: doc.progress,
      document_id: doc.id,
      md5: doc.md5,
      file_type: doc.file_type,
      token_count: doc.token_count,
      chunk_count: doc.chunk_count,
    }));
    streamDocumentProgress(doc.id, message, doc);
  });
}

function renderDocument(doc) {
  const checked = doc.status === "ready" ? "checked" : "";
  const disabled = doc.status === "ready" ? "" : "disabled";
  const error = doc.error_message ? `<div class="doc-error">${doc.error_message}</div>` : "";
  const actions = `<button type="button" class="delete-doc" data-id="${doc.id}">删除</button>`;

  return `
    <article class="doc-card ${doc.status}">
      <div class="doc-select">
        <input type="checkbox" class="doc-check" value="${doc.id}" ${checked} ${disabled}>
      </div>
      <div class="doc-body">
        <div class="doc-title-row">
          <div class="doc-name" title="${doc.original_filename}">${doc.original_filename}</div>
          ${actions}
        </div>
        <div class="doc-meta">${doc.status} · ${doc.token_count} tokens · ${doc.chunk_count} chunks</div>
        <progress value="${doc.progress}" max="100"></progress>
        <div class="doc-tech">id=${doc.id} · md5=${doc.md5.slice(0, 8)} · type=${doc.file_type}</div>
        ${error}
      </div>
    </article>
  `;
}

async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  appendMessage("user", `上传文件：${file.name}`);
  const pending = getProgressMessage({ original_filename: file.name }, uploadProgressMarkdown(file.name, {
    stage: "uploading",
    progress: 0,
    current_count: 0,
    total_count: 0,
  }));
  try {
    const doc = await api("/documents/upload", { method: "POST", body: formData });
    pending.innerHTML = renderMarkdown(uploadProgressMarkdown(doc.original_filename, {
      stage: doc.status,
      progress: doc.progress,
      current_count: 0,
      total_count: doc.chunk_count,
      document_id: doc.id,
      token_count: doc.token_count,
      chunk_count: doc.chunk_count,
      md5: doc.md5,
      file_type: doc.file_type,
      processed_dir: doc.processed_dir,
    }));
    await refreshDocuments();
    if (isProcessingDocument(doc)) {
      await streamDocumentProgress(doc.id, pending, doc);
    }
  } catch (error) {
    pending.innerHTML = renderMarkdown(`上传请求中断：${file.name}\n\n${error.message}\n\n如果后端已经收到文件，左侧 Documents 会继续显示处理进度。`);
    const docs = await refreshDocuments();
    const matching = docs.find((doc) => doc.original_filename === file.name && doc.status !== "failed");
    if (matching && isProcessingDocument(matching)) {
      await streamDocumentProgress(matching.id, pending, matching);
    }
  }
}

function streamDocumentProgress(documentId, messageEl, doc) {
  if (!window.EventSource) {
    return pollDocumentProgress(documentId, messageEl, doc);
  }
  activeProgressStreams.add(documentId);
  return new Promise((resolve) => {
    const source = new EventSource(`/api/documents/${documentId}/events`);
    let closed = false;

    function finish() {
      if (closed) return;
      closed = true;
      activeProgressStreams.delete(documentId);
      source.close();
      resolve();
    }

    source.addEventListener("progress", async (event) => {
      const progress = JSON.parse(event.data);
      renderProgressMessage(messageEl, documentId, doc, progress);
      await refreshDocuments();
      if (progress.stage === "ready" || progress.stage === "failed" || progress.status === "ready" || progress.status === "failed") {
        finish();
      }
    });

    source.onerror = async () => {
      source.close();
      await pollDocumentProgress(documentId, messageEl, doc);
      finish();
    };
  });
}

async function pollDocumentProgress(documentId, messageEl, doc) {
  activeProgressStreams.add(documentId);
  let done = false;
  while (!done) {
    await sleep(1000);
    const progress = await api(`/documents/${documentId}/progress`);
    renderProgressMessage(messageEl, documentId, doc, progress);
    await refreshDocuments();
    done = progress.stage === "ready" || progress.stage === "failed" || progress.status === "ready" || progress.status === "failed";
  }
  activeProgressStreams.delete(documentId);
}

function renderProgressMessage(messageEl, documentId, doc, progress) {
  rememberProgressMessage(progress.md5 || doc.md5 || doc.original_filename, messageEl);
  messageEl.innerHTML = renderMarkdown(uploadProgressMarkdown(progress.filename || doc.original_filename, {
    ...progress,
    document_id: documentId,
    md5: progress.md5 || doc.md5,
    file_type: progress.file_type || doc.file_type,
    token_count: progress.token_count ?? doc.token_count,
    chunk_count: progress.chunk_count ?? doc.chunk_count,
    processed_dir: progress.processed_dir || doc.processed_dir,
  }));
}

function progressKey(doc) {
  return doc.md5 || doc.original_filename || doc.filename;
}

function rememberProgressMessage(key, messageEl) {
  if (!key || !messageEl) return;
  progressMessages.set(key, messageEl);
}

function getProgressMessage(doc, markdown) {
  const key = progressKey(doc);
  const existing = key ? progressMessages.get(key) : null;
  if (existing && document.body.contains(existing)) {
    existing.innerHTML = renderMarkdown(markdown);
    return existing;
  }
  const message = appendMessage("assistant", markdown);
  rememberProgressMessage(key, message);
  return message;
}

function uploadProgressMarkdown(filename, progress) {
  const pct = progress.progress ?? 0;
  const current = progress.current_count ?? 0;
  const total = progress.total_count ?? 0;
  const stage = progress.stage || "queued";
  const bars = Math.max(0, Math.min(20, Math.round(pct / 5)));
  const bar = "█".repeat(bars) + "░".repeat(20 - bars);
  const statusLine = stage === "ready"
    ? `\n**已完成处理，可以开始询问。**`
    : stage === "failed"
      ? `\n**处理失败，请查看错误信息或重新上传。**`
      : "";
  return [
    `### 文档处理进度`,
    ``,
    `**文件**：${filename}`,
    `**阶段**：${stage}`,
    `**进度**：${pct}%  \`${bar}\``,
    `**Chunk 进度**：${current}/${total}`,
    ``,
    `| 技术项 | 值 |`,
    `|---|---|`,
    `| document_id | ${progress.document_id ?? "-"} |`,
    `| file_type | ${progress.file_type ?? "-"} |`,
    `| md5 | ${(progress.md5 || "-").slice(0, 12)} |`,
    `| token_count | ${progress.token_count ?? "-"} |`,
    `| chunk_count | ${progress.chunk_count ?? "-"} |`,
    `| current_chunk | ${current}/${total} |`,
    `| processed_dir | ${progress.processed_dir || "-"} |`,
    `| progress_transport | SSE / polling fallback |`,
    `| task_queue | Celery |`,
    `| embedding | Ollama qwen3-embedding:8b |`,
    `| vector_store | FAISS |`,
    `| embedding_store | HDF5 gzip compression_opts=1 |`,
    statusLine,
    progress.error_message ? `\n**错误**：${progress.error_message}` : "",
  ].filter(Boolean).join("\n");
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function selectedDocumentIds() {
  return Array.from(document.querySelectorAll(".doc-check:checked")).map((item) => Number(item.value));
}

async function ask(question) {
  appendMessage("user", question);
  const pending = appendMessage("assistant", `<span class="thinking">thinking<span>.</span><span>.</span><span>.</span></span>`, { rawHtml: true });
  const data = await api("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      conversation_id: state.conversationId,
      document_ids: selectedDocumentIds(),
    }),
  });
  state.conversationId = data.conversation_id;
  pending.innerHTML = renderMarkdown(data.answer);
  renderEvidence(data.citations, data.mode);
  await refreshHistory();
}

function renderEvidence(citations, mode) {
  const items = citations || [];
  if (!items.length) {
    evidenceEl.innerHTML = `<p class="muted">本次回答没有返回证据。</p>`;
    return;
  }
  evidenceEl.innerHTML = `
    <div class="evidence-mode">${modeLabel(mode)}</div>
    <div class="evidence-list">
      ${items.map((item) => `
        <article class="evidence-item">
          <strong>${escapeHtml(item.filename || `Document ${item.document_id}`)}</strong>
          <div>${modeLabel(item.mode || mode)}</div>
          ${item.chunk_id ? `<small>chunk ${item.chunk_id}</small>` : ""}
          ${item.score !== undefined ? `<small>score ${Number(item.score).toFixed(4)}</small>` : ""}
        </article>
      `).join("")}
    </div>
  `;
}

function modeLabel(mode) {
  if (mode === "direct_context") return "全文上下文：文档较小，已直接放入模型上下文";
  if (mode === "rag") return "RAG 检索：从文档 chunk 中检索相关证据";
  return mode || "未知模式";
}

async function refreshHistory() {
  const conversations = await api("/conversations");
  historyEl.innerHTML = conversations.length
    ? conversations.map(renderHistoryItem).join("")
    : `<p class="muted">暂无历史记录</p>`;

  historyEl.querySelectorAll(".history-open").forEach((button) => {
    button.addEventListener("click", () => loadConversation(Number(button.dataset.id)));
  });
  historyEl.querySelectorAll(".history-pin").forEach((button) => {
    button.addEventListener("click", async () => {
      await api(`/conversations/${Number(button.dataset.id)}/pin`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_pinned: button.dataset.pinned !== "true" }),
      });
      await refreshHistory();
    });
  });
  historyEl.querySelectorAll(".history-delete").forEach((button) => {
    button.addEventListener("click", async () => {
      await api(`/conversations/${Number(button.dataset.id)}`, { method: "DELETE" });
      if (state.conversationId === Number(button.dataset.id)) {
        state.conversationId = null;
        messagesEl.innerHTML = "";
        evidenceEl.innerHTML = "";
      }
      await refreshHistory();
    });
  });
}

function renderHistoryItem(item) {
  const title = item.last_question || item.title || `Conversation ${item.id}`;
  return `
    <article class="history-item ${item.is_pinned ? "pinned" : ""}">
      <button type="button" class="history-open" data-id="${item.id}">
        <strong>${escapeHtml(title)}</strong>
        <small>${escapeHtml(item.last_answer || "暂无回答")}</small>
      </button>
      <div class="history-actions">
        <button type="button" class="history-pin" data-id="${item.id}" data-pinned="${item.is_pinned}">${item.is_pinned ? "取消置顶" : "置顶"}</button>
        <button type="button" class="history-delete" data-id="${item.id}">删除</button>
      </div>
    </article>
  `;
}

async function loadConversation(conversationId) {
  const conversation = await api(`/conversations/${conversationId}`);
  state.conversationId = conversation.id;
  messagesEl.innerHTML = "";
  conversation.messages.forEach((message) => appendMessage(message.role, message.content));
  const lastAssistant = [...conversation.messages].reverse().find((message) => message.role === "assistant");
  renderEvidence(lastAssistant?.citations || [], lastAssistant?.citations?.[0]?.mode || "");
}

function appendMessage(role, text, options = {}) {
  const div = document.createElement("div");
  div.className = `message ${role}`;
  if (options.rawHtml) {
    div.innerHTML = text;
  } else if (role === "assistant") {
    div.innerHTML = renderMarkdown(text);
  } else {
    div.textContent = text;
  }
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return div;
}

function renderMarkdown(markdown) {
  const escaped = escapeHtml(markdown || "");
  const lines = escaped.split(/\n/);
  const html = [];
  let inList = false;
  let tableBuffer = [];

  function flushList() {
    if (inList) {
      html.push("</ul>");
      inList = false;
    }
  }

  function flushTable() {
    if (!tableBuffer.length) return;
    if (tableBuffer.length >= 2 && /^\s*\|?\s*:?-{3,}:?\s*\|/.test(tableBuffer[1])) {
      const rows = tableBuffer.filter((_, index) => index !== 1).map(parseTableRow);
      const [head, ...body] = rows;
      html.push("<table><thead><tr>");
      head.forEach((cell) => html.push(`<th>${formatInline(cell)}</th>`));
      html.push("</tr></thead><tbody>");
      body.forEach((row) => {
        html.push("<tr>");
        row.forEach((cell) => html.push(`<td>${formatInline(cell)}</td>`));
        html.push("</tr>");
      });
      html.push("</tbody></table>");
    } else {
      tableBuffer.forEach((line) => html.push(`<p>${formatInline(line)}</p>`));
    }
    tableBuffer = [];
  }

  for (const line of lines) {
    if (line.includes("|") && line.trim().startsWith("|")) {
      flushList();
      tableBuffer.push(line);
      continue;
    }
    flushTable();
    if (!line.trim()) {
      flushList();
      continue;
    }
    const heading = line.match(/^(#{1,4})\s+(.+)$/);
    if (heading) {
      flushList();
      const level = heading[1].length;
      html.push(`<h${level}>${formatInline(heading[2])}</h${level}>`);
      continue;
    }
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    if (bullet) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${formatInline(bullet[1])}</li>`);
      continue;
    }
    flushList();
    html.push(`<p>${formatInline(line)}</p>`);
  }
  flushList();
  flushTable();
  return html.join("");
}

function parseTableRow(line) {
  return line.replace(/^\s*\|/, "").replace(/\|\s*$/, "").split("|").map((cell) => cell.trim());
}

function formatInline(text) {
  return text
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/&lt;br&gt;/gi, "<br>");
}

function escapeHtml(text) {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

fileInput.addEventListener("change", async () => {
  for (const file of fileInput.files) await uploadFile(file);
});

dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropzone.classList.add("dragover");
});

dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));

dropzone.addEventListener("drop", async (event) => {
  event.preventDefault();
  dropzone.classList.remove("dragover");
  for (const file of event.dataTransfer.files) await uploadFile(file);
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionEl.value.trim();
  if (!question) return;
  questionEl.value = "";
  try {
    await ask(question);
  } catch (error) {
    appendMessage("assistant", `错误：${error.message}`);
  }
});

function installResize(handle, cssVar, calcWidth) {
  if (!handle) return;
  let dragging = false;
  handle.addEventListener("mousedown", () => {
    dragging = true;
    handle.classList.add("dragging");
    document.body.style.userSelect = "none";
  });
  window.addEventListener("mousemove", (event) => {
    if (!dragging) return;
    document.documentElement.style.setProperty(cssVar, `${calcWidth(event)}px`);
  });
  window.addEventListener("mouseup", () => {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove("dragging");
    document.body.style.userSelect = "";
  });
}

installResize(sidebarResizer, "--sidebar-width", (event) => Math.min(Math.max(event.clientX, 280), 620));
installResize(evidenceResizer, "--evidence-width", (event) => Math.min(Math.max(window.innerWidth - event.clientX, 280), 680));

refreshHealth();
refreshDocuments().then(resumeActiveDocumentStreams);
refreshHistory();
