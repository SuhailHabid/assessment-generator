import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import type { GenerationSpec, QuestionType } from "../lib/types";

const EMPTY_FORM: GenerationSpec = {
  topic: "",
  qualification_level: "nqf7",
  learning_outcome: "",
  difficulty: "intermediate",
  question_types: ["multiple_choice", "short_answer"],
  num_questions: 5,
  additional_instructions: "",
};

/*
 * The form is saved to sessionStorage on every change and restored on mount.
 * Without this, going back to this page after generating a paper can leave
 * the browser showing old text in the fields while React's state is empty,
 * which kept the Generate button disabled.
 */
const FORM_KEY = "assessment-form-v1";

function loadSavedForm(): { spec: GenerationSpec; title: string } {
  try {
    const raw = sessionStorage.getItem(FORM_KEY);
    if (raw) {
      const saved = JSON.parse(raw);
      if (saved?.spec?.topic !== undefined) {
        return { spec: { ...EMPTY_FORM, ...saved.spec }, title: saved.title ?? "" };
      }
    }
  } catch {
    // Corrupt or unavailable storage: just start with an empty form.
  }
  return { spec: EMPTY_FORM, title: "" };
}

/*
 * Shown while generation runs. The whole paper is one LLM call, so a large
 * paper can take a few minutes; we show a spinner, a live elapsed
 * counter and a status line. The messages are time-based, not real
 * progress, but they reassure the user that nothing is hanging.
 */
function GenerationProgress({ numQuestions }: { numQuestions: number }) {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  const status =
    seconds < 5
      ? "Sending your requirements to the model…"
      : seconds < 25
        ? `Writing ${numQuestions} questions with marking guidance…`
        : seconds < 50
          ? "Still working — a large paper can take a few minutes…"
          : "Almost there — validating and quality-checking the questions…";

  return (
    <div className="flex items-center gap-3 rounded border border-slate-300 bg-slate-50 px-4 py-3">
      <span
        className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-slate-700"
        aria-hidden="true"
      />
      <div className="text-sm">
        <p className="font-semibold">Generating your assessment ({seconds}s)</p>
        <p className="text-slate-500">{status}</p>
      </div>
    </div>
  );
}

