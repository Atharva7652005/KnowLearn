import React, { useState, useEffect } from "react";
import {
  CloudUpload,
  Mic,
  Languages,
  Sparkles,
  Check,
  CheckCircle2,
  Loader2,
  AlertCircle,
  X,
  Clock
} from "lucide-react";

const STAGES = [
  {
    id: "upload",
    title: (isYoutube) => (isYoutube ? "YouTube Stream Ingestion" : "Secure Media Upload"),
    shortTitle: "Upload & Ingest",
    icon: CloudUpload,
    startPct: 0,
    endPct: 25,
    messages: (isYoutube) =>
      isYoutube
        ? [
            "Connecting to YouTube stream...",
            "Resolving high-quality audio track...",
            "Validating video stream and audio availability..."
          ]
        : [
            "Uploading media to secure cloud storage...",
            "Verifying media file integrity...",
            "Preparing audio channels for AI decoding..."
          ]
  },
  {
    id: "transcribe",
    title: () => "Speech Recognition (ASR)",
    shortTitle: "Speech-to-Text",
    icon: Mic,
    startPct: 25,
    endPct: 70,
    messages: () => [
      "Analyzing acoustic waveforms (16kHz)...",
      "Identifying speaker voice boundaries...",
      "Transcribing multi-lingual speech to text...",
      "Extracting precise sentence timestamps...",
      "Polishing raw phonetic transcripts..."
    ]
  },
  {
    id: "translate",
    title: () => "Translation & Knowledge Structuring",
    shortTitle: "Translate & Structure",
    icon: Languages,
    startPct: 70,
    endPct: 90,
    messages: () => [
      "Detecting dialogue language...",
      "Translating transcript into clear English...",
      "Synthesizing key educational concepts...",
      "Structuring timeline chapter markers..."
    ]
  },
  {
    id: "finalize",
    title: () => "Grounding & Tutor Readiness",
    shortTitle: "Readying Lesson",
    icon: Sparkles,
    startPct: 90,
    endPct: 100,
    messages: () => [
      "Grounding context-aware AI tutor...",
      "Generating interactive study indices...",
      "Preparing summary, notes & quiz engine...",
      "Almost done! Opening your interactive lesson..."
    ]
  }
];

