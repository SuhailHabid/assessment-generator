import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";
import Spinner from "./Spinner";
import type { Question, QuestionContent } from "../lib/types";


/* Colour-coded automated quality score (green = good, amber = check, red = fix). */
function QualityBadge({ score }: { score: number }) {
  const colour =
    score >= 80
      ? "border-green-300 bg-green-50 text-green-800"
      : score >= 50
        ? "border-amber-300 bg-amber-50 text-amber-800"
        : "border-red-300 bg-red-50 text-red-700";
  return (
    <span className={`rounded border px-2 py-0.5 text-xs font-semibold ${colour}`}>
      quality {score}/100
    </span>
  );
}

export default function QuestionCard({
  assessmentId,
  question,
}: {
  assessmentId: number;
  question: Question;
}) {
  const queryClient = useQueryClient();
  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  const { content, quality } = question;
  const qtype = meta?.question_types.find(t => t.value === content.question_type);
  const typeLabel = qtype?.label ?? content.question_type;

  // Which panel is open under the question, if any.
  const [showMemo, setShowMemo] = useState(false);
  const [showRevise, setShowRevise] = useState(false);
  const [showEdit, setShowEdit] = useState(false);

  const [feedback, setFeedback] = useState("");
  const [editedText, setEditedText] = useState(content.question_text);

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ["assessment", assessmentId] });

  // AI revision: the question is regenerated taking the feedback into account.
  const revise = useMutation({
    mutationFn: () => api.reviseQuestion(assessmentId, question.id, feedback),
    onSuccess: () => {
      setShowRevise(false);
      setFeedback("");
      refresh();
    },
  });

  // Manual edit: saves the new text and re-runs the quality checks.
  const edit = useMutation({
    mutationFn: (updated: QuestionContent) =>
      api.editQuestion(assessmentId, question.id, updated),
    onSuccess: () => {
      setShowEdit(false);
      refresh();
    },
  });

  return (
    <article className="card">
      {/* Header: question number on the left, quality + marks on the right */}
      <header className="flex items-center justify-between gap-3 border-b border-slate-200 px-5 py-3">
        <div>
          <span className="font-bold">Question {question.position}</span>
          <span className="ml-2 text-xs text-slate-500">
            {typeLabel} · Bloom: {content.bloom_level}
            {question.version > 1 && ` · v${question.version}`}
          </span>
        </div>
        <div className="flex items-center gap-3">
          <QualityBadge score={quality.score} />
          <span className="text-sm font-bold">[{content.marks}]</span>
        </div>
      </header>

      <div className="space-y-3 px-5 py-4">
        {/* Question text, or the edit box when editing */}
        {showEdit ? (
          <div className="space-y-2">
            <label className="label" htmlFor={`edit-${question.id}`}>
              Edit question text
            </label>
            <textarea
              id={`edit-${question.id}`}
              className="input min-h-28"
              value={editedText}
              onChange={(e) => setEditedText(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                className="btn"
                disabled={editedText.trim().length < 10 || edit.isPending}
                onClick={() => edit.mutate({ ...content, question_text: editedText })}
              >
                {edit.isPending ? "Saving…" : "Save edit"}
              </button>
              <button className="btn-outline" onClick={() => setShowEdit(false)}>
                Cancel
              </button>
            </div>
            {edit.isError && (
              <p className="text-sm text-red-700">{(edit.error as Error).message}</p>
            )}
          </div>
        ) : (
          <p className="whitespace-pre-wrap">{content.question_text}</p>
        )}

        {/* Multiple choice / true-false options */}
        {content.options && !showEdit && (
          <ul className="space-y-1">
            {content.options.map((option) => (
              <li key={option.label} className="text-sm">
                <span className="font-bold">{option.label}.</span> {option.text}
                {showMemo && option.is_correct && (
                  <span className="ml-2 text-xs font-bold text-green-700">✓ correct</span>
                )}
              </li>
            ))}
          </ul>
        )}

        {/* Quality flags for the reviewer to resolve */}
        {quality.flags.length > 0 && (
          <ul className="space-y-1">
            {quality.flags.map((flag, i) => (
              <li
                key={i}
                className={`rounded border px-3 py-1.5 text-xs ${
                  flag.severity === "error"
                    ? "border-red-300 bg-red-50 text-red-700"
                    : "border-amber-300 bg-amber-50 text-amber-800"
                }`}
              >
                <span className="font-bold uppercase">{flag.severity}</span>:{" "}
                {flag.message}
              </li>
            ))}
          </ul>
        )}

        {/* Marking memorandum */}
        {showMemo && (
          <div className="space-y-2 rounded border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
            <p className="font-bold">Marking memorandum</p>
            <p>
              <span className="font-semibold">Expected answer: </span>
              {content.expected_answer}
            </p>
            {content.marking_guidance.length > 0 && (
              <table className="w-full">
                <tbody>
                  {content.marking_guidance.map((row, i) => (
                    <tr key={i} className="border-t border-slate-200">
                      <td className="py-1 pr-3">{row.criterion}</td>
                      <td className="py-1 text-right font-bold">[{row.marks}]</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <p className="text-xs italic text-slate-500">{content.outcome_alignment}</p>
          </div>
        )}

        {/* Revision form */}
        {showRevise && (
          <div className="space-y-2 border-t border-slate-200 pt-3">
            <label className="label" htmlFor={`feedback-${question.id}`}>
              Reviewer feedback for the regeneration
            </label>
            <textarea
              id={`feedback-${question.id}`}
              className="input min-h-20"
              placeholder='e.g. "Option B is too obviously wrong; set the scenario in a Durban retailer."'
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
            />
            <div className="flex gap-2">
              <button
                className="btn flex items-center gap-2"
                disabled={feedback.trim().length < 5 || revise.isPending}
                onClick={() => revise.mutate()}
              >
                {revise.isPending && <Spinner />}
                {revise.isPending ? "Revising…" : "Revise question"}
              </button>
              <button className="btn-outline" onClick={() => setShowRevise(false)}>
                Cancel
              </button>
            </div>
            {revise.isPending && (
              <p className="text-xs text-slate-500">
                Regenerating this question — usually 10 to 30 seconds.
              </p>
            )}
            {revise.isError && (
              <p className="text-sm text-red-700">{(revise.error as Error).message}</p>
            )}
          </div>
        )}
      </div>

      <footer className="flex flex-wrap gap-2 px-5 pb-4">
        <button className="btn-outline" onClick={() => setShowMemo(!showMemo)}>
          {showMemo ? "Hide memorandum" : "Show memorandum"}
        </button>
        <button
          className="btn-outline"
          onClick={() => {
            setShowRevise(!showRevise);
            setShowEdit(false);
          }}
        >
          Revise with feedback
        </button>
        <button
          className="btn-outline"
          onClick={() => {
            setShowEdit(!showEdit);
            setEditedText(content.question_text);
            setShowRevise(false);
          }}
        >
          Edit text
        </button>
      </footer>
    </article>
  );
}
