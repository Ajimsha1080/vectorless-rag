const uploadForm = document.querySelector("#uploadForm");
const askForm = document.querySelector("#askForm");
const pdfFile = document.querySelector("#pdfFile");
const fileLabel = document.querySelector("#fileLabel");
const docIdInput = document.querySelector("#docId");
const queryInput = document.querySelector("#query");
const statusEl = document.querySelector("#status");
const answerEl = document.querySelector("#answer");
const sectionsEl = document.querySelector("#sections");
const thinkingEl = document.querySelector("#thinking");
const copyButton = document.querySelector("#copyAnswer");

function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
}

async function parseResponse(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.detail || "Request failed");
  }
  return body;
}

async function checkCredentials() {
  try {
    await fetch("/api/credentials").then(parseResponse);
  } catch (error) {
    setStatus(error.message, true);
  }
}

pdfFile.addEventListener("change", () => {
  fileLabel.textContent = pdfFile.files[0]?.name || "Choose PDF";
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = pdfFile.files[0];
  if (!file) {
    setStatus("Choose a PDF first", true);
    return;
  }

  const form = new FormData();
  form.append("file", file);

  setStatus("Uploading...");
  uploadForm.querySelector("button").disabled = true;

  try {
    const data = await fetch("/api/documents", {
      method: "POST",
      body: form,
    }).then(parseResponse);

    docIdInput.value = data.doc_id;
    setStatus("Document ready");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    uploadForm.querySelector("button").disabled = false;
  }
});

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const query = queryInput.value.trim();
  const doc_id = docIdInput.value.trim();
  if (!doc_id || !query) {
    setStatus("Add document ID and question", true);
    return;
  }

  setStatus("Thinking...");
  answerEl.textContent = "Retrieving relevant sections and generating an answer...";
  answerEl.classList.add("empty");
  askForm.querySelector("button").disabled = true;

  try {
    const data = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, doc_id }),
    }).then(parseResponse);

    answerEl.textContent = data.answer || "No answer returned.";
    answerEl.classList.remove("empty");
    thinkingEl.textContent = data.thinking || "No retrieval rationale returned.";
    thinkingEl.classList.remove("muted");

    sectionsEl.innerHTML = "";
    if (!data.sections?.length) {
      sectionsEl.innerHTML = '<p class="muted">No sections returned.</p>';
    } else {
      for (const section of data.sections) {
        const item = document.createElement("article");
        item.className = "section-item";
        item.innerHTML = `
          <strong>${section.title || "Untitled"}</strong>
          <span>${section.node_id || "unknown"} · page ${section.page_index ?? "N/A"}</span>
        `;
        sectionsEl.appendChild(item);
      }
    }

    setStatus("Answer ready");
  } catch (error) {
    answerEl.textContent = "";
    setStatus(error.message, true);
  } finally {
    askForm.querySelector("button").disabled = false;
  }
});

copyButton.addEventListener("click", async () => {
  await navigator.clipboard.writeText(answerEl.textContent || "");
  setStatus("Copied answer");
});

checkCredentials();
