"use client";
import { useContext, useEffect, useRef, useState } from "react";
import { Mic, Volume2, Pause, Play, Square, VolumeX } from "lucide-react";
import { Account, request } from "@/lib/api";

let recording = false;
let active: object | undefined;
let silence: (() => void) | undefined;
const micError =
  "Microphone unavailable. Check permission and HTTPS, or type instead.";

async function encode(blob: Blob) {
  const context = new OfflineAudioContext(1, 1, 16000);
  const buffer = await context.decodeAudioData(await blob.arrayBuffer());
  if (buffer.duration > 30) throw Error("Too long");
  const pcm = buffer.getChannelData(0);
  const bytes = new ArrayBuffer(44 + 2 * pcm.length),
    view = new DataView(bytes);
  const tag = (i: number, s: string) =>
    [...s].forEach((c, j) => view.setUint8(i + j, c.charCodeAt(0)));
  tag(0, "RIFF");
  tag(8, "WAVEfmt ");
  tag(36, "data");
  for (const [i, v] of [
    [4, bytes.byteLength - 8],
    [16, 16],
    [24, 16000],
    [28, 32000],
    [40, pcm.length * 2],
  ])
    view.setUint32(i, v, true);
  for (const [i, v] of [
    [20, 1],
    [22, 1],
    [32, 2],
    [34, 16],
  ])
    view.setUint16(i, v, true);
  pcm.forEach((v, i) =>
    view.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, v)) * 32767, true),
  );
  return new Blob([bytes], { type: "audio/wav" });
}

type Session = {
  rec?: MediaRecorder;
  stream?: MediaStream;
  context?: AudioContext;
  frame?: number;
  timer?: number;
  abort: AbortController;
};
function release(s: Session) {
  if (s.rec?.state === "recording") s.rec.stop();
  s.stream?.getTracks().forEach((t) => t.stop());
  if (s.context?.state !== "closed") void s.context?.close();
  cancelAnimationFrame(s.frame ?? 0);
  clearTimeout(s.timer);
  recording = false;
}

export function VoiceInput({
  disabled,
  send,
}: {
  disabled: boolean;
  send: (text: string) => void;
}) {
  const owner = useContext(Account),
    session = useRef<Session | null>(null),
    meter = useRef<HTMLMeterElement>(null);
  const [state, set] = useState("idle"),
    [seconds, elapsed] = useState(0),
    [text, edit] = useState(""),
    [note, notify] = useState("");
  useEffect(
    () => () => {
      const s = session.current;
      if (s) {
        s.abort.abort();
        release(s);
      }
    },
    [],
  );
  function discard() {
    const s = session.current;
    if (s) {
      s.abort.abort();
      release(s);
    }
    session.current = null;
    edit("");
    notify("");
    set("idle");
    elapsed(0);
  }
  async function start() {
    discard();
    silence?.();
    recording = true;
    const s: Session = { abort: new AbortController() };
    session.current = s;
    set("permission");
    try {
      if (
        !window.MediaRecorder ||
        !navigator.mediaDevices?.getUserMedia ||
        !window.AudioContext
      )
        throw Error();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true },
      });
      if (s.abort.signal.aborted) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      s.stream = stream;
      const ctx = (s.context = new AudioContext()),
        analyser = ctx.createAnalyser();
      ctx.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const rec = (s.rec = new MediaRecorder(stream)),
        chunks: Blob[] = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onerror = () => {
        s.abort.abort();
        release(s);
        notify(micError);
        set("error");
      };
      rec.onstop = async () => {
        if (s.abort.signal.aborted) return;
        release(s);
        set("processing");
        try {
          const started = performance.now();
          const file = await encode(new Blob(chunks, { type: rec.mimeType }));
          const form = new FormData();
          performance.clearMeasures("voice-conversion");
          performance.measure("voice-conversion", { start: started });
          form.append("file", file, "speech.wav");
          const r = await fetch("/api/voice/transcribe", {
            method: "POST",
            headers: { "x-twiggy": "web", "x-account": owner },
            body: form,
            signal: s.abort.signal,
          });
          const data = await r.json();
          if (!r.ok) throw Error(data.error?.code);
          if (s.abort.signal.aborted) return;
          edit(data.text);
          notify(
            (data.language ?? "Language unknown") +
              (data.warnings.length ? " · Uncertain language" : "") +
              " · Check allergies, quantity and price before sending.",
          );
          set("review");
        } catch (e) {
          if (!s.abort.signal.aborted) {
            notify(
              e instanceof Error && e.message === "RATE_LIMITED"
                ? "Too many requests. Wait a minute or type."
                : "Could not transcribe. Try a shorter recording or type.",
            );
            set("error");
          }
        }
      };
      const begin = performance.now();
      function tick() {
        analyser.getByteTimeDomainData(samples);
        if (meter.current)
          meter.current.value = Math.max(...samples) - Math.min(...samples);
        elapsed(Math.floor((performance.now() - begin) / 1000));
        s.frame = requestAnimationFrame(tick);
      }
      rec.start();
      set("recording");
      tick();
      s.timer = window.setTimeout(() => release(s), 25000);
    } catch {
      if (!s.abort.signal.aborted) {
        release(s);
        notify(micError);
        set("error");
      }
    }
  }
  if (state === "idle")
    return (
      <button
        type="button"
        className="voiceMic"
        disabled={disabled}
        title="Record up to 25 seconds · Audio processed by Sarvam AI"
        aria-label="Record voice"
        onClick={start}
      >
        <Mic size={20} />
      </button>
    );
  return (
    <section className="voiceBox" aria-label="Voice review">
      <span role="status">
        {state === "permission"
          ? "Requesting microphone…"
          : state === "recording"
            ? "● Recording " + seconds + "s / 25s"
            : state === "processing"
              ? "Transcribing with Sarvam AI…"
              : note}
      </span>
      {state === "recording" && (
        <>
          <meter ref={meter} aria-label="Microphone level" min={0} max={160} />
          <button type="button" onClick={() => release(session.current!)}>
            Stop recording
          </button>
        </>
      )}
      {state === "review" && (
        <>
          <textarea
            aria-label="Review transcript"
            maxLength={1000}
            value={text}
            onChange={(e) => edit(e.target.value)}
          />
          <button
            type="button"
            disabled={disabled || !text.trim()}
            onClick={() => {
              const value = text.trim();
              discard();
              send(value);
            }}
          >
            Send reviewed transcript
          </button>
        </>
      )}
      {(state === "review" || state === "error") && (
        <button type="button" onClick={start}>
          Retry recording
        </button>
      )}
      <button type="button" onClick={discard}>
        {state === "review" ? "Discard" : "Cancel"}
      </button>
    </section>
  );
}

