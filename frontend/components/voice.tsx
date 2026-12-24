"use client";
import {
  createContext,
  useSyncExternalStore,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import { Mic, Volume2, Pause, Play, Square, VolumeX, X } from "lucide-react";
import { Account, request } from "@/lib/api";

let recording = false;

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
  insert,
}: {
  disabled: boolean;
  insert: (text: string) => void;
}) {
  const player = useContext(Speech)!;
  const owner = useContext(Account),
    session = useRef<Session | null>(null),
    meter = useRef<HTMLMeterElement>(null);
  const [state, set] = useState("idle"),
    [seconds, elapsed] = useState(0),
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

    notify("");
    set("idle");
    elapsed(0);
  }
  async function start() {
    discard();
    player.stop();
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
          if (typeof data.text !== "string" || !data.text.trim()) throw Error();
          insert(data.text.trim());
          discard();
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
  const capturing = state === "recording";
  return (
    <>
      <button
        type="button"
        className="voiceMic"
        disabled={
          disabled || !(capturing || state === "idle" || state === "error")
        }
        title={
          capturing
            ? "Stop recording"
            : "Record up to 25 seconds · Audio processed by Sarvam AI"
        }
        aria-label={capturing ? "Stop recording" : "Record voice"}
        onClick={capturing ? () => release(session.current!) : start}
      >
        {capturing ? (
          <Square size={16} fill="currentColor" />
        ) : (
          <Mic size={20} />
        )}
      </button>
      {state !== "idle" && (
        <span className="voiceStatus" role="status">
          {capturing ? (
            <>
              <meter
                ref={meter}
                aria-label="Microphone level"
                min={0}
                max={160}
              />{" "}
              Recording {seconds}s
            </>
          ) : state === "permission" ? (
            "Requesting microphone…"
          ) : state === "processing" ? (
            "Transcribing…"
          ) : (
            note
          )}
          <button
            type="button"
            aria-label="Cancel"
            title="Cancel"
            onClick={discard}
          >
            <X size={16} />
          </button>
        </span>
      )}
    </>
  );
}

type Track = { conversation: string; message: string };
type Status =
  "idle" | "loading" | "playing" | "paused" | "ended" | "blocked" | "error";
type Snapshot = {
  enabled: boolean;
  current?: Track;
  status: Status;
  muted: boolean;
};
const initial: Snapshot = { enabled: false, status: "idle", muted: false };

