// Mirrors the backend Pydantic schemas (backend/app/schemas.py).

export type QuestionType =
  | "multiple_choice"
  | "short_answer"
  | "essay"
  | "true_false"
  | "case_study";

export interface MCQOption {
  label: string;
  text: string;
  is_correct: boolean;
}

export interface MarkingCriterion {
  criterion: string;
  marks: number;
}

export interface QuestionContent {
  question_type: QuestionType;
  question_text: string;
  bloom_level: string;
  marks: number;
  options: MCQOption[] | null;
  expected_answer: string;
  marking_guidance: MarkingCriterion[];
  outcome_alignment: string;
}

export interface QualityFlag {
  severity: "warning" | "error";
  code: string;
  message: string;
}

export interface QualityReport {
  score: number;
  flags: QualityFlag[];
}

export interface Question {
  id: number;
  position: number;
  version: number;
  content: QuestionContent;
  quality: QualityReport;
}

export interface GenerationSpec {
  topic: string;
  qualification_level: string;
  learning_outcome: string;
  difficulty: string;
  question_types: QuestionType[];
  num_questions: number;
  additional_instructions?: string | null;
}

export interface Assessment {
  id: number;
  title: string;
  spec: GenerationSpec;
  provider: string;
  model: string | null;
  created_at: string;
  updated_at: string;
  total_marks: number;
  questions: Question[];
}

export interface AssessmentSummary {
  id: number;
  title: string;
  topic: string;
  qualification_level: string;
  difficulty: string;
  num_questions: number;
  total_marks: number;
  created_at: string;
}

export interface Meta {
  provider: string;
  model: string | null;
  max_questions: number;
  question_types: { value: QuestionType; label: string }[];
  qualification_levels: { value: string; label: string }[];
  difficulties: string[];
}
