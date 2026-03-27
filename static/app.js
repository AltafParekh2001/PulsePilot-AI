const STORAGE_KEY = "market-pulse-chatbot-sessions";

const chatFeed = document.getElementById("chat-feed");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const sendButton = document.getElementById("send-button");
const clearButton = document.getElementById("clear-button");
const statusPill = document.getElementById("status-pill");
const chatList = document.getElementById("chat-list");
const chatCount = document.getElementById("chat-count");
const currentChatTitle = document.getElementById("current-chat-title");
const currentChatSubtitle = document.getElementById("current-chat-subtitle");
const newChatButton = document.getElementById("new-chat-button");
const sidebarToggle = document.getElementById("sidebar-toggle");
const sidebarPanel = document.getElementById("sidebar-panel");
const sidebarBackdrop = document.getElementById("sidebar-backdrop");
const sidebarViewToggle = document.getElementById("sidebar-view-toggle");
const desktopSidebarToggle = document.getElementById("desktop-sidebar-toggle");
const layout = document.querySelector(".layout");

const state = {
    chats: [],
    activeChatId: null,
    busy: false,
    fullChatView: false,
};

const URL_PATTERN = /((https?:\/\/|www\.)[^\s<]+)/gi;

function generateChatId() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
        return window.crypto.randomUUID();
    }

    return `chat-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function getNow() {
    return new Date().toISOString();
}

function createChat(title = "New chat") {
    return {
        id: generateChatId(),
        title,
        history: [],
        createdAt: getNow(),
        updatedAt: getNow(),
    };
}

function getActiveChat() {
    return state.chats.find((chat) => chat.id === state.activeChatId) || null;
}

function truncateText(text, length = 60) {
    const cleaned = String(text || "").replace(/\s+/g, " ").trim();
    if (!cleaned) {
        return "";
    }

    return cleaned.length > length ? `${cleaned.slice(0, length - 1)}...` : cleaned;
}

function deriveTitleFromHistory(history) {
    const firstUserMessage = (history || []).find((item) => item.role === "user" && item.content);
    if (!firstUserMessage) {
        return "New chat";
    }

    const cleaned = String(firstUserMessage.content).replace(/\s+/g, " ").trim();
    const lowered = cleaned.toLowerCase();
    if (["hi", "hello", "hey", "yo", "ok", "okay", "hii"].includes(lowered)) {
        return "General Help";
    }

    return truncateText(cleaned, 34);
}

function sortChats() {
    state.chats.sort((a, b) => new Date(b.updatedAt) - new Date(a.updatedAt));
}

function persistChats() {
    localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
            activeChatId: state.activeChatId,
            chats: state.chats,
            fullChatView: state.fullChatView,
        })
    );
}

function ensureActiveChat() {
    if (state.chats.length === 0) {
        const chat = createChat();
        state.chats = [chat];
        state.activeChatId = chat.id;
        persistChats();
        return;
    }

    const activeExists = state.chats.some((chat) => chat.id === state.activeChatId);
    if (!activeExists) {
        state.activeChatId = state.chats[0].id;
        persistChats();
    }
}

function setSidebarOpen(isOpen) {
    sidebarPanel.classList.toggle("open", isOpen);
    sidebarBackdrop.classList.toggle("open", isOpen);
}

function renderViewMode() {
    layout.classList.toggle("full-chat", state.fullChatView);
    sidebarViewToggle.setAttribute("aria-pressed", String(state.fullChatView));
    sidebarViewToggle.textContent = state.fullChatView ? "Exit full view" : "Full chat view";
}

function setFullChatView(isEnabled) {
    if (state.fullChatView === isEnabled) {
        return;
    }

    state.fullChatView = isEnabled;
    setSidebarOpen(false);
    renderViewMode();
    persistChats();
}

function createMessage(role, content) {
    const article = document.createElement("article");
    article.className = `message ${role}`;

    if (role !== "system") {
        const roleLabel = document.createElement("span");
        roleLabel.className = "message-role";
        roleLabel.textContent = role === "assistant" ? "Assistant" : "You";
        article.appendChild(roleLabel);
    }

    const contentBlock = document.createElement("div");
    contentBlock.className = "message-content";
    renderMessageContent(contentBlock, content);
    article.appendChild(contentBlock);

    return article;
}

function normalizeUrl(url) {
    return url.startsWith("http://") || url.startsWith("https://") ? url : `https://${url}`;
}

function appendLinkedText(container, text) {
    let lastIndex = 0;
    URL_PATTERN.lastIndex = 0;

    text.replace(URL_PATTERN, (match, _full, _protocol, offset) => {
        let displayUrl = match;
        let trailingText = "";

        while (/[),.!?]$/.test(displayUrl)) {
            trailingText = displayUrl.slice(-1) + trailingText;
            displayUrl = displayUrl.slice(0, -1);
        }

        if (offset > lastIndex) {
            container.appendChild(document.createTextNode(text.slice(lastIndex, offset)));
        }

        const anchor = document.createElement("a");
        anchor.href = normalizeUrl(displayUrl);
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        anchor.textContent = displayUrl;
        anchor.className = "message-link";
        container.appendChild(anchor);

        if (trailingText) {
            container.appendChild(document.createTextNode(trailingText));
        }

        lastIndex = offset + match.length;
        return match;
    });

    if (lastIndex < text.length) {
        container.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
}

