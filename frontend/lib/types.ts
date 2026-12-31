/** Shapes named in CONTRACT.md. The backend's OpenAPI output is the source of truth once it lands. */
type Role = "researcher" | "supervisor" | "institution_admin" | "admin";

export type User = {
  id: string;
  email: string;
  name: string;
  role: Role;
  email_verified: boolean;
  mfa_enabled: boolean;
  institution_id: string | null;
  affiliation?: string | null;
  preferences?: Record<string, unknown>;
  created_at?: string;
  /** Sent by GET /me only. */
  has_password?: boolean;
  premium?: boolean;
  supervised_projects?: number;
  pending_supervisor_invitations?: number;
};
