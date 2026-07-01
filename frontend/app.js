// --- FIREBASE CONFIGURATION ---
// Paste your Firebase web configuration credentials here:
const firebaseConfig = {
    apiKey: "PASTE_YOUR_FIREBASE_API_KEY_HERE",
    authDomain: "PASTE_YOUR_FIREBASE_AUTH_DOMAIN_HERE",
    projectId: "PASTE_YOUR_FIREBASE_PROJECT_ID_HERE",
    storageBucket: "PASTE_YOUR_FIREBASE_STORAGE_BUCKET_HERE",
    messagingSenderId: "PASTE_YOUR_FIREBASE_MESSAGING_SENDER_ID_HERE",
    appId: "PASTE_YOUR_FIREBASE_APP_ID_HERE",
    measurementId: "PASTE_YOUR_FIREBASE_MEASUREMENT_ID_HERE"
};

// --- BACKEND API BASE ---
const API_BASE = "http://localhost:8000/api/v1";

// --- IMPORTS & INITIALIZATION ---
const {
    initializeApp, getAuth, GoogleAuthProvider, signInWithPopup, 
    createUserWithEmailAndPassword, signInWithEmailAndPassword, 
    onAuthStateChanged, signOut, updateProfile
} = window.firebaseAppImports;

const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const googleProvider = new GoogleAuthProvider();

// --- STATE MANAGEMENT ---
let currentUserToken = null;
let currentWorkspaces = [];
let activeWorkspaceId = null;
let activeChatSessionId = null;
let isSignupMode = false;
let flashcards = [];
let currentFlashcardIdx = 0;

// --- DOM ELEMENTS ---
const landingView = document.getElementById("landing-view");
const appView = document.getElementById("app-view");
const authModalOverlay = document.getElementById("auth-modal-overlay");
const authForm = document.getElementById("auth-form");
const authErrorMsg = document.getElementById("auth-error-msg");
const authModalTitle = document.getElementById("auth-modal-title");
const authModalSubtitle = document.getElementById("auth-modal-subtitle");
const authToggleLabel = document.getElementById("auth-toggle-label");
const authToggleLink = document.getElementById("auth-toggle-link");
const btnAuthSubmit = document.getElementById("btn-auth-submit");
const groupName = document.getElementById("group-signup-name");
const groupConfirm = document.getElementById("group-signup-confirm");

const workspacesList = document.getElementById("workspaces-list");
const activeWorkspaceTitle = document.getElementById("active-workspace-title");
const workspaceTabs = document.getElementById("workspace-tabs");
const emptyWorkspaceView = document.getElementById("empty-workspace-view");
const workspaceView = document.getElementById("workspace-view");
const digitToolView = document.getElementById("digit-tool-view");

const documentsList = document.getElementById("documents-list");
const fileInput = document.getElementById("fileInput");
const dropZone = document.getElementById("drop-zone");
const uploadProgressContainer = document.getElementById("upload-progress-container");
const uploadFilename = document.getElementById("upload-filename");
const uploadPercentage = document.getElementById("upload-percentage");
const uploadProgressFill = document.getElementById("upload-progress-fill");

const chatForm = document.getElementById("chat-form");
const chatInput = document.getElementById("chat-input");
const chatMessagesContainer = document.getElementById("chat-messages-container");
const chatSessionsSelect = document.getElementById("chat-sessions-select");
const btnNewChat = document.getElementById("btn-new-chat");
const streamCitations = document.getElementById("stream-citations");

