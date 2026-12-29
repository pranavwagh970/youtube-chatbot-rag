import React from "react";
import { createRoot } from "react-dom/client";
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  Database,
  FileUp,
  Link2,
  Loader2,
  MessageSquareText,
  PlayCircle,
  Send,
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
      setStoredVideos(result.videos || []);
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
      <section className="workspace">
        <header className="topbar">
          <div className="brand-mark">
            <PlayCircle size={28} aria-hidden="true" />
          </div>
          <div>
            <h1>Video RAG</h1>
            <p>{video ? `Ready: ${video.title || video.video_id}` : "Load a video to begin"}</p>
          </div>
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
              {storedVideos.map((storedVideo) => (
                <button
                  className={
                    video?.video_id === storedVideo.video_id
                      ? "stored-video active"
                      : "stored-video"
                  }
                  key={storedVideo.video_id}
                  onClick={() => selectStoredVideo(storedVideo)}
                  type="button"
                >
                  <span>{storedVideo.title || storedVideo.video_id}</span>
                  <small>
                    {storedVideo.chunks} chunks · {storedVideo.has_timestamps === false ? "text" : "timed"}
                  </small>
                </button>
              ))}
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
      </section>
    </main>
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
