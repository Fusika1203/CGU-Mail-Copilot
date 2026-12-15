export type Priority = 'High' | 'Medium' | 'Low';

export type EmailType =
  | 'thesis'
  | 'scholarship'
  | 'course'
  | 'admin'
  | 'event'
  | 'visa-arc'
  | 'internship'
  | 'lab'
  | 'research'
  | 'awards'
  | 'other';

export interface Attachment {
  name: string;
  type: 'pdf' | 'docx' | 'xlsx' | 'jpg' | 'png' | 'other';
}

/** One date of the deadline, looked up in the original text (backend deadline_check). */
export interface DeadlineCheck {
  /** YYYY-MM-DD */
  date: string;
  /** In the original text, only in a picture or scan, or in neither. */
  status: 'verified' | 'image' | 'not_found';
  /** 'body', 'subject' or an attachment name; '' when not found. */
  source: string;
  /** The original sentence with the date; only for 'verified'. */
  quote: string;
}

export interface Email {
  id: number;
  subject: string;
  senderName: string;
  senderEmail: string;
  receivedTime: string;
  priority: Priority;
  emailType: EmailType;
  hasAttachments: boolean;
  attachments: Attachment[];
  subjectEN: string;
  /** Language of detailedSummary, oneLineSummary, requiredActions and suggestedNextStep. */
  summaryLanguage: string;
  detailedSummary: string;
  summaryEN: string;
  oneLineSummary: string;
  deadline: string | null;
  /** Each date with where it came from: "- YYYY-MM-DD | what | email body or attachment". */
  deadlineSources: string;
  /** Model's note when the body and an attachment give different dates; '' or 'None' otherwise. */
  deadlineConflict: string;
  /** Empty for emails saved before the check existed. */
  deadlineCheck: DeadlineCheck[];
  /** ID of a later email that changed this email's deadline (backend deadline_tracking). */
  supersededBy: number | null;
  /** The deadline text of that later email. */
  latestDeadline: string;
  /** IDs of earlier emails whose deadline this email changed. */
  updatesIds: number[];
  requiredActions: string;
  requiredActionsEN: string;
  originalBody: string;
  suggestedNextStep: string;
  suggestedNextStepEN: string;
}

export type Tab = 'inbox' | 'ask-ai' | 'digest' | 'fetch' | 'settings';

export interface Filters {
  keyword: string;
  priority: string;
  emailType: string;
}
