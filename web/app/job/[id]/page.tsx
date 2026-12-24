"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { getAnalysis, getJobs } from "../../../src/lib/api";
import type { AnalysisResult, Job } from "../../../src/types";

type State =
  | { status: "loading" | "missing" | "error" }
  | { status: "ready"; job: Job; analysis?: AnalysisResult; analysisFailed: boolean };

// Must match MAX_LLM_DESCRIPTION_CHARS in app/agents/job_analyst.py.
const MAX_LLM_DESCRIPTION_CHARS = 32000;

// Greenhouse returns entity-escaped HTML. Show it as plain text only.
function toPlainText(raw: string) {
  const parse = (html: string) =>
    new DOMParser().parseFromString(html, "text/html").body.textContent ?? "";
  const markup = parse(raw.replace(/\n/g, "&#10;"));
  return parse(markup.replace(/<\/(p|li|h[1-6]|div)>|<br\s*\/?>/gi, "$&\n")).trim();
}

export default function JobDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;

    // The analysis is optional: if only it fails, still show the posting.
    Promise.allSettled([getJobs(), getAnalysis()]).then(([jobs, analyses]) => {
      if (cancelled) return;
      if (jobs.status === "rejected") {
        setState({ status: "error" });
        return;
      }
      const job = (jobs.value as Job[]).find((item) => String(item.id) === id);
      if (!job) {
        setState({ status: "missing" });
        return;
      }
      const analysis =
        analyses.status === "fulfilled"
          ? (analyses.value as AnalysisResult[]).find((item) => String(item.job_id) === id)
          : undefined;
      setState({ status: "ready", job, analysis, analysisFailed: analyses.status === "rejected" });
    });

    return () => {
      cancelled = true;
    };
  }, [id]);

  return (
    <main className="min-h-screen bg-black text-white px-4 py-6 md:px-6">
      <div className="mx-auto max-w-3xl">
        <Link href="/" className="text-sm text-cyan-300 hover:underline">
          ← Dashboard
        </Link>

        {state.status === "loading" && <p className="mt-6 text-zinc-400">불러오는 중...</p>}
        {state.status === "missing" && <p className="mt-6 text-zinc-400">해당 공고가 없습니다.</p>}
        {state.status === "error" && <p className="mt-6 text-red-300">공고를 불러오지 못했습니다.</p>}

        {state.status === "ready" && (
          <>
            <h1 className="mt-6 text-3xl font-black">{state.job.title}</h1>
            <p className="mt-2 text-zinc-400">
              {state.job.company} · {state.job.location ?? "Location not specified"}
            </p>
            {state.job.url && (
              <a
                href={state.job.url}
                target="_blank"
                rel="noreferrer"
                className="mt-3 inline-block text-sm text-cyan-400 hover:underline"
              >
                Open original posting →
              </a>
            )}

            <section className="mt-8 rounded-2xl border border-white/5 bg-[#111111] p-6">
              <h2 className="text-xl font-bold">AI Analysis</h2>
              {/* The rule-based fallback reads the whole text, so no notice for it. */}
              {state.analysis?.analysis_outcome !== "degraded_fallback" &&
                (state.job.description_raw?.length ?? 0) > MAX_LLM_DESCRIPTION_CHARS && (
                <p className="mt-2 text-xs text-amber-300">
                  공고가 길어 LLM 분석에는 원문(HTML 포함) 앞 32,000자만 쓰입니다. 뒤에 있는 비자·언어 조건은
                  빠졌을 수 있으니 원문을 확인하세요.
                </p>
              )}
              {state.analysisFailed ? (
                <p className="mt-3 text-red-300">분석 결과를 불러오지 못했습니다.</p>
              ) : state.analysis ? (
                <>
                  {state.analysis.analysis_outcome === "degraded_fallback" && (
                    <p className="mt-2 text-xs text-amber-300">
                      LLM을 쓰지 못해 규칙 기반으로 분석한 결과입니다.
                    </p>
                  )}
                  <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                    {[
                      ["Role", state.analysis.role],
                      ["Tech Stack", state.analysis.tech_stack],
                      ["Experience", state.analysis.experience_level],
                      ["Language", state.analysis.language_requirement],
                      ["Visa Sponsorship", state.analysis.visa_sponsorship],
                      ["Summary", state.analysis.summary],
                    ].map(([label, value]) => (
                      <div key={String(label)}>
                        <dt className="text-xs text-zinc-500">{String(label)}</dt>
                        <dd className="mt-1">{String(value || "unknown")}</dd>
                      </div>
                    ))}
                  </dl>
                </>
              ) : (
                <p className="mt-3 text-zinc-400">아직 분석되지 않은 공고입니다.</p>
              )}
            </section>

            {state.job.description_raw && (
              <section className="mt-6 rounded-2xl border border-white/5 bg-[#111111] p-6">
                <h2 className="text-xl font-bold">Description</h2>
                <p className="mt-4 whitespace-pre-line text-sm leading-6 text-zinc-300">
                  {toPlainText(state.job.description_raw)}
                </p>
              </section>
            )}
          </>
        )}
      </div>
    </main>
  );
}