export default function HomePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: meta } = useQuery({ queryKey: ["meta"], queryFn: api.meta });
  const { data: assessments } = useQuery({
    queryKey: ["assessments"],
    queryFn: api.listAssessments,
  });

  const [initial] = useState(loadSavedForm);
  const [spec, setSpec] = useState<GenerationSpec>(initial.spec);
  const [title, setTitle] = useState(initial.title);

  // Keep the saved copy in sync with what the user types.
  useEffect(() => {
    try {
      sessionStorage.setItem(FORM_KEY, JSON.stringify({ spec, title }));
    } catch {
      // Saving is best-effort.
    }
  }, [spec, title]);

  // The server tells us the maximum questions allowed (MAX_QUESTIONS setting).
  const maxQuestions = meta?.max_questions ?? 20;

  const generate = useMutation({
    mutationFn: () =>
      api.generate(
        { ...spec, additional_instructions: spec.additional_instructions || null },
        title || undefined,
      ),
    onSuccess: (assessment) => {
      sessionStorage.removeItem(FORM_KEY); // next paper starts with a clean form
      queryClient.invalidateQueries({ queryKey: ["assessments"] });
      navigate(`/assessments/${assessment.id}`);
    },
  });

  const remove = useMutation({
    mutationFn: api.deleteAssessment,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["assessments"] }),
    onError: (err) => alert(`Delete failed: ${(err as Error).message}`),
  });

  function toggleType(type: QuestionType) {
    setSpec((current) => {
      const types = new Set(current.question_types);
      types.has(type) ? types.delete(type) : types.add(type);
      if (types.size === 0) return current;
      return { ...current, question_types: [...types] };
    });
  }

  const canSubmit =
    spec.topic.trim().length >= 3 && spec.learning_outcome.trim().length >= 10;

  return (
    <div className="grid gap-10 lg:grid-cols-2">
      {/* ------------------------- Generation form ------------------------- */}
      <section>
        <h2 className="mb-1 text-lg font-bold">New assessment</h2>
        <p className="mb-4 text-sm text-slate-500">
          Describe what must be assessed. Questions are generated with marking
          guidance and checked against quality rules.
        </p>

        <fieldset
          disabled={generate.isPending}
          className="card space-y-4 p-5 disabled:opacity-60"
        >
          <div>
            <label className="label" htmlFor="topic">Topic</label>
            <input
              id="topic"
              className="input"
              placeholder="e.g. Working capital management"
              value={spec.topic}
              onChange={(e) => setSpec({ ...spec, topic: e.target.value })}
            />
          </div>

          <div>
            <label className="label" htmlFor="outcome">Learning outcome</label>
            <textarea
              id="outcome"
              className="input min-h-20"
              placeholder="e.g. Evaluate short-term financing decisions in a business context"
              value={spec.learning_outcome}
              onChange={(e) => setSpec({ ...spec, learning_outcome: e.target.value })}
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="level">Qualification level</label>
              <select
                id="level"
                className="input"
                value={spec.qualification_level}
                onChange={(e) => setSpec({ ...spec, qualification_level: e.target.value })}
              >
                {meta?.qualification_levels.map((level) => (
                  <option key={level.value} value={level.value}>{level.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="difficulty">Difficulty</label>
              <select
                id="difficulty"
                className="input"
                value={spec.difficulty}
                onChange={(e) => setSpec({ ...spec, difficulty: e.target.value })}
              >
                {(meta?.difficulties ?? []).map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <span className="label">Question types</span>
            <div className="flex flex-wrap gap-2">
              {meta?.question_types.map((type) => {
                const selected = spec.question_types.includes(type.value);
                return (
                  <button
                    key={type.value}
                    type="button"
                    onClick={() => toggleType(type.value)}
                    className={`rounded border px-3 py-1.5 text-xs font-semibold ${
                      selected
                        ? "border-slate-800 bg-slate-800 text-white"
                        : "border-slate-300 bg-white text-slate-600 hover:border-slate-500"
                    }`}
                  >
                    {type.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="label" htmlFor="num">
                Number of questions (1–{maxQuestions})
              </label>
              <input
                id="num"
                type="number"
                min={1}
                max={maxQuestions}
                className="input"
                value={spec.num_questions}
                onChange={(e) =>
                  setSpec({
                    ...spec,
                    num_questions: Math.max(
                      1,
                      Math.min(maxQuestions, Number(e.target.value) || 1),
                    ),
                  })
                }
              />
            </div>
            <div>
              <label className="label" htmlFor="title">Paper title (optional)</label>
              <input
                id="title"
                className="input"
                placeholder="Auto-generated if blank"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
          </div>

          <div>
            <label className="label" htmlFor="extra">
              Additional instructions (optional)
            </label>
            <input
              id="extra"
              className="input"
              placeholder="e.g. Use South African business examples"
              value={spec.additional_instructions ?? ""}
              onChange={(e) =>
                setSpec({ ...spec, additional_instructions: e.target.value })
              }
            />
          </div>

          {generate.isPending ? (
            <GenerationProgress numQuestions={spec.num_questions} />
          ) : (
            <div className="flex items-center gap-3">
              <button
                className="btn"
                disabled={!canSubmit}
                onClick={() => generate.mutate()}
              >
                Generate questions
              </button>
              {!canSubmit && (
                <span className="text-xs text-slate-500">
                  Add a topic and a learning outcome (10+ characters) to generate.
                </span>
              )}
            </div>
          )}

          {generate.isError && (
            <p className="rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-700">
              Generation failed: {(generate.error as Error).message}
            </p>
          )}
        </fieldset>
      </section>

      {/* -------------------------- Saved papers --------------------------- */}
      <section>
        <h2 className="mb-1 text-lg font-bold">Saved papers</h2>
        <p className="mb-4 text-sm text-slate-500">
          {assessments?.length
            ? `${assessments.length} assessment${assessments.length === 1 ? "" : "s"} on file.`
            : "Generated assessments are saved here automatically."}
        </p>

        <ul className="space-y-3">
          {assessments?.map((a) => (
            <li key={a.id} className="card flex items-start justify-between gap-3 px-4 py-3">
              <div>
                <Link
                  to={`/assessments/${a.id}`}
                  className="font-semibold hover:text-slate-600 hover:underline"
                >
                  {a.title}
                </Link>
                <div className="mt-1 text-xs text-slate-500">
                  {a.qualification_level.toUpperCase()} · {a.difficulty} ·{" "}
                  {a.num_questions} questions · {a.total_marks} marks ·{" "}
                  {new Date(a.created_at).toLocaleDateString()}
                </div>
              </div>
              <button
                className="text-xs text-slate-400 hover:text-red-600 disabled:opacity-40"
                disabled={remove.isPending}
                onClick={() => {
                  if (confirm(`Delete "${a.title}"? This cannot be undone.`))
                    remove.mutate(a.id);
                }}
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