// --- FIREBASE AUTHENTICATION TRIGGER ---
onAuthStateChanged(auth, async (user) => {
    if (user) {
        try {
            currentUserToken = await user.getIdToken();
            
            // Sync user details with local Postgres Database
            const res = await fetch(`${API_BASE}/auth/sync`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${currentUserToken}`
                }
            });
            const dbUser = await res.json();
            
            // Set User Details
            document.getElementById("user-name").textContent = dbUser.display_name || "Study Partner";
            document.getElementById("user-email").textContent = dbUser.email;
            document.getElementById("user-avatar").textContent = (dbUser.display_name || dbUser.email || "U").charAt(0).toUpperCase();
            
            // Toggle view to App
            landingView.style.display = "none";
            appView.style.display = "grid";
            closeAuthModal();
            
            // Fetch Workspaces
            await loadWorkspaces();
            
        } catch (error) {
            console.error("Login sync failed:", error);
            handleLogout();
        }
    } else {
        currentUserToken = null;
        landingView.style.display = "flex";
        appView.style.display = "none";
    }
});

// --- AUTH INTERACTIONS ---
window.openAuthModal = (signup = false) => {
    isSignupMode = signup;
    authErrorMsg.style.display = "none";
    authForm.reset();
    toggleAuthUI();
    authModalOverlay.classList.add("active");
};

window.closeAuthModal = () => {
    authModalOverlay.classList.remove("active");
};

function toggleAuthUI() {
    if (isSignupMode) {
        authModalTitle.textContent = "Create Account";
        authModalSubtitle.textContent = "Sign up to begin grouping study notes";
        btnAuthSubmit.textContent = "Sign Up";
        authToggleLabel.textContent = "Already have an account?";
        authToggleLink.textContent = "Sign In";
        groupName.style.display = "flex";
        groupConfirm.style.display = "flex";
        document.getElementById("auth-name").required = true;
        document.getElementById("auth-confirm").required = true;
    } else {
        authModalTitle.textContent = "Welcome Back";
        authModalSubtitle.textContent = "Sign in to sync your study workspaces";
        btnAuthSubmit.textContent = "Sign In";
        authToggleLabel.textContent = "Don't have an account?";
        authToggleLink.textContent = "Sign Up";
        groupName.style.display = "none";
        groupConfirm.style.display = "none";
        document.getElementById("auth-name").required = false;
        document.getElementById("auth-confirm").required = false;
    }
}

window.toggleAuthMode = () => {
    isSignupMode = !isSignupMode;
    toggleAuthUI();
};

document.getElementById("btn-google-login").addEventListener("click", async () => {
    try {
        await signInWithPopup(auth, googleProvider);
    } catch (error) {
        showAuthError(error.message);
    }
});

authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("auth-email").value;
    const password = document.getElementById("auth-password").value;
    
    try {
        if (isSignupMode) {
            const name = document.getElementById("auth-name").value;
            const confirm = document.getElementById("auth-confirm").value;
            
            if (password !== confirm) {
                showAuthError("Passwords do not match.");
                return;
            }
            
            const cred = await createUserWithEmailAndPassword(auth, email, password);
            await updateProfile(cred.user, { displayName: name });
        } else {
            await signInWithEmailAndPassword(auth, email, password);
        }
    } catch (error) {
        showAuthError(error.message);
    }
});

document.getElementById("btn-logout").addEventListener("click", handleLogout);

function handleLogout() {
    signOut(auth);
    currentUserToken = null;
    activeWorkspaceId = null;
    activeChatSessionId = null;
    appView.style.display = "none";
    landingView.style.display = "flex";
}

function showAuthError(msg) {
    authErrorMsg.textContent = msg.replace("Firebase: ", "");
    authErrorMsg.style.display = "block";
}

// --- WORKSPACE MANAGEMENT ---
async function loadWorkspaces() {
    try {
        const res = await fetch(`${API_BASE}/workspaces/`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        currentWorkspaces = await res.json();
        renderWorkspaces();
    } catch (error) {
        console.error("Error fetching workspaces:", error);
    }
}

function renderWorkspaces() {
    workspacesList.innerHTML = "";
    if (currentWorkspaces.length === 0) {
        workspacesList.innerHTML = `<li class="empty-list" style="text-align:left; padding:10px 0;">No workspaces yet.</li>`;
        return;
    }
    
    currentWorkspaces.forEach(ws => {
        const li = document.createElement("li");
        li.dataset.id = ws.id;
        li.className = activeWorkspaceId === ws.id ? "active" : "";
        li.innerHTML = `
            <span><i class="fa-solid fa-folder-open" style="margin-right: 8px;"></i> ${ws.name}</span>
            <button class="btn-delete-item" onclick="deleteWorkspace(${ws.id}, event)">
                <i class="fa-solid fa-trash-can"></i>
            </button>
        `;
        li.addEventListener("click", () => selectWorkspace(ws));
        workspacesList.appendChild(li);
    });
}

window.openCreateWorkspaceModal = () => {
    document.getElementById("workspace-modal").classList.add("active");
};

window.closeCreateWorkspaceModal = () => {
    document.getElementById("workspace-modal").classList.remove("active");
    document.getElementById("create-workspace-form").reset();
};

document.getElementById("create-workspace-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = document.getElementById("new-workspace-name").value;
    
    try {
        const res = await fetch(`${API_BASE}/workspaces/`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${currentUserToken}`
            },
            body: JSON.stringify({ name })
        });
        const ws = await res.json();
        closeCreateWorkspaceModal();
        await loadWorkspaces();
        selectWorkspace(ws);
    } catch (error) {
        console.error("Workspace creation failed:", error);
    }
});

