"use strict";

// Stable session id for this browser, so /chat history and /draft-email
// refer to the same conversation.
function getSessionId() {
  let sessionId = window.localStorage.getItem("assistant-session-id");
  if (!sessionId) {
    sessionId =
      window.crypto && window.crypto.randomUUID
        ? "web-" + window.crypto.randomUUID().slice(0, 8)
        : "web-" + Date.now().toString(36);
    window.localStorage.setItem("assistant-session-id", sessionId);
  }
  return sessionId;
}

const sessionId = getSessionId();

const messageList = document.getElementById("message-list");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");
const fileInput = document.getElementById("file-input");
const fileName = document.getElementById("file-name");
const uploadButton = document.getElementById("upload-button");
const uploadStatus = document.getElementById("upload-status");
const toneSelect = document.getElementById("tone-select");
const draftButton = document.getElementById("draft-button");
const draftPanel = document.getElementById("draft-panel");
const draftSubject = document.getElementById("draft-subject");
const draftBody = document.getElementById("draft-body");
const copyDraftButton = document.getElementById("copy-draft-button");
const copyStatus = document.getElementById("copy-status");
const loading = document.getElementById("loading");
const loadingText = document.getElementById("loading-text");
const errorBanner = document.getElementById("error-banner");
const errorMessage = document.getElementById("error-message");

document.getElementById("session-id").textContent = sessionId;

function showError(message) {
  errorMessage.textContent = message;
  errorBanner.hidden = false;
}

function hideError() {
  errorBanner.hidden = true;
}

document.getElementById("error-close").addEventListener("click", hideError);

function setLoading(isLoading, text) {
  loading.hidden = !isLoading;
  if (text) loadingText.textContent = text;
  sendButton.disabled = isLoading;
  draftButton.disabled = isLoading;
  uploadButton.disabled = isLoading || !fileInput.files.length;
}

// All message text is rendered with textContent / createElement, never
// innerHTML, so user or assistant text cannot inject HTML.
function addMessage(role, text, sources, toolCalls) {
  const article = document.createElement("article");
  article.className = "message " + role;

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const paragraph = document.createElement("p");
  paragraph.className = "message-text";
  paragraph.textContent = text;
  bubble.appendChild(paragraph);

  if (sources && sources.length) {
    const sourcesDiv = document.createElement("div");
    sourcesDiv.className = "sources";
    const heading = document.createElement("strong");
    heading.textContent = "Sources";
    sourcesDiv.appendChild(heading);
    const list = document.createElement("ul");
    sources.forEach(function (source) {
      const item = document.createElement("li");
      item.textContent = source.file + " — page " + source.page;
      list.appendChild(item);
    });
    sourcesDiv.appendChild(list);
    bubble.appendChild(sourcesDiv);
  }

  if (toolCalls && toolCalls.length) {
    const details = document.createElement("details");
    details.className = "how";
    const summary = document.createElement("summary");
    summary.textContent = "How I got this";
    details.appendChild(summary);
    const list = document.createElement("ul");
    toolCalls.forEach(function (call) {
      const item = document.createElement("li");
      const code = document.createElement("code");
      const args = Object.keys(call.arguments || {})
        .map(function (key) { return key + "=" + call.arguments[key]; })
        .join(", ");
      code.textContent = call.name + "(" + args + ")";
      item.appendChild(code);
      item.appendChild(
        document.createTextNode(" — " + call.result_summary)
      );
      list.appendChild(item);
    });
    details.appendChild(list);
    bubble.appendChild(details);
  }

  article.appendChild(bubble);
  messageList.appendChild(article);
  messageList.scrollTop = messageList.scrollHeight;
  return article;
}

async function readError(response, fallback) {
  try {
    const data = await response.json();
    if (data && typeof data.detail === "string") return data.detail;
  } catch (error) {
    // Response was not JSON; use the friendly fallback below.
  }
  return fallback;
}

async function sendMessage(text) {
  const message = text.trim();
  if (!message) return;
  hideError();
  addMessage("user", message);
  messageInput.value = "";
  setLoading(true, "Thinking...");
  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: message, session_id: sessionId }),
    });
    if (!response.ok) {
      throw new Error(
        await readError(response, "Sorry, something went wrong. Please try again.")
      );
    }
    const data = await response.json();
    addMessage("assistant", data.answer, data.sources, data.tool_calls);
  } catch (error) {
    showError(
      error instanceof TypeError
        ? "Could not reach the assistant. Is the server running on port 8000?"
        : error.message
    );
  } finally {
    setLoading(false);
    messageInput.focus();
  }
}

chatForm.addEventListener("submit", function (event) {
  event.preventDefault();
  sendMessage(messageInput.value);
});

document.querySelectorAll(".chip").forEach(function (chip) {
  chip.addEventListener("click", function () {
    sendMessage(chip.dataset.question);
  });
});

fileInput.addEventListener("change", function () {
  const file = fileInput.files[0];
  fileName.textContent = file ? file.name : "No file chosen (PDF or Word)";
  uploadButton.disabled = !file;
  uploadStatus.textContent = "";
});

uploadButton.addEventListener("click", async function () {
  const file = fileInput.files[0];
  if (!file) return;
  hideError();
  uploadStatus.textContent = "";
  setLoading(true, "Uploading " + file.name + "...");
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch("/documents", {
      method: "POST",
      body: formData,
    });
    if (response.status === 415) {
      throw new Error("That file type is not supported. Please upload a PDF or Word (.docx) file.");
    }
    if (!response.ok) {
      throw new Error(
        await readError(response, "Upload failed. Please try again.")
      );
    }
    const data = await response.json();
    uploadStatus.textContent =
      "Uploaded " + file.name + " (" + data.chunks + " chunks). Now ask a question about it.";
    addMessage(
      "assistant",
      "Uploaded " + file.name + " successfully. Ask me a question about it."
    );
  } catch (error) {
    showError(
      error instanceof TypeError
        ? "Could not reach the assistant. Is the server running on port 8000?"
        : error.message
    );
  } finally {
    setLoading(false);
  }
});

draftButton.addEventListener("click", async function () {
  hideError();
  copyStatus.textContent = "";
  setLoading(true, "Drafting email...");
  try {
    const response = await fetch("/draft-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, tone: toneSelect.value }),
    });
    if (response.status === 404) {
      throw new Error("No conversation yet. Ask a question first, then draft the email.");
    }
    if (!response.ok) {
      throw new Error(
        await readError(response, "Could not create the draft. Please try again.")
      );
    }
    const data = await response.json();
    draftSubject.value = data.subject;
    draftBody.value = data.body;
    draftPanel.hidden = false;
    draftPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    showError(
      error instanceof TypeError
        ? "Could not reach the assistant. Is the server running on port 8000?"
        : error.message
    );
  } finally {
    setLoading(false);
  }
});

copyDraftButton.addEventListener("click", async function () {
  const text = "Subject: " + draftSubject.value + "\n\n" + draftBody.value;
  try {
    await navigator.clipboard.writeText(text);
    copyStatus.textContent = "Copied.";
  } catch (error) {
    draftBody.select();
    copyStatus.textContent = "Press Ctrl+C to copy.";
  }
});
