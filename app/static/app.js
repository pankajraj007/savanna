const form = document.querySelector("#question-form");
const taskField = document.querySelector("#task");
const urlField = document.querySelector("#start-url");
const askButton = document.querySelector("#ask-button");
const buttonLabel = document.querySelector(".button-label");
const responsePanel = document.querySelector("#response-panel");
const responseState = document.querySelector("#response-state");
const responseError = document.querySelector("#response-error");
const answer = document.querySelector("#answer");

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const task = taskField.value.trim();
  if (!task) {
    taskField.focus();
    return;
  }

  responsePanel.hidden = false;
  responseError.hidden = true;
  answer.textContent = "";
  responseState.textContent = "Thinking…";
  askButton.disabled = true;
  buttonLabel.textContent = "Working…";

  const payload = { task };
  const startUrl = urlField.value.trim();
  if (startUrl) payload.start_url = startUrl;

  try {
    const response = await fetch("/agent/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const data = await response.json();
      const detail = typeof data.detail === "string" ? data.detail : "The agent could not complete your request.";
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let completed = false;

    const handleEvent = (eventText) => {
      const dataLine = eventText.split("\n").find((line) => line.startsWith("data: "));
      if (!dataLine) return;
      const event = JSON.parse(dataLine.slice(6));
      if (event.type === "token") {
        answer.textContent += event.text;
        responseState.textContent = "Writing…";
      } else if (event.type === "done") {
        completed = true;
        responseState.textContent = answer.textContent ? "Complete" : "No answer returned";
      } else if (event.type === "error") {
        throw new Error(event.detail || "The agent could not complete your request.");
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const events = buffer.split("\n\n");
      buffer = events.pop() || "";
      for (const eventText of events) handleEvent(eventText);
      if (done) break;
    }
    if (buffer.trim()) handleEvent(buffer);
    if (!completed) throw new Error("The connection ended before the agent finished.");
  } catch (error) {
    responseState.textContent = "Unable to answer";
    responseError.textContent = error instanceof Error ? error.message : "A network error occurred. Please try again.";
    responseError.hidden = false;
  } finally {
    askButton.disabled = false;
    buttonLabel.textContent = "Ask Savanna";
    responsePanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
});