window.deleteWorkspace = async (id, event) => {
    event.stopPropagation();
    if (!confirm("Are you sure you want to delete this workspace and all associated files/chat logs?")) return;
    
    try {
        await fetch(`${API_BASE}/workspaces/${id}`, {
            method: "DELETE",
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        if (activeWorkspaceId === id) {
            activeWorkspaceId = null;
            activeChatSessionId = null;
            workspaceView.style.display = "none";
            workspaceTabs.style.display = "none";
            emptyWorkspaceView.style.display = "flex";
            activeWorkspaceTitle.textContent = "Select a Workspace";
        }
        await loadWorkspaces();
    } catch (error) {
        console.error("Workspace deletion failed:", error);
    }
};

async function selectWorkspace(ws) {
    activeWorkspaceId = ws.id;
    activeChatSessionId = null;
    switchMainView("workspace");
    
    activeWorkspaceTitle.textContent = ws.name;
    document.getElementById("tab-digit-tool").classList.remove("active");
    workspaceTabs.style.display = "flex";
    emptyWorkspaceView.style.display = "none";
    workspaceView.style.display = "block";
    
    renderWorkspaces(); // Refresh active highlights
    
    // Switch to Chat tab by default
    switchWorkspaceTab("chat");
    
    // Load documents list & chat sessions
    await loadDocuments();
    await loadChatSessions();
    resetChatPanel();
}

function switchMainView(view) {
    if (view === "digit-tool") {
        workspaceView.style.display = "none";
        emptyWorkspaceView.style.display = "none";
        workspaceTabs.style.display = "none";
        digitToolView.style.display = "block";
        document.getElementById("tab-digit-tool").classList.add("active");
        activeWorkspaceTitle.textContent = "Handwritten Digit Recognizer";
    } else {
        digitToolView.style.display = "none";
        document.getElementById("tab-digit-tool").classList.remove("active");
    }
}

window.switchMainView = switchMainView;

// --- TAB SWITCHER ---
window.switchWorkspaceTab = (tabName) => {
    // Toggles button highlights
    document.querySelectorAll(".tab-btn").forEach(btn => {
        btn.classList.remove("active");
        if (btn.outerHTML.includes(tabName)) btn.classList.add("active");
    });
    
    // Toggles view panes
    document.querySelectorAll(".tab-pane").forEach(pane => {
        pane.classList.remove("active");
    });
    document.getElementById(`tab-content-${tabName}`).classList.add("active");
    
    // Tab-specific load triggers
    if (tabName === "notes") loadNotes();
    if (tabName === "flashcards") loadFlashcards();
    if (tabName === "quiz") loadQuiz();
};

// --- FILE UPLOADS & INGESTION ---
async function loadDocuments() {
    try {
        const res = await fetch(`${API_BASE}/documents/workspace/${activeWorkspaceId}`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        const docs = await res.json();
        renderDocuments(docs);
    } catch (error) {
        console.error("Failed to load documents:", error);
    }
}

function renderDocuments(docs) {
    documentsList.innerHTML = "";
    if (docs.length === 0) {
        documentsList.innerHTML = `<li class="empty-list">No documents uploaded yet</li>`;
        return;
    }
    
    docs.forEach(doc => {
        const li = document.createElement("li");
        li.innerHTML = `
            <div class="doc-name-container">
                <i class="fa-regular fa-file-lines" style="color: var(--accent-blue);"></i>
                <span title="${doc.name}">${doc.name}</span>
            </div>
            <button class="btn-delete-doc" onclick="deleteDocument(${doc.id}, event)" title="Delete Document">
                <i class="fa-solid fa-trash-can"></i>
            </button>
        `;
        documentsList.appendChild(li);
    });
}

// Drag & Drop
dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
});
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));
dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length) handleFileUpload(e.dataTransfer.files[0]);
});
fileInput.addEventListener("change", (e) => {
    if (e.target.files.length) handleFileUpload(e.target.files[0]);
});

