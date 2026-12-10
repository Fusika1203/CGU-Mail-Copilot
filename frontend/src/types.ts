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
