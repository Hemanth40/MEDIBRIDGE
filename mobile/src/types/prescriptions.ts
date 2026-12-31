export interface MatchedMedicineSummary {
  id: string;
  brand_name: string;
  generic_name: string;
  strength: string;
  dosage_form: string;
  selling_price: string;
  rx_required: boolean;
}

export interface PrescriptionItem {
  id: string;
  raw_line: string | null;
  extracted_medicine_name: string | null;
  extracted_strength: string | null;
  extracted_dosage_form: string | null;
  dosage: string | null;
  frequency: string | null;
  duration: string | null;
  quantity: number | null;
  confidence: string | null;
  matched_medicine_id: string | null;
  match_score: string | null;
  matched_medicine: MatchedMedicineSummary | null;
  pharmacist_medicine_id: string | null;
  pharmacist_corrected_name: string | null;
  pharmacist_corrected_strength: string | null;
  pharmacist_corrected_quantity: number | null;
  is_confirmed_by_pharmacist: boolean;
}

export interface PrescriptionExtraction {
  id: string;
  engine: string;
  model_name: string | null;
  doctor_name: string | null;
  doctor_registration_no: string | null;
  clinic_name: string | null;
  patient_name: string | null;
  prescribed_date: string | null;
  overall_confidence: string | null;
  warnings: string[];
  created_at: string;
}

export interface PrescriptionReview {
  id: string;
  pharmacist_id: string;
  pharmacist_name?: string | null;
  pharmacist_registration_number?: string | null;
  decision: string;
  remarks: string;
  reviewed_at: string;
}

export interface Prescription {
  id: string;
  customer_id: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  status: string;
  replaced_from_prescription_id: string | null;
  replaced_by_prescription_id?: string | null;
  customer_notes: string | null;
  latest_extraction: PrescriptionExtraction | null;
  items: PrescriptionItem[];
  unmatched_count: number;
  reviews: PrescriptionReview[];
  created_at: string;
  updated_at: string;
}

export interface PharmacistItemCorrection {
  item_id: string;
  pharmacist_medicine_id?: string | null;
  pharmacist_corrected_name?: string | null;
  pharmacist_corrected_strength?: string | null;
  pharmacist_corrected_quantity?: number | null;
  is_confirmed_by_pharmacist?: boolean;
}