function handleFileUpload(file) {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("workspace_id", activeWorkspaceId);
    
    uploadFilename.textContent = file.name;
    uploadPercentage.textContent = "0%";
    uploadProgressFill.style.width = "0%";
    uploadProgressContainer.style.display = "block";
    
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/documents/upload`, true);
    xhr.setRequestHeader("Authorization", `Bearer ${currentUserToken}`);
    
    xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) {
            const percent = Math.round((e.loaded / e.total) * 100);
            uploadPercentage.textContent = `${percent}%`;
            uploadProgressFill.style.width = `${percent}%`;
        }
    });
    
    xhr.onreadystatechange = async () => {
        if (xhr.readyState === XMLHttpRequest.DONE) {
            uploadProgressContainer.style.display = "none";
            if (xhr.status === 201) {
                await loadDocuments();
            } else {
                try {
                    const err = JSON.parse(xhr.responseText);
                    alert(`Upload failed: ${err.detail}`);
                } catch (e) {
                    alert("Upload failed. Check file type and size.");
                }
            }
        }
    };
    
    xhr.send(formData);
}

window.deleteDocument = async (docId, event) => {
    event.stopPropagation();
    if (!confirm("Delete this document? Chunks will be purged from search embeddings.")) return;
    
    try {
        await fetch(`${API_BASE}/documents/${docId}`, {
            method: "DELETE",
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        await loadDocuments();
    } catch (error) {
        console.error("Document deletion failed:", error);
    }
};

// --- CHAT CONVERSATION WORKSPACE ---
async function loadChatSessions() {
    try {
        const res = await fetch(`${API_BASE}/chat/workspace/${activeWorkspaceId}`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        const sessions = await res.json();
        
        chatSessionsSelect.innerHTML = `<option value="">-- Active Chat Sessions --</option>`;
        sessions.forEach(s => {
            const opt = document.createElement("option");
            opt.value = s.id;
            opt.textContent = s.title;
            chatSessionsSelect.appendChild(opt);
        });
        
        if (activeChatSessionId) {
            chatSessionsSelect.value = activeChatSessionId;
        }
    } catch (error) {
        console.error("Error loading chat sessions:", error);
    }
}

chatSessionsSelect.addEventListener("change", async (e) => {
    const val = e.target.value;
    if (val) {
        activeChatSessionId = val;
        await loadChatHistory();
    } else {
        activeChatSessionId = null;
        resetChatPanel();
    }
});

btnNewChat.addEventListener("click", async () => {
    try {
        const res = await fetch(`${API_BASE}/chat/sessions`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${currentUserToken}`
            },
            body: JSON.stringify({
                title: `Chat Session ${new Date().toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'})}`,
                workspace_id: activeWorkspaceId
            })
        });
        const newSession = await res.json();
        activeChatSessionId = newSession.id;
        await loadChatSessions();
        resetChatPanel();
    } catch (error) {
        console.error("New chat creation failed:", error);
    }
});