function renderMessageContent(container, content) {
    container.textContent = "";
    const text = String(content || "");
    const lines = text.split("\n");

    lines.forEach((line, index) => {
        appendLinkedText(container, line);
        if (index < lines.length - 1) {
            container.appendChild(document.createElement("br"));
        }
    });
}

function renderChatList() {
    chatList.innerHTML = "";
    chatCount.textContent = String(state.chats.length);

    state.chats.forEach((chat) => {
        const item = document.createElement("div");
        item.className = `chat-list-item${chat.id === state.activeChatId ? " active" : ""}`;
        item.dataset.chatId = chat.id;

        const switchButton = document.createElement("button");
        switchButton.type = "button";
        switchButton.className = "chat-switch";
        switchButton.dataset.action = "switch";
        switchButton.dataset.chatId = chat.id;
        switchButton.setAttribute("aria-label", `Open ${chat.title}`);

        const title = document.createElement("span");
        title.className = "chat-item-title";
        title.textContent = chat.title || "New chat";

        const preview = document.createElement("span");
        preview.className = "chat-item-preview";
        preview.textContent = truncateText(
            chat.history.length ? chat.history[chat.history.length - 1].content : "Empty conversation",
            72
        );

        switchButton.appendChild(title);
        switchButton.appendChild(preview);

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.className = "chat-delete";
        deleteButton.dataset.action = "delete";
        deleteButton.dataset.chatId = chat.id;
        deleteButton.setAttribute("aria-label", `Delete ${chat.title}`);
        deleteButton.textContent = "x";

        item.appendChild(switchButton);
        item.appendChild(deleteButton);
        chatList.appendChild(item);
    });
}

function renderMessages() {
    chatFeed.innerHTML = "";
    const activeChat = getActiveChat();
    const history = activeChat ? activeChat.history : [];

    if (history.length === 0) {
        chatFeed.appendChild(
            createMessage(
                "system",
                "Start the conversation here. Create as many chats as you want from the sidebar."
            )
        );
    } else {
        history.forEach((message) => {
            chatFeed.appendChild(createMessage(message.role, message.content));
        });
    }

    chatFeed.scrollTop = chatFeed.scrollHeight;
}

function renderHeader() {
    const activeChat = getActiveChat();
    currentChatTitle.textContent = activeChat ? activeChat.title : "New chat";
    currentChatSubtitle.textContent = activeChat && activeChat.history.length
        ? `${activeChat.history.length} message${activeChat.history.length === 1 ? "" : "s"} in this conversation`
        : "Start a new conversation and your messages will appear here.";
}

function renderAll() {
    sortChats();
    renderViewMode();
    renderChatList();
    renderHeader();
    renderMessages();
}

function setBusy(isBusy) {
    state.busy = isBusy;
    sendButton.disabled = isBusy;
    clearButton.disabled = isBusy;
    newChatButton.disabled = isBusy;
    messageInput.disabled = isBusy;
    statusPill.textContent = isBusy ? "Thinking" : (window.CHATBOT_CONFIG.tokenReady ? "Ready" : "Needs token");
}

function loadChats() {
    try {
        const rawState = localStorage.getItem(STORAGE_KEY);
        if (!rawState) {
            return;
        }

        const parsedState = JSON.parse(rawState);
        if (!parsedState || !Array.isArray(parsedState.chats)) {
            return;
        }

        state.chats = parsedState.chats
            .filter((chat) => chat && chat.id)
            .map((chat) => ({
                id: chat.id,
                title: chat.title || "New chat",
                history: Array.isArray(chat.history)
                    ? chat.history.filter((item) => item && item.role && item.content)
                    : [],
                createdAt: chat.createdAt || getNow(),
                updatedAt: chat.updatedAt || getNow(),
            }));
        state.activeChatId = parsedState.activeChatId || null;
        state.fullChatView = Boolean(parsedState.fullChatView);
    } catch (error) {
        console.error("Failed to load chats:", error);
    }
}

function createNewChat() {
    if (state.busy) {
        return;
    }

    const chat = createChat();
    state.chats.unshift(chat);
    state.activeChatId = chat.id;
    persistChats();
    renderAll();
    messageInput.focus();
    setSidebarOpen(false);
}

function selectChat(chatId) {
    if (state.busy || state.activeChatId === chatId) {
        return;
    }

    state.activeChatId = chatId;
    persistChats();
    renderAll();
    messageInput.focus();
    setSidebarOpen(false);
}

function deleteChat(chatId) {
    if (state.busy) {
        return;
    }

    state.chats = state.chats.filter((chat) => chat.id !== chatId);

    if (state.chats.length === 0) {
        const replacementChat = createChat();
        state.chats = [replacementChat];
        state.activeChatId = replacementChat.id;
    } else if (state.activeChatId === chatId) {
        state.activeChatId = state.chats[0].id;
    }

    persistChats();
    renderAll();
}

