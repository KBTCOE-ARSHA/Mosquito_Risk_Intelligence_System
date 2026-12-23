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
  let pendingTurn = null;
  let reportReview = null;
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

  // Provenance label emitted by the backend for answers quoting the synthetic demo DB.
  const SYNTHETIC_DEMO_PROVENANCE = "synthetic_demo_surveillance_database";

  let conversations = [];
  let activeConversationId = null;
  // Accessing the storage property itself can throw in restricted browsers.
  function tryStorage(operation) {
    try {
      operation();
      return true;
    } catch {
      return false;
    }
  }

  let currentRole = "citizen";
  tryStorage(() => localStorage.removeItem(STAFF_TOKEN_KEY));
  tryStorage(() => {
    const savedRole = localStorage.getItem(ROLE_STORAGE_KEY);
    if (["administrator", "field_worker"].includes(savedRole)) currentRole = savedRole;
  });
  if (currentRole !== "citizen" && !getStaffToken()) {
    currentRole = "citizen";
    tryStorage(() => localStorage.setItem(ROLE_STORAGE_KEY, currentRole));
  }

  function getStaffToken() {
    try {
      return sessionStorage.getItem(STAFF_TOKEN_KEY) || "";
    } catch {
      return "";
    }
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

  // Local copy only. Server detail, provider text and exception messages are untrusted.
  const messages = {
    demoBadge: ["Demo data", "डेमो डेटा", "नमुना माहिती"],
    sourceTitle: ["Sources", "स्रोत", "संदर्भ"],
    errorBadge: ["ERROR", "त्रुटि", "त्रुटी"],
    configured: ["Configured", "कॉन्फ़िगर किया गया", "सेवा संरचित आहे"],
    remote: ["External processing possible", "बाहरी सेवा का उपयोग संभव है", "बाह्य प्रक्रिया शक्य आहे"],
    serverLocal: ["Server-local text model", "सर्वर पर स्थानीय मॉडल", "सर्व्हरवरील स्थानिक मॉडेल"],
    setup: ["Chat needs administrator attention.", "चैट के लिए व्यवस्थापक से संपर्क करें।", "चॅटसाठी प्रशासकाशी संपर्क साधा."],
    retrieval: ["Reference sources are unavailable.", "संदर्भ स्रोत उपलब्ध नहीं हैं।", "संदर्भ स्रोत उपलब्ध नाहीत."],
    history: ["Save chats on this device for 30 days", "इस डिवाइस पर चैट 30 दिन रखें", "या डिव्हाइसवर गप्पा ३० दिवस साठवा"],
    invalid: ["Check your question and edit it before sending.", "अपना प्रश्न जाँचें और सुधारकर भेजें।", "प्रश्न तपासून दुरुस्त करा आणि पुन्हा पाठवा."],
    empty: ["Enter a question first.", "पहले प्रश्न लिखें।", "आधी प्रश्न लिहा."],
    long: ["Shorten your question to 4000 characters or fewer.", "प्रश्न 4000 अक्षरों तक छोटा करें।", "प्रश्न 4000 अक्षरांपर्यंत लहान करा."],
    notes: ["Limit report notes to 2000 characters.", "रिपोर्ट का विवरण 2000 अक्षरों तक रखें।", "अहवालाचा तपशील 2000 अक्षरांपर्यंत ठेवा."],
    report: ["Check the report. Include a description, photo or location.", "रिपोर्ट जाँचें। विवरण, फ़ोटो या स्थान दें।", "अहवाल तपासा. वर्णन, फोटो किंवा ठिकाण द्या."],
    photo: ["Choose a JPEG, PNG or WebP image.", "JPEG, PNG या WebP फ़ोटो चुनें।", "JPEG, PNG किंवा WebP फोटो निवडा."],
    size: ["Choose an image of 5 MB or less.", "5 MB या उससे छोटी फ़ोटो चुनें।", "5 MB किंवा त्यापेक्षा लहान फोटो निवडा."],
    network: ["Connection interrupted. Check your network and try again.", "कनेक्शन टूट गया। नेटवर्क जाँचकर फिर प्रयास करें।", "जोडणी तुटली. नेटवर्क तपासून पुन्हा प्रयत्न करा."],
    offline: ["Offline", "इंटरनेट उपलब्ध नहीं है", "इंटरनेट उपलब्ध नाही"],
    timeout: ["Request timed out after 60 seconds.", "60 सेकंड में जवाब नहीं मिला।", "60 सेकंदांत उत्तर मिळाले नाही."],
    server: ["Service temporarily unavailable. Try again later.", "सेवा अस्थायी रूप से उपलब्ध नहीं है। बाद में प्रयास करें।", "सेवा तात्पुरती उपलब्ध नाही. नंतर प्रयत्न करा."],
    pipeline_not_ready: ["Chat is starting. Please wait.", "चैट शुरू हो रही है। कृपया प्रतीक्षा करें।", "चॅट सुरू होत आहे. कृपया थांबा."],
    inference_busy: ["Chat is busy.", "चैट अभी व्यस्त है।", "चॅट सध्या व्यस्त आहे."],
    llm_unavailable: ["The language model is temporarily unavailable.", "भाषा मॉडल अभी उपलब्ध नहीं है।", "भाषा मॉडेल सध्या उपलब्ध नाही."],
    limit: ["Too many requests. Please wait.", "बहुत अधिक अनुरोध आए हैं। कृपया प्रतीक्षा करें।", "खूप विनंत्या आल्या आहेत. कृपया थांबा."],
    protocol: ["No usable answer was received. Please retry your question.", "उपयोगी जवाब नहीं मिला। फिर से पूछें।", "उपयुक्त उत्तर मिळाले नाही. पुन्हा विचारा."],
    auth: ["Enter a staff token before sending a staff chat request.", "पहले कर्मचारी टोकन दर्ज करें।", "आधी कर्मचारी टोकन प्रविष्ट करा."],
    expired: ["Staff access is no longer available. Please sign in again.", "कर्मचारी सत्र समाप्त हो गया। फिर साइन इन करें।", "कर्मचारी सत्र संपले. पुन्हा साइन इन करा."],
    denied: ["You do not have permission for this request.", "इस अनुरोध की अनुमति नहीं है।", "या विनंतीसाठी परवानगी नाही."],
    unconfirmed: ["No valid report confirmation was received.", "रिपोर्ट की पुष्टि नहीं मिली।", "अहवालाची पुष्टी मिळाली नाही."],
    reportTimeout: ["Report confirmation timed out after 35 seconds.", "35 सेकंड में रिपोर्ट की पुष्टि नहीं मिली।", "35 सेकंदांत अहवालाची पुष्टी मिळाली नाही."],
    uncertain: ["Your report may have been saved. Check with staff before submitting it again.", "रिपोर्ट सहेजी गई हो सकती है। फिर भेजने से पहले कर्मचारी से जाँच कराएँ।", "अहवाल जतन झाला असू शकतो. पुन्हा पाठवण्यापूर्वी कर्मचाऱ्यांकडून खात्री करा."],
    reattach: ["Reattach your photo during review.", "समीक्षा के समय फ़ोटो फिर जोड़ें।", "तपासताना फोटो पुन्हा जोडा."],
    locate: ["Add your location again during review.", "समीक्षा के समय स्थान फिर जोड़ें।", "तपासताना ठिकाण पुन्हा जोडा."],
    review: ["Review report", "रिपोर्ट जाँचें", "अहवाल तपासा"],
    checked: ["I checked with staff and confirmed this report was not saved.", "मैंने कर्मचारी से पुष्टि की कि रिपोर्ट सहेजी नहीं गई थी।", "अहवाल जतन झाला नाही याची मी कर्मचाऱ्यांकडून खात्री केली आहे."],
    clear: ["Clear the current draft or cancel the open review first.", "पहले मसौदा हटाएँ या समीक्षा रद्द करें।", "आधी मसुदा हटवा किंवा तपासणी रद्द करा."],
    retry: ["Retry query", "फिर पूछें", "पुन्हा विचारा"],
    failure: ["Unable to process query", "प्रश्न का उत्तर नहीं मिला", "प्रश्नाचे उत्तर मिळाले नाही"],
    session: ["Could not verify staff access. Please try again.", "कर्मचारी की पुष्टि नहीं हुई। फिर प्रयास करें।", "कर्मचारी प्रवेश तपासता आला नाही. पुन्हा प्रयत्न करा."],
    token: ["The server rejected this staff token.", "कर्मचारी टोकन अस्वीकार हुआ।", "कर्मचारी टोकन नाकारले."],
    sessionTimeout: ["Staff verification timed out. Please try again.", "कर्मचारी की पुष्टि में समय लग रहा है। फिर प्रयास करें।", "कर्मचारी पडताळणीची वेळ संपली. पुन्हा प्रयत्न करा."],
    health: ["Health check timed out", "सेवा जाँच का समय समाप्त", "सेवा तपासणीची वेळ संपली"],
    limited: ["Limited service", "सीमित सेवा", "मर्यादित सेवा"],
    down: ["Service unavailable", "सेवा उपलब्ध नहीं है", "सेवा उपलब्ध नाही"],
    ready: ["Ready", "तैयार", "तयार"],
    conflict: ["The request conflicts with the current state. Check the details.", "स्थिति बदल गई है। विवरण जाँचें।", "स्थिती बदलली आहे. तपशील तपासा."],
    wait: ["Server response timed out. Please try again.", "समय पर जवाब नहीं मिला। फिर प्रयास करें।", "वेळेत उत्तर मिळाले नाही. पुन्हा प्रयत्न करा."],
  };

  // Mirror src.multilingual.detect_language for errors before a reply is available.
  const mrWords = "आहे आहेत काय मधील कोणते कोणता कोणती संख्या महिना सर्वात कमी जास्त इथे बद्दल सांगा ठिकाण प्रमाण रुग्ण झाले प्रजाती फवारणी वॉर्ड मार्गदर्शक माहिती म्हणजे कसे कशी मध्ये थांबवायची शकतोस करायची आजचे अधिकृत दाखवा वाचायचे डेंग्यूपासून माझे तुम्ही साठवते करू शकता".split(" ");
  const hiWords = "है हैं क्या में कौनसा कौनसी संख्या महीना सबसे कम ज्यादा बताएं जानकारी स्थान प्रजाति छिड़काव वार्ड दिशा-निर्देश सूचना कैसी कैसे किस के का की को से दिखाइए दिखाओ आधिकारिक कहाँ रोकें बचें".split(" ");
  function messageLanguage(query = "") {
    if (["en", "hi", "mr"].includes(langSelect?.value)) return langSelect.value;
    const words = new Set(query.match(/[\u0900-\u097F]+/gu));
    if (!words.size) return "en";
    const score = markers => markers.filter(word => words.has(word)).length;
    return score(hiWords) > score(mrWords) ? "hi" : "mr";
  }

  function local(key, lang = messageLanguage()) {
    return messages[key][{en: 0, hi: 1, mr: 2}[lang]];
  }

  // ── Dynamic Language Selection Semantics ──
  if (langSelect) {
    langSelect.addEventListener("change", () => {
      const selectedLang = langSelect.value;
      document.getElementById("historyLabel").textContent = local("history");
      if (lastHealth) showHealth(...lastHealth);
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
  const HEALTH_TIMEOUT_MS = 5000;
  const HEALTH_POLL_INTERVAL_MS = 15000;
  const SESSION_TIMEOUT_MS = 10000;
  let sessionCheck = null;

  let lastHealth;
  function showHealth(ok, data) {
    const processing = document.getElementById("text-processing");
    if (processing) processing.textContent = local(data.external_text === false ? "serverLocal" : "remote");
    if (ok && data.status === "ready") {
      const configured = data.text_provider?.check === "configuration_only";
      updateStatus("ready", local(configured ? "configured" : "ready"));
    } else if (data.retrieval?.connected || data.text_provider?.available) {
      updateStatus("loading", local("limited"));
    } else {
      updateStatus("offline", local("down"));
    }
    const engine = data.text_provider || data.ollama;
    if (mLLMEngine) mLLMEngine.textContent = engine?.available
      ? engine.model || local("configured") : local("down");
  }

  async function checkHealth() {
    const controller = new AbortController();
    const deadline = setTimeout(() => controller.abort(), HEALTH_TIMEOUT_MS);
    try {
      const response = await fetch("/health/ready", { cache: "no-store", signal: controller.signal });
      const data = await response.json();

      lastHealth = [response.ok, data];
      showHealth(...lastHealth);

      // Update Modal Metrics
      if (mVectorDB && data.retrieval) {
        mVectorDB.textContent = data.retrieval.connected
          ? `${data.retrieval.backend || "Vector store"} (${data.retrieval.vector_count} vecs)`
          : "Disconnected";
      }
      if (mApiVersion && data.version) {
        mApiVersion.textContent = data.version;
      }
    } catch (err) {
      lastHealth = null;
      showHealth(false, {});
      updateStatus("offline", controller.signal.aborted ? local("health") : local("offline"));
      if (mVectorDB) mVectorDB.textContent = "Unreachable";
      if (mLLMEngine) mLLMEngine.textContent = "Unreachable";
      if (mApiVersion) mApiVersion.textContent = "Unknown";
    } finally {
      clearTimeout(deadline);
      // Schedule only after the body completes or the request fails.
      setTimeout(checkHealth, HEALTH_POLL_INTERVAL_MS);
    }
  }

  function updateStatus(state, text) {
    if (!statusIndicator) return;
    statusIndicator.title = text;
    statusIndicator.className = `status-indicator ${state}`;
    const txtEl = statusIndicator.querySelector(".status-text");
    if (txtEl) txtEl.textContent = text;
  }

  checkHealth();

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
    if (reportReview) {
      reportReview = null;
      questionInput.value = "";
      questionInput.dispatchEvent(new Event("input"));
      clearAttachedPhoto();
      clearAttachedGps();
    }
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

  function cancelSessionCheck() {
    if (sessionCheck) {
      sessionCheck.abort();
      sessionCheck = null;
      saveRoleBtn.disabled = false;
    }
    if (staffTokenInput) staffTokenInput.setCustomValidity("");
  }

  if (staffTokenInput) staffTokenInput.addEventListener("input", cancelSessionCheck);

  function closeRoleModal() {
    cancelSessionCheck();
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
        cancelSessionCheck();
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
      if (sessionCheck || pendingTurn?.report) return;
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
        const controller = new AbortController();
        sessionCheck = controller;
        saveRoleBtn.disabled = true;
        const deadline = setTimeout(() => controller.abort(), SESSION_TIMEOUT_MS);
        let session;
        try {
          const resp = await fetch("/auth/session", {
            headers: { "Authorization": `Bearer ${tok}` },
            cache: "no-store",
            signal: controller.signal,
          });
          if (!resp.ok) {
            resp.body?.cancel().catch(() => {});
            if (sessionCheck === controller) {
              rejectToken([401, 403].includes(resp.status)
                ? local("token")
                : local("session"));
            }
            return;
          }
          session = await resp.json();
          if (sessionCheck !== controller) return;
          if (!session?.authenticated) {
            rejectToken(local("token"));
            return;
          }
        } catch {
          if (sessionCheck === controller) {
            rejectToken(controller.signal.aborted
              ? local("sessionTimeout")
              : local("session"));
          }
          return;
        } finally {
          clearTimeout(deadline);
          if (sessionCheck === controller) {
            sessionCheck = null;
            saveRoleBtn.disabled = false;
          }
        }
        nextRole = session.role === "admin" ? "administrator" : "field_worker";
      }

      if (pendingTurn?.report) return;
      if (staffTokenInput) staffTokenInput.setCustomValidity("");
      if (nextRole === "citizen") {
        tryStorage(() => sessionStorage.removeItem(STAFF_TOKEN_KEY));
      } else if (!tryStorage(() => sessionStorage.setItem(STAFF_TOKEN_KEY, tok))) {
        rejectToken("Staff sign-in requires browser session storage. Enable it and try again.");
        return;
      }
      currentRole = nextRole;
      tryStorage(() => localStorage.setItem(ROLE_STORAGE_KEY, currentRole));
      if (staffTokenInput) staffTokenInput.value = "";
      updateRoleUI();
      resetConversationContextForRole();
      closeRoleModal();
      announceToScreenReader(`Role switched to ${currentRole}`);
    });
  }

  updateRoleUI();

  // ── 4. Conversation History Management (localStorage) ──
  function publicSourceLabels(data) {
    if (!Array.isArray(data?.sources)) return [];
    const labels = data.sources.map(source => {
      const label = typeof source === "string" ? source
        : source?.title || source?.source || source?.document;
      if (typeof label !== "string") return "";
      // Only the indexed public corpus layout can supply a path as a document label.
      const file = label === source?.document && /^raw[\\/]docs[\\/]([^\\/]+\.(?:txt|pdf))$/i.exec(label);
      return file ? file[1] : label.trim();
    }).filter(label => label && !/[\\/]|chunk/i.test(label));
    return Array.from(new Set(labels)).slice(0, 5);
  }

  function safeCitizenAssistantData(data) {
    const metadata = data && data.metadata ? data.metadata : {};
    return {
      answer: data && typeof data.answer === "string" ? data.answer : "",
      sources: publicSourceLabels(data),
      metadata: {
        route: metadata.route || null,
        data_provenance: metadata.data_provenance || null,
        language: ["en", "hi", "mr"].includes(metadata.language) ? metadata.language : null,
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
        const report = message.report;
        if (!report || typeof report.report_id !== "string" || !report.report_id.trim() ||
            typeof report.status !== "string" || !/^[a-z_]+$/.test(report.status)) return null;
        return {
          role: "report",
          report: {
            report_id: report.report_id || null,
            created_at: typeof report.created_at === "string" ? report.created_at : null,
            ai_visual_assessment: typeof report.ai_visual_assessment === "string" ? report.ai_visual_assessment : null,
            ai_risk_score: typeof report.ai_risk_score === "string" ? report.ai_risk_score : null,
            status: report.status || null,
            language: typeof report.language === "string" ? report.language : null,
          },
          timestamp: message.timestamp,
        };
      }
      return null;
    }).filter(Boolean) : [];
    return {
      id: conv.id,
      title: typeof conv.title === "string" ? conv.title : "New Conversation",
      createdAt: conv.createdAt || new Date().toISOString(),
      access_mode: "citizen",
      messages,
    };
  }

  const preferenceKey = STORAGE_KEY + "_disabled";
  const saveHistory = document.getElementById("saveCitizenHistory");
  function recent(conv) {
    const age = Date.now() - Date.parse(conv.createdAt);
    return age >= 0 && age < 30 * 86400000;
  }
  saveHistory.addEventListener("change", () => {
    if (saveHistory.checked) {
      tryStorage(() => localStorage.removeItem(preferenceKey));
    } else {
      tryStorage(() => localStorage.removeItem(STORAGE_KEY));
      tryStorage(() => localStorage.setItem(preferenceKey, "1"));
    }
  });
  window.addEventListener("storage", event => {
    if (event.key === preferenceKey) saveHistory.checked = event.newValue !== "1";
  });

  function loadConversationsFromStorage() {
    document.getElementById("historyPreference").hidden = currentRole !== "citizen";
    tryStorage(() => { saveHistory.checked = localStorage.getItem(preferenceKey) !== "1"; });
    if (!saveHistory.checked) {
      conversations = [];
      return;
    }
    if (currentRole !== "citizen") {
      conversations = [];
      return;
    }
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      conversations = Array.isArray(parsed)
        ? parsed.filter((conv) => conv && conv.access_mode === "citizen" &&
            typeof conv.id === "string" && conv.id).map(safeCitizenConversation).filter(recent)
        : [];
    } catch {
      conversations = [];
      return;
    }
    // A quota failure must not discard history we successfully read.
    saveConversationsToStorage();
  }

  function saveConversationsToStorage() {
    if (currentRole !== "citizen" || !saveHistory.checked) return;
    try {
      const publicConversations = conversations
        .filter((conv) => conv && conv.access_mode === "citizen")
        .map(safeCitizenConversation).filter(recent);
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
      delBtn.disabled = Boolean(pendingTurn?.report && pendingTurn.owner === conv);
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

    activeConversationId = id;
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
        } else if (msg.role === "error") {
          appendAssistantError(msg.text, msg.query, null, msg.lang, msg.retry);
        } else if (msg.role === "report") {
          appendCitizenReportCardDOM(msg.report);
        } else if (msg.role === "reportError") {
          appendReportRecovery(msg);
        }
      });
      if (pendingTurn?.owner === conv) chatStream.appendChild(pendingTurn.indicator);
      scrollToBottom();
    }
  }

  function startNewConversation() {
    closeReportWorkflow();
    const newConv = {
      id: "conv_" + Date.now(),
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
      questionInput.focus();
    }
  }

  function cancelDeletedChat() {
    if (!pendingTurn || conversations.includes(pendingTurn.owner)) return;
    activeRequestId++;
    activeAbortController.abort();
    finishRequest();
  }

  function deleteConversation(id) {
    conversations = conversations.filter((c) => c.id !== id);
    cancelDeletedChat();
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
    cancelDeletedChat();
    saveConversationsToStorage();
    startNewConversation();
  }

  if (newChatBtn) newChatBtn.addEventListener("click", () => { startNewConversation(); closeSidebar(); });
  if (clearHistoryBtn) clearHistoryBtn.addEventListener("click", clearAllConversations);

  loadConversationsFromStorage();
  if (conversations.length > 0) {
    activeConversationId = conversations[0].id;
    renderConversationList();
    selectConversation(activeConversationId);
  } else {
    startNewConversation();
  }

  function recordMessage(role, payload, conv) {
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
    cancelSessionCheck();
    tryStorage(() => sessionStorage.removeItem(STAFF_TOKEN_KEY));
    currentRole = "citizen";
    tryStorage(() => localStorage.setItem(ROLE_STORAGE_KEY, currentRole));
    updateRoleUI();
    resetConversationContextForRole();
  }

  // ── 5. Auto-Expanding Input & Character Counter ──
  questionInput.addEventListener("input", () => {
    questionInput.style.height = "auto";
    questionInput.style.height = Math.min(questionInput.scrollHeight, 140) + "px";

    const len = Array.from(questionInput.value.trim()).length;
    charCounter.textContent = len > 0 ? `${len} chars` : "";
  });

  questionInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!isRequestPending) {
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
        appendAssistantWarning(local("size", messageLanguage(questionInput.value)));
        photoInput.value = "";
        return;
      }

      if (!file.type.startsWith("image/")) {
        appendAssistantWarning(local("photo", messageLanguage(questionInput.value)));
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
        appendAssistantWarning(local("size", messageLanguage(questionInput.value)));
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
  // A report may already be committed even when its receipt is still in flight.
  function protectReport(busy) {
    for (const button of [clearBtn, clearHistoryBtn, roleSwitchBtn, sidebarRoleBtn]) {
      if (button) button.disabled = busy;
    }
    renderConversationList();
  }

  function startRequest() {
    isRequestPending = true;
    askForm.setAttribute("aria-busy", "true");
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
    askForm.setAttribute("aria-busy", "false");
    activeAbortController = null;
    const wasReport = pendingTurn?.report;
    pendingTurn = null;
    if (wasReport) protectReport(false);
    if (sendBtn) sendBtn.disabled = false;
    reportSubmitBtn.disabled = false;
    cancelReportBtn.disabled = false;
    if (questionInput) {
      questionInput.disabled = false;
      if (document.activeElement === document.body || askForm.contains(document.activeElement)) {
        questionInput.focus({ preventScroll: true });
      }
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

  function failureKey(response, data, report) {
    const status = response.status;
    if (status === 429) return "limit";
    if (status === 401) return "auth";
    if (status === 403) return "denied";
    if (status === 409) return "conflict";
    if (status === 408 || status === 504) return "wait";
    if (status === 503) {
      const type = data?.metadata?.error_type;
      if (["credentials", "quota", "model", "configuration"].includes(data?.metadata?.provider_error)) return "setup";
      if (type === "retrieval_failed") return "retrieval";
      if (["pipeline_not_ready", "inference_busy", "llm_unavailable"].includes(type)) return type;
    }
    if (report && status === 413) return "size";
    if (report && status === 415) return "photo";
    if ([400, 413, 415, 422].includes(status)) {
      const issues = Array.isArray(data?.detail) ? data.detail : [data?.detail];
      if (issues.some(issue => issue?.type === "string_too_long" &&
          Array.isArray(issue.loc) && issue.loc.at(-1) === (report ? "user_query" : "question"))) {
        return report ? "notes" : "long";
      }
      return report ? "report" : "invalid";
    }
    return "server";
  }

  function retryHint(response, lang) {
    const seconds = Number(response.headers.get("Retry-After"));
    if (!Number.isSafeInteger(seconds) || seconds <= 0) return "";
    if (lang === "hi") return ` ${seconds} सेकंड बाद फिर प्रयास करें।`;
    if (lang === "mr") return ` ${seconds} सेकंदांनी पुन्हा प्रयत्न करा.`;
    return ` Try again in ${seconds} seconds.`;
  }

  async function readResponseBody(response, signal) {
    try {
      return await response.json();
    } catch (err) {
      // Keep the HTTP error fallback for non-JSON bodies, but propagate timeouts.
      if (response.ok || signal.aborted) throw err;
      return {};
    }
  }

  async function readChatAnswer(response) {
    const mediaType = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
    if (response.status === 204 || mediaType !== "application/json") {
      await response.body?.cancel();
      return null;
    }
    try {
      return await response.json();
    } catch (err) {
      if (err instanceof SyntaxError) return null;
      throw err;
    }
  }

  async function submitMessage(e, explicitReport) {
    e.preventDefault();
    const query = questionInput.value.trim();
    const hasPhoto = !!attachedPhotoFile;
    const hasGps = !!attachedGpsLocation;

    if (isRequestPending) return;
    if (reportReview && !explicitReport) {
      appendAssistantWarning(local("review", reportReview.notice.lang));
      return;
    }
    const shouldRouteToReports = explicitReport === true;
    const lang = messageLanguage(query);
    const length = Array.from(query).length; // Python/Pydantic count Unicode code points.
    let invalid;
    if (shouldRouteToReports) {
      if (!query && !hasPhoto && !hasGps) invalid = "report";
      if (length > 2000) invalid = "notes";
    } else {
      if (!query) invalid = "empty";
      if (length > 4000) invalid = "long";
    }
    if (invalid) {
      appendAssistantWarning(local(invalid, lang));
      questionInput.focus();
      return;
    }
    if (!shouldRouteToReports && currentRole !== "citizen" && !getStaffToken()) {
      openRoleModal();
      if (staffTokenInput) {
        staffTokenInput.setCustomValidity(local("auth", lang));
        staffTokenInput.reportValidity();
        staffTokenInput.focus();
      }
      announceToScreenReader(local("auth", lang));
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
    // Navigation changes the selected id, but never the owner of an in-flight turn.
    const owner = conversations.find((conv) => conv.id === activeConversationId);
    const ownsTurn = () => currentRequestId === activeRequestId && conversations.includes(owner);
    const reportKey = shouldRouteToReports
      ? reportReview?.notice?.reportKey || window.crypto?.randomUUID?.()
      : null;
    const reportFailure = (message, uncertain = true) => {
      // Tab-only recovery. Never retain the file or coordinates for replay.
      const notice = { role: "reportError", lang, message, uncertain, reportKey: uncertain ? reportKey : null, query, hasPhoto, hasGps };
      owner.messages.push(notice);
      if (owner.id === activeConversationId) appendReportRecovery(notice);
    };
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
      recordMessage("user", { text: userMsgText, media: userMediaPayload }, owner);

      questionInput.value = "";
      questionInput.style.height = "auto";
      charCounter.textContent = "";

      let loadingFlow = "ask";
      if (shouldRouteToReports) {
        loadingFlow = hasPhoto ? "vision" : "report";
      }
      loadingId = appendLoadingIndicator(loadingFlow);
      pendingTurn = { owner, report: shouldRouteToReports, indicator: document.getElementById(loadingId) };

      if (shouldRouteToReports) {
        protectReport(true);
        const formData = new FormData();
        // The optional parent gateway forwards form bodies but filters custom headers.
        if (reportKey) formData.append("idempotency_key", reportKey);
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
        if (reportReview) {
          owner.messages = owner.messages.filter(msg => msg !== reportReview.notice);
          reportReview.row.remove();
          reportReview = null;
        }
        clearAttachedPhoto();
        clearAttachedGps();
        const response = await fetch("/reports", {
          method: "POST",
          headers: reportKey ? { "Idempotency-Key": reportKey } : {},
          body: formData,
          signal: signal,
        });

        if (!ownsTurn()) return;
        const reportData = await readResponseBody(response, signal);
        if (!ownsTurn()) return;

        if ([400, 401, 403, 409, 413, 415, 422, 429].includes(response.status)) {
          const hint = response.status === 429 ? retryHint(response, lang) : "";
          reportFailure(local(failureKey(response, reportData, true), lang) + hint, false);
        } else if (!response.ok || typeof reportData?.report_id !== "string" ||
                   !reportData.report_id.trim() || reportData.status !== "pending_verification") {
          reportFailure(local("unconfirmed", lang));
        } else {
          if (owner.id === activeConversationId) appendCitizenReportCardDOM(reportData);
          recordMessage("report", { report: reportData }, owner);
        }
      } else {
        const response = await fetch("/ask", {
          method: "POST",
          headers: buildAskHeaders(),
          body: JSON.stringify({
            question: query,
            language: langSelect ? langSelect.value : "auto",
            ...(owner?.serverConversationId
              ? { conversation_id: owner.serverConversationId } : {}),
          }),
          signal: signal,
        });

        if (!ownsTurn()) return;
        const data = response.ok
          ? await readChatAnswer(response)
          : await readResponseBody(response, signal);
        if (!ownsTurn()) return;

        if (!response.ok) {
          if ((response.status === 401 || response.status === 403) && currentRole !== "citizen") {
            invalidateChatStaffSession();
            appendAssistantWarning(local("expired", lang));
            return;
          }
          const retry = failureKey(response, data, false) !== "setup" &&
            ([408, 429].includes(response.status) || response.status >= 500);
          const hint = [429, 503].includes(response.status) ? retryHint(response, lang) : "";
          appendAssistantError(local(failureKey(response, data, false), lang) + hint, query, owner, lang, retry);
        } else if (!appendAssistantMessageDOM(data, owner.id === activeConversationId)) {
          appendAssistantError(local("protocol", lang), query, owner, lang);
        } else {
          if (typeof data.conversation_id === "string") {
            owner.serverConversationId = data.conversation_id;
          }
          recordMessage("assistant", { data }, owner);
        }

        if (hasPhoto) clearAttachedPhoto();
        if (hasGps) clearAttachedGps();
      }
    } catch (err) {
      if (!ownsTurn()) return;
      if (shouldRouteToReports) {
        reportFailure(local(signal.aborted ? "reportTimeout" : "unconfirmed", lang));
      } else {
        const key = signal.aborted ? "timeout" : navigator.onLine ? "network" : "offline";
        appendAssistantError(local(key, lang), query, owner, lang);
      }
    } finally {
      clearTimeout(timeoutId);
      if (currentRequestId === activeRequestId) {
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

  function appendAssistantMessageDOM(data, visible = true) {
    const message = buildAssistantMessage(data);
    if (!message) return false;
    if (visible) {
      chatStream.appendChild(message.row);
      scrollToBottom();
      announceToScreenReader(message.note ? `New response received. ${message.note}` : "New response received.");
    }
    return true;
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
  function clearChat() {
    if (pendingTurn?.report) return;
    const conv = conversations.find(c => c.id === activeConversationId);
    if (!conv) return;
    if (pendingTurn?.owner === conv) {
      activeRequestId++;
      activeAbortController?.abort();
      finishRequest();
    }
    conv.messages = [];
    conv.title = "New Conversation";
    conv.serverConversationId = null;
    clearAttachedPhoto();
    clearAttachedGps();
    saveConversationsToStorage();
    selectConversation(conv.id);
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
    if (meta.language === "hi") {
      const intro = meta.route === "hybrid" ? "स्वास्थ्य सलाह संदर्भ सामग्री से ली गई है। " : "";
      return intro + "वार्ड के आँकड़े केवल उदाहरण हैं। ये नाशिक के आधिकारिक निगरानी रिकॉर्ड नहीं हैं।";
    }
    if (meta.language === "mr") {
      const intro = meta.route === "hybrid" ? "आरोग्य मार्गदर्शन संदर्भ साहित्यातून घेतले आहे. " : "";
      return intro + "प्रभागाची आकडेवारी नमुन्यासाठी आहे. या नाशिकच्या अधिकृत निगराणी नोंदी नाहीत.";
    }
    if (meta.route === "hybrid") {
      return "Health guidance comes from reference material; the ward figures shown here are demo values, not official Nashik surveillance records.";
    }
    return "Ward figures shown here are demo values, not official Nashik surveillance records.";
  }

  function buildAssistantMessage(data) {
    if (!data || typeof data !== "object" || Array.isArray(data) || typeof data.answer !== "string") {
      return false;
    }
    const { answer } = data;

    const row = document.createElement("div");
    row.className = "msg-row assistant";

    const cleanAnswer = sanitizeCitizenText(answer);
    if (!cleanAnswer || /^(null|undefined|NaN|\[object Object\])$/i.test(cleanAnswer.trim())) return false;
    const formattedAnswer = renderMarkdown(cleanAnswer);

    const lang = ["en", "hi", "mr"].includes(data.metadata?.language)
      ? data.metadata.language : messageLanguage();
    const note = demoDataNote({...data.metadata, language: lang});
    const demoHTML = note
      ? `<div class="demo-note"><span class="route-pill structured">${local("demoBadge", lang)}</span><span>${escapeHtml(note)}</span></div>`
      : "";

    let evidenceHTML = "";
    const uniqueItems = publicSourceLabels(data);
    if (uniqueItems.length) {
      evidenceHTML = `
        <details class="evidence-details">
          <summary class="evidence-summary">${local("sourceTitle", lang)} &middot; ${uniqueItems.length}</summary>
          <ul class="evidence-list">
            ${uniqueItems.map((item) => `<li class="evidence-item">${escapeHtml(item)}</li>`).join("")}
          </ul>
        </details>
      `;
    }

    row.innerHTML = `
      <div class="msg-bubble">
        ${demoHTML}
        <div class="formatted-answer">${formattedAnswer}</div>
        ${evidenceHTML}
      </div>
    `;

    // A demo notice or source list must not make an empty Markdown answer look valid.
    if (!row.querySelector(".formatted-answer").textContent.trim()) return false;
    return { row, note };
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

  function appendReportRecovery(notice) {
    const { lang } = notice;
    let text = notice.message;
    if (notice.uncertain) text += " " + local("uncertain", lang);
    if (notice.hasPhoto) text += " " + local("reattach", lang);
    if (notice.hasGps) text += " " + local("locate", lang);
    const bubble = appendAssistantNotice("system", "CITIZEN REPORT", `<p>${escapeHtml(text)}</p>`);
    const review = document.createElement("button");
    review.type = "button";
    review.className = "clear-btn";
    review.textContent = local("review", lang);
    if (notice.uncertain) {
      const label = document.createElement("label");
      const checked = document.createElement("input");
      checked.type = "checkbox";
      review.disabled = true;
      checked.addEventListener("change", () => { review.disabled = !checked.checked; });
      label.append(checked, " " + local("checked", lang));
      bubble.append(label);
    }
    review.addEventListener("click", () => {
      if (isRequestPending) return;
      if (questionInput.value.trim() || attachedPhotoFile || attachedGpsLocation || reportReview) {
        appendAssistantWarning(local("clear"));
        return;
      }
      reportReview = { notice, row: bubble.closest(".msg-row") };
      questionInput.value = notice.query;
      questionInput.dispatchEvent(new Event("input"));
      focusReportInput();
    });
    bubble.append(review);
    scrollToBottom();
    announceToScreenReader(text);
  }

  function appendAssistantError(errorMsg, originalQuery, owner, lang, retry = true) {
    if (owner) {
      // Retry notices belong to this tab only. The storage allowlist omits them.
      owner.messages.push({ role: "error", lang, retry, text: errorMsg, query: originalQuery });
      if (owner.id !== activeConversationId) return;
    }
    const bubble = appendAssistantNotice(
      "error",
      local("errorBadge", lang),
      `<p><strong>${local("failure", lang)}:</strong> ${escapeHtml(errorMsg)}</p>`,
      "#f87171"
    );

    announceToScreenReader(errorMsg);
    if (!retry) return;
    const retryBtn = document.createElement("button");
    retryBtn.className = "chip-btn";
    retryBtn.style.cssText = "margin-top: 10px; border-color: #f87171; color: #f87171;";
    retryBtn.dataset.query = originalQuery;
    retryBtn.textContent = local("retry", lang);
    bubble.appendChild(retryBtn);

    scrollToBottom();
  }
});