function resetChatPanel() {
    chatMessagesContainer.innerHTML = `
        <div class="ai-message system-greeting">
            <div class="msg-avatar"><i class="fa-solid fa-robot"></i></div>
            <div class="msg-bubble">
                Hello! I'm your ReadNum AI Assistant. I can answer questions, summarize your uploaded papers, or find specific details using hybrid semantic search. Upload some documents to get started!
            </div>
        </div>
    `;
    streamCitations.style.display = "none";
}

async function loadChatHistory() {
    try {
        const res = await fetch(`${API_BASE}/chat/sessions/${activeChatSessionId}/history`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        const history = await res.json();
        
        chatMessagesContainer.innerHTML = "";
        if (history.length === 0) {
            resetChatPanel();
            return;
        }
        
        history.forEach(msg => {
            appendMessage(msg.sender, msg.content, msg.citations);
        });
        scrollChat();
    } catch (error) {
        console.error("Failed to load chat history:", error);
    }
}

function appendMessage(sender, content, citations = null) {
    const div = document.createElement("div");
    div.className = sender === "user" ? "user-message" : "ai-message";
    
    const avatarIcon = sender === "user" ? '<i class="fa-solid fa-user"></i>' : '<i class="fa-solid fa-robot"></i>';
    
    // Parse markdown code highlights
    let htmlContent = content
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>")
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\n/y, "<br>");
    
    // Inject citation badges
    let citationHtml = "";
    if (citations && citations.length > 0) {
        citationHtml = `
            <div class="citations-container">
                <span class="citation-title">Sources Cited</span>
                <div class="citations-list">
                    ${citations.map(c => `
                        <span class="citation-badge" title="${c.snippet}" onclick="alert('${c.snippet}')">
                            [${c.id}] ${c.doc_name} ${c.page ? `(p. ${c.page})` : ""}
                        </span>
                    `).join("")}
                </div>
            </div>
        `;
    }
    
    div.innerHTML = `
        <div class="msg-avatar">${avatarIcon}</div>
        <div class="msg-bubble">
            ${htmlContent}
            ${citationHtml}
        </div>
    `;
    chatMessagesContainer.appendChild(div);
    scrollChat();
}

function scrollChat() {
    chatMessagesContainer.scrollTop = chatMessagesContainer.scrollHeight;
}

