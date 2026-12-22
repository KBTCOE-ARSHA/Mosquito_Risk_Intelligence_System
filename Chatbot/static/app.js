/**
 * ARSHA — Conversational vector-control assistant and multi-role shell
 *
 * Supports:
 *   - Modern conversational UX with public-only persistent history
 *   - Grounded RAG / Structured / Hybrid Query Pipeline (/ask)
 *   - Robust Image Attachment Preview & Validation (JPEG, PNG, WebP)
 *   - Camera Capture Integration (WebRTC live video + fallback)
 *   - Browser-Native Voice Input (SpeechRecognition for mr-IN, hi-IN, en-IN)
 *   - GPS Geolocation Tagging & Citizen Hotspot Reporting (/reports)
 *   - Multi-Role UI Navigation (Citizen, Field Worker, Administrator)
 */

document.addEventListener("DOMContentLoaded", () => {
  // DOM Elements — Core Shell
  const sidebar = document.getElementById("sidebar");
  const sidebarToggleBtn = document.getElementById("sidebarToggleBtn");
  const sidebarCloseBtn = document.getElementById("sidebarCloseBtn");
  const sidebarBackdrop = document.getElementById("sidebarBackdrop");
  const sidebarRoleBtn = document.getElementById("sidebarRoleBtn");
  const sidebarRoleLabel = document.getElementById("sidebarRoleLabel");
  const newChatBtn = document.getElementById("newChatBtn");
  const conversationList = document.getElementById("conversationList");
  const clearHistoryBtn = document.getElementById("clearHistoryBtn");

  // DOM Elements — Sovereignty Proof Panel
  const sovereigntyPanel = document.getElementById("sovereigntyPanel");
  const sovereigntyToggleBtn = document.getElementById("sovereigntyToggleBtn");
  const sovereigntyCloseBtn = document.getElementById("sovereigntyCloseBtn");
  const sovereigntyBackdrop = document.getElementById("sovereigntyBackdrop");

  // DOM Elements — Roles
  const currentRoleBadge = document.getElementById("currentRoleBadge");
  const roleSwitchBtn = document.getElementById("roleSwitchBtn");
  const roleNavList = document.getElementById("roleNavList");
  const roleModal = document.getElementById("roleModal");
  const closeRoleModalBtn = document.getElementById("closeRoleModalBtn");
  const saveRoleBtn = document.getElementById("saveRoleBtn");
  const staffTokenSection = document.getElementById("staffTokenSection");
  const staffTokenInput = document.getElementById("staffTokenInput");

  // DOM Elements — Main Chat & Controls
  const statusIndicator = document.getElementById("statusIndicator");
  const chatStream = document.getElementById("chatStream");
  const welcomeBanner = document.getElementById("welcomeBanner");
  const askForm = document.getElementById("askForm");
  // Never navigate the embedded frame if later client initialization fails.
  askForm.addEventListener("submit", (event) => event.preventDefault());
  const questionInput = document.getElementById("questionInput");
  const sendBtn = document.getElementById("sendBtn");
  const reportWorkflow = document.getElementById("reportWorkflow");
  const reportSubmitBtn = document.getElementById("reportSubmitBtn");
  const cancelReportBtn = document.getElementById("cancelReportBtn");
  const clearBtn = document.getElementById("clearBtn");
  const infoBtn = document.getElementById("infoBtn");
  const headerInfoBtn = document.getElementById("headerInfoBtn");
  const infoModal = document.getElementById("infoModal");
  const closeModalBtn = document.getElementById("closeModalBtn");
  const charCounter = document.getElementById("charCounter");
  const langSelect = document.getElementById("langSelect");
  const srLiveAnnouncer = document.getElementById("srLiveAnnouncer");

  // DOM Elements — Media & Input Actions
  const voiceBtn = document.getElementById("voiceBtn");
  const photoBtn = document.getElementById("photoBtn");
  const photoInput = document.getElementById("photoInput");
  const cameraBtn = document.getElementById("cameraBtn");
  const cameraInput = document.getElementById("cameraInput");
  const gpsBtn = document.getElementById("gpsBtn");
  const gpsBadge = document.getElementById("gpsBadge");

  // DOM Elements — Previews
  const imagePreviewCard = document.getElementById("imagePreviewCard");
  const imagePreviewImg = document.getElementById("imagePreviewImg");
  const imagePreviewName = document.getElementById("imagePreviewName");
  const imagePreviewSize = document.getElementById("imagePreviewSize");
  const removeImageBtn = document.getElementById("removeImageBtn");
  const gpsPreviewCard = document.getElementById("gpsPreviewCard");
  const gpsPreviewText = document.getElementById("gpsPreviewText");
  const removeGpsBtn = document.getElementById("removeGpsBtn");

  // DOM Elements — Camera Modal
  const cameraModal = document.getElementById("cameraModal");
  const closeCameraModalBtn = document.getElementById("closeCameraModalBtn");
  const cameraVideo = document.getElementById("cameraVideo");
  const cameraCanvas = document.getElementById("cameraCanvas");
  const cameraSnapshotPreview = document.getElementById("cameraSnapshotPreview");
  const cameraErrorMsg = document.getElementById("cameraErrorMsg");
  const captureSnapshotBtn = document.getElementById("captureSnapshotBtn");
  const retakeSnapshotBtn = document.getElementById("retakeSnapshotBtn");
  const useSnapshotBtn = document.getElementById("useSnapshotBtn");

  // Modal Metric Elements
  const mVectorDB = document.getElementById("mVectorDB");
  const mLLMEngine = document.getElementById("mLLMEngine");
  const mApiVersion = document.getElementById("mApiVersion");

  // Global State & Lifecycle Management
  let isRequestPending = false;
  let activeAbortController = null;
  let activeRequestId = 0;
  let attachedPhotoFile = null;
  let attachedGpsLocation = null; // { latitude, longitude, accuracy }
  let isRecordingVoice = false;
  let speechRecognizer = null;
  let voiceBaseText = "";
  let lastFocusedElement = null;
  let lastDrawerFocus = null;
  let activeCameraStream = null;
  let stagedCameraBlob = null;

  // Conversations Storage
  const STORAGE_KEY = "mosquito_rag_conversations_v1";
  const ROLE_STORAGE_KEY = "mosquito_rag_role";
  const STAFF_TOKEN_KEY = "staff_bearer_token";
  const ACTIVE_CHAT_KEY = "mosquito_rag_active_chat_v1";
  // Provenance label emitted by the backend for answers quoting the synthetic demo DB.
  const SYNTHETIC_DEMO_PROVENANCE = "synthetic_demo_surveillance_database";

  let conversations = [];
  let activeConversationId = null;
  let currentRole = localStorage.getItem(ROLE_STORAGE_KEY) || "citizen";

  // An earlier build persisted the staff token in localStorage; never leave it there.
  localStorage.removeItem(STAFF_TOKEN_KEY);
  // The token lives only for the browser session, the remembered role does not.
  // A staff role with no token would show a staff badge for what the server
  // treats as an anonymous citizen, so fall back to the truthful mode.
  if (currentRole !== "citizen" && !sessionStorage.getItem(STAFF_TOKEN_KEY)) {
    currentRole = "citizen";
    localStorage.setItem(ROLE_STORAGE_KEY, currentRole);
  }

  function getStaffToken() {
    return sessionStorage.getItem(STAFF_TOKEN_KEY) || "";
  }

  function buildAskHeaders() {
    const headers = { "Content-Type": "application/json" };
    const staffToken = getStaffToken();
    if (currentRole !== "citizen") {
      if (!staffToken) {
        throw new Error("Staff token is required for staff chat requests.");
      }
      headers.Authorization = `Bearer ${staffToken}`;
    }
    return headers;
  }

  // ── Screen Reader Announcement Helper ──
  function announceToScreenReader(message) {
    if (!srLiveAnnouncer || !message) return;
    srLiveAnnouncer.textContent = "";
    setTimeout(() => {
      srLiveAnnouncer.textContent = message;
    }, 50);
  }

  // ── Dynamic Language Selection Semantics ──
  if (langSelect) {
    langSelect.addEventListener("change", () => {
      const selectedLang = langSelect.value;
      if (selectedLang === "mr") {
        document.documentElement.lang = "mr";
      } else if (selectedLang === "hi") {
        document.documentElement.lang = "hi";
      } else {
        document.documentElement.lang = "en";
      }
      announceToScreenReader(`Language changed to ${langSelect.options[langSelect.selectedIndex].text}`);
    });
  }

  // ── 1. Backend Health Readiness Polling ──
  async function checkHealth() {
    try {
      const response = await fetch("/health/ready", { cache: "no-store" });
      const data = await response.json();

      if (response.ok && data.status === "ready") {
        updateStatus("ready", "Ready");
      } else if (data.retrieval && data.retrieval.connected) {
        updateStatus("loading", "Limited service");
      } else {
        updateStatus("offline", "Service unavailable");
      }

      // Update Modal Metrics
      if (mVectorDB && data.retrieval) {
        mVectorDB.textContent = data.retrieval.connected
          ? `${data.retrieval.backend || "Vector store"} (${data.retrieval.vector_count} vecs)`
          : "Disconnected";
      }
      if (mLLMEngine && data.ollama) {
        mLLMEngine.textContent = data.ollama.available
          ? data.ollama.model
          : "Offline / Fallback";
      }
      if (mApiVersion && data.version) {
        mApiVersion.textContent = data.version;
      }
    } catch (err) {
      updateStatus("offline", "Offline");
      if (mVectorDB) mVectorDB.textContent = "Unreachable";
      if (mLLMEngine) mLLMEngine.textContent = "Unreachable";
    }
  }

  function updateStatus(state, text) {
    if (!statusIndicator) return;
    statusIndicator.className = `status-indicator ${state}`;
    const txtEl = statusIndicator.querySelector(".status-text");
    if (txtEl) txtEl.textContent = text;
  }

  checkHealth();
  setInterval(checkHealth, 15000);

  // ── 2. Sidebar & Navigation Toggle ──
  function openSidebar() {
    closeSovereigntyPanel(false);
    lastDrawerFocus = document.activeElement;
    if (sidebar) sidebar.classList.add("open");
    if (sidebar) sidebar.setAttribute("aria-hidden", "false");
    if (sidebarToggleBtn) sidebarToggleBtn.setAttribute("aria-expanded", "true");
    if (sidebarBackdrop) sidebarBackdrop.classList.remove("hidden");
    if (sidebarCloseBtn) sidebarCloseBtn.focus();
  }

  function closeSidebar(restoreFocus = true) {
    if (sidebar) sidebar.classList.remove("open");
    if (sidebar) sidebar.setAttribute("aria-hidden", "true");
    if (sidebarToggleBtn) sidebarToggleBtn.setAttribute("aria-expanded", "false");
    if (sidebarBackdrop) sidebarBackdrop.classList.add("hidden");
    if (restoreFocus && lastDrawerFocus && typeof lastDrawerFocus.focus === "function") {
      lastDrawerFocus.focus();
    }
  }

  if (sidebarToggleBtn) sidebarToggleBtn.addEventListener("click", openSidebar);
  if (sidebarCloseBtn) sidebarCloseBtn.addEventListener("click", closeSidebar);
  if (sidebarBackdrop) sidebarBackdrop.addEventListener("click", closeSidebar);

  // ── 2b. Sovereignty Panel Toggle ──
  function openSovereigntyPanel() {
    closeSidebar(false);
    lastDrawerFocus = document.activeElement;
    if (sovereigntyPanel) sovereigntyPanel.classList.add("open");
    if (sovereigntyPanel) sovereigntyPanel.setAttribute("aria-hidden", "false");
    if (sovereigntyToggleBtn) sovereigntyToggleBtn.setAttribute("aria-expanded", "true");
    if (sovereigntyBackdrop) sovereigntyBackdrop.classList.remove("hidden");
    if (sovereigntyCloseBtn) sovereigntyCloseBtn.focus();
  }

  function closeSovereigntyPanel(restoreFocus = true) {
    if (sovereigntyPanel) sovereigntyPanel.classList.remove("open");
    if (sovereigntyPanel) sovereigntyPanel.setAttribute("aria-hidden", "true");
    if (sovereigntyToggleBtn) sovereigntyToggleBtn.setAttribute("aria-expanded", "false");
    if (sovereigntyBackdrop) sovereigntyBackdrop.classList.add("hidden");
    if (restoreFocus && lastDrawerFocus && typeof lastDrawerFocus.focus === "function") {
      lastDrawerFocus.focus();
    }
  }

  if (sovereigntyToggleBtn) sovereigntyToggleBtn.addEventListener("click", openSovereigntyPanel);
  if (sovereigntyCloseBtn) sovereigntyCloseBtn.addEventListener("click", closeSovereigntyPanel);
  if (sovereigntyBackdrop) sovereigntyBackdrop.addEventListener("click", closeSovereigntyPanel);

  window.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" && event.key !== "Esc") return;
    if (cameraModal && !cameraModal.classList.contains("hidden")) {
      event.preventDefault();
      closeCameraModal();
    } else if (roleModal && !roleModal.classList.contains("hidden")) {
      event.preventDefault();
      closeRoleModal();
    } else if (sovereigntyPanel && sovereigntyPanel.classList.contains("open")) {
      event.preventDefault();
      closeSovereigntyPanel();
    } else if (sidebar && sidebar.classList.contains("open")) {
      event.preventDefault();
      closeSidebar();
    }
  });

  // ── 3. Role-Based Navigation & Management ──
  function updateRoleUI() {
    if (currentRoleBadge) {
      currentRoleBadge.className = `role-badge ${currentRole}`;
      currentRoleBadge.textContent = currentRole === "field_worker"
        ? "Staff: Field Worker"
        : currentRole === "administrator"
        ? "Staff: Administrator"
        : "Citizen (public access)";
      currentRoleBadge.title = currentRole === "citizen"
        ? "No staff token: public questions and report submission only."
        : "Server-verified staff token for this browser session only.";
    }
    if (sidebarRoleLabel) {
      sidebarRoleLabel.textContent = currentRole === "field_worker"
        ? "Field Worker"
        : currentRole === "administrator"
        ? "Administrator"
        : "Citizen";
    }

    if (!roleNavList) return;
    roleNavList.innerHTML = "";

    const dashboardHref = "/dashboard";

    let navItems = [];
    if (currentRole === "citizen") {
      navItems = [
        { label: "Chat", action: () => { selectConversation(activeConversationId); closeSidebar(); } },
        { label: "New conversation", action: () => { startNewConversation(); closeSidebar(); } },
        { label: "Report a breeding site", action: () => { focusReportInput(); closeSidebar(); } },
        { label: "Demo GIS map", href: "/static/map.html" },
        { label: "About ARSHA", action: () => { openInfoModal(); closeSidebar(false); } },
      ];
    } else if (currentRole === "field_worker") {
      navItems = [
        { label: "Chat", action: () => { selectConversation(activeConversationId); closeSidebar(); } },
        { label: "New conversation", action: () => { startNewConversation(); closeSidebar(); } },
        { label: "Assigned reports", href: dashboardHref + "#reports" },
        { label: "Verify reports", href: dashboardHref + "#reports" },
        { label: "Hotspot candidates", href: dashboardHref + "#candidates" },
        { label: "Operational GIS map", href: dashboardHref + "#gis" },
        { label: "About ARSHA", action: () => { openInfoModal(); closeSidebar(false); } },
      ];
    } else if (currentRole === "administrator") {
      navItems = [
        { label: "Chat", action: () => { selectConversation(activeConversationId); closeSidebar(); } },
        { label: "New conversation", action: () => { startNewConversation(); closeSidebar(); } },
        { label: "All citizen reports", href: dashboardHref + "#reports" },
        { label: "Approvals and decisions", href: dashboardHref + "#candidates" },
        { label: "Operational GIS", href: dashboardHref + "#gis" },
        { label: "Staff access", href: dashboardHref },
        { label: "About ARSHA", action: () => { openInfoModal(); closeSidebar(false); } },
      ];
    }

    navItems.forEach((item) => {
      const li = document.createElement("li");
      li.className = "role-nav-item";
      if (item.href) {
        const a = document.createElement("a");
        a.href = item.href;
        a.target = "_top";
        a.className = "role-nav-link";
        a.textContent = item.label;
        li.appendChild(a);
      } else {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "role-nav-link-btn";
        btn.textContent = item.label;
        btn.addEventListener("click", item.action);
        li.appendChild(btn);
      }
      roleNavList.appendChild(li);
    });
  }

  function focusReportInput() {
    if (isRequestPending) return;
    reportWorkflow.classList.remove("hidden");
    questionInput.focus();
  }

  function closeReportWorkflow() {
    reportWorkflow.classList.add("hidden");
  }

  cancelReportBtn.addEventListener("click", () => {
    closeReportWorkflow();
    clearAttachedPhoto();
    clearAttachedGps();
    questionInput.value = "";
    questionInput.dispatchEvent(new Event("input"));
    questionInput.focus();
  });

  function openRoleModal() {
    lastFocusedElement = document.activeElement;
    if (roleModal) {
      const radio = roleModal.querySelector(`input[name="userRoleChoice"][value="${currentRole}"]`);
      if (radio) radio.checked = true;

      const token = getStaffToken();
      if (staffTokenInput) staffTokenInput.value = token;

      if (staffTokenSection) {
        if (currentRole === "citizen") {
          staffTokenSection.classList.add("hidden");
        } else {
          staffTokenSection.classList.remove("hidden");
        }
      }

      roleModal.classList.remove("hidden");
      if (closeRoleModalBtn) closeRoleModalBtn.focus();
    }
  }

  function closeRoleModal() {
    if (roleModal) roleModal.classList.add("hidden");
    if (lastFocusedElement && typeof lastFocusedElement.focus === "function") {
      lastFocusedElement.focus();
    }
  }

  if (roleSwitchBtn) roleSwitchBtn.addEventListener("click", openRoleModal);
  if (sidebarRoleBtn) sidebarRoleBtn.addEventListener("click", () => {
    closeSidebar(false);
    openRoleModal();
  });
  if (closeRoleModalBtn) closeRoleModalBtn.addEventListener("click", closeRoleModal);

  if (roleModal) {
    roleModal.addEventListener("click", (e) => {
      if (e.target === roleModal) closeRoleModal();
    });

    const radios = roleModal.querySelectorAll("input[name='userRoleChoice']");
    radios.forEach((r) => {
      r.addEventListener("change", () => {
        if (staffTokenSection) {
          if (r.value === "citizen") {
            staffTokenSection.classList.add("hidden");
          } else {
            staffTokenSection.classList.remove("hidden");
          }
        }
      });
    });
  }

  if (saveRoleBtn) {
    saveRoleBtn.addEventListener("click", async () => {
      const selected = roleModal.querySelector("input[name='userRoleChoice']:checked");
      let nextRole = selected ? selected.value : currentRole;
      const tok = staffTokenInput ? staffTokenInput.value.trim() : "";
      const rejectToken = (message) => {
        if (staffTokenInput) {
          staffTokenInput.setCustomValidity(message);
          staffTokenInput.reportValidity();
          staffTokenInput.focus();
        }
      };
      if (nextRole !== "citizen" && !tok) {
        rejectToken("Enter a staff token before selecting a staff role.");
        return;
      }

      if (nextRole !== "citizen") {
        // The badge must reflect what the server granted, not the radio button.
        let session = null;
        try {
          const resp = await fetch("/auth/session", {
            headers: { "Authorization": `Bearer ${tok}` },
            cache: "no-store",
          });
          session = resp.ok ? await resp.json() : null;
        } catch (_error) {
          session = null;
        }
        if (!session || !session.authenticated) {
          rejectToken("The server rejected this staff token. You remain in citizen mode.");
          return;
        }
        nextRole = session.role === "admin" ? "administrator" : "field_worker";
      }

      if (staffTokenInput) staffTokenInput.setCustomValidity("");
      currentRole = nextRole;
      localStorage.setItem(ROLE_STORAGE_KEY, currentRole);
      if (currentRole === "citizen") {
        sessionStorage.removeItem(STAFF_TOKEN_KEY);
      } else {
        sessionStorage.setItem(STAFF_TOKEN_KEY, tok);
      }
      if (staffTokenInput) staffTokenInput.value = "";
      updateRoleUI();
      resetConversationContextForRole();
      closeRoleModal();
      announceToScreenReader(`Role switched to ${currentRole}`);
    });
  }

  updateRoleUI();

  // ── 4. Conversation History Management (localStorage) ──
  function safeCitizenAssistantData(data) {
    const sourceLabels = Array.isArray(data && data.sources)
      ? data.sources.map((source) => {
          if (typeof source === "string") return source.trim();
          if (source && source.title) return String(source.title).trim();
          if (source && source.source) return String(source.source).trim();
          return "";
        }).filter((source) => source && !source.includes("\\") && !source.includes("/") && !source.toLowerCase().includes("chunk"))
      : [];
    const metadata = data && data.metadata ? data.metadata : {};
    return {
      answer: data && typeof data.answer === "string" ? data.answer : "",
      sources: Array.from(new Set(sourceLabels)).slice(0, 5),
      metadata: {
        route: metadata.route || null,
        data_provenance: metadata.data_provenance || null,
      },
    };
  }

  function safeCitizenConversation(conv) {
    const messages = Array.isArray(conv.messages) ? conv.messages.map((message) => {
      if (!message || typeof message !== "object") return null;
      if (message.role === "user") {
        return {
          role: "user",
          text: typeof message.text === "string" ? message.text : "",
          media: {
            photoDataUrl: null,
            photoName: message.media && message.media.photoName ? String(message.media.photoName) : null,
            hasGps: Boolean(message.media && message.media.hasGps),
            gpsCoords: null,
          },
          timestamp: message.timestamp,
        };
      }
      if (message.role === "assistant") {
        return { role: "assistant", data: safeCitizenAssistantData(message.data), timestamp: message.timestamp };
      }
      if (message.role === "report") {
        const report = message.report || {};
        return {
          role: "report",
          report: {
            report_id: report.report_id || null,
            created_at: report.created_at || null,
            ai_visual_assessment: report.ai_visual_assessment || null,
            ai_risk_score: report.ai_risk_score || null,
            status: report.status || null,
            language: report.language || null,
          },
          timestamp: message.timestamp,
        };
      }
      return null;
    }).filter(Boolean) : [];
    return {
      id: conv.id,
      serverConversationId: typeof conv.serverConversationId === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(conv.serverConversationId)
        ? conv.serverConversationId : null,
      pendingRequest: ["ask", "report"].includes(conv.pendingRequest) ? conv.pendingRequest : null,
      title: conv.title || "New Conversation",
      createdAt: conv.createdAt,
      access_mode: "citizen",
      messages,
    };
  }

  function loadConversationsFromStorage() {
    if (currentRole !== "citizen") {
      conversations = [];
      return;
    }
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      conversations = Array.isArray(parsed)
        ? parsed.filter((conv) => conv && conv.access_mode === "citizen").map(safeCitizenConversation)
        : [];
      // Purge legacy/unlabelled or over-broad records instead of assuming they are public-safe.
      localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
    } catch (e) {
      conversations = [];
      localStorage.removeItem(STORAGE_KEY);
    }
  }

  function saveConversationsToStorage() {
    if (currentRole !== "citizen") return;
    try {
      const publicConversations = conversations
        .filter((conv) => conv && conv.access_mode === "citizen")
        .map(safeCitizenConversation);
      localStorage.setItem(STORAGE_KEY, JSON.stringify(publicConversations));
    } catch (e) {
      console.warn("Failed to save conversations to storage:", e);
    }
  }

  function renderConversationList() {
    if (!conversationList) return;
    conversationList.innerHTML = "";

    if (conversations.length === 0) {
      const emptyLi = document.createElement("div");
      emptyLi.className = "history-empty-hint";
      emptyLi.textContent = "No previous chats";
      conversationList.appendChild(emptyLi);
      return;
    }

    conversations.forEach((conv) => {
      const item = document.createElement("div");
      item.className = `conv-item ${conv.id === activeConversationId ? "active" : ""}`;
      item.dataset.id = conv.id;

      const titleSpan = document.createElement("span");
      titleSpan.className = "conv-title";
      titleSpan.textContent = conv.title || "New Conversation";
      titleSpan.title = conv.title || "New Conversation";

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "conv-del-btn";
      delBtn.innerHTML = "&times;";
      delBtn.title = "Delete chat";
      delBtn.setAttribute("aria-label", `Delete chat: ${conv.title}`);
      delBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        deleteConversation(conv.id);
      });

      item.appendChild(titleSpan);
      item.appendChild(delBtn);

      item.addEventListener("click", () => {
        selectConversation(conv.id);
        closeSidebar();
      });

      conversationList.appendChild(item);
    });
  }

  function selectConversation(id) {
    closeReportWorkflow();
    const conv = conversations.find((c) => c.id === id);
    if (!conv) return;

    cancelActiveRequest();

    activeConversationId = id;
    if (currentRole === "citizen") {
      try { sessionStorage.setItem(ACTIVE_CHAT_KEY, id); } catch { /* History still works in memory. */ }
    }
    renderConversationList();

    chatStream.innerHTML = "";
    if (!conv.messages || conv.messages.length === 0) {
      if (welcomeBanner) {
        welcomeBanner.style.display = "block";
        chatStream.appendChild(welcomeBanner);
      }
      chatStream.scrollTop = 0;
    } else {
      if (welcomeBanner) welcomeBanner.style.display = "none";
      conv.messages.forEach((msg) => {
        if (msg.role === "user") {
          appendUserMessageDOM(msg.text, msg.media);
        } else if (msg.role === "assistant") {
          appendAssistantMessageDOM(msg.data);
        } else if (msg.role === "report") {
          appendCitizenReportCardDOM(msg.report);
        }
      });
      scrollToBottom();
    }
    if (currentRole === "citizen" && !conv.serverConversationId && conv.messages.some(message => message.role === "assistant")) {
      appendAssistantWarning("This saved chat has no resumable conversation context. Your messages are still available; please restate the topic once to continue.");
    }
    if (conv.pendingRequest === "ask") {
      const lastQuestion = [...conv.messages].reverse().find(message => message.role === "user");
      appendAssistantError("The previous reply was interrupted before it was received. You can retry that question.", lastQuestion ? lastQuestion.text : "");
    } else if (conv.pendingRequest === "report") {
      appendAssistantWarning("The report receipt was interrupted. The report may already have been received; check with staff before submitting it again.");
    }
  }

  function startNewConversation() {
    closeReportWorkflow();
    const newConv = {
      id: "conv_" + crypto.randomUUID(),
      serverConversationId: null,
      title: "New Conversation",
      createdAt: new Date().toISOString(),
      access_mode: currentRole === "citizen" ? "citizen" : "staff",
      messages: [],
    };
    conversations.unshift(newConv);
    activeConversationId = newConv.id;
    saveConversationsToStorage();
    renderConversationList();
    selectConversation(newConv.id);
    clearAttachedPhoto();
    clearAttachedGps();
    if (questionInput) {
      questionInput.value = "";
      questionInput.style.height = "auto";
      charCounter.textContent = "";
      updateSendButton();
      questionInput.focus();
    }
  }

  function deleteConversation(id) {
    conversations = conversations.filter((c) => c.id !== id);
    saveConversationsToStorage();
    if (activeConversationId === id) {
      if (conversations.length > 0) {
        selectConversation(conversations[0].id);
      } else {
        startNewConversation();
      }
    } else {
      renderConversationList();
    }
  }

  function clearAllConversations() {
    conversations = [];
    saveConversationsToStorage();
    startNewConversation();
  }

  if (newChatBtn) newChatBtn.addEventListener("click", () => { startNewConversation(); closeSidebar(); });
  if (clearHistoryBtn) clearHistoryBtn.addEventListener("click", clearAllConversations);

  function recordMessageInActiveConversation(role, payload) {
    const conv = conversations.find((c) => c.id === activeConversationId);
    if (!conv) return;

    if (role === "user") {
      const media = payload.media || {};
      conv.messages.push({
        role: "user",
        text: payload.text,
        media: {
          photoDataUrl: null,
          photoName: media.photoName || null,
          hasGps: Boolean(media.hasGps),
          gpsCoords: null,
        },
        timestamp: Date.now(),
      });
      if (conv.title === "New Conversation" && payload.text) {
        conv.title = payload.text.slice(0, 32) + (payload.text.length > 32 ? "..." : "");
      }
    } else if (role === "assistant") {
      conv.messages.push({
        role: "assistant",
        data: currentRole === "citizen" ? safeCitizenAssistantData(payload.data) : payload.data,
        timestamp: Date.now(),
      });
    } else if (role === "report") {
      conv.messages.push({ role: "report", report: payload.report, timestamp: Date.now() });
    }
    saveConversationsToStorage();
    renderConversationList();
  }

  function resetConversationContextForRole() {
    // A response authorized for the previous role must never append into the
    // replacement conversation. Invalidate its request id before clearing or
    // restoring any public chat state; the completion path then becomes inert.
    activeRequestId++;
    if (isRequestPending) {
      activeAbortController?.abort();
      finishRequest();
    }
    conversations = [];
    activeConversationId = null;
    chatStream.innerHTML = "";
    loadConversationsFromStorage();
    if (conversations.length > 0) {
      activeConversationId = conversations[0].id;
      renderConversationList();
      selectConversation(activeConversationId);
    } else {
      startNewConversation();
    }
  }

  function invalidateChatStaffSession() {
    sessionStorage.removeItem(STAFF_TOKEN_KEY);
    currentRole = "citizen";
    localStorage.setItem(ROLE_STORAGE_KEY, currentRole);
    updateRoleUI();
    resetConversationContextForRole();
  }

  // ── 5. Auto-Expanding Input & Character Counter ──
  questionInput.addEventListener("input", () => {
    questionInput.style.height = "auto";
    questionInput.style.height = Math.min(questionInput.scrollHeight, 140) + "px";

    const len = questionInput.value.length;
    charCounter.textContent = len > 0 ? `${len} chars` : "";
    updateSendButton();
  });

  questionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      if (!isRequestPending && (questionInput.value.trim() || attachedPhotoFile || attachedGpsLocation)) {
        askForm.requestSubmit();
      }
    }
  });

  // ── 6. Voice Input Integration with SpeechRecognition ──
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  if (SpeechRecognition) {
    speechRecognizer = new SpeechRecognition();
    speechRecognizer.continuous = false;
    speechRecognizer.interimResults = true;

    speechRecognizer.onstart = () => {
      isRecordingVoice = true;
      voiceBaseText = questionInput.value ? questionInput.value.trim() + " " : "";
      voiceBtn.classList.add("recording");
      voiceBtn.setAttribute("aria-pressed", "true");
      voiceBtn.title = "Listening... Speak your query (Click to stop)";
    };

    speechRecognizer.onresult = (event) => {
      let transcript = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        transcript += event.results[i][0].transcript;
      }
      questionInput.value = voiceBaseText + transcript;
      questionInput.dispatchEvent(new Event("input"));
    };

    speechRecognizer.onerror = (event) => {
      console.warn("Speech recognition error:", event.error);
      if (event.error !== "aborted") {
        appendAssistantWarning(voiceErrorMessage(event.error));
      }
      stopVoiceRecording();
    };

    speechRecognizer.onend = () => {
      stopVoiceRecording();
      questionInput.focus();
    };
  } else if (voiceBtn) {
    voiceBtn.title = "Voice input is supported in Chrome & Edge browsers";
  }

  function voiceErrorMessage(errorCode) {
    switch (errorCode) {
      case "not-allowed":
      case "service-not-allowed":
        return "Microphone access was denied. Please allow microphone access in your browser settings and try again.";
      case "audio-capture":
        return "No microphone was found. Please connect a microphone and try again.";
      case "network":
        return "Voice input could not reach the speech service. Please check your connection or type your query instead.";
      case "no-speech":
        return "No speech was detected. Please tap the microphone and speak again.";
      case "language-not-supported":
        return "Voice input is not available for the selected language in this browser. Please type your query instead.";
      default:
        return "Voice input could not be started. Please type your query instead.";
    }
  }

  function startVoiceRecording() {
    if (!speechRecognizer) {
      appendAssistantWarning("Voice input is supported in Chrome and Edge browsers. Please type your query.");
      return;
    }

    const currentLang = langSelect ? langSelect.value : "auto";
    if (currentLang === "mr") {
      speechRecognizer.lang = "mr-IN";
    } else if (currentLang === "hi") {
      speechRecognizer.lang = "hi-IN";
    } else {
      speechRecognizer.lang = "en-IN";
    }

    try {
      speechRecognizer.start();
    } catch (e) {
      stopVoiceRecording();
      appendAssistantWarning(voiceErrorMessage(e && e.name));
    }
  }

  function stopVoiceRecording() {
    isRecordingVoice = false;
    if (voiceBtn) {
      voiceBtn.classList.remove("recording");
      voiceBtn.setAttribute("aria-pressed", "false");
      voiceBtn.title = "Voice Input (English / मराठी / हिन्दी)";
    }
    if (speechRecognizer) {
      try { speechRecognizer.stop(); } catch (e) {}
    }
  }

  if (voiceBtn) {
    voiceBtn.addEventListener("click", () => {
      if (isRecordingVoice) {
        stopVoiceRecording();
      } else {
        startVoiceRecording();
      }
    });
  }

  // ── 7. Photo Upload & Attachment Preview ──
  function formatBytes(bytes) {
    if (!bytes || bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
  }

  if (photoBtn && photoInput) {
    photoBtn.addEventListener("click", () => {
      if (!isRequestPending) photoInput.click();
    });

    photoInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;

      if (file.size > 5 * 1024 * 1024) {
        appendAssistantWarning("Photo size exceeds 5MB limit. Please select a smaller image.");
        photoInput.value = "";
        return;
      }

      if (!file.type.startsWith("image/")) {
        appendAssistantWarning("Unsupported file format. Please upload a JPEG, PNG, or WebP image.");
        photoInput.value = "";
        return;
      }

      attachedPhotoFile = file;
      imagePreviewName.textContent = file.name;
      if (imagePreviewSize) imagePreviewSize.textContent = formatBytes(file.size);

      const reader = new FileReader();
      reader.onload = (evt) => {
        imagePreviewImg.src = evt.target.result;
        imagePreviewCard.classList.remove("hidden");
      };
      reader.readAsDataURL(file);
    });
  }

  if (removeImageBtn) {
    removeImageBtn.addEventListener("click", clearAttachedPhoto);
  }

  function clearAttachedPhoto() {
    attachedPhotoFile = null;
    if (photoInput) photoInput.value = "";
    if (cameraInput) cameraInput.value = "";
    if (imagePreviewCard) imagePreviewCard.classList.add("hidden");
    if (imagePreviewImg) imagePreviewImg.src = "";
  }

  // ── 8. WebRTC Camera Capture Implementation ──
  async function openCameraModal() {
    if (isRequestPending) return;

    // Mobile check or lack of WebRTC
    const isMobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
    if (isMobile || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      if (cameraInput) {
        cameraInput.click();
      }
      return;
    }

    lastFocusedElement = document.activeElement;
    cameraModal.classList.remove("hidden");
    if (cameraErrorMsg) cameraErrorMsg.classList.add("hidden");
    if (cameraSnapshotPreview) cameraSnapshotPreview.classList.add("hidden");
    if (cameraVideo) cameraVideo.classList.remove("hidden");
    if (captureSnapshotBtn) captureSnapshotBtn.classList.remove("hidden");
    if (retakeSnapshotBtn) retakeSnapshotBtn.classList.add("hidden");
    if (useSnapshotBtn) useSnapshotBtn.classList.add("hidden");

    try {
      activeCameraStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      cameraVideo.srcObject = activeCameraStream;
    } catch (err) {
      console.warn("Camera access error:", err);
      let msg = "Camera access unavailable or permission denied. You can still upload photos via the attach button.";
      if (err.name === "NotAllowedError") {
        msg = "Camera permission was denied. Please allow camera access in browser settings.";
      }
      if (cameraErrorMsg) {
        cameraErrorMsg.textContent = msg;
        cameraErrorMsg.classList.remove("hidden");
      }
      if (captureSnapshotBtn) captureSnapshotBtn.classList.add("hidden");
      appendAssistantWarning(msg);
    }
  }

  function stopCameraStream() {
    if (activeCameraStream) {
      activeCameraStream.getTracks().forEach((t) => t.stop());
      activeCameraStream = null;
    }
    if (cameraVideo) cameraVideo.srcObject = null;
  }

  function closeCameraModal() {
    stopCameraStream();
    if (cameraModal) cameraModal.classList.add("hidden");
    stagedCameraBlob = null;
    if (lastFocusedElement && typeof lastFocusedElement.focus === "function") {
      lastFocusedElement.focus();
    }
  }

  if (cameraBtn) cameraBtn.addEventListener("click", openCameraModal);
  if (closeCameraModalBtn) closeCameraModalBtn.addEventListener("click", closeCameraModal);

  if (cameraModal) {
    cameraModal.addEventListener("click", (e) => {
      if (e.target === cameraModal) closeCameraModal();
    });
  }

  if (captureSnapshotBtn) {
    captureSnapshotBtn.addEventListener("click", () => {
      if (!cameraVideo || !cameraCanvas) return;
      const width = cameraVideo.videoWidth || 640;
      const height = cameraVideo.videoHeight || 480;

      cameraCanvas.width = width;
      cameraCanvas.height = height;
      const ctx = cameraCanvas.getContext("2d");
      ctx.drawImage(cameraVideo, 0, 0, width, height);

      const dataUrl = cameraCanvas.toDataURL("image/jpeg", 0.88);
      cameraSnapshotPreview.src = dataUrl;
      cameraSnapshotPreview.classList.remove("hidden");
      cameraVideo.classList.add("hidden");

      captureSnapshotBtn.classList.add("hidden");
      retakeSnapshotBtn.classList.remove("hidden");
      useSnapshotBtn.classList.remove("hidden");

      cameraCanvas.toBlob((blob) => {
        stagedCameraBlob = blob;
      }, "image/jpeg", 0.88);
    });
  }

  if (retakeSnapshotBtn) {
    retakeSnapshotBtn.addEventListener("click", () => {
      stagedCameraBlob = null;
      cameraSnapshotPreview.classList.add("hidden");
      cameraVideo.classList.remove("hidden");
      captureSnapshotBtn.classList.remove("hidden");
      retakeSnapshotBtn.classList.add("hidden");
      useSnapshotBtn.classList.add("hidden");
    });
  }

  if (useSnapshotBtn) {
    useSnapshotBtn.addEventListener("click", () => {
      if (stagedCameraBlob) {
        const file = new File([stagedCameraBlob], `camera_hotspot_${Date.now()}.jpg`, {
          type: "image/jpeg",
        });
        attachedPhotoFile = file;
        imagePreviewName.textContent = file.name;
        if (imagePreviewSize) imagePreviewSize.textContent = formatBytes(file.size);
        imagePreviewImg.src = cameraSnapshotPreview.src;
        imagePreviewCard.classList.remove("hidden");
      }
      closeCameraModal();
    });
  }

  if (cameraInput) {
    cameraInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;
      if (file.size > 5 * 1024 * 1024) {
        appendAssistantWarning("Captured photo size exceeds 5MB limit.");
        cameraInput.value = "";
        return;
      }
      attachedPhotoFile = file;
      imagePreviewName.textContent = file.name;
      if (imagePreviewSize) imagePreviewSize.textContent = formatBytes(file.size);
      const reader = new FileReader();
      reader.onload = (evt) => {
        imagePreviewImg.src = evt.target.result;
        imagePreviewCard.classList.remove("hidden");
      };
      reader.readAsDataURL(file);
    });
  }

  // ── 9. GPS Location Permission & Capture ──
  if (gpsBtn) {
    gpsBtn.addEventListener("click", () => {
      if (isRequestPending) return;

      if (attachedGpsLocation) {
        clearAttachedGps();
        return;
      }

      if (!navigator.geolocation) {
        appendAssistantWarning("Geolocation is not supported by your browser.");
        return;
      }

      gpsBtn.disabled = true;
      navigator.geolocation.getCurrentPosition(
        (position) => {
          if (!isRequestPending) gpsBtn.disabled = false;
          attachedGpsLocation = {
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
            accuracy: position.coords.accuracy,
          };
          gpsBtn.classList.add("active");
          gpsBtn.setAttribute("aria-pressed", "true");
          if (gpsBadge) gpsBadge.classList.remove("hidden");
          if (gpsPreviewCard) {
            const accuracyLabel = Number.isFinite(attachedGpsLocation.accuracy)
              ? ` (±${Math.round(attachedGpsLocation.accuracy)}m)`
              : "";
            gpsPreviewText.textContent = `GPS: ${attachedGpsLocation.latitude.toFixed(4)}°, ${attachedGpsLocation.longitude.toFixed(4)}°${accuracyLabel}`;
            gpsPreviewCard.classList.remove("hidden");
          }
        },
        (error) => {
          if (!isRequestPending) gpsBtn.disabled = false;
          gpsBtn.setAttribute("aria-pressed", "false");
          let msg = "Unable to retrieve location.";
          if (error.code === error.PERMISSION_DENIED) {
            msg = "Location permission denied. You can still submit reports with text or photo.";
          }
          appendAssistantWarning(msg);
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
      );
    });
  }

  if (removeGpsBtn) {
    removeGpsBtn.addEventListener("click", clearAttachedGps);
  }

  function clearAttachedGps() {
    attachedGpsLocation = null;
    if (gpsBtn) {
      gpsBtn.classList.remove("active");
      gpsBtn.setAttribute("aria-pressed", "false");
    }
    if (gpsBadge) gpsBadge.classList.add("hidden");
    if (gpsPreviewCard) gpsPreviewCard.classList.add("hidden");
  }

  // ── 10. Sample Query Chips Listener ──
  document.addEventListener("click", (e) => {
    const chip = e.target.closest(".chip-btn");
    if (chip) {
      if (isRequestPending) return;
      if (chip.getAttribute("data-action") === "report") {
        focusReportInput();
        return;
      }
      const query = chip.getAttribute("data-query");
      if (query) {
        questionInput.value = query;
        questionInput.dispatchEvent(new Event("input"));
        askForm.requestSubmit();
      }
    }
  });

  // ── 11. Explicit Workflow & Lifecycle Helpers ──
  function updateSendButton() {
    sendBtn.disabled = isRequestPending || !questionInput.value.trim();
  }

  function startRequest() {
    isRequestPending = true;
    if (sendBtn) sendBtn.disabled = true;
    reportSubmitBtn.disabled = true;
    cancelReportBtn.disabled = true;
    if (questionInput) questionInput.disabled = true;
    if (voiceBtn) voiceBtn.disabled = true;
    if (photoBtn) photoBtn.disabled = true;
    if (cameraBtn) cameraBtn.disabled = true;
    if (gpsBtn) gpsBtn.disabled = true;
    if (removeImageBtn) removeImageBtn.disabled = true;
    if (removeGpsBtn) removeGpsBtn.disabled = true;
    if (langSelect) langSelect.disabled = true;
  }

  function finishRequest() {
    isRequestPending = false;
    activeAbortController = null;
    updateSendButton();
    reportSubmitBtn.disabled = false;
    cancelReportBtn.disabled = false;
    if (questionInput) {
      questionInput.disabled = false;
      questionInput.focus();
    }
    if (voiceBtn) voiceBtn.disabled = false;
    if (photoBtn) photoBtn.disabled = false;
    if (cameraBtn) cameraBtn.disabled = false;
    if (gpsBtn) gpsBtn.disabled = false;
    if (removeImageBtn) removeImageBtn.disabled = false;
    if (removeGpsBtn) removeGpsBtn.disabled = false;
    if (langSelect) langSelect.disabled = false;
  }

  // ── 12. Form Submission & Shared Request Lifecycle ──
  // Chat Send/Enter always asks. Only the dedicated report button can mutate.
  askForm.addEventListener("submit", (e) => submitMessage(e, false));
  reportSubmitBtn.addEventListener("click", (e) => submitMessage(e, true));

  async function readResponseBody(response, signal) {
    try {
      return await response.json();
    } catch (err) {
      // Keep the HTTP error fallback for non-JSON bodies, but propagate timeouts.
      if (response.ok || signal.aborted) throw err;
      return {};
    }
  }

  async function submitMessage(e, explicitReport) {
    e.preventDefault();
    const query = questionInput.value.trim();
    const hasPhoto = !!attachedPhotoFile;
    const hasGps = !!attachedGpsLocation;

    if (!query && !hasPhoto && !hasGps) return;
    if (isRequestPending) return;

    const shouldRouteToReports = explicitReport === true;
    if (!shouldRouteToReports && !query) {
      announceToScreenReader("Type a chat question, or use Submit citizen report to send attachments.");
      questionInput.focus();
      return;
    }
    if (!shouldRouteToReports && currentRole !== "citizen" && !getStaffToken()) {
      openRoleModal();
      if (staffTokenInput) {
        staffTokenInput.setCustomValidity("Enter a staff token before sending a staff chat request.");
        staffTokenInput.reportValidity();
        staffTokenInput.focus();
      }
      announceToScreenReader("A staff token is required before sending a staff chat request.");
      return;
    }

    if (isRecordingVoice) {
      stopVoiceRecording();
    }

    if (activeAbortController) {
      activeAbortController.abort();
    }
    const controller = new AbortController();
    activeAbortController = controller;
    const currentRequestId = ++activeRequestId;
    const submittedConversationId = activeConversationId;
    const submittedConversation = conversations.find(conv => conv.id === submittedConversationId);
    if (submittedConversation) submittedConversation.pendingRequest = shouldRouteToReports ? "report" : "ask";
    const signal = controller.signal;
    const requestTimeoutMs = shouldRouteToReports ? 35000 : 60000;
    const timeoutId = setTimeout(() => controller.abort(), requestTimeoutMs);
    let loadingId;

    try {
      startRequest();

      if (welcomeBanner) {
        welcomeBanner.style.display = "none";
      }

      const photoDataUrl = hasPhoto && imagePreviewImg ? imagePreviewImg.src : null;
      const photoName = hasPhoto && imagePreviewName ? imagePreviewName.textContent : null;
      const gpsInfo = hasGps && attachedGpsLocation ? { ...attachedGpsLocation } : null;

      const userMsgText = query || (!hasPhoto && !hasGps ? "" : !hasPhoto ? "Reported hotspot location." : "");
      const userMediaPayload = {
        photoDataUrl,
        photoName,
        hasGps,
        gpsCoords: gpsInfo,
      };

      appendUserMessageDOM(userMsgText, userMediaPayload);
      recordMessageInActiveConversation("user", { text: userMsgText, media: userMediaPayload });

      questionInput.value = "";
      questionInput.style.height = "auto";
      charCounter.textContent = "";

      let loadingFlow = "ask";
      if (shouldRouteToReports) {
        loadingFlow = hasPhoto ? "vision" : "report";
      }
      loadingId = appendLoadingIndicator(loadingFlow);

      if (shouldRouteToReports) {
        const formData = new FormData();
        if (query) formData.append("user_query", query);
        formData.append("language", langSelect ? langSelect.value : "auto");
        if (hasPhoto) formData.append("photo", attachedPhotoFile);
        if (hasGps) {
          formData.append("latitude", attachedGpsLocation.latitude);
          formData.append("longitude", attachedGpsLocation.longitude);
          if (Number.isFinite(attachedGpsLocation.accuracy)) {
            formData.append("location_accuracy", attachedGpsLocation.accuracy);
          }
        }
        const response = await fetch("/reports", {
          method: "POST",
          body: formData,
          signal: signal,
        });

        if (currentRequestId !== activeRequestId || activeConversationId !== submittedConversationId) return;
        const reportData = await readResponseBody(response, signal);
        if (currentRequestId !== activeRequestId || activeConversationId !== submittedConversationId) return;

        if (!response.ok) {
          appendAssistantError(reportData.detail || "Report submission failed.", query);
        } else {
          if (submittedConversation) submittedConversation.pendingRequest = null;
          appendCitizenReportCardDOM(reportData);
          recordMessageInActiveConversation("report", { report: reportData });
        }

        clearAttachedPhoto();
        clearAttachedGps();
      } else {
        const activeConversation = conversations.find((conv) => conv.id === submittedConversationId);
        const response = await fetch("/ask", {
          method: "POST",
          headers: buildAskHeaders(),
          body: JSON.stringify({
            question: query,
            language: langSelect ? langSelect.value : "auto",
            ...(activeConversation && activeConversation.serverConversationId
              ? { conversation_id: activeConversation.serverConversationId } : {}),
          }),
          signal: signal,
        });

        if (currentRequestId !== activeRequestId || activeConversationId !== submittedConversationId) return;
        const data = await readResponseBody(response, signal);
        if (currentRequestId !== activeRequestId || activeConversationId !== submittedConversationId) return;

        if (!response.ok) {
          const detailMsg = data.detail || data.answer || `Server error (${response.status})`;
          if ((response.status === 401 || response.status === 403) && currentRole !== "citizen") {
            invalidateChatStaffSession();
          }
          appendAssistantError(detailMsg, query);
        } else {
          if (activeConversation && typeof data.conversation_id === "string") {
            activeConversation.serverConversationId = data.conversation_id;
          }
          if (submittedConversation) submittedConversation.pendingRequest = null;
          if (data.conversation_reset === true) {
            appendAssistantWarning("Earlier conversation context has expired. Your messages are still saved, but please restate the topic for follow-up questions.");
          }
          appendAssistantMessageDOM(data);
          recordMessageInActiveConversation("assistant", { data: data });
        }

        if (hasPhoto) clearAttachedPhoto();
        if (hasGps) clearAttachedGps();
      }
    } catch (err) {
      if (currentRequestId !== activeRequestId || activeConversationId !== submittedConversationId) return;
      if (signal.aborted && shouldRouteToReports) {
        appendAssistantWarning("Report confirmation timed out after 35 seconds. Your report may have been saved. Check with staff before submitting it again.");
      } else if (signal.aborted) {
        appendAssistantError(`Request timed out after ${requestTimeoutMs / 1000} seconds. Local LLM may be busy.`, query);
      } else {
        appendAssistantError("Network connection error: " + (err.message || "unknown"), query);
      }
    } finally {
      clearTimeout(timeoutId);
      if (currentRequestId === activeRequestId) {
        if (submittedConversation) submittedConversation.pendingRequest = null;
        saveConversationsToStorage();
        if (loadingId) removeLoadingIndicator(loadingId);
        finishRequest();
        closeReportWorkflow();
      }
    }
  }

  // ── 13. DOM Append Functions ──
  function appendUserMessageDOM(text, media = {}) {
    const row = document.createElement("div");
    row.className = "msg-row user";

    let mediaHTML = "";
    if (media.photoDataUrl) {
      mediaHTML += `
        <div class="user-attached-media">
          <img class="user-photo-thumb" src="${escapeHtml(media.photoDataUrl)}" alt="Attached hotspot photo" />
          ${media.photoName ? `<span class="user-media-label">Attached photo · ${escapeHtml(media.photoName)}</span>` : ""}
        </div>
      `;
    }
    if (media.hasGps && media.gpsCoords) {
      mediaHTML += `
        <div class="user-gps-pill">
          Location: ${media.gpsCoords.latitude.toFixed(4)}°, ${media.gpsCoords.longitude.toFixed(4)}°
        </div>
      `;
    }

    const textHTML = text ? `<div class="user-text">${escapeHtml(text)}</div>` : "";
    row.innerHTML = `<div class="msg-bubble">${mediaHTML}${textHTML}</div>`;
    chatStream.appendChild(row);
    scrollToBottom();
  }

  function appendLoadingIndicator(flowType = "ask") {
    const id = "loading-" + Date.now();
    const row = document.createElement("div");
    row.className = "msg-row assistant";
    row.id = id;

    let loadingText = "Preparing an answer...";
    if (flowType === "vision") {
      loadingText = "Reviewing the photo and submitting an unverified report...";
    } else if (flowType === "report") {
      loadingText = "Submitting citizen report for vector control officer verification...";
    }

    announceToScreenReader(loadingText);

    row.innerHTML = `
      <div class="typing-indicator">
        <div class="typing-dots">
          <span></span><span></span><span></span>
        </div>
        <span>${escapeHtml(loadingText)}</span>
      </div>
    `;
    chatStream.appendChild(row);
    scrollToBottom();
    return id;
  }

  function removeLoadingIndicator(id) {
    const el = document.getElementById(id);
    if (el) el.remove();
  }

  function appendCitizenReportCardDOM(report) {
    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    const statusBadgeClass = report.status || "pending";
    const statusText = (report.status || "pending_verification").replace(/_/g, " ").toUpperCase();
    const riskScore = report.ai_risk_score || "Indeterminate";

    let imgHTML = "";
    if (report.image_url) {
      imgHTML = `<img class="report-image-preview" src="${escapeHtml(report.image_url)}" alt="Hotspot Photo Evidence" />`;
    }

    let gpsHTML = "";
    if (report.latitude && report.longitude) {
      gpsHTML = `
        <div class="report-detail-item">
          <strong>GPS Coordinates:</strong> ${report.latitude.toFixed(4)}°, ${report.longitude.toFixed(4)}°
          (${report.location_accuracy ? Math.round(report.location_accuracy) + 'm acc' : 'approx'})
        </div>
      `;
    }

    bubble.innerHTML = `
      <div class="route-badge-row">
        <span class="route-pill hybrid">CITIZEN HOTSPOT REPORT</span>
        <span class="report-badge ${statusBadgeClass}">STATUS: ${escapeHtml(statusText)}</span>
      </div>

      <div class="formatted-answer">
        <p><strong>Hotspot Report Submitted Successfully</strong></p>
        <p>Report ID: <code>${escapeHtml(report.report_id)}</code></p>
      </div>

      ${imgHTML}

      <div class="report-card">
        <div class="formatted-answer">
          <p><strong>AI Visual Evidence Assessment (Unverified Screening):</strong></p>
          <p>${renderMarkdown(report.ai_visual_assessment)}</p>
        </div>
        <div class="report-details-grid">
          <div class="report-detail-item">
            <strong>Assessed Risk:</strong> <span style="color:${riskScore === 'High' ? '#f87171' : riskScore === 'Medium' ? '#fbbf24' : '#34d399'}; font-weight:700;">${escapeHtml(riskScore)}</span>
          </div>
          ${gpsHTML}
        </div>
        <div class="report-disclaimer">
          <strong>Important:</strong> This AI visual assessment is unverified citizen input. It is stored separately, is never counted as confirmed surveillance, and can only become official municipal record once a Nashik vector control officer verifies it. (This prototype holds no official NMC surveillance data — its ward figures are demo values.)
        </div>
      </div>
    `;

    row.appendChild(bubble);
    chatStream.appendChild(row);
    scrollToBottom();
    announceToScreenReader(`Citizen hotspot report logged with ID ${report.report_id}. Status: Pending verification.`);
  }

  function appendAssistantMessageDOM(data) {
    appendAssistantMessage(data);
  }

  // ── 14. Modals & UI Handlers ──
  function openInfoModal() {
    lastFocusedElement = document.activeElement;
    if (infoModal) {
      infoModal.classList.remove("hidden");
      if (closeModalBtn) closeModalBtn.focus();
      announceToScreenReader("About ARSHA dialog opened.");
    }
  }

  function closeInfoModal() {
    if (infoModal) {
      infoModal.classList.add("hidden");
      if (lastFocusedElement && typeof lastFocusedElement.focus === "function") {
        lastFocusedElement.focus();
      }
      announceToScreenReader("Dialog closed.");
    }
  }

  if (infoBtn) infoBtn.addEventListener("click", openInfoModal);
  if (headerInfoBtn) headerInfoBtn.addEventListener("click", openInfoModal);
  if (closeModalBtn) closeModalBtn.addEventListener("click", closeInfoModal);

  if (infoModal) {
    infoModal.addEventListener("click", (e) => {
      if (e.target === infoModal) closeInfoModal();
    });

    window.addEventListener("keydown", (e) => {
      if (infoModal.classList.contains("hidden")) return;

      if (e.key === "Escape" || e.key === "Esc") {
        e.preventDefault();
        closeInfoModal();
        return;
      }

      if (e.key === "Tab") {
        const focusableElements = infoModal.querySelectorAll(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
        );
        const focusable = Array.from(focusableElements).filter(
          (el) => !el.disabled && el.offsetParent !== null
        );
        if (focusable.length === 0) return;

        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (e.shiftKey) {
          if (document.activeElement === first || !infoModal.contains(document.activeElement)) {
            e.preventDefault();
            last.focus();
          }
        } else {
          if (document.activeElement === last || !infoModal.contains(document.activeElement)) {
            e.preventDefault();
            first.focus();
          }
        }
      }
    });
  }

  // ── 15. Clear Chat Stream ──
  function cancelActiveRequest() {
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }
    activeRequestId++;

    if (isRequestPending) {
      finishRequest();
    }
  }

  function clearChat() {
    startNewConversation();
    announceToScreenReader("Chat conversation cleared.");
  }

  if (clearBtn) clearBtn.addEventListener("click", clearChat);

  function scrollToBottom() {
    chatStream.scrollTop = chatStream.scrollHeight;
  }

  function escapeHtml(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function renderMarkdown(text) {
    if (!text) return "";
    let html = escapeHtml(text);

    html = html.replace(/```([\s\S]*?)```/g, '<pre class="sql-code"><code>$1</code></pre>');
    html = html.replace(/`([^`]+)`/g, '<code class="source-tag">$1</code>');
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');

    const lines = html.split('\n');
    let inList = false;
    let result = [];

    lines.forEach((line) => {
      const trimmed = line.trim();

      if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
        if (inList !== 'ul') {
          if (inList) result.push(`</${inList}>`);
          result.push('<ul>');
          inList = 'ul';
        }
        result.push(`<li>${trimmed.substring(2)}</li>`);
      } else if (/^\d+\.\s/.test(trimmed)) {
        if (inList !== 'ol') {
          if (inList) result.push(`</${inList}>`);
          result.push('<ol>');
          inList = 'ol';
        }
        result.push(`<li>${trimmed.replace(/^\d+\.\s/, '')}</li>`);
      } else {
        if (inList) {
          result.push(`</${inList}>`);
          result.push('');
          inList = false;
        }
        if (trimmed.length > 0) {
          result.push(`<p>${line}</p>`);
        }
      }
    });

    if (inList) {
      result.push(`</${inList}>`);
    }

    return result.join('');
  }

  // ── 16. Sanitization & Provenance Functions (Contract Tested) ──
  function sanitizeCitizenText(text) {
    if (!text) return "";
    let clean = String(text);

    // 1. Remove leaked chunk metadata header lines (e.g. "[Chunk 1] | Source: ... | Chunk ID: ...")
    clean = clean.replace(/^\s*\[Chunk\s*\d+\]\s*(?:\||Source:).*$/gim, "");

    // 2. Remove raw JSON data dumps (e.g. [{"ward_name": ...}])
    clean = clean.replace(/^\s*\[[\s\S]*?\{[\s\S]*?\}[\s\S]*?\]\s*$/gm, "");

    // 3. Remove DEBUG / INTERNAL markers
    clean = clean.replace(/^\s*(?:DEBUG|INTERNAL|METADATA)\s*:.*$/gim, "");

    // 4. Remove fallback banner lines if present
    clean = clean.replace(/^\s*Retrieved Technical Guidance:\s*/gim, "");

    // 5. Remove chunk citations (both line-start and inline)
    clean = clean.replace(/^\s*\[\s*Chunk\s*\d+(?:\s*,\s*Chunk\s*\d+)*\s*\]\s*/gim, "");
    clean = clean.replace(/\[\s*Chunk\s*\d+(?:\s*,\s*Chunk\s*\d+)*\s*\]/gi, "");
    clean = clean.replace(/\(\s*Chunk\s*\d+(?:\s*,\s*Chunk\s*\d+)*\s*\)/gi, "");
    clean = clean.replace(/\bChunk\s+\d+\b/gi, "");

    // 6. Remove leaked source footnote blocks (e.g. "Sources:\n[1] who_guidelines.pdf, p. 45")
    clean = clean.replace(/^\s*Sources?:\s*$/gim, "");
    clean = clean.replace(/^\s*Sources?:\s*(?:\[\d+\].*|[\w/\\.-]+\.(?:pdf|txt|csv|json|db))\s*$/gim, "");
    clean = clean.replace(/^\s*\[\d+\]\s*[\w/\\.-]+\.(?:pdf|txt|csv|json|db).*/gim, "");

    // 7. Remove any leaked local filesystem paths (Windows drive paths and POSIX paths)
    clean = clean.replace(/[a-zA-Z]:\\[^\s<>"']+/g, "");
    clean = clean.replace(/(?:\/[\w.-]+){2,}\.(?:pdf|txt|csv|json|db|py|md|html|js|css)\b/gi, "");
    clean = clean.replace(/\b[\w-]+\.(?:pdf|docx?|xlsx?)\b/gi, "");

    // 8. Clean up leftover punctuation artifacts from removed citation tokens
    clean = clean.replace(/According to\s*,\s*/gi, "According to guidelines, ");
    clean = clean.replace(/According to\s*\.\s*/gi, "");
    clean = clean.replace(/As per\s*,\s*/gi, "As per guidelines, ");
    clean = clean.replace(/Based on\s*,\s*/gi, "Based on vector control data, ");
    clean = clean.replace(/\s+([.,;:!?])/g, "$1");
    clean = clean.replace(/[ \t]{2,}/g, " ");
    clean = clean.replace(/\n{3,}/g, "\n\n");

    return clean.trim();
  }

  // Provenance: ward/surveillance numbers come from the synthetic demo DB.
  // The backend declares this in metadata.data_provenance — the route is NOT
  // evidence of provenance, so an answer without the label gets no notice.
  // Route only picks between the two existing wordings once the backend has
  // already said the answer carries demo figures.
  function demoDataNote(metadata) {
    const meta = metadata || {};
    if (meta.data_provenance !== SYNTHETIC_DEMO_PROVENANCE) {
      return "";
    }
    if (meta.route === "hybrid") {
      return "Health guidance comes from reference material; the ward figures shown here are demo values, not official Nashik surveillance records.";
    }
    return "Ward figures shown here are demo values, not official Nashik surveillance records.";
  }

  function appendAssistantMessage(data) {
    const { answer } = data;

    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const cleanAnswer = sanitizeCitizenText(answer);
    const formattedAnswer = renderMarkdown(cleanAnswer);

    const note = demoDataNote(data ? data.metadata : null);
    const demoHTML = note
      ? `<div class="demo-note"><span class="route-pill structured">Demo data</span><span>${escapeHtml(note)}</span></div>`
      : "";

    let evidenceHTML = "";
    if (data && Array.isArray(data.sources) && data.sources.length > 0) {
      const cleanList = data.sources
        .map((s) => {
          if (typeof s === "string") return s.trim();
          if (s && s.title) return String(s.title).trim();
          if (s && s.source) return String(s.source).trim();
          return "";
        })
        .filter((s) => s.length > 0 && !s.includes("\\") && !s.includes("/") && !s.toLowerCase().includes("chunk"));

      if (cleanList.length > 0) {
        const uniqueItems = Array.from(new Set(cleanList)).slice(0, 5);
        evidenceHTML = `
          <details class="evidence-details">
            <summary class="evidence-summary">Sources &middot; ${uniqueItems.length}</summary>
            <ul class="evidence-list">
              ${uniqueItems.map((item) => `<li class="evidence-item">${escapeHtml(item)}</li>`).join("")}
            </ul>
          </details>
        `;
      }
    }

    row.innerHTML = `
      <div class="msg-bubble">
        ${demoHTML}
        <div class="formatted-answer">${formattedAnswer}</div>
        ${evidenceHTML}
      </div>
    `;

    chatStream.appendChild(row);
    scrollToBottom();
    announceToScreenReader(note ? `New response received. ${note}` : "New response received.");
  }

  // Shared in-chat notice bubble. Returns the bubble so callers can append extras.
  function appendAssistantNotice(pillClass, pillText, bodyHTML, textColor) {
    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const bubble = document.createElement("div");
    bubble.className = "msg-bubble";

    const badgeRow = document.createElement("div");
    badgeRow.className = "route-badge-row";
    const pill = document.createElement("span");
    pill.className = `route-pill ${pillClass}`;
    pill.textContent = pillText;
    badgeRow.appendChild(pill);

    const answerDiv = document.createElement("div");
    answerDiv.className = "formatted-answer";
    if (textColor) answerDiv.style.color = textColor;
    answerDiv.innerHTML = bodyHTML;

    bubble.appendChild(badgeRow);
    bubble.appendChild(answerDiv);
    row.appendChild(bubble);

    chatStream.appendChild(row);
    scrollToBottom();
    return bubble;
  }

  // Non-blocking, in-chat replacement for native browser dialogs (voice / photo / GPS warnings).
  function appendAssistantWarning(message) {
    appendAssistantNotice("system", "NOTICE", `<p>${escapeHtml(message)}</p>`);
    announceToScreenReader(message);
  }

  function appendAssistantError(errorMsg, originalQuery) {
    const bubble = appendAssistantNotice(
      "error",
      "ERROR",
      `<p><strong>Unable to process query:</strong> ${escapeHtml(errorMsg)}</p>`,
      "#f87171"
    );

    const retryBtn = document.createElement("button");
    retryBtn.className = "chip-btn";
    retryBtn.style.cssText = "margin-top: 10px; border-color: #f87171; color: #f87171;";
    retryBtn.dataset.query = originalQuery;
    retryBtn.textContent = "Retry query";
    bubble.appendChild(retryBtn);

    scrollToBottom();
    announceToScreenReader(`Error processing query: ${errorMsg}`);
  }

  // Restore history only after constants and all event handlers are initialized.
  loadConversationsFromStorage();
  if (conversations.length > 0) {
    let selectedId = null;
    if (currentRole === "citizen") {
      try { selectedId = sessionStorage.getItem(ACTIVE_CHAT_KEY); } catch { /* Use the latest saved chat. */ }
    }
    selectConversation(conversations.some(conv => conv.id === selectedId) ? selectedId : conversations[0].id);
  } else {
    startNewConversation();
  }
  questionInput.disabled = false;
  updateSendButton();
});
