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

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  per_page: number;
}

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
  documents: DocumentRead[];
}

export interface DocumentRead {
  id: string;
  case_id: string;
  document_type: string;
  file_name: string | null;
  is_processed: boolean;
  processing_error: string | null;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
}

export interface GeneratedLetter {
  id: string;
  case_id: string;
  version: number;
  letter_text: string;
  model_used: string | null;
  citation_verified: boolean;
  has_disclaimer: boolean;
  pdf_download_url: string | null;
  created_at: string;
}

export interface EligibleCourt {
  court_name: string;
  state: string;
  county: string | null;
  max_claim_amount: string | null;
  required_form_types: string[];
  notes: string | null;
  forms: {
    id: string;
    state: string;
    county: string | null;
    court_name: string;
    form_type: string;
    title: string;
    source_url: string | null;
    is_active: boolean;
  }[];
}

export interface GeneratedCourtForm {
  id: string;
  case_id: string;
  template_version_id: string;
  status: string;
  warnings: string[];
  error: string | null;
  download_url: string | null;
  created_at: string;
}

export interface Address {
  id: string;
  kind: string;
  name: string;
  line1: string;
  line2: string | null;
  city: string;
  state: string;
  zip_code: string;
  country: string;
  verification_status: string;
  is_default: boolean;
}

export interface SavedCard {
  id: string;
  provider: string;
  brand: string | null;
  last4: string | null;
  is_default: boolean;
}

export interface MailQuote {
  id: string;
  case_id: string;
  artifact_type: string;
  artifact_id: string;
  page_count: number;
  provider_cost_cents: number;
  service_fee_cents: number;
  total_cents: number;
  expires_at: string;
}

export interface MailBatch {
  id: string;
  case_id: string;
  artifact_type: string;
  status: string;
  payment_status: string;
  tracking_number: string | null;
  certified: boolean;
  cost_cents: number;
  error: string | null;
  created_at: string;
}

export interface CompanyResponse {
  id: string;
  case_id: string;
  document_id: string;
  status: string;
  error: string | null;
  created_at: string;
}

export interface ResponseAnalysis {
  id: string;
  company_response_id: string;
  classification: string;
  confidence: number;
  summary: string;
  recommended_strategy: string;
  counter_letter_draft: string | null;
  offer_amount: string | null;
  review_status: string;
}

export interface EFilingSubmission {
  id: string;
  case_id: string;
  document_id: string | null;
  status: string;
  tracking_number: string | null;
  pdfa_compliant: boolean;
  error: string | null;
  submitted_at: string | null;
  created_at: string;
}