// --- Conversational RAG SSE Stream Client ---
chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const query = chatInput.value.strip ? chatInput.value.strip() : chatInput.value.trim();
    if (!query) return;
    
    if (!activeChatSessionId) {
        // Automatically spawn a new session if none is selected
        await btnNewChat.click();
    }
    
    // Append User Message
    appendMessage("user", query);
    chatInput.value = "";
    
    // Setup AI response bubble in DOM for streaming
    const aiDiv = document.createElement("div");
    aiDiv.className = "ai-message";
    aiDiv.innerHTML = `
        <div class="msg-avatar"><i class="fa-solid fa-robot"></i></div>
        <div class="msg-bubble">
            <span class="streaming-text">Thinking...</span>
            <div id="active-citations-dock" class="citations-container" style="display:none;">
                <span class="citation-title">Sources Cited</span>
                <div id="active-citations-list" class="citations-list"></div>
            </div>
        </div>
    `;
    chatMessagesContainer.appendChild(aiDiv);
    scrollChat();
    
    const textSpan = aiDiv.querySelector(".streaming-text");
    const activeCitationsDock = aiDiv.querySelector("#active-citations-dock");
    const activeCitationsList = aiDiv.querySelector("#active-citations-list");
    
    try {
        const response = await fetch(`${API_BASE}/chat/sessions/${activeChatSessionId}/ask`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${currentUserToken}`
            },
            body: JSON.stringify({ query })
        });
        
        if (!response.ok) throw new Error("RAG API Call Failed");
        
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        
        let partialResponse = "";
        let buffer = "";
        
        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split("\n");
            
            // Retain the last uncompleted line in buffer
            buffer = lines.pop();
            
            for (const line of lines) {
                if (line.startsWith("event: ")) {
                    var currentEvent = line.replace("event: ", "").trim();
                } else if (line.startsWith("data: ")) {
                    const dataStr = line.replace("data: ", "").trim();
                    if (!dataStr) continue;
                    
                    const data = JSON.parse(dataStr);
                    
                    if (currentEvent === "citations") {
                        // Render retrieved citations immediately
                        if (data && data.length > 0) {
                            activeCitationsList.innerHTML = data.map(c => `
                                <span class="citation-badge" title="${c.snippet}" onclick="alert('${c.snippet}')">
                                    [${c.id}] ${c.doc_name} ${c.page ? `(p. ${c.page})` : ""}
                                </span>
                            `).join("");
                            activeCitationsDock.style.display = "flex";
                        }
                    } else if (currentEvent === "token") {
                        if (textSpan.textContent === "Thinking...") {
                            textSpan.textContent = "";
                        }
                        partialResponse += data;
                        textSpan.innerHTML = partialResponse
                            .replace(/&/g, "&amp;")
                            .replace(/</g, "&lt;")
                            .replace(/>/g, "&gt;")
                            .replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>")
                            .replace(/`([^`]+)`/g, "<code>$1</code>")
                            .replace(/\n/g, "<br>");
                        scrollChat();
                    } else if (currentEvent === "error") {
                        textSpan.textContent = `Error: ${data.error}`;
                    }
                }
            }
        }
        
        // Refresh session menu to lock in the new title if auto-spawned
        await loadChatSessions();
        
    } catch (error) {
        textSpan.textContent = `Internal Connection Error: ${error.message}`;
    }
});

// --- STUDY STUDIO TAB RENDERS ---

// 1. NOTES
async function loadNotes() {
    const notesContent = document.getElementById("notes-content");
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/notes`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        
        if (res.status === 404) {
            notesContent.innerHTML = `
                <div class="notes-placeholder">
                    <i class="fa-solid fa-note-sticky placeholder-icon"></i>
                    <p>No notes generated for this workspace yet. Click the button above to build study guide notes.</p>
                </div>
            `;
            return;
        }
        
        const note = await res.json();
        renderMarkdownNotes(note.content);
        
    } catch (error) {
        console.error("Notes load error:", error);
    }
}

document.getElementById("btn-generate-notes").addEventListener("click", async () => {
    const notesContent = document.getElementById("notes-content");
    notesContent.innerHTML = `
        <div class="notes-placeholder">
            <div class="digit-spinner"></div>
            <p>Synthesizing workspace documents and generating Markdown study guides...</p>
        </div>
    `;
    
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/notes`, {
            method: "POST",
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        const note = await res.json();
        renderMarkdownNotes(note.content);
    } catch (error) {
        notesContent.innerHTML = `<p class="error-msg">Failed to compile notes: ${error.message}</p>`;
    }
});

