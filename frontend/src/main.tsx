import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, chatStream, cite } from "./api";
import "./style.css";
import {PcmPlayer, ConversationMic} from './voice';

type Source = {
  number: number;
  url: string;
  title: string;
  excerpt: string;
  snippet_only: boolean;
  retrieved: string;
};
type Message = {
  id: string;
  role: string;
  text: string;
  status: string;
  turn_id: string;
  sources: Source[];
};
type Conversation = { id: string; title: string };
type Settings = {
  runtime: "ollama" | "llamacpp";
  search_context_policy: "legacy" | "compact";
  search_evidence_budget: number;
  model: string;
  num_ctx: number;
  max_tokens: number;
  voice: string;
  speed: number;
  auto_speak: boolean;
  auto_send: boolean;
  theme: string;
  stt_model: string;
  tts_model: string;
};
const identifier = () => crypto.randomUUID();
function App() {
  const [conversations, setConversations] = useState<Conversation[]>([]),
    [cid, setCid] = useState(""),
    [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState(""),
    [searchMode, setSearchMode] = useState<"auto" | "off" | "always">("auto"),
    [query, setQuery] = useState(""),
    [activeQuery, setActiveQuery] = useState(""),
    [state, setState] = useState("ready"),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [settings, setSettings] = useState<Settings | null>(null),
    [health, setHealth] = useState<any>(null),
    [drawer, setDrawer] = useState(false),
    [sidebar, setSidebar] = useState(false);
  const [prompt, setPrompt] = useState(""),
    [versions, setVersions] = useState<any[]>([]),
    [prefs, setPrefs] = useState<any[]>([]),
    [preference, setPreference] = useState("");
  const [memories, setMemories] = useState<any[]>([]);
  const [context, setContext] = useState<any>(null),
    [timings, setTimings] = useState<any>(null),
    [warning, setWarning] = useState(""),
    [recording, setRecording] = useState(false),
    [seconds, setSeconds] = useState(0);
  const [examples, setExamples] = useState<any[]>([]),
    [editing, setEditing] = useState<{
      id: string;
      text: string;
      included: boolean;
    } | null>(null),
    [notice, setNotice] = useState("");
  const [playFallback, setPlayFallback] = useState(false),
    [playing, setPlaying] = useState(false);
  const [conversationMode,setConversationMode]=useState(false);
  const liveMic=useRef<ConversationMic|null>(null);
  const pcmPlayer=useRef(new PcmPlayer());
  const latestSend=useRef<(value:string)=>void>(()=>{});
  const voiceMetrics=useRef<Record<string,number>|null>(null);
  const holdActive = useRef(false),
    micStarting = useRef(false);
  const controller = useRef<AbortController | null>(null),
    turn = useRef(""),
    epoch = useRef(0),
    audio = useRef<HTMLAudioElement | null>(null),
    audioJob = useRef(""),
    recorder = useRef<MediaRecorder | null>(null),
    stream = useRef<MediaStream | null>(null),
    recordTimer = useRef<ReturnType<typeof setInterval> | null>(null),
    discard = useRef(false),
    end = useRef<HTMLDivElement | null>(null),
    transcript = useRef<HTMLTextAreaElement | null>(null),
    selected = useRef("");
  useEffect(() => {
    selected.current = cid;
  }, [cid]);
  async function refresh(loadSettings = false) {
    const [cs, ss, pp] = await Promise.all([
      api("/conversations"),
      loadSettings ? api("/settings") : Promise.resolve(null),
      api("/preferences"),
    ]);
    setConversations(cs);
    if (ss) setSettings(ss);
    setPrefs(pp);
  }
  async function checkHealth() {
    try {
      setHealth(await api("/health"));
    } catch {
      setError("Cannot reach IM. Start it with ./scripts/start.");
    }
  }
  useEffect(() => {
    refresh(true).catch((e) => setError(e.message));
    checkHealth();
    const timer = setInterval(checkHealth, 30000);
    return () => {
      clearInterval(timer);
      epoch.current++;
      controller.current?.abort();
      stream.current?.getTracks().forEach((t) => t.stop());
      audio.current?.pause();
      void liveMic.current?.stop();
      pcmPlayer.current.close();
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = settings?.theme || "dark";
  }, [settings?.theme]);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, state]);
  function resetAudio() {
    pcmPlayer.current.stop();
    audio.current?.pause();
    if (audio.current) {
      audio.current.removeAttribute("src");
      audio.current.load();
    }
    audio.current = null;
    setPlaying(false);
    setPlayFallback(false);
    if (audioJob.current) {
      api("/audio/" + audioJob.current, "DELETE").catch(() => {});
      audioJob.current = "";
    }
  }
  function stop() {
    epoch.current++;
    controller.current?.abort();
    controller.current = null;
    resetAudio();
    discard.current = true;
    if (recorder.current?.state === "recording") recorder.current.stop();
    stream.current?.getTracks().forEach((t) => t.stop());
    if (recordTimer.current) clearInterval(recordTimer.current);
    setRecording(false);
    setBusy(false);
    setState("cancelled");
    if (turn.current)
      api("/turns/" + turn.current + "/cancel", "POST").catch(() => {});
  }
  async function toggleConversation(){
    if(liveMic.current){await liveMic.current.stop();liveMic.current=null;setConversationMode(false);stop();return;}
    stop();setConversationMode(true);setError('');setState('preparing microphone');
    await pcmPlayer.current.unlock();
    const mic=new ConversationMic({interrupt:stop,partial:setText,state:setState,
      final:(value,metrics)=>{voiceMetrics.current=metrics;latestSend.current(value);},
      error:(message)=>{setError(message);setState('failed');setConversationMode(false);void liveMic.current?.stop();liveMic.current=null;}});
    liveMic.current=mic;
    try{await mic.start();}catch(e:any){await mic.stop();if(liveMic.current===mic)liveMic.current=null;setConversationMode(false);setError(e.message);setState('failed');}
  }
  async function newChat() {
    stop();
    try {
      const c = await api("/conversations", "POST");
      setCid(c.id);
      setMessages([]);
      setContext(null);
      setTimings(null);
      setError("");
      setWarning("");
      setState("ready");
      setSidebar(false);
      await refresh();
      transcript.current?.focus();
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function openChat(id: string) {
    stop();
    try {
      const c = await api("/conversations/" + id);
      setCid(id);
      setMessages(c.messages);
      setError("");
      setState("ready");
      setContext(null);
      setTimings(null);
      setWarning("");
      setSidebar(false);
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function deleteChat(id: string) {
    if (!confirm("Delete this conversation and its saved messages?")) return;
    stop();
    try {
      await api("/conversations/" + id, "DELETE");
      if (id === cid) {
        setCid("");
        setMessages([]);
      }
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function say(message_id?: string, preview = false) {
    resetAudio();
    const token = ++epoch.current;
    const tid = identifier();
    turn.current = tid;
    setState("synthesizing");
    setError("");
    try {
      const j = await api("/speech", "POST", {
        message_id,
        preview,
        turn_id: tid,
        voice: settings!.voice,
        speed: settings!.speed,
      });
      if (epoch.current !== token) {
        api("/audio/" + j.id, "DELETE").catch(() => {});
        return;
      }
      audioJob.current = j.id;
      const started = performance.now();
      while (epoch.current === token) {
        const status = await api("/audio/" + j.id + "/status");
        if (epoch.current !== token) return;
        if (status.cancelled || status.status === "cancelled") return;
        if (status.status === "failed")
          throw new Error(status.error || "Speech synthesis failed");
        if (status.status === 'streaming') {
          setPlaying(true);setState('speaking');
          await pcmPlayer.current.play('/api/audio/'+j.id+'/stream',status.sample_rate,()=>performance.mark(`echo:${tid}:playback-start`));
          if(epoch.current===token){setPlaying(false);setState('ready');api('/audio/'+j.id,'DELETE').catch(()=>{});audioJob.current='';}
          return;
        }
        if (status.status === "ready") {
          const a = new Audio("/api/audio/" + j.id);
          audio.current = a;
          setPlaying(true);
          a.onended = () => {
            if (epoch.current === token) {
              setPlaying(false);
              setState("ready");
              api("/audio/" + j.id, "DELETE").catch(() => {});
              audioJob.current = "";
            }
          };
          a.onerror = () => {
            if (epoch.current === token) {
              setError(
                "Audio could not play. Press Play again to regenerate it.",
              );
              setState("failed");
              setPlaying(false);
            }
          };
          setTimings((t: any) => ({
            ...t,
            synthesis_seconds: status.seconds,
            audio_ready_seconds: (performance.now() - started) / 1000,
          }));
          try {
            await a.play();
            if (epoch.current === token) setState("speaking");
          } catch {
            if (epoch.current === token) {
              setPlayFallback(true);
              setState("ready");
            }
          }
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 300));
      }
    } catch (e: any) {
      if (epoch.current === token) {
        setError("Speech: " + e.message);
        setState("failed");
        setPlaying(false);
      }
    }
  }
  async function speakProgress(tid: string, token: number, segmentId?: string) {
    const mark = (stage: string) => performance.mark(`echo:${tid}:${segmentId ?? "progress"}:${stage}`);
    mark("tts-request");
    let job = "";
    try {
      const j = await api("/speech", "POST", {progress: !segmentId, segment_id: segmentId, turn_id: tid,
        voice: settings!.voice, speed: settings!.speed});
      job = j.id;
      if (epoch.current !== token) return;
      audioJob.current = job;
      while (epoch.current === token) {
        const status = await api("/audio/" + job + "/status");
        if (status.cancelled || status.status === "failed") return;
        if(status.status==='streaming'){
          mark('audio-ready');setPlaying(true);
          try{await pcmPlayer.current.play('/api/audio/'+job+'/stream',status.sample_rate,()=>mark('playback-start'));}
          finally{if(epoch.current===token)setPlaying(false);}
          return;
        }
        if (status.status === "ready") {
          if (epoch.current !== token) return;
          mark("audio-ready");
          const a = new Audio("/api/audio/" + job);
          a.onplaying = () => mark("playback-start");
          audio.current = a;
          await new Promise<void>((resolve) => {
            a.onended = () => resolve();
            a.onerror = () => resolve();
            // Cancellation resets playback; do not leave the final reply waiting.
            const check = window.setInterval(() => {
              if (epoch.current !== token) { window.clearInterval(check); resolve(); }
            }, 100);
            a.onended = () => { window.clearInterval(check); resolve(); };
            a.onerror = () => { window.clearInterval(check); resolve(); };
            a.play().catch(() => { window.clearInterval(check); resolve(); });
          });
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 150));
      }
    } catch { /* Final answer remains available if progress audio fails. */ }
    finally {
      if (job) api("/audio/" + job, "DELETE").catch(() => {});
      if (audioJob.current === job) audioJob.current = "";
    }
  }
  async function send(override?: string, voiceSubmit=false) {
    const value = (override ?? text).trim();
    if (!value || ((!voiceSubmit) && (busy || recording)) || !settings) return;
    const inputTimings=voiceSubmit?voiceMetrics.current:null;voiceMetrics.current=null;
    stop();
    const token = ++epoch.current;
    setBusy(true);
    setError("");
    setWarning("");
    setNotice("");
    setTimings(inputTimings);
    setContext(null);
    setState("generating");
    setActiveQuery("");
    const modeForTurn = searchMode;
    if (searchMode === "always") {
      setSearchMode("auto");
      setQuery("");
    }
    const tid = identifier();
    turn.current = tid;
    const abort = new AbortController();
    controller.current = abort;
    let currentCid = cid;
    let localAssistant = identifier();
    let completedId = "";
    let complete = false;
    let progressAudio: Promise<void> | null = null;
    let segmentedAnswer = false;
    try {
      if (!currentCid) {
        const c = await api("/conversations", "POST");
        if (epoch.current !== token) return;
        currentCid = c.id;
        setCid(c.id);
      }
      setText("");
      setMessages((ms) => [
        ...ms,
        {
          id: identifier(),
          role: "user",
          text: value,
          status: "complete",
          turn_id: tid,
          sources: [],
        },
        {
          id: localAssistant,
          role: "assistant",
          text: "",
          status: "generating",
          turn_id: tid,
          sources: [],
        },
      ]);
      performance.mark(`echo:${tid}:request-send`);
      await chatStream(
        {
          conversation_id: currentCid,
          turn_id: tid,
          text: value,
          search_mode: modeForTurn,
          query,
        },
        abort.signal,
        ({ event, data }) => {
          if (epoch.current !== token) return;
          const update = (fn: (m: Message) => Message) =>
            setMessages((ms) =>
              ms.map((m) =>
                m.turn_id === tid && m.role === "assistant" ? fn(m) : m,
              ),
            );
          if (event === "status") {
            setState(data.state);
            if (data.context) setContext(data.context);
            if (data.query) setActiveQuery(data.query);
            if (data.warning) setWarning(data.warning);
          }
          if (event === "speech_segment") {
            performance.mark(`echo:${tid}:${data.segment_id}:segment-received`);
            if (data.kind === "search") setWarning(data.text);
            if (settings.auto_speak) {
              if (data.kind === "answer") segmentedAnswer = true;
              progressAudio = (progressAudio ?? Promise.resolve()).then(async () => {
                if (epoch.current === token) await speakProgress(tid, token, data.segment_id);
              });
            }
          }
          if (event === "search_progress" && !progressAudio) {
            setWarning(data.text);
            if (settings.auto_speak) progressAudio = speakProgress(tid, token);
          }
          if (event === "sources")
            update((m) => ({ ...m, sources: data.sources }));
          if (event === "text_replace")
            update((m) => ({ ...m, text: data.text }));
          if (event === "text_delta")
            update((m) => ({ ...m, text: m.text + data.text }));
          if (event === "done") {
            completedId = data.message_id;
            complete = data.status === "complete";
            setTimings({...data.timings,...inputTimings});
            if (data.context) setContext(data.context);
            setState(data.status === "interrupted" ? "cancelled" : "ready");
            update((m) => ({ ...m, id: data.message_id, status: data.status }));
          }
          if (event === "error") {
            setError(data.message);
            setState("failed");
            update((m) => ({ ...m, id: data.message_id, status: "failed" }));
          }
        },
      );
      if (epoch.current !== token) return;
      const c = await api("/conversations/" + currentCid);
      if (epoch.current !== token) return;
      setMessages(c.messages);
      await refresh();
    } catch (e: any) {
      if (epoch.current === token) {
        setError(e.message);
        setState("failed");
      }
    } finally {
      if (epoch.current === token) {
        setBusy(false);
        controller.current = null;
        if (complete && settings.auto_speak) {
          if (progressAudio) await progressAudio;
          if (epoch.current === token && !segmentedAnswer) void say(completedId);
        }
      }
    }
  }
  latestSend.current=(value)=>{void send(value,true);};
  function releaseRecording() {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }
  async function startRecording(held = false) {
    if (recording || micStarting.current || conversationMode) return;
    micStarting.current = true;
    stop();
    discard.current = false;
    const token = ++epoch.current;
    setError("");
    setSeconds(0);
    try {
      if (
        !navigator.mediaDevices?.getUserMedia ||
        typeof MediaRecorder === "undefined"
      )
        throw new Error(
          "This browser cannot record audio. Use a current Safari or Chrome at localhost.",
        );
      const media = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (epoch.current !== token || (held && !holdActive.current)) {
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = media;
      const mime = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
        "audio/webm",
      ].find((x) => MediaRecorder.isTypeSupported(x));
      const rec = new MediaRecorder(
        media,
        mime ? { mimeType: mime } : undefined,
      );
      recorder.current = rec;
      const parts: BlobPart[] = [];
      rec.ondataavailable = (e) => {
        if (e.data.size) parts.push(e.data);
      };
      rec.onerror = () => {
        if (epoch.current !== token) return;
        discard.current = true;
        setError("Recording failed. Check your microphone and try again.");
        releaseRecording();
        media.getTracks().forEach((t) => t.stop());
        setRecording(false);
        setState("failed");
        if (recordTimer.current) clearInterval(recordTimer.current);
      };
      rec.onstop = async () => {
        media.getTracks().forEach((t) => t.stop());
        if (epoch.current !== token) return;
        if (recordTimer.current) clearInterval(recordTimer.current);
        setRecording(false);
        if (discard.current) return;
        const blob = new Blob(parts, { type: rec.mimeType });
        if (!blob.size) {
          setError("Recording was empty. Try again.");
          setState("failed");
          return;
        }
        if (blob.size > 20 * 1024 * 1024) {
          setError("Recording exceeds 20MB. Try a shorter recording.");
          setState("failed");
          return;
        }
        const tid = identifier();
        turn.current = tid;
        setBusy(true);
        setState("transcribing");
        const abort = new AbortController();
        controller.current = abort;
        try {
          const body = new FormData();
          body.append("file", blob, "recording");
          const r = await fetch("/api/transcribe?turn_id=" + tid, {
            method: "POST",
            body,
            signal: abort.signal,
          });
          const j = await r.json();
          if (!r.ok) throw new Error(j.detail || "Transcription failed");
          if (epoch.current !== token) return;
          setText(j.text);
          const inputTimings={
            transcription_seconds: j.seconds,
            recording_seconds: j.duration,
            cold: j.cold,
          };setTimings(inputTimings);voiceMetrics.current=inputTimings;
          setState("ready");
          setBusy(false);
          controller.current = null;
          transcript.current?.focus();
          if (settings?.auto_send) void send(j.text,true);
        } catch (e: any) {
          if (epoch.current === token) {
            setError(e.message);
            setState("failed");
          }
        } finally {
          if (epoch.current === token) setBusy(false);
        }
      };
      rec.start(200);
      setRecording(true);
      setState("recording");
      let elapsed = 0;
      recordTimer.current = setInterval(() => {
        elapsed++;
        setSeconds(elapsed);
        if (elapsed >= 60) releaseRecording();
      }, 1000);
    } catch (e: any) {
      if (epoch.current === token) {
        setError(
          e.name === "NotAllowedError"
            ? "Microphone permission denied. Allow microphone access in your browser settings."
            : e.message,
        );
        setState("failed");
      }
    } finally {
      micStarting.current = false;
    }
  }
  async function openSettings() {
    setDrawer(true);
    setNotice("");
    try {
      const [p, ex] = await Promise.all([api("/prompt"), api("/examples")]);
      setPrompt(p.current?.text || "");
      setVersions(p.versions);
      setExamples(ex);
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function saveSettings() {
    try {
      await api("/settings", "PUT", settings);
      if (prompt.trim()) await api("/prompt", "PUT", { text: prompt });
      await refresh(true);
      await checkHealth();
      setNotice("Settings saved. Prompt changes are versioned.");
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function addPreference() {
    if (!preference.trim()) return;
    try {
      await api("/preferences", "POST", { text: preference, enabled: true });
      setPreference("");
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  }
  async function curate() {
    if (!editing) return;
    try {
      await api("/messages/" + editing.id + "/example", "PUT", {
        corrected: editing.text,
        included: editing.included,
      });
      setEditing(null);
      setExamples(await api("/examples"));
      setNotice("Correction saved. No preference or model was changed.");
    } catch (e: any) {
      setError(e.message);
    }
  }
  const patch = (key: keyof Settings, value: any) =>
    setSettings((s) => (s ? { ...s, [key]: value } : s));
  return (
    <div className="app">
      <aside className={sidebar ? "sidebar open" : "sidebar"}>
        <div className="brand">
          <span className="im">
            im<span>·</span>
          </span>
          <span>inner monologue</span>
        </div>
        <button className="new-chat" onClick={newChat}>
          <span>+</span> New conversation
        </button>
        <div className="side-label">CONVERSATIONS</div>
        <nav aria-label="Conversations">
          {conversations.map((c) => (
            <div
              key={c.id}
              className={"conversation " + (cid === c.id ? "selected" : "")}
            >
              <button onClick={() => openChat(c.id)}>{c.title}</button>
              <button
                className="delete"
                aria-label={"Delete " + c.title}
                onClick={() => deleteChat(c.id)}
              >
                ×
              </button>
            </div>
          ))}
        </nav>
        <div className="side-bottom">
          <span className="local-dot" /> On your machine{" "}
          <button onClick={openSettings} aria-label="Open settings">
            ⚙
          </button>
        </div>
      </aside>
      <main>
        <header>
          <button
            className="menu"
            onClick={() => setSidebar(!sidebar)}
            aria-label="Toggle conversations"
          >
            ☰
          </button>
          <div className="echo-heading">
            <strong>Echo</strong>
            <span>{settings?.model || "local assistant"}</span>
          </div>
          <div className="header-right">
            <button
              className={"pill " + (settings?.auto_speak ? "active" : "")}
              onClick={async () => {
                if (!settings) return;
                const ss = { ...settings, auto_speak: !settings.auto_speak };
                setSettings(ss);
                if (!ss.auto_speak) stop();
                try {
                  await api("/settings", "PUT", ss);
                } catch (e: any) {
                  setError(e.message);
                }
              }}
            >
              {settings?.auto_speak ? "◖ Auto-speak on" : "◖ Auto-speak off"}
            </button>
            <button
              className="icon"
              onClick={openSettings}
              aria-label="Settings"
            >
              ⚙
            </button>
          </div>
        </header>
        <div className="transcript" role="log" aria-label="Conversation">
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="echo-mark">
                e<span>·</span>
              </div>
              <h1>A little space to think out loud.</h1>
              <p>Talk to Echo. Your conversations stay here.</p>
              <div className="welcome-hints">
                <span>Type a thought</span>
                <span>Hold to talk</span>
                <span>Search when it helps</span>
              </div>
            </div>
          ) : (
            <div className="message-list">
              {messages.map((m) => (
                <article key={m.id} className={"message " + m.role}>
                  <div className="message-label">
                    {m.role === "user" ? "YOU" : "ECHO"}
                    {m.status !== "complete" && m.status !== "generating" && (
                      <span className="message-status">
                        {m.status === "truncated"
                          ? "response limit reached"
                          : m.status}
                      </span>
                    )}
                  </div>
                  <div className="message-content">
                    {m.text ? (
                      <Markdown
                        remarkPlugins={[remarkGfm]}
                        skipHtml
                        components={{
                          img: () => null,
                          a: ({ href, children }) => {
                            const label = String(children),
                              numeric = /^\d+$/.test(label),
                              source = numeric
                                ? m.sources.find((s) => s.number === +label)
                                : undefined;
                            return numeric && !source ? (
                              <span title="No retrieved source for this citation">
                                [{label}]
                              </span>
                            ) : (
                              <a
                                href={source?.url || href}
                                target="_blank"
                                rel="noreferrer noopener"
                              >
                                {children}
                              </a>
                            );
                          },
                        }}
                      >
                        {cite(m.text, m.sources)}
                      </Markdown>
                    ) : (
                      <span className="thinking">
                        {m.status === "generating"
                          ? "Working…"
                          : m.status === "interrupted"
                            ? "Stopped before an answer arrived."
                            : "No answer was completed."}
                      </span>
                    )}
                  </div>
                  {m.sources.length > 0 && (
                    <details className="sources">
                      <summary>{m.sources.length} retrieved sources</summary>
                      {m.sources.map((s) => (
                        <div className="source" key={s.number}>
                          <a href={s.url} target="_blank" rel="noreferrer">
                            [{s.number}] {s.title} ↗
                          </a>
                          <small>
                            {s.snippet_only ? "Snippet only" : "Page read"} ·{" "}
                            {new URL(s.url).hostname}
                          </small>
                          <p>{s.excerpt}</p>
                        </div>
                      ))}
                    </details>
                  )}
                  {m.role === "assistant" && m.status === "complete" && (
                    <div className="message-actions">
                      <button
                        onClick={() => say(m.id)}
                        disabled={busy || recording}
                      >
                        ◖ Play
                      </button>
                      <button
                        onClick={() =>
                          setEditing({
                            id: m.id,
                            text: m.text,
                            included: false,
                          })
                        }
                      >
                        Save correction
                      </button>
                    </div>
                  )}
                </article>
              ))}
            </div>
          )}
          <div ref={end} />
        </div>
        <section className="composer-area">
          {health && health.inference.state !== "ready" && (
            <div className="setup-banner">
              <span>The inference runtime isn’t connected yet.</span>
              <button onClick={openSettings}>Check setup ↗</button>
            </div>
          )}
          {error && (
            <div className="alert" role="alert">
              {error}
              {!busy && messages.some((m) => m.role === "user") && (
                <button
                  onClick={() => {
                    setText(
                      [...messages].reverse().find((m) => m.role === "user")!
                        .text,
                    );
                    setError("");
                    transcript.current?.focus();
                  }}
                >
                  Use message again
                </button>
              )}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                ×
              </button>
            </div>
          )}
          {warning && <div className="alert warning">{warning}</div>}
          {playFallback && (
            <button
              className="play-fallback"
              onClick={async () => {
                try {
                  await audio.current?.play();
                  setPlayFallback(false);
                  setState("speaking");
                } catch {
                  setError(
                    "Browser blocked playback. Try pressing Play again.",
                  );
                }
              }}
            >
              ▶ Play Echo’s reply
            </button>
          )}
          <div className="composer">
            <textarea
              ref={transcript}
              aria-label="Message Echo"
              placeholder="What’s on your mind?"
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  void send();
                }
              }}
              disabled={busy || recording}
            />
            {searchMode === "always" && (
              <input
                className="query"
                aria-label="Search query override"
                placeholder="Search query for this turn (optional)"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            )}
            <div className="composer-tools">
              <label className="search-toggle">
                <span aria-hidden="true">◎</span>
                <select
                  aria-label="Web search mode"
                  value={searchMode}
                  disabled={busy || recording}
                  onChange={(e) =>
                    setSearchMode(e.target.value as "auto" | "off" | "always")
                  }
                >
                  <option value="auto">Search · Auto</option>
                  <option value="off">Search · Off</option>
                  <option value="always">Search · Now</option>
                </select>
              </label>
              <div className="record-controls">
                <button
                  className={recording ? "record active" : "record"}
                  disabled={conversationMode}
                  onClick={() =>
                    recording ? releaseRecording() : startRecording()
                  }
                  aria-label={recording ? "Finish recording" : "Record voice"}
                >
                  {recording ? (
                    "● " + seconds + "s"
                  ) : (
                    <svg
                      width="17"
                      height="19"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.5"
                      aria-hidden="true"
                    >
                      <rect x="9" y="2" width="6" height="12" rx="3" />
                      <path d="M5 10v2a7 7 0 0014 0v-2M12 19v3M8 22h8" />
                    </svg>
                  )}
                  <span>{recording ? "Finish" : "Record"}</span>
                </button>
                <button
                  className="hold"
                  disabled={conversationMode}
                  onPointerDown={(e) => {
                    e.preventDefault();
                    e.currentTarget.setPointerCapture(e.pointerId);
                    holdActive.current = true;
                    void startRecording(true);
                  }}
                  onPointerUp={() => {
                    holdActive.current = false;
                    releaseRecording();
                  }}
                  onPointerCancel={() => {
                    holdActive.current = false;
                    releaseRecording();
                  }}
                >
                  Hold to talk
                </button>
                <button className={conversationMode?'record active':'record'} onClick={()=>void toggleConversation()} aria-pressed={conversationMode}>
                  {conversationMode?'Mic on · stop listening':'Conversation'}
                </button>
              </div>
              <div className="send-tools">
                {(busy || recording || playing || conversationMode || state === "synthesizing") && (
                  <button className="stop" onClick={()=>{stop();if(liveMic.current){void liveMic.current.stop();liveMic.current=null;setConversationMode(false);}}}>
                    ■ Stop
                  </button>
                )}
                <button
                  className="send"
                  disabled={!text.trim() || busy || recording || !settings}
                  onClick={() => send()}
                  aria-label="Send message"
                >
                  ↑
                </button>
              </div>
            </div>
          </div>
          <div className="status-line" aria-live="polite">
            <span
              className={"status-dot " + (busy || recording ? "working" : "")}
            />
            <span title={activeQuery || undefined}>
              {recording ? "recording · " + seconds + "/60s" : state}
              {activeQuery &&
              (state === "searching" || state === "reading sources")
                ? " · " + activeQuery
                : ""}
            </span>
            {context && (
              <span className="context">
                ~{context.estimated_input_tokens.toLocaleString()} input tokens
                {context.omitted_turns > 0
                  ? ` · ${context.omitted_turns} older turns outside context`
                  : ""}
              </span>
            )}
            {timings && (
              <details className="timings">
                <summary>Timing</summary>
                <pre>{JSON.stringify(timings, null, 2)}</pre>
              </details>
            )}
          </div>
          <p className="privacy">
            {searchMode === "off"
              ? "Local chat · web search is disabled."
              : "Echo can search when needed · chosen queries and page requests leave your machine."}
          </p>
        </section>
      </main>
      {drawer && settings && (
        <div className="overlay" onClick={() => setDrawer(false)}>
          <section
            className="drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Settings"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="drawer-title">
              <h2>Make yourself at home.</h2>
              <button
                onClick={() => setDrawer(false)}
                aria-label="Close settings"
              >
                ×
              </button>
            </div>
            <p className="muted">
              Explicit choices. Nothing learns a permanent rule without you
              saving it.
            </p>
            {error && (
              <div className="alert" role="alert">
                {error}
              </div>
            )}
            <section>
              <h3>Components</h3>
              <div className="health-grid">
                {["inference", "search", "audio"].map((k) => (
                  <div key={k}>
                    <span>
                      {k === "audio"
                        ? "Local voice"
                        : k === "inference"
                          ? "Inference"
                          : "Web search"}
                    </span>
                    <strong>{health?.[k]?.state || "checking"}</strong>
                    {health?.[k]?.detail && <p className="muted small">{health[k].detail}</p>}
                  </div>
                ))}
              </div>
              <button onClick={checkHealth}>Refresh health</button>
              <p className="muted small">
                Voice setup: <code>./scripts/prepare-audio</code>
                <br />
                Search setup: <code>./scripts/search-start</code>
              </p>
            </section>
            <section>
              <h3>Conversation</h3>
              <p className="muted small">Inference runtime: {settings.runtime}</p>
              <label>
                Served model alias
                <input
                  value={settings.model}
                  onChange={(e) => patch("model", e.target.value)}
                />
              </label>
              <div className="field-row">
                <label>
                  Context budget
                  <input
                    type="number"
                    min="2048"
                    max="65536"
                    value={settings.num_ctx}
                    onChange={(e) => patch("num_ctx", +e.target.value)}
                  />
                </label>
                <label>
                  Response limit
                  <input
                    type="number"
                    min="64"
                    max="4096"
                    value={settings.max_tokens}
                    onChange={(e) => patch("max_tokens", +e.target.value)}
                  />
                </label>
              </div>
              <p className="muted small">
                Input counts are conservative estimates. Your prompt and enabled
                preferences stay in every request.
              </p>
              <label>
                Search memory
                <select value={settings.search_context_policy || "legacy"}
                  onChange={(e) => patch("search_context_policy", e.target.value)}>
                  <option value="legacy">Original history</option>
                  <option value="compact">Compact history for speech</option>
                </select>
              </label>
              {settings.search_context_policy === "compact" && <label>
                Search detail
                <select value={settings.search_evidence_budget || 300}
                  onChange={(e) => patch("search_evidence_budget", +e.target.value)}>
                  <option value={200}>Brief</option>
                  <option value={300}>Balanced</option>
                  <option value={400}>Detailed</option>
                </select>
              </label>}
              <details>
                <summary>Echo’s personality prompt</summary>
                <p className="muted small">
                  Your saved Echo personality. Saving creates a new version here
                  and never changes the installed model.
                </p>
                <textarea
                  className="prompt"
                  value={prompt}
                  placeholder="Your actual Echo prompt — required if the model has no saved prompt"
                  onChange={(e) => setPrompt(e.target.value)}
                />
                <label>
                  View an earlier version
                  <select
                    defaultValue=""
                    onChange={async (e) => {
                      if (e.target.value) {
                        const p = await api("/prompt/" + e.target.value);
                        setPrompt(p.text);
                      }
                    }}
                  >
                    <option value="">Choose a version</option>
                    {versions.map((v) => (
                      <option key={v.id} value={v.id}>
                        v{v.id} · {v.model} · {v.created}
                      </option>
                    ))}
                  </select>
                </label>
              </details>
            </section>
            <section>
              <h3>Voice</h3>
              <label>Speech model
                <select value={settings.tts_model} onChange={e=>setSettings({...settings,tts_model:e.target.value,
                    voice:e.target.value.includes('Qwen3-TTS')?'soft-american':'af_heart'})}>
                  <option value="mlx-community/Kokoro-82M-bf16">Kokoro · fast baseline</option>
                  <option value="mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit">Qwen3-TTS · expressive voice descriptions</option>
                  <option value="mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit">Qwen3-TTS · saved consistent voices</option>
                </select>
              </label>
              <label>
                Voice
                <select
                  aria-label="Voice"
                  value={settings.voice}
                  onChange={(e) => patch("voice", e.target.value)}
                >
                  {(settings.tts_model.includes('Qwen3-TTS')?['soft-american','soft-british','soft-german']:['af_heart','af_bella','af_nicole','af_sarah','af_sky','am_adam','am_michael','bf_emma','bf_isabella','bm_george','bm_lewis']).map((v: string) => (
                    <option key={v} value={v}>
                      {v.startsWith('soft-') ? 'Soft female · '+v.slice(5) : v.replace(/^[ab][fm]_/, "")}
                    </option>
                  ))}
                </select>
              </label>
              {settings.tts_model.includes('1.7B-Base') && <p>Uses the same saved speaker recording for every reply. Direct emotion instructions are unavailable in this mode.</p>}
              <label>
                Speaking speed · {settings.speed.toFixed(1)}×
                <input
                  type="range"
                  disabled={settings.tts_model.includes('Qwen3-TTS')}
                  min="0.5"
                  max="2"
                  step="0.1"
                  value={settings.speed}
                  onChange={(e) => patch("speed", +e.target.value)}
                />
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={settings.auto_speak}
                  onChange={(e) => patch("auto_speak", e.target.checked)}
                />{" "}
                Speak completed replies automatically
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={settings.auto_send}
                  onChange={(e) => patch("auto_send", e.target.checked)}
                />{" "}
                Send transcripts without review
              </label>
              <button
                onClick={async () => {
                  try {
                    const current = await api('/settings');
                    await api('/settings','PUT',{...current,tts_model:settings.tts_model,voice:settings.voice,speed:settings.speed});
                    await say(undefined,true);
                  } catch(e:any) { setError(e.message); }
                }}
                disabled={busy || recording}
              >
                Preview voice
              </button>
              <p className="muted small">
                Local speech. Conversation mode sends at the end of each utterance and lets you interrupt by speaking. Manual recording keeps the review setting above.
              </p>
            </section>
            <section>
              <h3>Local memory</h3>
              <p className="muted small">Older user messages can be recalled within this conversation. Say “remember that …” to save a fact across chats. Assistant claims are never saved as facts. Deleting a conversation also deletes its saved facts. The readable saved.md export is a snapshot; edit memory here by deleting and saving again.</p>
              <button onClick={async () => { try { setMemories(await api("/memory")); } catch(e:any) { setError(e.message); } }}>Show saved memories</button>
              {memories.map(m => <div className="preference" key={m.id}><span>{m.text}</span><button disabled={busy} onClick={async () => { try { await api("/memory/"+m.id,"DELETE"); setMemories(await api("/memory")); } catch(e:any) { setError(e.message); } }}>Delete</button></div>)}
              <h3>Saved preferences</h3>
              <p className="muted small">
                These preferences and explicitly saved memories carry into new conversations.
                Deleting one removes it from future requests; old chat text
                stays in history.
              </p>
              {prefs.map((p) => (
                <div className="preference" key={p.id}>
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={!!p.enabled}
                      onChange={async (e) => {
                        await api("/preferences/" + p.id, "PUT", {
                          text: p.text,
                          enabled: e.target.checked,
                        });
                        await refresh();
                      }}
                    />
                    {p.text}
                  </label>
                  <button
                    aria-label="Edit preference"
                    onClick={async () => {
                      const text = window.prompt("Edit preference", p.text);
                      if (text?.trim()) {
                        await api("/preferences/" + p.id, "PUT", {
                          text,
                          enabled: !!p.enabled,
                        });
                        await refresh();
                      }
                    }}
                  >
                    Edit
                  </button>
                  <button
                    aria-label="Delete preference"
                    onClick={async () => {
                      await api("/preferences/" + p.id, "DELETE");
                      await refresh();
                    }}
                  >
                    ×
                  </button>
                </div>
              ))}
              <div className="field-row">
                <input
                  aria-label="New preference"
                  placeholder="e.g. Use Celsius for temperatures"
                  value={preference}
                  onChange={(e) => setPreference(e.target.value)}
                />
                <button onClick={addPreference}>Add</button>
              </div>
            </section>
            <section>
              <h3>Appearance</h3>
              <label>
                Theme
                <select
                  aria-label="Theme"
                  value={settings.theme}
                  onChange={(e) => patch("theme", e.target.value)}
                >
                  <option value="dark">Dark</option>
                  <option value="light">Light</option>
                </select>
              </label>
            </section>
            <section>
              <h3>Keep a copy</h3>
              <div className="export-links">
                <a href="/api/export/json" download>
                  Export chats & settings
                </a>
                <a href="/api/export/md" download>
                  Chats as Markdown
                </a>
              </div>
              <p className="muted small">
                The JSON backup includes your prompt and preferences. Keep it
                private.
              </p>
              <details>
                <summary>Reviewed examples ({examples.length})</summary>
                <p className="muted small">
                  Only corrections you explicitly mark for export are included.
                  Review for private details before training later.
                </p>
                {examples.map((ex) => (
                  <div className="example" key={ex.id}>
                    <p>{ex.corrected}</p>
                    <small>
                      {ex.included
                        ? "Included in export"
                        : "Excluded from export"}
                    </small>
                    <button
                      onClick={() =>
                        setEditing({
                          id: ex.message_id,
                          text: ex.corrected,
                          included: !!ex.included,
                        })
                      }
                    >
                      Edit
                    </button>
                    <button
                      onClick={async () => {
                        await api("/examples/" + ex.id, "DELETE");
                        setExamples(await api("/examples"));
                      }}
                    >
                      Delete
                    </button>
                  </div>
                ))}
                <a href="/api/export/examples" download>
                  Export selected examples (JSONL)
                </a>
              </details>
            </section>
            {notice && (
              <p role="status" className="notice">
                {notice}
              </p>
            )}
            <div className="drawer-footer">
              <button className="primary" onClick={saveSettings}>
                Save settings
              </button>
              <button onClick={() => setDrawer(false)}>Done</button>
            </div>
          </section>
        </div>
      )}
      {editing && (
        <div className="overlay modal-overlay">
          <section
            className="correction"
            role="dialog"
            aria-modal="true"
            aria-label="Save correction"
          >
            <h2>Keep a better reply.</h2>
            <p className="muted">
              Save your correction for a possible future training set. Echo’s
              model and preferences won’t change.
            </p>
            <textarea
              value={editing.text}
              onChange={(e) => setEditing({ ...editing, text: e.target.value })}
            />
            <label className="check">
              <input
                type="checkbox"
                checked={editing.included}
                onChange={(e) =>
                  setEditing({ ...editing, included: e.target.checked })
                }
              />{" "}
              Include in future training export
            </label>
            <p className="muted small">
              Review the conversation for personal details before including it.
            </p>
            <div className="field-row">
              <button className="primary" onClick={curate}>
                Save correction
              </button>
              <button onClick={() => setEditing(null)}>Cancel</button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
