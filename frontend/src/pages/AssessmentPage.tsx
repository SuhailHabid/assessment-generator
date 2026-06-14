import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import QuestionCard from "../components/QuestionCard";
import { api } from "../lib/api";

export default function AssessmentPage() {
  const { id } = useParams();
  const assessmentId = Number(id);

  const { data, isLoading, error } = useQuery({
    queryKey: ["assessment", assessmentId],
    queryFn: () => api.getAssessment(assessmentId),
    enabled: Number.isFinite(assessmentId),
  });

  if (isLoading) return <p className="text-sm text-slate-500">Loading paper…</p>;

  if (error || !data)
    return (
      <div className="space-y-3">
        <p className="text-sm text-red-700">
          {(error as Error)?.message ?? "Assessment not found."}
        </p>
        <Link to="/" className="btn-outline inline-block">Back to papers</Link>
      </div>
    );

  // Questions with unresolved error-level quality flags.
  const errorCount = data.questions.filter((q) =>
    q.quality.flags.some((flag) => flag.severity === "error"),
  ).length;

  return (
    <div className="space-y-6">
      <Link to="/" className="text-sm text-slate-500 hover:text-slate-800">
        ← All papers
      </Link>

      {/* Paper header with details and export buttons */}
      <header className="card px-6 py-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold">{data.title}</h2>
            <div className="mt-2 space-y-0.5 text-sm text-slate-600">
              <p><span className="font-semibold">Outcome:</span> {data.spec.learning_outcome}</p>
              <p>
                <span className="font-semibold">Level:</span>{" "}
                {data.spec.qualification_level.toUpperCase()} · {data.spec.difficulty}
              </p>
              <p>
                <span className="font-semibold">Source:</span> {data.provider}
                {data.model ? ` (${data.model})` : ""} ·{" "}
                {new Date(data.created_at).toLocaleString()}
              </p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-xs uppercase text-slate-500">Total marks</p>
            <p className="text-2xl font-bold">[{data.total_marks}]</p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {/* Marker copy includes the memorandum; student copy is questions only. */}
          <a className="btn-outline" href={api.exportPdfUrl(data.id, true)} download>
            Export PDF for marker (with solutions)
          </a>
          <a className="btn-outline" href={api.exportPdfUrl(data.id, false)} download>
            Export PDF for students (no solutions)
          </a>
          {errorCount > 0 && (
            <span className="text-xs font-semibold text-red-700">
              {errorCount} question{errorCount === 1 ? "" : "s"} with unresolved
              errors — revise before release.
            </span>
          )}
        </div>
      </header>

      <section className="space-y-4">
        {data.questions.map((q) => (
          <QuestionCard key={q.id} assessmentId={data.id} question={q} />
        ))}
      </section>
    </div>
  );
}