function renderMarkdownNotes(markdown) {
    const notesContent = document.getElementById("notes-content");
    // Extremely basic regex-based Markdown-to-HTML converter
    let html = markdown
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/^# (.*$)/gim, '<h1>$1</h1>')
        .replace(/^## (.*$)/gim, '<h2>$2</h2>')
        .replace(/^### (.*$)/gim, '<h3>$1</h3>')
        .replace(/^\* (.*$)/gim, '<li>$1</li>')
        .replace(/^\- (.*$)/gim, '<li>$1</li>')
        .replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>")
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\n/g, "<br>");
        
    notesContent.innerHTML = html;
}

// 2. FLASHCARDS
async function loadFlashcards() {
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/flashcards`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        
        if (res.status === 404) {
            resetFlashcardUI();
            return;
        }
        
        flashcards = await res.json();
        currentFlashcardIdx = 0;
        showFlashcard();
    } catch (error) {
        console.error("Flashcards load error:", error);
    }
}

document.getElementById("btn-generate-flashcards").addEventListener("click", async () => {
    resetFlashcardUI("Generating study flashcards...");
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/flashcards`, {
            method: "POST",
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        flashcards = await res.json();
        currentFlashcardIdx = 0;
        showFlashcard();
    } catch (error) {
        resetFlashcardUI(`Generation failed: ${error.message}`);
    }
});

function resetFlashcardUI(msg = "Click generate to create flippable flashcards.") {
    flashcards = [];
    document.getElementById("flashcard-counter").textContent = "0 / 0";
    document.getElementById("flashcard-front-text").textContent = msg;
    document.getElementById("flashcard-back-text").textContent = "Answers will render on the back.";
    document.getElementById("active-flashcard").classList.remove("flipped");
}

function showFlashcard() {
    if (flashcards.length === 0) return;
    
    document.getElementById("active-flashcard").classList.remove("flipped");
    
    // Add minor timeout to allow rotation animation to complete before changing text
    setTimeout(() => {
        const card = flashcards[currentFlashcardIdx];
        document.getElementById("flashcard-front-text").textContent = card.front;
        document.getElementById("flashcard-back-text").textContent = card.back;
        document.getElementById("flashcard-counter").textContent = `${currentFlashcardIdx + 1} / ${flashcards.length}`;
    }, 150);
}

document.getElementById("active-flashcard").addEventListener("click", () => {
    document.getElementById("active-flashcard").classList.toggle("flipped");
});

document.getElementById("btn-prev-card").addEventListener("click", () => {
    if (flashcards.length === 0) return;
    currentFlashcardIdx = (currentFlashcardIdx - 1 + flashcards.length) % flashcards.length;
    showFlashcard();
});

document.getElementById("btn-next-card").addEventListener("click", () => {
    if (flashcards.length === 0) return;
    currentFlashcardIdx = (currentFlashcardIdx + 1) % flashcards.length;
    showFlashcard();
});

