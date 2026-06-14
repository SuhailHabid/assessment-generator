import axios from "axios";
import type {
  Assessment,
  AssessmentSummary,
  GenerationSpec,
  Meta,
  Question,
  QuestionContent,
} from "./types";

const client = axios.create({
  headers: { "Content-Type": "application/json" },
});

client.interceptors.response.use(
  (res) => res,
  (err) => {
    const body = err.response?.data;
    let message = `Request failed (${err.response?.status})`;
    if (typeof body?.detail === "string") message = body.detail;
    else if (Array.isArray(body?.detail))
      message = body.detail
        .map((e: { loc?: unknown[]; msg?: string }) =>
          `${(e.loc ?? []).slice(1).join(".")}: ${e.msg}`)
        .join("; ");
    return Promise.reject(new Error(message));
  },
);

const get  = <T>(url: string) => client.get<T>(url).then(r => r.data);
const post = <T>(url: string, body: unknown) => client.post<T>(url, body).then(r => r.data);
const put  = <T>(url: string, body: unknown) => client.put<T>(url, body).then(r => r.data);
const del  = (url: string) => client.delete(url);

export const api = {
  meta:             () => get<Meta>("/api/meta"),
  listAssessments:  () => get<AssessmentSummary[]>("/api/assessments"),
  getAssessment:    (id: number) => get<Assessment>(`/api/assessments/${id}`),
  deleteAssessment: (id: number) => del(`/api/assessments/${id}`),

  generate: (spec: GenerationSpec, title?: string) =>
    post<Assessment>("/api/assessments", { spec, title: title || null }),

  reviseQuestion: (assessmentId: number, questionId: number, feedback: string) =>
    post<Question>(
      `/api/assessments/${assessmentId}/questions/${questionId}/revise`,
      { feedback },
    ),

  editQuestion: (assessmentId: number, questionId: number, content: QuestionContent) =>
    put<Question>(
      `/api/assessments/${assessmentId}/questions/${questionId}`,
      { content },
    ),

  exportPdfUrl: (id: number, withSolutions: boolean) =>
    `/api/assessments/${id}/export.pdf?memo=${withSolutions}`,
};