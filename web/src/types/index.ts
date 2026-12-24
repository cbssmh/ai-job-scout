export type Job = {
  id?: number | string;
  description_raw?: string;
  title?: string;
  company?: string;
  location?: string;
  url?: string;
};

export type AnalysisResult = {
  id?: number | string;
  job_id: number;
  summary?: string;
  analysis_outcome?: string;
  role?: string;
  tech_stack?: string | string[];
  experience_level?: string;
  language_requirement?: string;
  visa_sponsorship?: boolean | string;
};

export type Recommendation = {
  job_id: number;
  title?: string;
  company?: string;
  location?: string;
  match_score?: number;
  skill_score?: number;
  language_bonus?: number;
  visa_bonus?: number;
  location_bonus?: number;
  matched_skills?: string[];
  missing_skills?: string[];
};