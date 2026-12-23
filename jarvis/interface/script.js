(() => {
  const micBtn = document.getElementById("micBtn");
  const sistemaAtivo = document.getElementById("sistemaAtivo");
  const bootMessage = document.getElementById("bootMessage");
  const systemLog = document.getElementById("systemLog");
  const bars = document.querySelectorAll(".loading-progress");

  const AGENT_ID = (
    document.querySelector("elevenlabs-convai")?.getAttribute("agent-id") || ""
  ).trim();
  const USE_ELEVEN = AGENT_ID && !AGENT_ID.includes("SEU_AGENT_ID");
  const API = "";

  let listening = false;
  let busy = false;
  let sessionOn = false;
  let recognition = null;

  function log(msg) {
    if (!systemLog) return;
    const line = document.createElement("div");
    line.textContent = msg;
    systemLog.prepend(line);
    while (systemLog.children.length > 10) systemLog.removeChild(systemLog.lastChild);
  }

  function setUi(state, text) {
    listening = state === "listening";
    micBtn.classList.toggle("listening", listening || state === "busy" || sessionOn);
    if (state === "listening") {
      sistemaAtivo.textContent = "OUVINDO...";
      sistemaAtivo.style.color = "#ff4d5a";
      bootMessage.textContent = text || "CANAL DE VOZ ABERTO. FALE SEU COMANDO.";
    } else if (state === "busy") {
      sistemaAtivo.textContent = "PROCESSANDO...";
      sistemaAtivo.style.color = "#00e5ff";
      bootMessage.textContent = text || "PROCESSANDO SOLICITAÇÃO...";
    } else if (sessionOn) {
      sistemaAtivo.textContent = "SESSÃO ATIVA";
      sistemaAtivo.style.color = "#39ff8a";
      bootMessage.textContent = text || "SESSÃO ATIVA — ESPAÇO PARA ENCERRAR.";
    } else {
      sistemaAtivo.textContent = "SISTEMA ATIVO";
      sistemaAtivo.style.color = "";
      bootMessage.textContent =
        text ||
        "VIVIANE ONLINE. TV BOX, PC E AGENDA PRONTOS. SISTEMA INICIADO";
    }
  }

  async function speak(text) {
    try {
      const res = await fetch(`${API}/api/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error("tts");
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      await new Promise((resolve, reject) => {
        audio.onended = () => {
          URL.revokeObjectURL(url);
          resolve();
        };
        audio.onerror = reject;
        audio.play().catch(reject);
      });
    } catch {
      await new Promise((resolve) => {
        const u = new SpeechSynthesisUtterance(text);
        u.lang = "pt-BR";
        u.onend = resolve;
        speechSynthesis.speak(u);
      });
    }
  }

  async function askJarvis(query) {
    busy = true;
    setUi("busy", `CONSULTA: ${query}`);
    log(`[USER] ${query}`);
    try {
      const res = await fetch(`${API}/api/jarvis`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query }),
      });
      const data = await res.json();
      const answer = data.response || data.result || data.error || "Sem resposta.";
      log(`[JARVIS] ${answer}`);
      bootMessage.textContent = answer;
      await speak(answer);
    } catch (err) {
      const msg = `Falha de comunicação: ${err.message || err}`;
      log(`[ERROR] ${msg}`);
      bootMessage.textContent = msg;
    } finally {
      busy = false;
      if (sessionOn) listenOnce();
      else setUi("idle");
    }
  }

  function ensureRecognition() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return null;
    if (recognition) return recognition;
    recognition = new SR();
    recognition.lang = "pt-BR";
    recognition.interimResults = false;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;
    recognition.onresult = (ev) => {
      const text = ev.results[0][0].transcript;
      askJarvis(text);
    };
    recognition.onerror = (ev) => {
      log(`[VOICE] ${ev.error || "erro"}`);
      if (sessionOn && !busy) setTimeout(listenOnce, 400);
      else setUi("idle");
    };
    recognition.onend = () => {
      if (sessionOn && !busy) {
        /* wait for askJarvis to re-arm, or re-listen if silence */
      }
    };
    return recognition;
  }

  function listenOnce() {
    const rec = ensureRecognition();
    if (!rec) {
      const typed = prompt("Digite o comando para JARVIS:");
      if (typed) askJarvis(typed);
      else {
        sessionOn = false;
        setUi("idle");
      }
      return;
    }
    setUi("listening");
    try {
      rec.start();
    } catch {
      setTimeout(() => {
        try { rec.start(); } catch (_) {}
      }, 300);
    }
  }

  function toggleLocalSession() {
    if (busy) return;
    if (sessionOn) {
      sessionOn = false;
      try { recognition && recognition.stop(); } catch (_) {}
      setUi("idle", "SESSÃO ENCERRADA.");
      log("[VOICE] SESSION OFF");
      return;
    }
    sessionOn = true;
    log("[VOICE] SESSION ON (contínua)");
    speak("Sistemas online, senhor. Pode falar.").then(listenOnce);
  }

  function toggleElevenLabs() {
    const host = document.querySelector("elevenlabs-convai");
    if (!host) return toggleLocalSession();
    const root = host.shadowRoot;
    let btn = null;
    if (root) {
      btn =
        root.querySelector("button") ||
        root.querySelector("[part='trigger']") ||
        root.querySelector("[aria-label*='call' i]");
    }
    if (btn) btn.click();
    else host.click();
    sessionOn = !sessionOn;
    setUi(sessionOn ? "listening" : "idle");
  }

  function toggleVoice() {
    if (USE_ELEVEN) toggleElevenLabs();
    else toggleLocalSession();
  }

  micBtn.addEventListener("click", (e) => {
    e.preventDefault();
    toggleVoice();
  });

  window.addEventListener("keydown", (e) => {
    if (e.code === "Space") {
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || e.target.isContentEditable) return;
      e.preventDefault();
      toggleVoice();
    }
    if (e.key === "/" && !e.ctrlKey && !e.metaKey) {
      const tag = (e.target && e.target.tagName) || "";
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      e.preventDefault();
      const typed = prompt("Comando para JARVIS:");
      if (typed) askJarvis(typed);
    }
  });

  setInterval(() => {
    bars.forEach((el) => {
      const cur = parseFloat(el.style.width) || 50;
      const next = Math.max(35, Math.min(98, cur + (Math.random() * 14 - 7)));
      el.style.width = `${next.toFixed(0)}%`;
    });
  }, 2600);

  fetch(`${API}/api/health`)
    .then((r) => r.json())
    .then((h) => {
      log(`[BOOT] NUCLEO ONLINE`);
      log(`[LLM] openai=${h.openai} groq=${h.groq}`);
      log(USE_ELEVEN ? "[MODE] ELEVENLABS WIDGET" : "[MODE] SESSAO LOCAL CONTINUA");
      log("[HINT] ESPACO=SESSAO  /=DIGITAR");
    })
    .catch(() => log("[BOOT] API OFFLINE"));
})();
