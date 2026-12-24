"use client";

import { useState } from "react";
import { checkPosting, type CheckResult, type Finding } from "../src/lib/api";

const MAX_CHARS = 20_000;

// Keep in step with LANGUAGES in app/judge/language.py.
const LANGUAGES = [
  "english", "german", "french", "dutch", "spanish", "italian", "portuguese",
  "polish", "swedish", "danish", "japanese", "korean", "chinese",
];
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "native"];

// Invented for this demo, not a real company or posting.
const EXAMPLE = `Junior Backend Engineer (Berlin)

You will build and run our APIs in Python.
2+ years of experience with backend development.
Fluent English is required (C1). German is a nice to have.
We are happy to sponsor your work visa.`;

const VERDICTS = {
  eligible: { title: "No stated blocker", style: "border-emerald-500/40 bg-emerald-500/10" },
  check: { title: "Check before applying", style: "border-amber-500/40 bg-amber-500/10" },
  difficult: { title: "A requirement is not met", style: "border-red-500/40 bg-red-500/10" },
};

const STATUS: Record<string, string> = {
  met: "You meet this",
  unmet: "You do not meet this",
  unclear: "Unclear, read it yourself",
  bonus: "Nice to have",
  bonus_met: "Nice to have, you have it",
  not_required: "Not required",
  not_checked: "Not compared",
};

const FIELD =
  "rounded-lg border border-white/15 bg-[#181818] px-3 py-2 capitalize focus:border-cyan-400/60 outline-none";

type Row = { id: number; language: string; level: string };

function label(finding: Finding) {
  if (finding.kind === "visa") return "Visa";
  if (finding.kind === "experience") return "Experience";
  const name = finding.subject.charAt(0).toUpperCase() + finding.subject.slice(1);
  return finding.level ? `${name} ${finding.level}` : name;
}

