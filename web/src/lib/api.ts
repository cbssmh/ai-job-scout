// Same origin in production; `next dev` talks to the API on port 8000.
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export type Verdict = "eligible" | "check" | "difficult";

export type Finding = {
  kind: "language" | "visa" | "experience";
  subject: string;
  level: string | null;
  status: string;
  evidence: string;
};

export type CheckResult = {
  verdict: Verdict;
  reasons: string[];
  findings: Finding[];
  not_checked: string[];
};

export async function checkPosting(payload: {
  text: string;
  languages: Record<string, string>;
  visa_needed: boolean;
}): Promise<CheckResult> {
  const res = await fetch(`${API_BASE_URL}/check`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(60_000),
  });

  if (res.status === 413 || res.status === 422) {
    throw new Error("This text is too long. Paste only the job posting itself.");
  }
  if (!res.ok) {
    throw new Error("The server could not check this posting. Please try again.");
  }

  return res.json();
}
