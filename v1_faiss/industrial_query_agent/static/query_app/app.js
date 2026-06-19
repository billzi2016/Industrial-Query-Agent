const state = { conversationId: null };

const healthEl = document.querySelector("#health");
const documentsEl = document.querySelector("#documents");
const evidenceEl = document.querySelector("#evidence");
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
}

function renderDocument(doc) {
  const checked = doc.status === "ready" ? "checked" : "";
  const disabled = doc.status === "ready" ? "" : "disabled";
  const error = doc.error_message ? `<div class="doc-error">${doc.error_message}</div>` : "";
  const actions = doc.status === "failed"
    ? `<button type="button" class="delete-doc" data-id="${doc.id}">删除失败记录</button>`
    : "";

  return `
    <article class="doc-card ${doc.status}">
      <div class="doc-select">
        <input type="checkbox" class="doc-check" value="${doc.id}" ${checked} ${disabled}>
      </div>
      <div class="doc-body">
        <div class="doc-name" title="${doc.original_filename}">${doc.original_filename}</div>
        <div class="doc-meta">${doc.status} · ${doc.token_count} tokens · ${doc.chunk_count} chunks</div>
        <progress value="${doc.progress}" max="100"></progress>
        ${error}
        <div class="doc-actions">${actions}</div>
      </div>
    </article>
  `;
}

async function uploadFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  appendMessage("user", `上传文件：${file.name}`);
  const pending = appendMessage("assistant", `正在上传并处理：${file.name}\n请等待，PDF 解析和 embedding 可能需要一些时间。`);
  try {
    const doc = await api("/documents/upload", { method: "POST", body: formData });
    pending.textContent = `处理完成：${doc.original_filename}\n状态：${doc.status}\nchunk：${doc.chunk_count}`;
    await refreshDocuments();
  } catch (error) {
    pending.innerHTML = renderMarkdown(`上传或处理失败：${file.name}\n\n${error.message}`);
    await refreshDocuments();
  }
}

function selectedDocumentIds() {
  return Array.from(document.querySelectorAll(".doc-check:checked")).map((item) => Number(item.value));
}

async function ask(question) {
  appendMessage("user", question);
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
  appendMessage("assistant", data.answer);
  evidenceEl.innerHTML = `<pre>${JSON.stringify(data.citations, null, 2)}</pre><p>mode: ${data.mode}</p>`;
}

function appendMessage(role, text) {
  const div = document.createElement("div");
  div.className = `message ${role}`;
  if (role === "assistant") {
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
refreshDocuments();