export default function ProcessingOverlay({ uploadProgress, onClose }) {
  const [progress, setProgress] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const isYoutube = Boolean(uploadProgress?.isYoutube);
  const isComplete = Boolean(uploadProgress?.isComplete);
  const error = uploadProgress?.error;
  const serverPercent = uploadProgress?.serverPercent || 0;
  const serverMessage = uploadProgress?.serverMessage || "";
  const title = uploadProgress?.title || (isYoutube ? "YouTube Video" : "Media Content");

  // Smooth asymptotic progression timer
  useEffect(() => {
    if (!uploadProgress) return;
    const startTime = Date.now();
    const interval = setInterval(() => {
      const elapsed = (Date.now() - startTime) / 1000;
      setElapsedSeconds(Math.floor(elapsed));

      if (error) {
        return;
      }

      if (isComplete) {
        setProgress((prev) => {
          if (prev >= 100) return 100;
          return Math.min(100, prev + Math.max(3, (100 - prev) * 0.45));
        });
        return;
      }

      // Dynamic asymptotic curve:
      // First 3s: 0 -> 22%
      // 3s - 14s: 22% -> 58%
      // 14s - 32s: 58% -> 82%
      // 32s+: approaches 92% smoothly
      let target = 0;
      if (elapsed < 3) {
        target = (elapsed / 3) * 22;
      } else if (elapsed < 14) {
        target = 22 + ((elapsed - 3) / 11) * 36;
      } else if (elapsed < 32) {
        target = 58 + ((elapsed - 14) / 18) * 24;
      } else {
        target = 82 + (1 - Math.exp(-(elapsed - 32) / 30)) * 10;
      }

      const effectiveTarget = Math.min(92, Math.max(target, serverPercent));

      setProgress((prev) => {
        if (prev >= effectiveTarget) return prev;
        const diff = effectiveTarget - prev;
        const step = Math.max(0.25, diff * 0.2);
        return Math.min(effectiveTarget, Math.round((prev + step) * 10) / 10);
      });
    }, 150);

    return () => clearInterval(interval);
  }, [uploadProgress, isComplete, error, serverPercent]);

  if (!uploadProgress) return null;

  const displayPercent = isComplete ? 100 : Math.min(95, Math.round(progress));

  const activeStageIndex = isComplete
    ? 3
    : STAGES.findIndex((s) => displayPercent >= s.startPct && displayPercent < s.endPct);

  const currentStage = STAGES[activeStageIndex >= 0 ? activeStageIndex : 0];
  const stageMessages = currentStage.messages(isYoutube);
  const msgIdx = Math.floor(elapsedSeconds / 3.5) % stageMessages.length;
  const dynamicMessage = isComplete
    ? "All materials ready! Launching your lesson..."
    : (serverMessage && serverPercent > 0 && elapsedSeconds < 3 ? serverMessage : stageMessages[msgIdx]);

  return (
    <div className="fixed inset-0 z-[200] flex items-center justify-center p-4 sm:p-6 bg-slate-950/70 backdrop-blur-md animate-in fade-in duration-300">
      <div className="relative w-full max-w-lg bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 rounded-3xl shadow-2xl overflow-hidden transition-all duration-300">
        
        {/* Top Accent Gradient Bar */}
        <div
          className={`h-1.5 w-full ${
            error
              ? "bg-red-500"
              : isComplete
              ? "bg-gradient-to-r from-emerald-500 via-teal-500 to-green-500"
              : "bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600"
          }`}
        />

        <div className="p-6 sm:p-8">
          {/* Header Row */}
          <div className="flex items-start justify-between gap-4 mb-5">
            <div>
              <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full text-xs font-semibold mb-2 bg-blue-50 dark:bg-blue-950/50 text-blue-700 dark:text-blue-300 border border-blue-200/60 dark:border-blue-900/50">
                {isComplete ? (
                  <>
                    <CheckCircle2 size={13} className="text-emerald-500" />
                    <span>Processing Complete</span>
                  </>
                ) : error ? (
                  <>
                    <AlertCircle size={13} className="text-red-500" />
                    <span>Processing Stopped</span>
                  </>
                ) : (
                  <>
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-blue-500"></span>
                    </span>
                    <span>Knowledge Pipeline</span>
                  </>
                )}
              </div>
              <h3 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
                {error ? "Processing Error" : isComplete ? "Lesson Workspace Ready!" : "Analyzing Study Content"}
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-1" title={title}>
                Target: <span className="font-medium text-slate-700 dark:text-slate-300">{title}</span>
              </p>
            </div>

            {error && onClose && (
              <button
                onClick={onClose}
                className="p-1.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                title="Close"
              >
                <X size={18} />
              </button>
            )}
          </div>

          {/* Error Banner if any */}
          {error ? (
            <div className="mb-6 p-4 rounded-2xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/60 text-red-700 dark:text-red-300">
              <div className="flex items-start gap-3">
                <AlertCircle className="shrink-0 mt-0.5" size={18} />
                <div className="text-xs sm:text-sm">
                  <p className="font-semibold">Unable to complete processing</p>
                  <p className="mt-1 text-red-600 dark:text-red-400 opacity-90">{error}</p>
                </div>
              </div>
              {onClose && (
                <button
                  onClick={onClose}
                  className="mt-4 w-full py-2.5 px-4 rounded-xl text-xs font-semibold bg-red-600 hover:bg-red-700 text-white transition-colors"
                >
                  Dismiss & Try Again
                </button>
              )}
            </div>
          ) : (
            <>
              {/* Main Progress Bar & Counter */}
              <div className="mb-6">
                <div className="flex items-center justify-between text-xs mb-2">
                  <span className="font-medium text-slate-600 dark:text-slate-300 line-clamp-1 max-w-[75%]">
                    {dynamicMessage}
                  </span>
                  <span className="font-bold font-mono text-sm text-slate-900 dark:text-white shrink-0">
                    {displayPercent}%
                  </span>
                </div>

                {/* Bar Track */}
                <div className="w-full bg-slate-100 dark:bg-slate-800 rounded-full h-3 p-0.5 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ease-out relative ${
                      isComplete
                        ? "bg-gradient-to-r from-emerald-500 to-green-500"
                        : "bg-gradient-to-r from-blue-600 via-indigo-600 to-purple-600"
                    }`}
                    style={{ width: `${displayPercent}%` }}
                  >
                    {!isComplete && (
                      <div className="absolute inset-0 bg-white/25 animate-pulse rounded-full" />
                    )}
                  </div>
                </div>

                <div className="flex items-center justify-between text-[11px] text-slate-400 dark:text-slate-500 mt-1.5">
                  <span className="flex items-center gap-1">
                    <Clock size={12} />
                    <span>Elapsed: {elapsedSeconds}s</span>
                  </span>
                  <span>{isComplete ? "Ready!" : "Estimated: ~20-45s"}</span>
                </div>
              </div>

              {/* 4 Pipeline Stages */}
              <div className="space-y-3.5 pt-1">
                {STAGES.map((stage, idx) => {
                  const Icon = stage.icon;
                  const isStageComplete = isComplete || displayPercent >= stage.endPct;
                  const isStageActive =
                    !isComplete && displayPercent >= stage.startPct && displayPercent < stage.endPct;

                  return (
                    <div
                      key={stage.id}
                      className={`relative flex items-center gap-3.5 p-3 rounded-2xl border transition-all duration-300 ${
                        isStageActive
                          ? "bg-blue-50/70 dark:bg-blue-950/20 border-blue-200 dark:border-blue-900/60 shadow-sm"
                          : isStageComplete
                          ? "bg-slate-50/50 dark:bg-slate-800/20 border-transparent text-slate-700 dark:text-slate-300"
                          : "bg-transparent border-transparent opacity-50"
                      }`}
                    >
                      {/* Left Icon Node */}
                      <div
                        className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 transition-colors ${
                          isStageComplete
                            ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30"
                            : isStageActive
                            ? "bg-blue-600 text-white shadow-md shadow-blue-500/25"
                            : "bg-slate-100 dark:bg-slate-800 text-slate-400 dark:text-slate-500 border border-slate-200/60 dark:border-slate-700/60"
                        }`}
                      >
                        {isStageComplete ? (
                          <Check size={16} strokeWidth={2.8} />
                        ) : isStageActive ? (
                          <Loader2 size={16} className="animate-spin" />
                        ) : (
                          <Icon size={16} />
                        )}
                      </div>

                      {/* Stage Information */}
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p
                            className={`text-xs font-semibold truncate ${
                              isStageActive
                                ? "text-blue-900 dark:text-blue-200"
                                : isStageComplete
                                ? "text-slate-800 dark:text-slate-200"
                                : "text-slate-500 dark:text-slate-400"
                            }`}
                          >
                            {stage.title(isYoutube)}
                          </p>

                          <span
                            className={`text-[10px] font-medium px-2 py-0.5 rounded-full shrink-0 ${
                              isStageComplete
                                ? "bg-emerald-100 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 font-semibold"
                                : isStageActive
                                ? "bg-blue-100 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 font-semibold animate-pulse"
                                : "text-slate-400 dark:text-slate-500"
                            }`}
                          >
                            {isStageComplete ? "Complete" : isStageActive ? "Processing" : "Queued"}
                          </span>
                        </div>

                        <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
                          {isStageActive
                            ? dynamicMessage
                            : isStageComplete
                            ? "Finished successfully"
                            : `Step ${idx + 1} of ${STAGES.length}`}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Bottom Reassurance Footer */}
              <div className="mt-6 pt-4 border-t border-slate-100 dark:border-slate-800 flex items-center justify-center text-center">
                <p className="text-[11px] text-slate-400 dark:text-slate-500 flex items-center gap-1.5">
                  <Sparkles size={13} className="text-purple-500 shrink-0" />
                  <span>KnowLearn engine is grounding knowledge without hallucinations.</span>
                </p>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
