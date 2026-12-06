"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { PhoneCall, PhoneOff, Loader2 } from "lucide-react";
import { getSupabaseClient } from "@/lib/supabase";

interface VozSesionResponse {
  ticket_id: number;
  signed_url: string;
  agent_id: string;
  dynamic_variables: Record<string, string>;
}

interface Props {
  ticketId: number;
  apiUrl: string;
  onEstadoChange?: (activa: boolean) => void;
}

const INPUT_SAMPLE_RATE = 16000;

function parseOutputSampleRate(format: unknown): number {
  if (typeof format !== "string") return INPUT_SAMPLE_RATE;
  const match = /^pcm_(\d+)$/.exec(format.trim().toLowerCase());
  if (!match) return INPUT_SAMPLE_RATE;
  const rate = Number(match[1]);
  return Number.isFinite(rate) && rate >= 8000 ? rate : INPUT_SAMPLE_RATE;
}

function downsampleToInt16(
  input: Float32Array,
  sourceSampleRate: number
): Int16Array {
  if (sourceSampleRate === INPUT_SAMPLE_RATE) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = sourceSampleRate / INPUT_SAMPLE_RATE;
  const newLength = Math.round(input.length / ratio);
  const out = new Int16Array(newLength);
  let offsetBuffer = 0;
  for (let i = 0; i < newLength; i += 1) {
    const nextOffset = Math.round((i + 1) * ratio);
    let accum = 0;
    let count = 0;
    for (let j = offsetBuffer; j < nextOffset && j < input.length; j += 1) {
      accum += input[j];
      count += 1;
    }
    const sample = count > 0 ? Math.max(-1, Math.min(1, accum / count)) : 0;
    out[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
    offsetBuffer = nextOffset;
  }
  return out;
}

function int16ToBase64(pcm: Int16Array): string {
  const bytes = new Uint8Array(pcm.buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

function base64ToFloat32(b64: string): Float32Array {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const view = new DataView(bytes.buffer);
  const samples = Math.floor(bytes.byteLength / 2);
  const out = new Float32Array(samples);
  for (let i = 0; i < samples; i += 1) {
    out[i] = view.getInt16(i * 2, true) / 0x8000;
  }
  return out;
}

export default function LlamadaAgenteButton({
  ticketId,
  apiUrl,
  onEstadoChange,
}: Props) {
  const [estado, setEstado] = useState<"idle" | "conectando" | "activa">("idle");
  const [ultimoTexto, setUltimoTexto] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const outputSampleRateRef = useRef<number>(INPUT_SAMPLE_RATE);
  const nextPlayTimeRef = useRef<number>(0);
  const activeSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());
  const onEstadoChangeRef = useRef(onEstadoChange);

  useEffect(() => {
    onEstadoChangeRef.current = onEstadoChange;
  }, [onEstadoChange]);

  const detenerAudioProgramado = useCallback(() => {
    activeSourcesRef.current.forEach((src) => {
      try {
        src.stop();
      } catch {
        // Ignorar si ya finalizó
      }
    });
    activeSourcesRef.current.clear();
    if (audioCtxRef.current) {
      nextPlayTimeRef.current = audioCtxRef.current.currentTime;
    } else {
      nextPlayTimeRef.current = 0;
    }
  }, []);

  const detenerLlamada = useCallback(() => {
    detenerAudioProgramado();
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        // Ignorar cierre duplicado
      }
      wsRef.current = null;
    }
    if (processorRef.current) {
      processorRef.current.disconnect();
      processorRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => undefined);
      audioCtxRef.current = null;
    }
    outputSampleRateRef.current = INPUT_SAMPLE_RATE;
    nextPlayTimeRef.current = 0;
    setEstado("idle");
    onEstadoChangeRef.current?.(false);
  }, [detenerAudioProgramado]);

  useEffect(() => {
    return () => {
      detenerLlamada();
    };
  }, [detenerLlamada, ticketId]);

  const reproducirPcm = (audioBase64: string) => {
    const ctx = audioCtxRef.current;
    if (!ctx) return;
    const floats = base64ToFloat32(audioBase64);
    if (floats.length === 0) return;

    const buffer = ctx.createBuffer(
      1,
      floats.length,
      outputSampleRateRef.current
    );
    buffer.getChannelData(0).set(floats);

    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    activeSourcesRef.current.add(source);
    source.onended = () => {
      activeSourcesRef.current.delete(source);
    };

    const now = ctx.currentTime;
    const startAt = Math.max(now, nextPlayTimeRef.current);
    source.start(startAt);
    nextPlayTimeRef.current = startAt + buffer.duration;
  };

  const iniciarLlamada = async () => {
    setError(null);
    setUltimoTexto(null);
    setEstado("conectando");
    onEstadoChangeRef.current?.(true);

    try {
      const headers: Record<string, string> = {};
      try {
        const supabase = getSupabaseClient();
        const {
          data: { session },
        } = await supabase.auth.getSession();
        if (session?.access_token) {
          headers.Authorization = `Bearer ${session.access_token}`;
        }
      } catch {
        // Permite operar si Supabase Auth no está inicializado en modo demo
      }

      const res = await fetch(`${apiUrl}/api/tickets/${ticketId}/voz-sesion`, {
        method: "POST",
        headers,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        const detail =
          body && typeof body.detail === "string"
            ? body.detail
            : `No se pudo iniciar la llamada (HTTP ${res.status}).`;
        throw new Error(detail);
      }
      const sesion: VozSesionResponse = await res.json();

      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;

      const audioCtx = new AudioContext();
      if (audioCtx.state === "suspended") {
        await audioCtx.resume();
      }
      audioCtxRef.current = audioCtx;
      nextPlayTimeRef.current = audioCtx.currentTime;

      const ws = new WebSocket(sesion.signed_url);
      wsRef.current = ws;

      ws.onopen = () => {
        ws.send(
          JSON.stringify({
            type: "conversation_initiation_client_data",
            dynamic_variables: sesion.dynamic_variables,
          })
        );

        const source = audioCtx.createMediaStreamSource(stream);
        const processor = audioCtx.createScriptProcessor(4096, 1, 1);
        processorRef.current = processor;

        processor.onaudioprocess = (event) => {
          if (ws.readyState !== WebSocket.OPEN) return;
          const input = event.inputBuffer.getChannelData(0);
          const pcm = downsampleToInt16(input, audioCtx.sampleRate);
          ws.send(JSON.stringify({ user_audio_chunk: int16ToBase64(pcm) }));
        };

        source.connect(processor);
        processor.connect(audioCtx.destination);
        setEstado("activa");
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(String(event.data));
          if (
            msg.type === "conversation_initiation_metadata" &&
            msg.conversation_initiation_metadata_event?.agent_output_audio_format
          ) {
            outputSampleRateRef.current = parseOutputSampleRate(
              msg.conversation_initiation_metadata_event.agent_output_audio_format
            );
          } else if (msg.type === "ping" && msg.ping_event?.event_id != null) {
            ws.send(
              JSON.stringify({
                type: "pong",
                event_id: msg.ping_event.event_id,
              })
            );
          } else if (msg.type === "audio" && msg.audio_event?.audio_base_64) {
            reproducirPcm(msg.audio_event.audio_base_64);
          } else if (
            msg.type === "agent_response" &&
            msg.agent_response_event?.agent_response
          ) {
            setUltimoTexto(msg.agent_response_event.agent_response);
          } else if (msg.type === "interruption") {
            detenerAudioProgramado();
          }
        } catch {
          // Ignorar frames no JSON
        }
      };

      ws.onerror = () => {
        setError("Error de conexión con el agente de voz.");
        detenerLlamada();
      };

      ws.onclose = () => {
        detenerLlamada();
      };
    } catch (err) {
      detenerLlamada();
      setError(
        err instanceof Error
          ? err.message
          : "No se pudo conectar el micrófono o el agente de voz."
      );
    }
  };

  return (
    <div className="w-full space-y-2">
      {estado === "idle" ? (
        <button
          type="button"
          onClick={iniciarLlamada}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-navy px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-slate-800"
        >
          <PhoneCall className="h-3.5 w-3.5" />
          Llamar a cuadrilla (Voz IA)
        </button>
      ) : estado === "conectando" ? (
        <button
          type="button"
          disabled
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-700 px-4 py-2.5 text-xs font-semibold text-white opacity-80"
        >
          <Loader2 className="h-3.5 w-3.5 animate-spin" />
          Conectando agente de voz...
        </button>
      ) : (
        <button
          type="button"
          onClick={detenerLlamada}
          className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-riesgo-critico px-4 py-2.5 text-xs font-semibold text-white transition hover:opacity-90"
        >
          <PhoneOff className="h-3.5 w-3.5" />
          Colgar llamada (en vivo)
        </button>
      )}

      {ultimoTexto && (
        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-700">
          <span className="font-semibold text-slate-900">Agente:</span>{" "}
          {ultimoTexto}
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[11px] font-medium text-riesgo-critico"
        >
          {error}
        </p>
      )}
    </div>
  );
}
