import React from "react";
import { createRoot } from "react-dom/client";
import {
  AlertCircle,
  ArrowUpRight,
  BookOpenCheck,
  CheckCircle2,
  Clock3,
  Database,
  FileUp,
  Github,
  Lightbulb,
  Link2,
  Loader2,
  MessageSquareText,
  PlayCircle,
  Send,
  ShieldCheck,
  Workflow,
} from "lucide-react";

import "./styles.css";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function App() {
  const [inputMode, setInputMode] = React.useState("url");
  const [youtubeUrl, setYoutubeUrl] = React.useState("");
  const [transcriptTitle, setTranscriptTitle] = React.useState("");
  const [transcriptText, setTranscriptText] = React.useState("");
  const [transcriptFormat, setTranscriptFormat] = React.useState("auto");
  const [transcriptFileName, setTranscriptFileName] = React.useState("");
  const [question, setQuestion] = React.useState("");
  const [video, setVideo] = React.useState(null);
  const [storedVideos, setStoredVideos] = React.useState([]);
  const [messages, setMessages] = React.useState([]);
  const [isLoadingVideo, setIsLoadingVideo] = React.useState(false);
  const [isLoadingStored, setIsLoadingStored] = React.useState(true);
  const [isAsking, setIsAsking] = React.useState(false);
  const [error, setError] = React.useState("");

  React.useEffect(() => {
    refreshStoredVideos();
  }, []);

  async function request(path, options) {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });

    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(body.detail || "Request failed");
    }
    return body;
  }

  async function refreshStoredVideos() {
    setIsLoadingStored(true);
    try {
      const result = await request("/api/videos");
      const videos = result.videos || [];
      setStoredVideos(videos);
      const demoVideo = videos.find((storedVideo) => storedVideo.video_id === "aircAruvnKk");
      if (demoVideo && !video) {
        selectStoredVideo(demoVideo);
      }
    } catch {
      setStoredVideos([]);
    } finally {
      setIsLoadingStored(false);
    }
  }

  function selectStoredVideo(storedVideo) {
    setVideo({
      video_id: storedVideo.video_id,
      title: storedVideo.title,
      chunks: storedVideo.chunks,
      cached: true,
      message: "Stored video selected.",
      source_type: storedVideo.source_type || "youtube",
      has_timestamps: storedVideo.has_timestamps !== false,
    });
    setMessages([]);
    setError("");
  }

  async function loadVideo(event) {
    event.preventDefault();
    const value = youtubeUrl.trim();
    if (!value || isLoadingVideo) return;

    setError("");
    setIsLoadingVideo(true);
    setVideo(null);
    setMessages([]);

    try {
      const result = await request("/api/videos/load", {
        method: "POST",
        body: JSON.stringify({ youtube_url: value }),
      });
      setVideo(result);
      await refreshStoredVideos();
    } catch (err) {
      setVideo(null);
      setError(`${err.message} If captions are unavailable, switch to Paste or upload.`);
    } finally {
      setIsLoadingVideo(false);
    }
  }

  async function handleTranscriptFile(event) {
    const file = event.target.files?.[0];
    if (!file) return;

    if (file.size > 2_000_000) {
      setError("Transcript files must be 2 MB or smaller.");
      event.target.value = "";
      return;
    }

    try {
      const text = await file.text();
      const extension = file.name.split(".").pop()?.toLowerCase();
      setTranscriptText(text);
      setTranscriptTitle(file.name.replace(/\.[^.]+$/, ""));
      setTranscriptFileName(file.name);
      setTranscriptFormat(["srt", "vtt"].includes(extension) ? extension : "text");
      setError("");
    } catch {
      setError("Could not read that file. Try a .vtt, .srt, or .txt transcript.");
    }
  }

  async function loadTranscript(event) {
    event.preventDefault();
    if (!transcriptText.trim() || isLoadingVideo) {
      if (!transcriptText.trim()) setError("Paste transcript text or choose a transcript file first.");
      return;
    }

    setError("");
    setIsLoadingVideo(true);
    setVideo(null);
    setMessages([]);

    try {
      const result = await request("/api/videos/load-transcript", {
        method: "POST",
        body: JSON.stringify({
          title: transcriptTitle.trim() || "Imported transcript",
          transcript: transcriptText,
          transcript_format: transcriptFormat,
          input_method: transcriptFileName ? "upload" : "paste",
        }),
      });
      setVideo(result);
      await refreshStoredVideos();
    } catch (err) {
      setError(err.message);
    } finally {
      setIsLoadingVideo(false);
    }
  }

  async function askQuestion(event) {
    event.preventDefault();
    const value = question.trim();
    if (!value || !video || isAsking) return;

    const userMessage = { role: "user", text: value };
    setMessages((current) => [...current, userMessage]);
    setQuestion("");
    setError("");
    setIsAsking(true);

    try {
      const result = await request("/api/chat", {
        method: "POST",
        body: JSON.stringify({
          video_id: video.video_id,
          question: value,
          top_k: 4,
        }),
      });

      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          text: result.answer,
          sources: result.sources,
        },
      ]);
    } catch (err) {
      setError(err.message);
    } finally {
      setIsAsking(false);
    }
  }

  const canAsk = Boolean(video) && !isAsking;
  const sourceLabel = video?.source_type === "youtube"
    ? "YouTube captions"
    : video?.source_type === "upload"
      ? "Uploaded transcript"
      : "Pasted transcript";

  return (
    <main className="app-shell">
      <section className="workspace" id="demo">
        <header className="topbar">
          <div className="brand-mark">
            <PlayCircle size={28} aria-hidden="true" />
          </div>
          <div>
            <h1>Video RAG</h1>
            <p>{video ? `Ready: ${video.title || video.video_id}` : "Transcript-grounded video Q&A with source timestamps"}</p>
          </div>
          <nav className="topbar-links" aria-label="Project links">
            <a href="#project-story">Project story</a>
            <a
              className="github-link"
              href="https://github.com/pranavwagh970/youtube-chatbot-rag"
              rel="noreferrer"
              target="_blank"
            >
              <Github size={17} aria-hidden="true" />
              <span>View GitHub</span>
              <ArrowUpRight size={15} aria-hidden="true" />
            </a>
          </nav>
        </header>

        <section className="load-panel" aria-labelledby="load-heading">
          <div className="load-heading">
            <div>
              <h2 id="load-heading">Choose a transcript source</h2>
              <p>Load captions from a video or provide transcript text directly.</p>
            </div>
            <span className="local-badge">Saved in transcript library</span>
          </div>

          <div className="load-tabs" role="group" aria-label="Transcript input method">
            <button
              aria-pressed={inputMode === "url"}
              className={inputMode === "url" ? "load-tab active" : "load-tab"}
              onClick={() => setInputMode("url")}
              type="button"
            >
              <Link2 size={17} aria-hidden="true" />
              YouTube URL
            </button>
            <button
              aria-pressed={inputMode === "transcript"}
              className={inputMode === "transcript" ? "load-tab active" : "load-tab"}
              onClick={() => setInputMode("transcript")}
              type="button"
            >
              <FileUp size={17} aria-hidden="true" />
              Paste or upload
            </button>
          </div>

          {inputMode === "url" ? (
            <form
              aria-labelledby="load-heading"
              className="load-form"
              onSubmit={loadVideo}
            >
              <label htmlFor="youtube-url">YouTube URL</label>
              <div className="input-row">
                <div className="field">
                  <Link2 size={18} aria-hidden="true" />
                  <input
                    id="youtube-url"
                    value={youtubeUrl}
                    onChange={(event) => setYoutubeUrl(event.target.value)}
                    placeholder="https://www.youtube.com/watch?v=..."
                  />
                </div>
                <button type="submit" disabled={isLoadingVideo}>
                  {isLoadingVideo ? <Loader2 className="spin" size={18} /> : <PlayCircle size={18} />}
                  <span>{isLoadingVideo ? "Loading" : "Load video"}</span>
                </button>
              </div>
              <p className="input-hint">URL loading depends on captions being available to the backend.</p>
            </form>
          ) : (
            <form
              aria-labelledby="load-heading"
              className="load-form transcript-form"
              onSubmit={loadTranscript}
            >
              <div className="upload-row">
                <label className="upload-control" htmlFor="transcript-file">
                  <FileUp size={18} aria-hidden="true" />
                  <span>{transcriptFileName || "Choose a .vtt, .srt, or .txt file"}</span>
                  <input
                    accept=".vtt,.srt,.txt,text/vtt,application/x-subrip,text/plain"
                    className="visually-hidden"
                    id="transcript-file"
                    onChange={handleTranscriptFile}
                    type="file"
                  />
                </label>
                <span className="input-hint">or paste text below</span>
              </div>

              <label htmlFor="transcript-title">Video title</label>
              <input
                className="text-field"
                id="transcript-title"
                maxLength={200}
                onChange={(event) => setTranscriptTitle(event.target.value)}
                placeholder="For example: Intro to neural networks"
                value={transcriptTitle}
              />

              <label htmlFor="transcript-body">Transcript text</label>
              <textarea
                className="transcript-area"
                id="transcript-body"
                onChange={(event) => {
                  setTranscriptText(event.target.value);
                  setTranscriptFileName("");
                  setTranscriptFormat("auto");
                }}
                maxLength={2_000_000}
                placeholder="Paste a transcript here, or choose a subtitle file above."
                rows={7}
                value={transcriptText}
              />
              <p className="input-hint">
                VTT and SRT timestamps are preserved. Plain text sources are labeled by chunk.
              </p>
              <button className="index-transcript-button" type="submit" disabled={isLoadingVideo}>
                {isLoadingVideo ? <Loader2 className="spin" size={18} /> : <Database size={18} />}
                <span>{isLoadingVideo ? "Indexing transcript" : "Index transcript"}</span>
              </button>
            </form>
          )}
        </section>

        <section className="stored-panel" aria-label="Stored videos">
          <div className="panel-title">
            <Database size={18} aria-hidden="true" />
            <span>Stored videos</span>
          </div>
          {isLoadingStored ? (
            <div className="stored-empty">Checking saved indexes</div>
          ) : storedVideos.length > 0 ? (
            <div className="stored-list">
              {storedVideos.map((storedVideo) => {
                const isActive = video?.video_id === storedVideo.video_id;
                return (
                  <div className={isActive ? "stored-video-card active" : "stored-video-card"} key={storedVideo.video_id}>
                    <button
                      aria-label={`Select ${storedVideo.title || storedVideo.video_id}`}
                      className={isActive ? "stored-video active" : "stored-video"}
                      onClick={() => selectStoredVideo(storedVideo)}
                      type="button"
                    >
                      <span>{storedVideo.title || storedVideo.video_id}</span>
                      <small>
                        {storedVideo.chunks} chunks · {storedVideo.has_timestamps === false ? "text" : "timed"}
                      </small>
                    </button>
                    {storedVideo.source_type === "youtube" && (
                      <a
                        className="stored-video-source"
                        href={`https://www.youtube.com/watch?v=${encodeURIComponent(storedVideo.video_id)}`}
                        rel="noreferrer"
                        target="_blank"
                      >
                        <PlayCircle size={15} aria-hidden="true" />
                        <span>
                          Source video{storedVideo.video_id === "aircAruvnKk" ? " · 3Blue1Brown" : ""}
                        </span>
                        <ArrowUpRight size={14} aria-hidden="true" />
                      </a>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="stored-empty">No indexed videos yet</div>
          )}
        </section>

        {video && (
          <div className="status-strip" role="status">
            <CheckCircle2 size={18} aria-hidden="true" />
            <span>{video.cached ? "Loaded from saved index" : "Transcript indexed"}</span>
            <span className="status-source">{sourceLabel}</span>
            <strong>{video.chunks} chunks</strong>
          </div>
        )}

        {error && (
          <div className="error-strip" role="alert">
            <AlertCircle size={18} aria-hidden="true" />
            <span>{error}</span>
          </div>
        )}

        <section className="chat-surface" aria-label="Chat">
          <div className="messages">
            {messages.length === 0 ? (
              <div className="empty-state">
                <MessageSquareText size={34} aria-hidden="true" />
                <h2>Ask about the loaded video</h2>
              </div>
            ) : (
              messages.map((message, index) => (
                <MessageBubble key={`${message.role}-${index}`} message={message} />
              ))
            )}
            {isAsking && (
              <div className="assistant-thinking">
                <Loader2 className="spin" size={18} aria-hidden="true" />
                <span>Thinking</span>
              </div>
            )}
          </div>

          <form className="ask-row" onSubmit={askQuestion}>
            <input
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              maxLength={2000}
              placeholder={video ? "Ask a question about this video" : "Load a video first"}
              disabled={!video}
            />
            <button type="submit" disabled={!canAsk}>
              <Send size={18} aria-hidden="true" />
              <span>Ask</span>
            </button>
          </form>
        </section>

        <ProjectShowcase />
      </section>
    </main>
  );
}

function ProjectShowcase() {
  const metrics = [
    { value: "1.00", label: "Answer relevancy", detail: "mean · 5 questions" },
    { value: "1.00", label: "Faithfulness", detail: "mean · 5 questions" },
    { value: "0.538", label: "Contextual relevancy", detail: "up from 0.260 baseline" },
    { value: "1 / 1", label: "Abstention check", detail: "unanswerable case passed" },
  ];

  return (
    <section className="project-story" id="project-story" aria-labelledby="story-heading">
      <div className="story-hero">
        <div>
          <p className="story-eyebrow">PROJECT CASE STUDY · RETRIEVAL-AUGMENTED GENERATION</p>
          <h2 id="story-heading">Answers grounded in video transcripts, with retrieval quality measured.</h2>
          <p className="story-intro">
            A full-stack YouTube RAG chatbot built to handle unreliable captions and make answer quality inspectable.
            Load a video or bring a transcript, ask a question, then open the timestamped evidence behind the answer.
          </p>
        </div>
        <div className="story-actions">
          <a
            className="story-repo-link"
            href="https://github.com/pranavwagh970/youtube-chatbot-rag"
            rel="noreferrer"
            target="_blank"
          >
            <Github size={18} aria-hidden="true" />
            Explore source code
            <ArrowUpRight size={16} aria-hidden="true" />
          </a>
        </div>
      </div>

      <div className="story-tech" aria-label="Project technologies">
        {[
          "React",
          "FastAPI",
          "LangChain",
          "FAISS",
          "Gemini",
          "DeepEval",
          "LangSmith",
        ].map((technology) => <span key={technology}>{technology}</span>)}
      </div>

      <div className="story-section-heading">
        <div>
          <p className="story-eyebrow">MEASURED SMOKE RUN</p>
          <h3>Evaluation results</h3>
        </div>
        <span className="sample-label">5-case sample · synthetic transcript</span>
      </div>
      <div className="metric-grid">
        {metrics.map((metric) => (
          <article className="metric-card" key={metric.label}>
            <strong>{metric.value}</strong>
            <span>{metric.label}</span>
            <small>{metric.detail}</small>
          </article>
        ))}
      </div>
      <p className="metric-caveat">
        Scores are Gemini/DeepEval judge outputs from the five-question smoke split, not a production benchmark.
        The 25-question dataset is included in the repo; the full split was not part of this reported run.
      </p>

      <div className="story-section-heading achievements-heading">
        <div>
          <p className="story-eyebrow">WHAT I BUILT</p>
          <h3>From transcript ingestion to regression checks</h3>
        </div>
      </div>
      <div className="achievement-grid">
        <article className="achievement-card">
          <div className="achievement-icon"><BookOpenCheck size={20} aria-hidden="true" /></div>
          <h4>Reliable transcript inputs</h4>
          <p>Load available YouTube captions or paste and upload SRT, VTT, and plain-text transcripts when caption retrieval fails.</p>
        </article>
        <article className="achievement-card">
          <div className="achievement-icon"><Database size={20} aria-hidden="true" /></div>
          <h4>Inspectable RAG answers</h4>
          <p>Index transcript chunks with FAISS, retrieve relevant context, and show source excerpts with timestamps alongside answers.</p>
        </article>
        <article className="achievement-card">
          <div className="achievement-icon"><ShieldCheck size={20} aria-hidden="true" /></div>
          <h4>Evaluation and regression workflow</h4>
          <p>Score answer relevancy, faithfulness, contextual relevancy, and a narrow deterministic abstention check; compare runs against a saved baseline.</p>
        </article>
        <article className="achievement-card">
          <div className="achievement-icon"><Workflow size={20} aria-hidden="true" /></div>
          <h4>Resilient developer workflow</h4>
          <p>Run cases sequentially, retry temporary Gemini failures, resume from checkpoints, and use optional LangSmith tracing for app runs.</p>
        </article>
      </div>

      <div className="learning-panel">
        <div className="learning-heading">
          <div className="achievement-icon"><Lightbulb size={20} aria-hidden="true" /></div>
          <div>
            <p className="story-eyebrow">WHAT THE PROJECT TAUGHT ME</p>
            <h3>Good answers depend on the evidence retrieved.</h3>
          </div>
        </div>
        <div className="learning-grid">
          <div>
            <strong>Retrieval quality is a separate problem.</strong>
            <p>Faithfulness and answer relevancy scored 1.00, while contextual relevancy averaged 0.538. A fluent, supported answer can still come with extra irrelevant chunks.</p>
          </div>
          <div>
            <strong>Build around real input failures.</strong>
            <p>YouTube caption availability varies, so paste and file-upload fallbacks make the demo usable with transcripts the user already has.</p>
          </div>
          <div>
            <strong>Evaluation has operational limits.</strong>
            <p>LLM judges use API quota and can vary between runs. A small smoke set helps iterate, but broader and repeated evaluation is needed before making strong quality claims.</p>
          </div>
        </div>
      </div>

      <div className="delivery-strip">
        <div>
          <span className="delivery-number">21</span>
          <span><strong>backend tests passed</strong><small>deterministic test suite</small></span>
        </div>
        <div>
          <span className="delivery-number">2 / 2</span>
          <span><strong>GitHub Actions checks passed</strong><small>backend checks + frontend build</small></span>
        </div>
        <a href="#demo">Back to the live demo <ArrowUpRight size={15} aria-hidden="true" /></a>
      </div>
    </section>
  );
}

function MessageBubble({ message }) {
  return (
    <article className={`message ${message.role}`}>
      <p>{message.text}</p>
      {message.sources?.length > 0 && (
        <div className="sources">
          {message.sources.map((source) => (
            <details key={source.chunk_id}>
              <summary>
                <Clock3 size={15} aria-hidden="true" />
                <span>Source {source.chunk_id + 1} · {source.timestamp}</span>
              </summary>
              <p>{source.text}</p>
              {source.url && (
                <a className="source-link" href={source.url} rel="noreferrer" target="_blank">
                  Open video at this timestamp
                </a>
              )}
            </details>
          ))}
        </div>
      )}
    </article>
  );
}

createRoot(document.getElementById("root")).render(<App />);
