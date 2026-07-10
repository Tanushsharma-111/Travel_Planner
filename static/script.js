/**
 * AI Travel Planner — Frontend Script
 * Handles chat UI, AJAX calls to Flask /chat endpoint,
 * typing indicators, auto-scroll, and suggestion chips.
 */

// ── DOM References ────────────────────────────────────────
const chatContainer   = document.getElementById("chatContainer");
const messagesArea    = document.getElementById("messagesArea");
const welcomeScreen   = document.getElementById("welcomeScreen");
const userInput       = document.getElementById("userInput");
const sendBtn         = document.getElementById("sendBtn");
const typingIndicator = document.getElementById("typingIndicator");
const newChatBtn      = document.getElementById("newChatBtn");
const hamburgerBtn    = document.getElementById("hamburgerBtn");
const sidebar         = document.querySelector(".sidebar");

// ── State ─────────────────────────────────────────────────
let isWaiting = false;   // Prevent double-sending while AI is responding


// ══════════════════════════════════════════════════════════
// SEND MESSAGE
// ══════════════════════════════════════════════════════════

/**
 * Main function to send a user message to the Flask backend
 * and display the AI response in the chat window.
 * @param {string} messageText - The message to send
 */
async function sendMessage(messageText) {
  // Validate input
  const text = (messageText || userInput.value).trim();
  if (!text || isWaiting) return;

  // Hide the welcome screen once the first message is sent
  if (welcomeScreen) welcomeScreen.style.display = "none";

  // Clear input and reset height
  userInput.value = "";
  userInput.style.height = "auto";

  // Block further sending while waiting for response
  isWaiting = true;
  sendBtn.disabled = true;

  // 1. Display the user's message bubble
  appendMessage("user", text);

  // 2. Show typing indicator
  showTyping(true);

  try {
    // 3. Call the Flask /chat endpoint via Fetch API
    const response = await fetch("/chat", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ message: text }),
    });

    const data = await response.json();

    // 4. Hide typing indicator
    showTyping(false);

    if (response.ok && data.response) {
      // 5a. Display the AI response
      appendMessage("ai", data.response);
    } else {
      // 5b. Display error if something went wrong
      const errMsg = data.error || "Something went wrong. Please try again.";
      appendMessage("ai", `⚠️ ${errMsg}`, true);
    }

  } catch (networkError) {
    // Network failure (server not running, etc.)
    showTyping(false);
    appendMessage(
      "ai",
      "⚠️ Could not reach the server. Please make sure the Flask app is running.",
      true
    );
    console.error("Network error:", networkError);
  }

  // Re-enable sending
  isWaiting = false;
  sendBtn.disabled = false;
  userInput.focus();
}


// ══════════════════════════════════════════════════════════
// DOM HELPERS
// ══════════════════════════════════════════════════════════

/**
 * Create and append a chat bubble to the messages area.
 * @param {"user"|"ai"} role     - Who sent the message
 * @param {string}      text     - Message content
 * @param {boolean}     isError  - Apply error styling if true
 */
function appendMessage(role, text, isError = false) {
  const row = document.createElement("div");
  row.classList.add("message-row", role);

  // Avatar emoji
  const avatar = document.createElement("div");
  avatar.classList.add("avatar", role === "user" ? "user-avatar" : "ai-avatar");
  avatar.textContent = role === "user" ? "👤" : "🤖";

  // Message bubble
  const bubble = document.createElement("div");
  bubble.classList.add("bubble");
  if (isError) bubble.classList.add("error-bubble");

  // Render text — preserve newlines and basic formatting
  bubble.textContent = text;

  row.appendChild(avatar);
  row.appendChild(bubble);
  messagesArea.appendChild(row);

  // Auto-scroll to the latest message
  scrollToBottom();
}


/**
 * Show or hide the typing indicator.
 * @param {boolean} visible
 */
function showTyping(visible) {
  typingIndicator.style.display = visible ? "flex" : "none";
  if (visible) scrollToBottom();
}


/**
 * Smoothly scroll the chat container to the very bottom.
 */
function scrollToBottom() {
  requestAnimationFrame(() => {
    chatContainer.scrollTop = chatContainer.scrollHeight;
  });
}


// ══════════════════════════════════════════════════════════
// AUTO-RESIZE TEXTAREA
// ══════════════════════════════════════════════════════════

/**
 * Auto-grow the textarea as the user types multiple lines.
 */
userInput.addEventListener("input", () => {
  userInput.style.height = "auto";
  userInput.style.height = Math.min(userInput.scrollHeight, 140) + "px";
});


// ══════════════════════════════════════════════════════════
// KEYBOARD & BUTTON EVENTS
// ══════════════════════════════════════════════════════════

/**
 * Send on Enter key (Shift+Enter = new line).
 */
userInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
});

/**
 * Send button click.
 */
sendBtn.addEventListener("click", () => sendMessage());


// ══════════════════════════════════════════════════════════
// SUGGESTION CHIPS
// ══════════════════════════════════════════════════════════

/**
 * When a suggestion chip is clicked, send that preset message directly.
 */
document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    const msg = chip.getAttribute("data-msg");
    if (msg) sendMessage(msg);
  });
});


// ══════════════════════════════════════════════════════════
// NEW CHAT / RESET
// ══════════════════════════════════════════════════════════

/**
 * Clear the chat window and reset the conversation on the server.
 */
newChatBtn.addEventListener("click", async () => {
  // Clear messages from the DOM
  messagesArea.innerHTML = "";

  // Show the welcome screen again
  if (welcomeScreen) welcomeScreen.style.display = "flex";

  // Reset conversation history on the Flask backend
  try {
    await fetch("/reset", { method: "POST" });
  } catch (e) {
    console.warn("Could not reset session:", e);
  }

  userInput.focus();
});


// ══════════════════════════════════════════════════════════
// MOBILE SIDEBAR TOGGLE
// ══════════════════════════════════════════════════════════

/**
 * Toggle the sidebar on small screens via hamburger button.
 */
hamburgerBtn.addEventListener("click", () => {
  sidebar.classList.toggle("open");
});

/**
 * Close sidebar when clicking outside it on mobile.
 */
document.addEventListener("click", (e) => {
  if (
    sidebar.classList.contains("open") &&
    !sidebar.contains(e.target) &&
    e.target !== hamburgerBtn
  ) {
    sidebar.classList.remove("open");
  }
});


// ══════════════════════════════════════════════════════════
// INIT
// ══════════════════════════════════════════════════════════

// Focus the input field on page load
window.addEventListener("load", () => {
  userInput.focus();
});
