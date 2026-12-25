export const day = (s: string | null | undefined) => (s ? new Date(s).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "not set");
export const moment = (s: string | null | undefined) => (s ? new Date(s).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "not set");
export const ago = (s: string) => {
  const m = Math.round((Date.now() - new Date(s).getTime()) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  if (m < 60 * 24) return `${Math.round(m / 60)} h ago`;
  const d = Math.round(m / 1440);
  return d === 1 ? "yesterday" : `${d} days ago`;
};
export const rs = (v: string | number | null | undefined) => (v === null || v === undefined ? "not known" : `Rs. ${Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 })}`);

const WORDS: Record<string, string> = {
  AWAITING_HUMAN_REVIEW: "Waiting for review", AI_PROCESSING: "Agents working", UNDER_INVESTIGATION: "Under investigation", APPROVED_FOR_LEGAL_REFERRAL: "Ready for legal referral", REFERRED_TO_LEGAL: "With legal team", IN_REHABILITATION: "In rehabilitation",
  NOT_ASSESSED: "Not assessed", SUPPORTED: "Supported", PARTIALLY_SUPPORTED: "Partially supported", UNVERIFIED: "Unverified", CONFLICTING: "Conflicting", DISPROVED: "Disproved",
  NEW_REFERRAL: "New referral", AWAITING_LAWYER_ACKNOWLEDGEMENT: "Awaiting lawyer acknowledgement", UNDER_LEGAL_REVIEW: "Under legal review", ADDITIONAL_INFORMATION_REQUIRED: "Additional information required", READY_FOR_HUMAN_APPROVAL: "Ready for human approval",
  SUBMITTED_TO_COMPETENT_AUTHORITY: "Submitted to competent authority", FOLLOW_UP_REQUIRED: "Follow-up required", LEDGER_OCR: "Uploaded record (OCR)", WORKER_INTERVIEW: "Worker", CNIC: "CNIC", BRICK_KILN: "Brick kiln", HOUSE: "House work", "1000_BRICKS": "1,000 bricks",
  INTEREST_OR_CHARGE: "Interest or charge", WAGE_CREDIT: "Wages recorded", STATED_BALANCE: "Balance written", UNKNOWN: "Not clear", WAITING_ON_SERVICE: "Waiting on a service", NOT_POSSIBLE: "Not possible", EXACT_DOCUMENTED: "Exact, from a document",
  CHILD_LABOUR: "Child labour", NGO_RECORD: "NGO record", NGO_SUPERVISOR: "NGO supervisor", CO_WORKER: "Co-worker", EXTERNAL_AI_PROCESSING: "Outside AI service", SHARE_WITH_LEGAL_TEAM: "Lawyers may see the case", SHARE_IDENTITY_WITH_LAWYER: "Lawyer may see name and number", STORE_AND_PROCESS_CASE: "Keep and work on the case", EXTERNAL_SUBMISSION: "Send to an outside office", CONTACT_WITNESSES: "Speak to named witnesses", DO_NOT_CONTACT: "Do not contact", MESSAGE_ONLY: "Message only, no calls", PHONE_CALL: "Phone call is safe", WAITING_FOR_TRANSLATION: "Needs a human translation", MACHINE_UNVERIFIED: "Machine translation, not checked",
  HUMAN_TRANSLATED: "Translated by staff", NOT_NEEDED: "In English", GOVERNMENT_DEPARTMENT_OR_MINISTRY: "Government department or ministry",
};
export const words = (code: string | null | undefined) => {
  if (!code) return "Not set";
  return WORDS[code] ?? code.charAt(0) + code.slice(1).toLowerCase().replaceAll("_", " ");
};
export const LANG_NAME: Record<string, string> = { en: "English", ur: "Urdu", sd: "Sindhi", ps: "Pashto" };
export const RTL = (lang: string) => lang !== "en";
export const span = (from: string | null, to: string | null, precision: string) => {
  if (!from && !to) return "Date not known";
  const y = (s: string) => s.slice(0, 4);
  if (precision === "EXACT_DOCUMENTED") return day(from);
  if (from && to) return y(from) === y(to) ? `About ${y(from)}` : `${y(from)} to ${y(to)}`;
  return from ? `After ${y(from)}` : `Before ${y(to!)}`;
};
