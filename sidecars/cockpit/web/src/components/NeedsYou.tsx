import { useMemo, useRef, useState } from "react";
import { postJson } from "../lib/api";
import { interactionControls } from "../lib/interactionView";
import type { NeedsYouRequest } from "../types";

function key(prefix: string, id: string) { return `${prefix}-${id}-${Date.now().toString(36)}`; }

export function NeedsYou({ item }: { item: NeedsYouRequest }) {
  const questions = item.question?.questions ?? [];
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const idempotencyKey = useRef(key(item.kind === "question" ? "answer" : "decision", item.id));
  const controls = interactionControls(item, busy);
  const complete = useMemo(() => questions.length > 0 && questions.every((q) => (answers[q.id] || "").trim()), [answers, questions]);
  const send = (decision?: "approve" | "reject") => {
    setBusy(true); setError("");
    const call = item.kind === "question"
      ? postJson(`/api/questions/${encodeURIComponent(item.id)}/continue`, {
          answers: Object.fromEntries(Object.entries(answers).map(([id, value]) => [id, [value.trim()]])), idempotency_key: idempotencyKey.current,
        })
      : postJson(`/api/approvals/${encodeURIComponent(item.id)}/decision`, {
          decision, grantor: "principal", idempotency_key: idempotencyKey.current,
        });
    void call.catch((reason: Error) => setError(reason.message)).finally(() => setBusy(false));
  };
  return <section className={`needs-you needs-you--${item.kind}`} aria-labelledby="needs-you-title">
    <div className="needs-you__signal"><span /><span /><span /></div>
    <div className="needs-you__body">
      <p className="eyebrow">Needs You · {item.kind === "approval" ? "One-shot authority" : "Jarvis paused safely"}</p>
      <h2 id="needs-you-title">{item.kind === "approval" ? "Review the consequence" : questions[0]?.header || "A decision is blocking progress"}</h2>
      {item.kind === "approval" ? <><p className="needs-you__prompt">{item.consequence}</p><dl className="needs-you__facts"><div><dt>Action</dt><dd>{item.action?.type || "Provider action"}</dd></div><div><dt>Target</dt><dd>{String(item.action?.target || "Not supplied")}</dd></div><div><dt>Scope</dt><dd>{item.scope?.mode || "one-shot"}</dd></div></dl></> :
        <div className="needs-you__questions">{questions.map((question) => <label key={question.id}><span>{question.question}</span>{question.options?.length ? <div className="needs-you__options">{question.options.map((option) => <button type="button" className={answers[question.id] === option.label ? "is-selected" : ""} onClick={() => setAnswers((old) => ({ ...old, [question.id]: option.label }))} key={option.label}><strong>{option.label}</strong>{option.description ? <small>{option.description}</small> : null}</button>)}</div> : <input value={answers[question.id] || ""} onChange={(event) => setAnswers((old) => ({ ...old, [question.id]: event.target.value }))} placeholder="Type your answer…" />}</label>)}</div>}
      <div className="needs-you__footer"><span className={`needs-you__state needs-you__state--${item.state}`}>{controls.status}</span><div>{item.kind === "approval" ? <><button className="needs-you__reject" disabled={controls.disabled} onClick={() => send("reject")}>Reject</button><button className="needs-you__approve" disabled={controls.disabled} onClick={() => send("approve")}>{busy ? "Recording…" : "Approve once"}</button></> : <button className="needs-you__continue" disabled={controls.disabled || !complete} onClick={() => send()}>{busy ? "Sending…" : "Continue"}</button>}</div></div>
      {error ? <p className="needs-you__error" role="alert">{error}</p> : null}
    </div>
  </section>;
}