async function sendMessage(chatId, message, historySnapshot) {
    setBusy(true);

    try {
        const response = await fetch("/api/chat/stream", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                message,
                history: historySnapshot,
            }),
        });

        if (!response.ok || !response.body) {
            throw new Error("Unable to start the streaming response.");
        }

        const chat = state.chats.find((item) => item.id === chatId);
        if (!chat) {
            return;
        }

        chat.history.push({ role: "assistant", content: "" });
        chat.updatedAt = getNow();
        persistChats();
        renderAll();

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let completedPayload = null;

        while (true) {
            const { value, done } = await reader.read();
            if (done) {
                break;
            }

            buffer += decoder.decode(value, { stream: true });
            const events = buffer.split("\n\n");
            buffer = events.pop() || "";

            for (const rawEvent of events) {
                const parsedEvent = parseSseEvent(rawEvent);
                if (!parsedEvent) {
                    continue;
                }

                if (parsedEvent.event === "chunk") {
                    const activeAssistant = chat.history[chat.history.length - 1];
                    if (activeAssistant && activeAssistant.role === "assistant") {
                        activeAssistant.content += parsedEvent.data.delta || "";
                        chat.updatedAt = getNow();
                        persistChats();
                        renderAll();
                    }
                }

                if (parsedEvent.event === "done") {
                    completedPayload = parsedEvent.data;
                }

                if (parsedEvent.event === "error") {
                    throw new Error(parsedEvent.data.error || "Streaming failed.");
                }
            }
        }

        if (!completedPayload) {
            throw new Error("The response stream ended unexpectedly.");
        }

        chat.history = completedPayload.history;
        chat.title = completedPayload.title || deriveTitleFromHistory(chat.history);
        chat.updatedAt = getNow();

        if (completedPayload.finish_reason === "length") {
            chat.history.push({
                role: "system",
                content: "The reply may be truncated because the model hit its output limit.",
            });
        }

        persistChats();
        renderAll();
    } catch (error) {
        const chat = state.chats.find((item) => item.id === chatId);
        if (chat) {
            const lastMessage = chat.history[chat.history.length - 1];
            if (lastMessage && lastMessage.role === "assistant" && !lastMessage.content.trim()) {
                chat.history.pop();
            }
            if (!chat.title || chat.title === "Thinking of a title...") {
                chat.title = deriveTitleFromHistory(chat.history);
            }
            chat.history.push({ role: "system", content: error.message });
            chat.updatedAt = getNow();
            persistChats();
            renderAll();
        }
    } finally {
        setBusy(false);
        messageInput.focus();
    }
}

function parseSseEvent(rawEvent) {
    const lines = rawEvent.split("\n");
    let eventName = "message";
    const dataLines = [];

    lines.forEach((line) => {
        if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
        }
        if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
        }
    });

    if (dataLines.length === 0) {
        return null;
    }

    return {
        event: eventName,
        data: JSON.parse(dataLines.join("\n")),
    };
}

chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (state.busy) {
        return;
    }

    const message = messageInput.value.trim();
    if (!message) {
        return;
    }

    const activeChat = getActiveChat();
    if (!activeChat) {
        return;
    }

    activeChat.history.push({ role: "user", content: message });
    if (!activeChat.history.slice(0, -1).some((item) => item.role === "user")) {
        activeChat.title = "Thinking of a title...";
    }
    activeChat.updatedAt = getNow();
    persistChats();
    renderAll();
    messageInput.value = "";

    await sendMessage(activeChat.id, message, activeChat.history.slice(0, -1));
});

messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        chatForm.requestSubmit();
    }
});

clearButton.addEventListener("click", () => {
    if (state.busy) {
        return;
    }

    const activeChat = getActiveChat();
    if (!activeChat) {
        return;
    }

    activeChat.history = [];
    activeChat.title = "New chat";
    activeChat.updatedAt = getNow();
    persistChats();
    renderAll();
    messageInput.focus();
});

newChatButton.addEventListener("click", createNewChat);

chatList.addEventListener("click", (event) => {
    const target = event.target.closest("button[data-action]");
    if (!target) {
        return;
    }

    const { action, chatId } = target.dataset;
    if (action === "switch") {
        selectChat(chatId);
    }
    if (action === "delete") {
        deleteChat(chatId);
    }
});

sidebarToggle.addEventListener("click", () => {
    setSidebarOpen(!sidebarPanel.classList.contains("open"));
});

sidebarViewToggle.addEventListener("click", () => {
    setFullChatView(!state.fullChatView);
});

desktopSidebarToggle.addEventListener("click", () => {
    setFullChatView(false);
});

sidebarBackdrop.addEventListener("click", () => {
    setSidebarOpen(false);
});

window.addEventListener("resize", () => {
    if (window.innerWidth > 980) {
        setSidebarOpen(false);
    }
});

loadChats();
ensureActiveChat();
renderAll();
messageInput.focus();