// One player per authenticated shell. Only SSE completion enqueues speech.
export class Player {
  constructor(readonly owner: string) {}
  listeners = new Set<() => void>();
  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => {
      this.listeners.delete(fn);
    };
  };
  state = initial;
  snapshot = () => this.state;
  update(patch: Partial<Snapshot>) {
    this.state = { ...this.state, ...patch };
    this.listeners.forEach((fn) => fn());
  }
  queue: Track[] = [];
  seen = new Set<string>();
  // Keep a small, conversation-local replay cache. Never persist audio.
  clips = new Map<string, Blob>();
  scope?: string;
  reset() {
    this.stop();
    this.seen.clear();
    this.clips.clear();
    this.scope = undefined;
  }
  audio?: HTMLAudioElement;
  abort?: AbortController;
  automatic = false;
  get key() {
    return "twiggy.speech." + this.owner;
  }
  restore() {
    try {
      this.update({ enabled: localStorage.getItem(this.key) === "1" });
    } catch {
      /* Session only. */
    }
  }
  toggle() {
    const enabled = !this.state.enabled;
    this.update({ enabled });
    try {
      localStorage.setItem(this.key, enabled ? "1" : "0");
    } catch {
      /* Storage may be disabled. */
    }
    if (!enabled) {
      this.queue = [];
      if (this.automatic) this.stop();
    }
  }
  stop() {
    this.queue = [];
    this.release();
    this.update({ current: undefined, status: "idle", muted: false });
  }
  release() {
    this.abort?.abort();
    if (this.audio) {
      this.audio.onended = null;
      this.audio.pause();
      URL.revokeObjectURL(this.audio.src);
      this.audio = undefined;
    }
  }
  enqueue(track: Track) {
    const key = track.conversation + "/" + track.message;
    if (!this.state.enabled || this.seen.has(key) || recording) return;
    this.seen.add(key);
    this.queue.push(track);
    this.next();
  }
  next() {
    if (["playing", "loading", "paused"].includes(this.state.status)) return;
    const track = this.queue.shift();
    if (track) void this.play(track, true);
  }
  toggleMute() {
    const muted = !this.state.muted;
    if (this.audio) this.audio.muted = muted;
    this.update({ muted });
  }
  async play(track: Track, automatic = false) {
    if (recording) return;
    if (this.scope && this.scope !== track.conversation) this.reset();
    this.scope = track.conversation;
    const same =
      this.state.current?.conversation === track.conversation &&
      this.state.current?.message === track.message;
    if (same && ["loading", "playing"].includes(this.state.status)) return;
    if (!same) this.release();
    if (!same || this.state.status !== "paused") this.automatic = automatic;
    const ac = (this.abort = new AbortController());
    this.update({
      current: track,
      status: "loading",
      muted: same && this.state.muted,
    });
    try {
      if (!this.audio) {
        let blob = this.clips.get(track.message);
        if (!blob) {
          const r = await request(
            "voice/synthesize",
            this.owner,
            "POST",
            { conversation_id: track.conversation, message_id: track.message },
            ac.signal,
          );
          blob = await r.blob();
          if (ac.signal.aborted) return;
          if (this.clips.size >= 5)
            this.clips.delete(this.clips.keys().next().value!);
          this.clips.set(track.message, blob);
        }
        this.audio = new Audio(URL.createObjectURL(blob));
      }
      this.audio.muted = this.state.muted;
      this.audio.onended = () => {
        this.update({ status: "ended" });
        this.next();
      };
      await this.audio.play();
      if (!ac.signal.aborted) this.update({ status: "playing" });
    } catch (e) {
      if (ac.signal.aborted) return;
      const blocked = e instanceof DOMException && e.name === "NotAllowedError";
      if (!blocked) {
        this.clips.delete(track.message);
        this.release();
      }
      this.update({ status: blocked ? "blocked" : "error" });
      this.next();
    }
  }
}
export const Speech = createContext<Player | null>(null);
function usePlayer() {
  const player = useContext(Speech)!;
  const state = useSyncExternalStore(
    player.subscribe,
    player.snapshot,
    () => initial,
  );
  return { player, ...state };
}
export function AutoSpeech() {
  const { player, enabled } = usePlayer();
  const label = enabled ? "Disable spoken replies" : "Enable spoken replies";
  return (
    <button
      type="button"
      className="voiceMic"
      aria-pressed={enabled}
      aria-label={label}
      title={label}
      onClick={() => player.toggle()}
    >
      {enabled ? <Volume2 size={20} /> : <VolumeX size={20} />}
    </button>
  );
}
export function Speak({ conversation, message }: Track) {
  const { player, current, muted, status: active } = usePlayer();
  const status =
    current?.conversation === conversation && current.message === message
      ? active
      : "idle";
  const label =
    status === "paused"
      ? "Resume response"
      : status === "ended"
        ? "Replay response"
        : "Play response";
  return (
    <span className="speak">
      {status === "playing" ? (
        <button
          aria-label="Pause response"
          onClick={() => {
            player.audio?.pause();
            player.update({ status: "paused" });
          }}
        >
          <Pause size={16} />
        </button>
      ) : (
        <button
          title={label}
          aria-label={label}
          disabled={status === "loading"}
          onClick={() => void player.play({ conversation, message })}
        >
          {status === "loading" ? (
            "Preparing audio…"
          ) : status === "paused" || status === "blocked" ? (
            <Play size={16} />
          ) : (
            <Volume2 size={16} />
          )}
        </button>
      )}
      {["playing", "paused", "loading"].includes(status) && (
        <button aria-label="Stop response" onClick={() => player.stop()}>
          <Square size={15} />
        </button>
      )}
      {["playing", "paused", "ended"].includes(status) && (
        <button
          aria-label={muted ? "Unmute response" : "Mute response"}
          onClick={() => {
            player.toggleMute();
          }}
        >
          <VolumeX size={16} />
        </button>
      )}
      {status === "blocked" && (
        <small role="status">Playback blocked. Tap Play.</small>
      )}
      {status === "error" && (
        <small role="alert">Audio unavailable. Try Play again.</small>
      )}
    </span>
  );
}
