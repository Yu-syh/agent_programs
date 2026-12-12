export type RoleCode =
  | "platform_admin"
  | "school_admin"
  | "teacher"
  | "competition_advisor"
  | "expert"
  | "student";

export interface Role {
  role: RoleCode;
  label: string;
  verified: boolean;
  scope_id: string | null;
}

export interface School {
  id: string;
  name: string;
  code: string;
}

export interface User {
  id: string;
  username: string;
  display_name: string;
  email: string | null;
  school_id: string | null;
  school: School | null;
  status: "active" | "disabled";
  storage_quota_mb: number;
  compute_quota_hours: number;
  created_at: string;
  roles: Role[];
}

export interface CourseListItem {
  id: string;
  code: string;
  title: string;
  term: string;
  description: string;
  status: "draft" | "active" | "archived";
  teacher: { id: string; display_name: string } | null;
  student_count: number;
  material_count: number;
  progress: number;
  can_manage?: boolean;
}

export interface Chapter {
  id: string;
  title: string;
  content: string;
  position: number;
}

export interface Material {
  id: string;
  title: string;
  kind: "video" | "document" | "link";
  file_name: string | null;
  mime_type: string | null;
  size_bytes: number;
  external_url: string | null;
  progress_percent: number;
}

export interface Assignment {
  id: string;
  title: string;
  description: string;
  due_at: string | null;
  max_score: number;
  my_submission: AssignmentSubmission | null;
  submissions?: AssignmentSubmission[];
}

export interface AssignmentSubmission {
  id: string;
  student_id: string;
  student_name?: string;
  content: string;
  file_name: string | null;
  status: "submitted" | "graded";
  score: number | null;
  feedback: string | null;
  submitted_at: string;
  graded_at: string | null;
}

export interface CourseDetail extends CourseListItem {
  chapters: Chapter[];
  materials: Material[];
  assignments: Assignment[];
  members: Array<{
    id: string;
    username: string;
    display_name: string;
    email: string | null;
    member_role: "teacher" | "student";
  }>;
}

export interface Track {
  id: string;
  competition_id: string;
  name: string;
  stage: "preliminary" | "final";
  submission_kind: "zip" | "questions";
  min_members: number;
  max_members: number;
  description: string;
}

export interface Submission {
  id: string;
  team_id: string;
  track_id: string;
  submission_kind: "zip" | "questions";
  content: string;
  file_name: string | null;
  size_bytes: number;
  status: "draft" | "submitted";
  submitted_by: string;
  submitted_at: string | null;
}

export interface TeamMember {
  id: string;
  username: string;
  display_name: string;
  role: "captain" | "member";
  status: "active" | "pending";
}

export interface Team {
  id: string;
  competition_id: string;
  track_id: string;
  track_name: string;
  stage: "preliminary" | "final";
  submission_kind: "zip" | "questions";
  min_members: number;
  max_members: number;
  competition_title: string;
  school_id: string;
  school_name: string;
  name: string;
  status: "pending_school_review" | "approved" | "rejected" | "withdrawn";
  created_by: string;
  review_comment: string | null;
  created_at: string;
  members: TeamMember[];
  advisors: Array<{
    id: string;
    username: string;
    display_name: string;
    role: "first" | "second";
  }>;
  submission: Submission | null;
  average_score: number | null;
  score_count: number;
}

export interface Competition {
  id: string;
  title: string;
  description: string;
  status:
    | "draft"
    | "registration"
    | "running"
    | "reviewing"
    | "published"
    | "ended";
  registration_start: string | null;
  registration_end: string | null;
  submission_start: string | null;
  submission_end: string | null;
  tracks: Track[];
  team_count: number;
  approved_team_count: number;
  teams?: Team[];
  my_team_ids?: string[];
  can_manage?: boolean;
}

export interface Dashboard {
  users: { total: number; active: number; online: number };
  roles: Record<RoleCode, number>;
  courses: number;
  competitions: number;
  pending_teams: number;
  storage: { used_mb: number; quota_mb: number };
  services: Array<{ name: string; status: string; detail: string }>;
  audit_logs: AuditLog[];
}

export interface AuditLog {
  id: string;
  actor_name: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  detail: string | null;
  result: string;
  created_at: string;
}

export interface TeamScoreResult {
  team_id: string;
  scores: Array<{
    score: number;
    comment: string;
    updated_at: string;
    expert_name?: string;
  }>;
  average: number | null;
}

export interface CompetitionResults {
  competition_id: string;
  published: boolean;
  rankings: Array<{
    rank: number;
    team_id: string;
    team_name: string;
    school_name: string;
    track_name: string;
    average_score: number | null;
    score_count: number;
  }>;
}
