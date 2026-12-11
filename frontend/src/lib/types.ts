export type CaseStatus =
  | "DRAFT"
  | "PROCESSING_DOCS"
  | "READY_FOR_REVIEW"
  | "SIGNED"
  | "SENT"
  | "AWAITING_RESPONSE"
  | "ESCALATED"
  | "RESPONSE_RECEIVED"
  | "SETTLED"
  | "CLOSED";

export interface CaseSummary {
  id: string;
  status: CaseStatus;
  item_description: string | null;
  item_model: string | null;
  item_category: string | null;
  company_name: string | null;
  zip_code: string | null;
  claim_amount: string | null;
  legal_hold: boolean;
  created_at: string;
  updated_at: string;
}

export interface CaseDetail extends CaseSummary {
  user_id: string;
  company_contact_email: string | null;
  denial_reason: string | null;
  purchase_date: string | null;
  purchase_price: string | null;
  warranty_period_days: number | null;
  legal_strategy: string | null;
}

export interface DocumentRead {
  id: string;
  document_type: string;
  status: string;
  original_filename: string | null;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
}
