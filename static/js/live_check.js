// Live check for the registration pages: as soon as a complete student ID or
// faculty email has been typed, ask the server whether it is already registered
// and show the answer under the box. The server also checks on submit, so this
// script is a convenience and nothing depends on it.
(function () {
  const input = document.querySelector("[data-check-url]");
  if (!input) return;

  const url = input.dataset.checkUrl;
  const kind = input.dataset.checkKind;
  const domain = (input.dataset.checkDomain || "").toLowerCase();
  let timer = null;
  let latestRequest = 0;

  // The place where the live message appears, right under the box.
  const feedback = document.createElement("div");
  feedback.className = "text-danger small";
  feedback.setAttribute("aria-live", "polite");
  input.insertAdjacentElement("afterend", feedback);

  // Only ask when what has been typed could be a finished ID or email.
  function looksComplete(value) {
    if (kind === "student") {
      return /^[0-9]{8}$/.test(value);
    }
    const text = value.toLowerCase();
    return !text.includes(" ") && text.length > domain.length + 1 && text.endsWith("@" + domain);
  }

  function clearLiveMessage() {
    feedback.textContent = "";
    input.classList.remove("is-invalid");
  }

  // Messages the server drew when the form was submitted are out of date as soon
  // as the person starts typing again.
  function clearServerMessages() {
    const wrapper = input.closest(".mb-3");
    if (wrapper) {
      wrapper.querySelectorAll(".field-error").forEach(function (element) {
        element.remove();
      });
    }
  }

  async function check() {
    const value = input.value.trim();
    if (!looksComplete(value)) {
      clearLiveMessage();
      return;
    }
    const thisRequest = ++latestRequest;
    try {
      const query = new URLSearchParams({ kind: kind, value: value });
      const response = await fetch(url + "?" + query.toString(), {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!response.ok) return;
      const data = await response.json();
      if (thisRequest !== latestRequest) return; // a newer check has started
      if (data.message) {
        feedback.textContent = data.message; // textContent, never innerHTML
        input.classList.add("is-invalid");
      } else {
        clearLiveMessage();
      }
    } catch (error) {
      // Ignore. The server checks again on submit.
    }
  }

  input.addEventListener("input", function () {
    latestRequest++; // invalidate responses for the previous input
    clearLiveMessage();
    clearServerMessages();
    clearTimeout(timer);
    timer = setTimeout(check, 400); // wait until typing pauses
  });
  input.addEventListener("blur", check);
})();