// Remember opt-in only for this mounted account. Never autoplay history.
let opted = "";
let queued = "";
export function queueReply(
  owner: string,
  conversation: string,
  message: string,
) {
  queued = opted === owner ? [owner, conversation, message].join("/") : "";
}
export function useSpeechSession(owner: string) {
  useEffect(
    () => () => {
      opted = "";
      queued = "";
      silence?.();
    },
    [owner],
  );
}
export function AutoSpeech() {
  const owner = useContext(Account);
  const [on, toggle] = useState(() => opted === owner);
  return (
    <label>
      <input
        type="checkbox"
        checked={on}
        onChange={(e) => {
          toggle(e.target.checked);
          opted = e.target.checked ? owner : "";
          if (!e.target.checked) {
            queued = "";
            silence?.();
          }
        }}
      />{" "}
      Read new replies aloud
    </label>
  );
}

export function Speak({
  conversation,
  message,
}: {
  conversation: string;
  message: string;
}) {
  const owner = useContext(Account),
    trigger = useRef<HTMLButtonElement | null>(null),
    clip = useRef<HTMLAudioElement | null>(null),
    abort = useRef<AbortController | null>(null);
  const [status, set] = useState("idle"),
    [muted, mute] = useState(false);
  useEffect(() => {
    const id = [owner, conversation, message].join("/");
    const task = setTimeout(() => {
      if (queued === id && opted === owner) {
        queued = "";
        trigger.current?.click();
      }
    }, 0);
    return () => clearTimeout(task);
  }, [owner, conversation, message]);
  function stop() {
    abort.current?.abort();
    const a = clip.current;
    if (a) {
      a.pause();
      a.currentTime = 0;
    }
    set("idle");
    if (active === clip) {
      silence = undefined;
      active = undefined;
    }
  }
  useEffect(
    () => () => {
      abort.current?.abort();
      const a = clip.current;
      if (a) {
        a.pause();
        URL.revokeObjectURL(a.src);
      }
      if (active === clip) {
        silence = undefined;
        active = undefined;
      }
    },
    [],
  );
  async function play() {
    if (recording) return;
    silence?.();
    active = clip;
    silence = stop;
    set("loading");
    const ac = (abort.current = new AbortController());
    try {
      if (!clip.current) {
        const r = await request(
          "voice/synthesize",
          owner,
          "POST",
          { conversation_id: conversation, message_id: message },
          ac.signal,
        );
        const blob = await r.blob();
        if (ac.signal.aborted) return;
        const audio = new Audio(URL.createObjectURL(blob));
        clip.current = audio;
        audio.onended = () => set("ended");
      }
      const a = clip.current;
      a.muted = muted;
      await a.play();
      if (!ac.signal.aborted) set("playing");
    } catch {
      if (!ac.signal.aborted) set("error");
    }
  }
  return (
    <span className="speak">
      {status === "playing" ? (
        <button
          aria-label="Pause response"
          onClick={() => {
            clip.current?.pause();
            set("paused");
          }}
        >
          <Pause size={16} />
        </button>
      ) : (
        <button
          ref={trigger}
          disabled={status === "loading"}
          aria-label={
            status === "paused"
              ? "Resume response"
              : status === "ended"
                ? "Replay response"
                : "Play response"
          }
          onClick={
            status === "paused"
              ? async () => {
                  if (!recording) {
                    try {
                      await clip.current?.play();
                      set("playing");
                    } catch {
                      set("error");
                    }
                  }
                }
              : play
          }
        >
          {status === "loading" ? (
            "Loading…"
          ) : status === "paused" ? (
            <Play size={16} />
          ) : (
            <Volume2 size={16} />
          )}
        </button>
      )}
      {["playing", "paused", "loading"].includes(status) && (
        <button aria-label="Stop response" onClick={stop}>
          <Square size={15} />
        </button>
      )}
      {["playing", "paused", "ended"].includes(status) && (
        <button
          aria-label={muted ? "Unmute response" : "Mute response"}
          onClick={() => {
            clip.current!.muted = !muted;
            mute(!muted);
          }}
        >
          <VolumeX size={16} />
        </button>
      )}
      {status === "error" && (
        <small role="alert">Audio unavailable. Read the reply below.</small>
      )}
    </span>
  );
}