// 3. QUIZ
async function loadQuiz() {
    const quizBody = document.getElementById("quiz-body");
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/quiz`, {
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        
        if (res.status === 404) {
            quizBody.innerHTML = `
                <div class="quiz-placeholder">
                    <i class="fa-solid fa-circle-question placeholder-icon"></i>
                    <p>No quiz generated for this workspace yet. Click the generate button above.</p>
                </div>
            `;
            return;
        }
        
        const quiz = await res.json();
        renderQuiz(quiz.questions);
    } catch (error) {
        console.error("Quiz load error:", error);
    }
}

document.getElementById("btn-generate-quiz").addEventListener("click", async () => {
    const quizBody = document.getElementById("quiz-body");
    quizBody.innerHTML = `
        <div class="quiz-placeholder">
            <div class="digit-spinner"></div>
            <p>Compiling quiz questions from workspace docs...</p>
        </div>
    `;
    
    try {
        const res = await fetch(`${API_BASE}/workspace/${activeWorkspaceId}/quiz`, {
            method: "POST",
            headers: { "Authorization": `Bearer ${currentUserToken}` }
        });
        const quiz = await res.json();
        renderQuiz(quiz.questions);
    } catch (error) {
        quizBody.innerHTML = `<p class="error-msg">Failed to generate quiz: ${error.message}</p>`;
    }
});

function renderQuiz(questions) {
    const quizBody = document.getElementById("quiz-body");
    quizBody.innerHTML = "";
    
    if (!questions || questions.length === 0) {
        quizBody.innerHTML = `<p class="empty-list">No questions generated.</p>`;
        return;
    }
    
    questions.forEach((q, qIdx) => {
        const card = document.createElement("div");
        card.className = "quiz-card";
        
        // Build options HTML
        const optionsHtml = q.options.map(opt => `
            <button class="quiz-option" onclick="submitQuizAnswer(this, '${opt.replace(/'/g, "\\'")}', '${q.answer.replace(/'/g, "\\'")}', ${qIdx})">
                ${opt}
            </button>
        `).join("");
        
        card.innerHTML = `
            <div class="quiz-question-num">Question ${qIdx + 1}</div>
            <div class="quiz-question-text">${q.question}</div>
            <div class="quiz-options">${optionsHtml}</div>
            <div id="quiz-explain-${qIdx}" class="quiz-explanation" style="display: none;">
                <strong>Explanation:</strong> ${q.explanation}
            </div>
        `;
        quizBody.appendChild(card);
    });
}

window.submitQuizAnswer = (btn, selectedOption, correctOption, questionIndex) => {
    const parentContainer = btn.parentElement;
    
    // Disable all options in this question block
    parentContainer.querySelectorAll(".quiz-option").forEach(opt => {
        opt.disabled = true;
        // Highlight correct option in green
        if (opt.textContent.trim() === correctOption) {
            opt.classList.add("correct");
        }
    });
    
    // If user's selected choice is wrong, highlight in red
    if (selectedOption !== correctOption) {
        btn.classList.add("incorrect");
    }
    
    // Reveal explanation card
    document.getElementById(`quiz-explain-${questionIndex}`).style.display = "block";
};


// --- DIGIT RECOGNIZER SECURE TOOL ---
const digitDropZone = document.getElementById("digit-drop-zone");
const digitFileInput = document.getElementById("digitFileInput");
const digitPreview = document.getElementById("digit-preview");
const digitSpinner = document.getElementById("digit-spinner");
const digitPlaceholder = document.getElementById("digit-placeholder");
const digitResultLabel = document.getElementById("digit-result-label");
const digitResultValue = document.getElementById("digit-result-value");

digitDropZone.addEventListener("click", () => digitFileInput.click());
digitDropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    digitDropZone.classList.add("dragover");
});
digitDropZone.addEventListener("dragleave", () => digitDropZone.classList.remove("dragover"));
digitDropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    digitDropZone.classList.remove("dragover");
    if (e.dataTransfer.files.length) handleDigitUpload(e.dataTransfer.files[0]);
});
digitFileInput.addEventListener("change", (e) => {
    if (e.target.files.length) handleDigitUpload(e.target.files[0]);
});

function handleDigitUpload(file) {
    if (!file.type.startsWith("image/")) {
        alert("Please select a valid image (PNG/JPG).");
        return;
    }
    
    // Draw preview image
    const reader = new FileReader();
    reader.onload = (e) => {
        digitPreview.src = e.target.result;
        digitPreview.style.display = "block";
        digitPlaceholder.style.display = "none";
        
        digitResultLabel.style.display = "none";
        digitResultValue.style.display = "none";
        
        processDigitImage(file);
    };
    reader.readAsDataURL(file);
}

async function processDigitImage(file) {
    digitSpinner.style.display = "block";
    
    const formData = new FormData();
    formData.append("file", file);
    
    try {
        const res = await fetch(`${API_BASE}/chat/digit`, {
            method: "POST",
            headers: { "Authorization": `Bearer ${currentUserToken}` },
            body: formData
        });
        
        if (!res.ok) throw new Error("Backend recognition failed");
        
        const data = await res.json();
        digitSpinner.style.display = "none";
        digitResultLabel.style.display = "block";
        digitResultValue.textContent = data.result;
        digitResultValue.style.display = "block";
        
    } catch (error) {
        digitSpinner.style.display = "none";
        alert(`Error recognizing digit: ${error.message}`);
    }
}