export default function HomePage() {
  const [text, setText] = useState("");
  const [rows, setRows] = useState<Row[]>([{ id: 0, language: "english", level: "" }]);
  const [visaNeeded, setVisaNeeded] = useState(false);
  const [result, setResult] = useState<CheckResult | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(false);

  // An old verdict must never sit next to changed inputs.
  function clearResult() {
    setResult(null);
    setError("");
    setNotice("");
  }

  function updateRow(id: number, change: Partial<Row>) {
    clearResult();
    setRows(rows.map((row) => (row.id === id ? { ...row, ...change } : row)));
  }

  const languages = Object.fromEntries(
    rows.filter((r) => r.language && r.level).map((r) => [r.language, r.level]),
  );
  const incomplete = rows.some((r) => !r.language || !r.level) || rows.length === 0;
  const canCheck = text.trim() !== "" && !incomplete && !loading;

  function useExample() {
    clearResult();
    setText(EXAMPLE);
    if (Object.keys(languages).length === 0) {
      setRows([{ id: 0, language: "english", level: "C1" }]);
      setVisaNeeded(true);
      setNotice("Sample conditions were filled in. Change them to yours.");
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!canCheck) return;
    clearResult();
    setLoading(true);
    try {
      setResult(await checkPosting({ text, languages, visa_needed: visaNeeded }));
    } catch (e) {
      // Network errors and timeouts carry browser-specific messages.
      const known = e instanceof Error && e.name === "Error";
      setError(known ? e.message : "Could not reach the server. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-8">
      <h1 className="text-3xl font-bold mb-2">AI Job Scout</h1>
      <p className="text-zinc-400 mb-8">
        Paste a job posting to see whether its language or visa conditions block you,
        with the sentence that says so.
      </p>

      <form onSubmit={submit}>
        {/* Inputs are locked while checking so the answer matches what is shown. */}
        <fieldset disabled={loading} className="space-y-6">
          <div>
            <div className="flex items-baseline justify-between mb-2">
              <label htmlFor="posting" className="font-semibold">Job posting</label>
              <button type="button" onClick={useExample} className="text-sm text-cyan-400 underline">
                Try an example
              </button>
            </div>
            <textarea
              id="posting"
              value={text}
              maxLength={MAX_CHARS}
              onChange={(e) => { clearResult(); setText(e.target.value); }}
              rows={10}
              placeholder="Paste the whole posting here"
              className="w-full rounded-lg border border-white/15 bg-[#181818] p-3 focus:border-cyan-400/60 outline-none"
            />
            <p className="text-xs text-zinc-500 text-right">
              {text.length.toLocaleString("en-US")} / {MAX_CHARS.toLocaleString("en-US")}
            </p>
          </div>

          <div>
            <p className="font-semibold mb-1">Languages you speak</p>
            <p className="text-sm text-zinc-500 mb-3">Add all of them. A missing one counts as not spoken.</p>
            <div className="space-y-2">
              {rows.map((row) => (
                <div key={row.id} className="flex gap-2">
                  <select
                    aria-label="Language"
                    value={row.language}
                    onChange={(e) => updateRow(row.id, { language: e.target.value })}
                    className={`${FIELD} flex-1`}
                  >
                    <option value="">Language</option>
                    {LANGUAGES.filter(
                      (name) => name === row.language || !rows.some((r) => r.language === name),
                    ).map((name) => (
                      <option key={name} value={name}>{name.charAt(0).toUpperCase() + name.slice(1)}</option>
                    ))}
                  </select>
                  <select
                    aria-label="Level"
                    value={row.level}
                    onChange={(e) => updateRow(row.id, { level: e.target.value })}
                    className={`${FIELD} flex-1`}
                  >
                    <option value="">Level</option>
                    {LEVELS.map((level) => (
                      <option key={level} value={level}>{level}</option>
                    ))}
                  </select>
                  <button
                    type="button"
                    aria-label="Remove language"
                    disabled={rows.length === 1}
                    onClick={() => { clearResult(); setRows(rows.filter((r) => r.id !== row.id)); }}
                    className="px-3 text-zinc-500 disabled:opacity-30"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
            <button
              type="button"
              disabled={rows.length >= LANGUAGES.length}
              onClick={() => {
                clearResult();
                setRows([...rows, { id: Math.max(0, ...rows.map((r) => r.id)) + 1, language: "", level: "" }]);
              }}
              className="mt-2 text-sm text-cyan-400 underline"
            >
              Add a language
            </button>
          </div>

          <label className="flex items-center gap-3">
            <input
              type="checkbox"
              checked={visaNeeded}
              onChange={(e) => { clearResult(); setVisaNeeded(e.target.checked); }}
              className="h-4 w-4"
            />
            I need visa sponsorship
          </label>

          <button
            type="submit"
            disabled={!canCheck}
            className="w-full rounded-lg bg-cyan-500 py-3 font-semibold text-black disabled:opacity-40"
          >
            {loading ? "Loading…" : "Check posting"}
          </button>
        </fieldset>
      </form>

      <div aria-live="polite" className="mt-4">
        {notice && <p className="text-sm text-amber-300">{notice}</p>}
        {!canCheck && !loading && (
          <p className="text-sm text-zinc-500">
            {incomplete ? "Choose a language and level for every row." : "Paste a posting to check it."}
          </p>
        )}
        {loading && (
          <p className="text-sm text-zinc-400">
            The first check can take a while if the server is waking up.
          </p>
        )}
        {error && <p role="alert" className="text-red-400">{error}</p>}

        {result && (
          <section className="mt-4 space-y-4">
            <div className={`rounded-xl border p-5 ${VERDICTS[result.verdict].style}`}>
              <h2 className="text-2xl font-bold">{VERDICTS[result.verdict].title}</h2>
              <ul className="mt-2 list-disc pl-5 text-zinc-300">
                {result.reasons.map((reason) => <li key={reason}>{reason}</li>)}
              </ul>
            </div>

            {result.findings.map((finding, i) => (
              <div key={i} className="rounded-xl border border-white/10 bg-[#111111] p-4">
                <p className="text-sm font-semibold">
                  {label(finding)}
                  <span className="ml-2 font-normal text-zinc-400">
                    {STATUS[finding.status] ?? finding.status}
                  </span>
                </p>
                <blockquote className="mt-2 border-l-2 border-white/20 pl-3 text-zinc-300 break-words">
                  {finding.evidence}
                </blockquote>
              </div>
            ))}

            <p className="text-sm text-zinc-500">Not compared: {result.not_checked.join(", ")}.</p>
          </section>
        )}
      </div>

      <footer className="mt-10 border-t border-white/10 pt-4 text-sm text-zinc-500">
        <p className="font-semibold text-zinc-400">Limits</p>
        <ul className="list-disc pl-5">
          <li>It follows fixed rules and can miss or misread indirect wording. Read the posting too.</li>
          <li>&ldquo;Fluent&rdquo; without a level is counted as met from C1.</li>
          <li>Language levels have only been checked with English and German postings.</li>
          <li>It only knows what the text says. It is not a hiring chance or a visa decision.</li>
          <li>The posting you paste is not saved.</li>
        </ul>
      </footer>
    </main>
  );
}
