import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import {
  AlertCircle, AlertTriangle, BookOpen, CheckCircle2, ChevronDown, ChevronUp, FileSearch,
  HelpCircle, History, Info, Loader2, MessageSquare, RefreshCw, Send,
  Settings2, Sparkles,
} from 'lucide-react';
import type { Email } from '../types';
import { labelFor } from '../lib/settings';
import { useDefaultState } from '../lib/useDefaultState';

const LANGUAGES = [
  'Tiếng Việt (Vietnamese)', 'English', '中文繁體 (Traditional Chinese)',
  '日本語 (Japanese)', '한국어 (Korean)', 'ภาษาไทย (Thai)',
  'Bahasa Indonesia', 'Français (French)', 'Deutsch (German)',
  'हिन्दी (Hindi)',
];

const LANG_API: Record<string, string> = {
  'Tiếng Việt (Vietnamese)': 'Vietnamese', 'English': 'English',
  '中文繁體 (Traditional Chinese)': 'Traditional Chinese',
  '日本語 (Japanese)': 'Japanese', '한국어 (Korean)': 'Korean',
  'ภาษาไทย (Thai)': 'Thai', 'Bahasa Indonesia': 'Indonesian',
  'Français (French)': 'French', 'Deutsch (German)': 'German',
  'हिन्दी (Hindi)': 'Hindi',
};

const EXAMPLE_QUESTIONS = [
  { label: 'Select a predefined suggestion...', value: '' },
  { label: '🇺🇸 Any emails about thesis or academic integrity?', value: 'Are there any emails about thesis writing, research ethics, or academic integrity?' },
  { label: '🇺🇸 Any lab or radiation safety training due?', value: 'Do I need to complete any lab safety or radiation safety training soon?' },
  { label: '🇻🇳 Học bổng MOE/MOFA tháng này cần làm gì?', value: 'Học bổng MOE/MOFA tháng này tôi cần làm gì và hạn chót ký nhận là khi nào?' },
  { label: '🇻🇳 Email nào cần tôi hành động trong tuần này?', value: 'Có email nào cần tôi hành động trong tuần này không?' },
  { label: '🇹🇼 下學期宿舍申請截止日是哪天？', value: '下學期宿舍申請的截止日期是什麼時候？需要準備哪些資料？' },
  { label: '🇹🇭 หมดเขตสมัครหอพักเมื่อไหร่?', value: 'หมดเขตสมัครหอพักภาคเรียนหน้าเมื่อไหร่ และต้องเตรียมเอกสารอะไรบ้าง?' },
  { label: '🇯🇵 研究インターンシップの募集はありますか？', value: '研究インターンシップやポスドクの募集メールはありますか？' },
];

const QUICK_PROMPTS = EXAMPLE_QUESTIONS.slice(1, 5);

const FIELD_LABELS: Record<string, string> = {
  subject: 'Original subject',
  subject_en: 'English subject',
  email_type: 'Classification',
  deadline: 'Important date',
  required_actions: 'Required actions',
  required_actions_en: 'Required actions (EN)',
  one_sentence_summary: 'Summary (reading language)',
  detailed_summary: 'Detailed summary',
  short_english_summary: 'English summary',
  suggested_next_step: 'Suggested next step',
  suggested_next_step_en: 'Suggested next step (EN)',
  attachment_summary: 'Attachment summary',
  sender: 'Sender',
};

interface AskAIPageProps {
  emails: Email[];
  onOpenEmail: (emailId: number) => void;
  /** API language name from Settings, e.g. 'English'. */
  defaultLanguage: string;
  /** Emails retrieved per question, from Settings. */
  defaultTopK: number;
}

interface RetrievalMatch {
  email_id: number;
  score: number;
  matched_terms: string[];
  matched_fields: string[];
}

interface ConversationTurn {
  question: string;
  answer: string;
  emailIdsUsed: number[];
  status: 'matched' | 'no_match';
}

type RequestState = 'idle' | 'matched' | 'no_match' | 'error';

// Conversation memory persists to sessionStorage (survives a page refresh, but
// clears when the tab/browser closes — unlike localStorage). Only the
// successful-answer state is persisted; transient connection/API errors are not,
// so a refresh always lands on a retryable, non-stale state.
const ASK_AI_SESSION_KEY = 'cgu_ask_ai_session';

interface StoredAskAISession {
  turns: ConversationTurn[];
  answer: string;
  emailIdsUsed: number[];
  retrieval: RetrievalMatch[];
  requestState: RequestState;
}

function loadAskAISession(): StoredAskAISession | null {
  try {
    const raw = sessionStorage.getItem(ASK_AI_SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && Array.isArray(parsed.turns) ? (parsed as StoredAskAISession) : null;
  } catch {
    return null;
  }
}

function saveAskAISession(session: StoredAskAISession) {
  try { sessionStorage.setItem(ASK_AI_SESSION_KEY, JSON.stringify(session)); } catch {
    // sessionStorage unavailable (private mode / quota) — conversation just won't persist.
  }
}

function clearAskAISession() {
  try { sessionStorage.removeItem(ASK_AI_SESSION_KEY); } catch {
    // Ignore storage failures and keep the in-memory state usable.
  }
}

function priorityBadge(priority: string) {
  const values: Record<string, { bg: string; color: string }> = {
    High: { bg: '#fee2e2', color: '#b91c1c' },
    Medium: { bg: '#fef3c7', color: '#92400e' },
    Low: { bg: '#d1fae5', color: '#065f46' },
  };
  return values[priority] ?? { bg: '#f1f5f9', color: '#475569' };
}

function relevanceLabel(position: number) {
  if (position === 0) return 'Primary match';
  if (position < 3) return 'Strong match';
  return 'Supporting match';
}

function parsePlainInline(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean);
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index} style={{ fontWeight: 700, color: '#1e1b4b', background: 'rgba(99,102,241,0.08)', padding: '0 3px', borderRadius: 3 }}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={index} style={{ background: '#f1f5f9', border: '1px solid #e2e8f0', color: '#b91c1c', fontFamily: 'monospace', fontSize: 11, padding: '0 4px', borderRadius: 4 }}>{part.slice(1, -1)}</code>;
    }
    return part;
  });
}

function parseInline(text: string, onCitation: (id: number) => void): ReactNode[] {
  const parts = text.split(/(\[Email\s+#\d+\])/gi).filter(Boolean);
  return parts.flatMap((part, index) => {
    const citation = part.match(/^\[Email\s+#(\d+)\]$/i);
    if (!citation) return parsePlainInline(part).map((node, nodeIndex) => <span key={`${index}-${nodeIndex}`}>{node}</span>);
    const emailId = Number(citation[1]);
    return [
      <button
        key={`${index}-${emailId}`}
        type="button"
        className="ask-ai-citation"
        onClick={() => onCitation(emailId)}
        title={`Jump to Email #${emailId} source`}
      >
        Email #{emailId}
      </button>,
    ];
  });
}

function renderMarkdown(text: string, onCitation: (id: number) => void): ReactNode[] {
  const lines = text.split('\n');
  const nodes: ReactNode[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (bullet || ordered) {
      const isOrdered = Boolean(ordered);
      const items: ReactNode[] = [];
      while (index < lines.length) {
        const item = isOrdered
          ? lines[index].match(/^\s*\d+[.)]\s+(.+)$/)
          : lines[index].match(/^\s*[-*]\s+(.+)$/);
        if (!item) break;
        items.push(<li key={index}>{parseInline(item[1], onCitation)}</li>);
        index += 1;
      }
      const List = isOrdered ? 'ol' : 'ul';
      nodes.push(<List key={`list-${index}`} className="ask-ai-markdown-list">{items}</List>);
      continue;
    }
    if (line.startsWith('### ')) {
      nodes.push(<h3 key={index} className="ask-ai-h3">{line.slice(4)}</h3>);
    } else if (line.startsWith('## ')) {
      nodes.push(<h3 key={index} className="ask-ai-h2">{line.slice(3)}</h3>);
    } else if (line.startsWith('# ')) {
      nodes.push(<h2 key={index} className="ask-ai-h1">{line.slice(2)}</h2>);
    } else if (line.startsWith('---')) {
      nodes.push(<hr key={index} className="ask-ai-rule" />);
    } else if (line.trim()) {
      nodes.push(<p key={index} className="ask-ai-paragraph">{parseInline(line, onCitation)}</p>);
    } else {
      nodes.push(<div key={index} style={{ height: 7 }} />);
    }
    index += 1;
  }
  return nodes;
}

export default function AskAIPage({ emails, onOpenEmail, defaultLanguage, defaultTopK }: AskAIPageProps) {
  const [lang, setLang] = useDefaultState(labelFor(LANG_API, defaultLanguage, LANGUAGES[0]));
  const [contextSize, setContextSize] = useDefaultState(defaultTopK);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState(() => loadAskAISession()?.answer ?? '');
  const [errorMessage, setErrorMessage] = useState('');
  const [emailIdsUsed, setEmailIdsUsed] = useState<number[]>(() => loadAskAISession()?.emailIdsUsed ?? []);
  const [retrieval, setRetrieval] = useState<RetrievalMatch[]>(() => loadAskAISession()?.retrieval ?? []);
  const [requestState, setRequestState] = useState<RequestState>(() => loadAskAISession()?.requestState ?? 'idle');
  const [turns, setTurns] = useState<ConversationTurn[]>(() => loadAskAISession()?.turns ?? []);
  const [loading, setLoading] = useState(false);
  const [contextExpanded, setContextExpanded] = useState(false);
  const [highlightedSourceId, setHighlightedSourceId] = useState<number | null>(null);
  const questionRef = useRef<HTMLTextAreaElement>(null);
  const answerRef = useRef<HTMLDivElement>(null);

  const emailById = useMemo(() => new Map(emails.map(email => [email.id, email])), [emails]);
  const retrievedEmails = useMemo(() => emailIdsUsed
    .map(id => emailById.get(id))
    .filter((email): email is Email => email !== undefined), [emailById, emailIdsUsed]);
  const retrievalById = useMemo(() => new Map(retrieval.map(item => [item.email_id, item])), [retrieval]);
  const earlierTurns = turns.slice(0, -1).reverse();
  const currentTurn = turns[turns.length - 1];

  const focusQuestion = () => {
    questionRef.current?.focus();
    questionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  const showSource = (emailId: number) => {
    if (!emailById.has(emailId)) return;
    setHighlightedSourceId(emailId);
    setContextExpanded(true);
    window.setTimeout(() => {
      document.getElementById(`ask-ai-source-${emailId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 0);
  };

  const handleAsk = async () => {
    const trimmedQuestion = question.trim();
    if (!trimmedQuestion || loading) return;

    setLoading(true);
    setAnswer('');
    setErrorMessage('');
    setEmailIdsUsed([]);
    setRetrieval([]);
    setRequestState('idle');
    setContextExpanded(false);
    setHighlightedSourceId(null);

    try {
      const history = turns.slice(-3).flatMap(turn => [
        { role: 'user', content: turn.question.slice(0, 1000), email_ids_used: [] },
        { role: 'assistant', content: turn.answer.slice(0, 4000), email_ids_used: turn.emailIdsUsed },
      ]);
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: trimmedQuestion,
          top_k: contextSize,
          language: LANG_API[lang] ?? 'English',
          history,
        }),
      });

      if (!response.ok) {
        let detail = `Request failed with status ${response.status}`;
        try {
          const body = await response.json();
          detail = body.detail || detail;
        } catch {
          // Use the safe status-based fallback when a proxy returns non-JSON.
        }
        setErrorMessage(detail);
        setRequestState('error');
        return;
      }

      const body = await response.json();
      const nextAnswer = body.answer || 'No answer returned.';
      const nextEmailIds: number[] = body.email_ids_used || [];
      const nextRetrieval: RetrievalMatch[] = body.retrieval || [];
      const status: 'matched' | 'no_match' = body.retrieval_status === 'no_match' ? 'no_match' : 'matched';
      const nextTurns = [...turns, {
        question: trimmedQuestion,
        answer: nextAnswer,
        emailIdsUsed: nextEmailIds,
        status,
      }].slice(-6);
      setAnswer(nextAnswer);
      setEmailIdsUsed(nextEmailIds);
      setRetrieval(nextRetrieval);
      setRequestState(status);
      setContextExpanded(nextEmailIds.length > 0);
      setTurns(nextTurns);
      saveAskAISession({ turns: nextTurns, answer: nextAnswer, emailIdsUsed: nextEmailIds, retrieval: nextRetrieval, requestState: status });
      if (status === 'matched') setQuestion('');
      window.requestAnimationFrame(() => answerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    } catch {
      setErrorMessage('Connection failed. Please ensure the backend server is running on port 8001, then try again.');
      setRequestState('error');
    } finally {
      setLoading(false);
    }
  };

  const handleQuestionKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault();
      void handleAsk();
    }
  };

  const clearConversation = () => {
    setTurns([]);
    setAnswer('');
    setErrorMessage('');
    setEmailIdsUsed([]);
    setRetrieval([]);
    setRequestState('idle');
    setHighlightedSourceId(null);
    setContextExpanded(false);
    clearAskAISession();
    focusQuestion();
  };

  // Keep the current answer and its evidence until the user intentionally sends
  // another request. This is useful after opening a cited email in Inbox.
  const startAnotherQuestion = () => {
    setQuestion('');
    focusQuestion();
  };

  return (
    <div className="ask-ai-page">
      <header className="ask-ai-header">
        <h2><Sparkles size={20} color="#667eea" /> Ask CGU Mail Copilot</h2>
        <p>Ask grounded questions over your saved university emails. Every answer links back to the emails used as evidence.</p>
      </header>

      <div className="ask-ai-layout">
        <section className="ask-ai-composer" aria-label="Ask a question">
          <div className="ask-ai-settings-block">
            <div className="ask-ai-settings">
              <div>
                <label className="ask-ai-label" htmlFor="ask-ai-language"><Settings2 size={12} color="#667eea" /> ANSWER LANGUAGE</label>
                <div className="ask-ai-select-wrap">
                  <select id="ask-ai-language" value={lang} onChange={event => setLang(event.target.value)}>
                    {LANGUAGES.map(value => <option key={value} value={value}>{value}</option>)}
                  </select>
                  <ChevronDown size={13} color="#9ca3af" />
                </div>
              </div>
              <div>
                <div className="ask-ai-slider-heading">
                  <label className="ask-ai-label" htmlFor="ask-ai-source-limit"><BookOpen size={12} color="#667eea" /> MAXIMUM SOURCES</label>
                  <span>{contextSize} {contextSize === 1 ? 'email' : 'emails'}</span>
                </div>
                <input id="ask-ai-source-limit" type="range" min={1} max={10} value={contextSize} onChange={event => setContextSize(Number(event.target.value))} aria-describedby="ask-ai-source-limit-help ask-ai-source-guidance" />
                <div id="ask-ai-source-limit-help" className="ask-ai-range-help"><span>1 source</span><span>10 sources</span></div>
              </div>
            </div>
            <div id="ask-ai-source-guidance" className="ask-ai-settings-warning" role="note"><AlertTriangle size={15} aria-hidden="true" /><span>More sources can improve context, but use more input tokens. For a clear, specific question, 5 sources is recommended.</span></div>
          </div>

          <div className="ask-ai-suggestions">
            <label className="ask-ai-label" htmlFor="ask-ai-suggestions"><HelpCircle size={12} color="#667eea" /> EXAMPLE QUESTIONS</label>
            <div className="ask-ai-select-wrap">
              <select id="ask-ai-suggestions" value="" onChange={event => { if (event.target.value) setQuestion(event.target.value); }}>
                {EXAMPLE_QUESTIONS.map(example => <option key={example.value || 'placeholder'} value={example.value}>{example.label}</option>)}
              </select>
              <ChevronDown size={14} color="#9ca3af" />
            </div>
            <div className="ask-ai-quick-prompts">
              {QUICK_PROMPTS.map(example => <button key={example.value} type="button" onClick={() => setQuestion(example.value)}>{example.label.replace(/^.{2}\s/, '')}</button>)}
            </div>
          </div>

          <div className="ask-ai-question-group">
            <div className="ask-ai-question-heading">
              <label className="ask-ai-label" htmlFor="ask-ai-question"><MessageSquare size={12} color="#667eea" /> YOUR QUESTION</label>
              <span>{question.length}/1000</span>
            </div>
            <textarea
              ref={questionRef}
              id="ask-ai-question"
              value={question}
              maxLength={1000}
              onChange={event => setQuestion(event.target.value)}
              onKeyDown={handleQuestionKeyDown}
              placeholder="E.g., Are there any updates on my thesis writing or research ethics requirements?"
              rows={4}
            />
            <div className="ask-ai-input-help"><span>Use a topic, department, date, or a few exact words from the email.</span><span>Ctrl/⌘ + Enter to send</span></div>
          </div>

          <button className="ask-ai-submit" type="button" onClick={() => void handleAsk()} disabled={loading || !question.trim()}>
            {loading ? <><Loader2 size={15} className="ask-ai-spin" /> Finding grounded sources…</> : <><Send size={15} /> Ask CGU Mail Copilot</>}
          </button>
        </section>

        <aside className="ask-ai-context-card" aria-label="Conversation context">
          <div className="ask-ai-context-title"><History size={15} color="#a78bfa" /><span>Conversation Context</span></div>
          <p>Follow-up questions reuse the last three turns. Sources are ranked by content, dates and matched fields, not by priority alone.</p>
          <div className="ask-ai-context-points">
            {[['#ff4b4b', 'Most relevant saved emails first'], ['#667eea', 'Citations jump to the matching source'], ['#00b894', 'Answers in 10 supported languages']].map(([color, text]) => (
              <div key={text}><i style={{ background: color }} />{text}</div>
            ))}
          </div>
          <div className="ask-ai-context-metric"><span>DATABASE</span><strong>{emails.length} emails available</strong></div>
          <div className="ask-ai-context-metric ask-ai-conversation-metric">
            <div><span>MEMORY</span><strong>{turns.length} {turns.length === 1 ? 'turn' : 'turns'} remembered</strong></div>
            {turns.length > 0 && <button type="button" onClick={clearConversation}>Clear</button>}
          </div>
          {turns.length > 0 && <div className="ask-ai-last-question">Latest: {turns[turns.length - 1].question}</div>}
        </aside>
      </div>

      {loading && <div className="ask-ai-loading-card" role="status"><Loader2 size={16} className="ask-ai-spin" /><div><strong>Searching your saved email summaries</strong><span>Checking multilingual terms, dates and relevant fields before CGU AIR answers.</span></div></div>}

      {requestState === 'error' && (
        <section ref={answerRef} className="ask-ai-result ask-ai-error" role="alert">
          <div className="ask-ai-result-icon"><AlertCircle size={18} /></div>
          <div className="ask-ai-result-copy"><h3>We could not complete this request</h3><p>{errorMessage}</p><button type="button" onClick={() => void handleAsk()} disabled={loading || !question.trim()}><RefreshCw size={13} /> Retry question</button></div>
        </section>
      )}

      {requestState === 'no_match' && answer && (
        <section ref={answerRef} className="ask-ai-result ask-ai-no-match" aria-live="polite">
          <div className="ask-ai-result-icon"><FileSearch size={18} /></div>
          <div className="ask-ai-result-copy"><h3>No sufficiently relevant saved email</h3><p>{answer}</p><div className="ask-ai-no-match-tip"><Info size={14} /> Try adding an office, topic, date, or a few words from the subject.</div><button type="button" onClick={focusQuestion}>Edit question</button></div>
        </section>
      )}

      {requestState === 'matched' && answer && (
        <section ref={answerRef} className="ask-ai-answer-card" aria-live="polite">
          <div className="ask-ai-answer-header">
            <div className="ask-ai-answer-heading">
              <div className="ask-ai-answer-icon"><Sparkles size={17} color="#4f46e5" /></div>
              <div><h3>Copilot Solution Answer</h3><p><CheckCircle2 size={12} /> Grounded in {retrievedEmails.length} {retrievedEmails.length === 1 ? 'saved email' : 'saved emails'} and processed by CGU AIR</p></div>
            </div>
            <button className="ask-ai-another-question" type="button" onClick={startAnotherQuestion}><MessageSquare size={14} /> Ask another question</button>
          </div>
          {currentTurn && <div className="ask-ai-question-recap"><span><MessageSquare size={13} /> YOUR QUESTION</span><p>{currentTurn.question}</p></div>}
          <div className="ask-ai-answer-body">{renderMarkdown(answer, showSource)}</div>
          {retrievedEmails.length > 0 && <div className="ask-ai-answer-footnote">Click an <span>Email #ID</span> citation to review the source and matching evidence.</div>}
        </section>
      )}

      {earlierTurns.length > 0 && (
        <section className="ask-ai-history" aria-label="Earlier conversation turns">
          <div className="ask-ai-history-heading"><History size={15} color="#667eea" /><h3>Earlier conversation</h3><span>Most recent first</span></div>
          <div className="ask-ai-history-list">
            {earlierTurns.map((turn, index) => <article key={`${turn.question}-${index}`} className="ask-ai-history-turn"><div className="ask-ai-history-question"><MessageSquare size={13} />{turn.question}</div><p>{turn.answer.slice(0, 260)}{turn.answer.length > 260 ? '…' : ''}</p><span>{turn.status === 'matched' ? `${turn.emailIdsUsed.length} source${turn.emailIdsUsed.length === 1 ? '' : 's'} used` : 'No matching source found'}</span></article>)}
          </div>
        </section>
      )}

      {retrievedEmails.length > 0 && (
        <section className="ask-ai-sources">
          <button type="button" className="ask-ai-sources-toggle" onClick={() => setContextExpanded(value => !value)} aria-expanded={contextExpanded}>
            <div><FileSearch size={15} color="#667eea" /><span>RETRIEVED SOURCES USED AS CONTEXT</span><em>{retrievedEmails.length} of maximum {contextSize}</em></div>
            {contextExpanded ? <ChevronUp size={16} color="#9ca3af" /> : <ChevronDown size={16} color="#9ca3af" />}
          </button>
          {contextExpanded && <div className="ask-ai-source-table-wrap"><table className="ask-ai-source-table"><thead><tr>{['PRIORITY', 'SENDER', 'SUBJECT', 'WHY THIS MATCHED', 'TYPE', 'DEADLINE'].map(title => <th key={title}>{title}</th>)}</tr></thead><tbody>{retrievedEmails.map((email, index) => {
            const badge = priorityBadge(email.priority);
            const evidence = retrievalById.get(email.id);
            const isHighlighted = highlightedSourceId === email.id;
            return <tr id={`ask-ai-source-${email.id}`} key={email.id} className={isHighlighted ? 'ask-ai-source-highlighted' : ''}>
              <td><span className="ask-ai-priority" style={{ background: badge.bg, color: badge.color }}>{email.priority.toUpperCase()}</span></td>
              <td className="ask-ai-ellipsis">{email.senderName}</td>
              <td className="ask-ai-subject"><strong>{email.subject}</strong>{email.subjectEN && email.subjectEN !== email.subject && <span>{email.subjectEN}</span>}<button type="button" onClick={() => onOpenEmail(email.id)}>Open in Inbox</button></td>
              <td><div className="ask-ai-evidence"><strong>{relevanceLabel(index)}</strong>{evidence?.matched_terms?.length ? <div className="ask-ai-term-list">{evidence.matched_terms.slice(0, 4).map(term => <span key={term}>{term}</span>)}</div> : <span>Relevant content</span>}{evidence?.matched_fields?.length ? <small>{evidence.matched_fields.slice(0, 3).map(field => FIELD_LABELS[field] || field).join(' · ')}</small> : null}</div></td>
              <td className="ask-ai-type">{email.emailType}</td>
              <td>{email.deadline ? <span className="ask-ai-deadline">{email.deadline}</span> : <span className="ask-ai-empty">—</span>}</td>
            </tr>;
          })}</tbody></table></div>}
        </section>
      )}

      <style>{`
        .ask-ai-page { padding: 28px; color: #1a1a2e; container-type: inline-size; }
        .ask-ai-header { margin-bottom: 24px; }
        .ask-ai-header h2 { display: flex; align-items: center; gap: 8px; margin: 0 0 5px; font-size: 25px; font-weight: 800; }
        .ask-ai-header p { margin: 0; color: #718096; font-size: 13px; line-height: 1.55; }
        .ask-ai-layout { display: grid; grid-template-columns: minmax(0, 1fr) 292px; gap: 20px; margin-bottom: 20px; }
        .ask-ai-composer { background: #fff; border: 1px solid #e8eaf0; border-radius: 14px; padding: 24px; box-shadow: 0 2px 8px rgba(0,0,0,.04); }
        .ask-ai-settings-block { margin-bottom: 20px; padding-bottom: 18px; border-bottom: 1px solid #f1f5f9; }
        .ask-ai-settings { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 14px; }
        .ask-ai-label { display: flex; align-items: center; gap: 5px; color: #8b95a7; font-size: 10px; font-weight: 700; letter-spacing: .08em; margin-bottom: 9px; }
        .ask-ai-select-wrap { position: relative; }
        .ask-ai-select-wrap select { appearance: none; width: 100%; box-sizing: border-box; padding: 10px 34px 10px 11px; border: 1px solid #e1e6ef; border-radius: 9px; background: #fafbfc; color: #374151; font-family: inherit; font-size: 14px; font-weight: 500; cursor: pointer; outline: none; }
        .ask-ai-select-wrap select:focus, .ask-ai-question-group textarea:focus { border-color: #818cf8; box-shadow: 0 0 0 3px rgba(129,140,248,.13); }
        .ask-ai-select-wrap svg { position: absolute; right: 11px; top: 50%; transform: translateY(-50%); pointer-events: none; }
        .ask-ai-slider-heading, .ask-ai-question-heading { display: flex; justify-content: space-between; gap: 10px; align-items: center; }
        .ask-ai-slider-heading .ask-ai-label, .ask-ai-question-heading .ask-ai-label { margin-bottom: 9px; }
        .ask-ai-slider-heading span { color: #fff; background: #667eea; border-radius: 999px; padding: 2px 9px; font-size: 10px; font-weight: 700; }
        .ask-ai-settings input[type=range] { width: 100%; margin: 3px 0 0; accent-color: #667eea; }
        .ask-ai-range-help, .ask-ai-input-help { display: flex; justify-content: space-between; gap: 12px; margin-top: 3px; color: #a4adbb; font-size: 10px; line-height: 1.45; }
        .ask-ai-settings-warning { display: flex; align-items: flex-start; gap: 10px; padding: 12px 16px; background: #fffbeb; border: 1px solid #fcd34d; border-radius: 10px; color: #b45309; font-size: 11px; line-height: 1.5; }
        .ask-ai-settings-warning svg { flex: 0 0 auto; margin-top: 1px; color: #d97706; }
        .ask-ai-suggestions { margin-bottom: 18px; }
        .ask-ai-quick-prompts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
        .ask-ai-quick-prompts button { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: 1px solid #e0e7ff; background: #f8f9ff; color: #5963b5; border-radius: 999px; padding: 5px 9px; font-family: inherit; font-size: 11px; font-weight: 600; cursor: pointer; }
        .ask-ai-quick-prompts button:hover { background: #eef2ff; border-color: #c7d2fe; }
        .ask-ai-question-group { margin-bottom: 18px; }
        .ask-ai-question-heading > span { color: #a4adbb; font-size: 10px; margin-bottom: 9px; }
        .ask-ai-question-group textarea { width: 100%; min-height: 92px; box-sizing: border-box; resize: vertical; border: 1px solid #e1e6ef; border-radius: 10px; padding: 12px 14px; background: #fafbfc; color: #1f2937; font-family: inherit; font-size: 14px; line-height: 1.65; outline: none; }
        .ask-ai-submit { width: 100%; display: flex; align-items: center; justify-content: center; gap: 8px; border: 0; border-radius: 10px; padding: 12px; background: linear-gradient(135deg,#667eea,#764ba2); color: #fff; box-shadow: 0 4px 14px rgba(102,126,234,.35); font-family: inherit; font-size: 14px; font-weight: 700; cursor: pointer; transition: transform .18s, box-shadow .18s; }
        .ask-ai-submit:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 7px 18px rgba(102,126,234,.32); }
        .ask-ai-submit:disabled { background: #e8eaf0; color: #9ca3af; box-shadow: none; cursor: not-allowed; }
        .ask-ai-context-card { align-self: start; border-radius: 14px; padding: 20px; background: #1a1a2e; color: #fff; }
        .ask-ai-context-title { display: flex; align-items: center; gap: 8px; margin-bottom: 13px; font-size: 13px; font-weight: 700; }
        .ask-ai-context-card > p { margin: 0 0 14px; color: rgba(255,255,255,.58); font-size: 11px; line-height: 1.65; }
        .ask-ai-context-points { display: flex; flex-direction: column; gap: 8px; color: rgba(255,255,255,.68); font-size: 11px; }
        .ask-ai-context-points div { display: flex; align-items: center; gap: 8px; }
        .ask-ai-context-points i { width: 6px; height: 6px; flex: 0 0 auto; border-radius: 50%; }
        .ask-ai-context-metric { margin-top: 15px; padding: 10px 12px; border-radius: 8px; background: rgba(255,255,255,.06); }
        .ask-ai-context-metric span { display: block; color: rgba(255,255,255,.38); font-size: 10px; }
        .ask-ai-context-metric strong { display: block; margin-top: 4px; color: #c4b5fd; font-size: 12px; }
        .ask-ai-conversation-metric { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
        .ask-ai-conversation-metric button, .ask-ai-result-copy button { display: inline-flex; align-items: center; gap: 6px; border: 1px solid rgba(255,255,255,.16); border-radius: 6px; padding: 5px 8px; background: rgba(255,255,255,.06); color: rgba(255,255,255,.78); font-family: inherit; font-size: 10px; font-weight: 600; cursor: pointer; }
        .ask-ai-last-question { margin-top: 8px; color: rgba(255,255,255,.48); font-size: 10px; line-height: 1.5; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .ask-ai-loading-card, .ask-ai-result { display: flex; align-items: flex-start; gap: 12px; margin-bottom: 16px; border-radius: 14px; padding: 16px 18px; }
        .ask-ai-loading-card { border: 1px solid #ddd6fe; background: #faf9ff; color: #5b56a9; }
        .ask-ai-loading-card strong, .ask-ai-loading-card span { display: block; }
        .ask-ai-loading-card strong { font-size: 12px; }
        .ask-ai-loading-card span { margin-top: 3px; color: #7774a7; font-size: 11px; }
        .ask-ai-spin { animation: ask-ai-spin 1s linear infinite; }
        .ask-ai-result-icon { display: grid; place-items: center; width: 35px; height: 35px; flex: 0 0 auto; border-radius: 10px; }
        .ask-ai-result-copy h3 { margin: 0 0 4px; font-size: 13px; }
        .ask-ai-result-copy p { margin: 0; color: #596273; font-size: 12px; line-height: 1.6; }
        .ask-ai-result-copy button { margin-top: 11px; border-color: currentColor; background: transparent; }
        .ask-ai-error { border: 1px solid #fecaca; background: #fffafa; }
        .ask-ai-error .ask-ai-result-icon { background: #fee2e2; color: #b91c1c; }
        .ask-ai-error h3 { color: #991b1b; }
        .ask-ai-error .ask-ai-result-copy button { color: #b91c1c; }
        .ask-ai-no-match { border: 1px solid #fde68a; background: #fffbeb; }
        .ask-ai-no-match .ask-ai-result-icon { background: #fef3c7; color: #b45309; }
        .ask-ai-no-match h3 { color: #92400e; }
        .ask-ai-no-match .ask-ai-result-copy button { color: #a16207; }
        .ask-ai-no-match-tip { display: flex; align-items: center; gap: 6px; margin-top: 9px; color: #9a6a16; font-size: 11px; }
        .ask-ai-answer-card { margin-bottom: 16px; border: 1px solid #c7d2fe; border-radius: 14px; padding: 24px; background: #fff; box-shadow: 0 4px 24px rgba(99,102,241,.08); }
        .ask-ai-answer-header { display: flex; align-items: center; justify-content: space-between; gap: 14px; margin-bottom: 16px; padding-bottom: 14px; border-bottom: 1px solid #e0e7ff; }
        .ask-ai-answer-heading { display: flex; align-items: center; gap: 10px; min-width: 0; }
        .ask-ai-answer-icon { display: grid; place-items: center; flex: 0 0 auto; width: 34px; height: 34px; border-radius: 10px; background: #eef2ff; }
        .ask-ai-answer-header h3 { margin: 0; color: #4f46e5; font-size: 13px; font-weight: 800; }
        .ask-ai-answer-header p { display: flex; align-items: center; gap: 4px; margin: 3px 0 0; color: #5f6fc4; font-size: 10px; }
        .ask-ai-another-question { display: inline-flex; flex: 0 0 auto; align-items: center; gap: 6px; border: 1px solid #c7d2fe; border-radius: 8px; padding: 7px 10px; background: #f8f9ff; color: #4f46e5; font-family: inherit; font-size: 11px; font-weight: 700; cursor: pointer; }
        .ask-ai-another-question:hover { border-color: #a5b4fc; background: #eef2ff; }
        .ask-ai-question-recap { margin: 0 0 14px; border: 1px solid #e0e7ff; border-left: 3px solid #818cf8; border-radius: 8px; padding: 9px 12px; background: #fafbff; }
        .ask-ai-question-recap span { display: flex; align-items: center; gap: 5px; color: #667eea; font-size: 10px; font-weight: 700; letter-spacing: .06em; }
        .ask-ai-question-recap p { margin: 5px 0 0; color: #334155; font-size: 12px; font-weight: 600; line-height: 1.5; white-space: pre-wrap; }
        .ask-ai-answer-body { border: 1px solid rgba(199,210,254,.55); border-radius: 10px; padding: 16px 20px; background: rgba(238,242,255,.3); }
        .ask-ai-paragraph { margin: 0 0 7px; color: #475569; font-size: 12px; line-height: 1.7; }
        .ask-ai-h1 { margin: 17px 0 8px; color: #0f172a; font-size: 17px; }
        .ask-ai-h2 { margin: 16px 0 7px; color: #0f172a; font-size: 15px; }
        .ask-ai-h3 { margin: 14px 0 6px; padding-bottom: 4px; color: #1e1b4b; border-bottom: 1px solid #e0e7ff; font-size: 13px; }
        .ask-ai-rule { margin: 14px 0; border: 0; border-top: 1px dashed #cbd5e1; }
        .ask-ai-markdown-list { margin: 5px 0 9px; padding-left: 20px; color: #475569; font-size: 12px; line-height: 1.7; }
        .ask-ai-citation { display: inline-flex; align-items: center; margin: 0 1px; border: 1px solid #c7d2fe; border-radius: 5px; padding: 1px 5px; background: #eef2ff; color: #4f46e5; font-family: inherit; font-size: 10px; font-weight: 700; cursor: pointer; vertical-align: baseline; }
        .ask-ai-citation:hover { background: #e0e7ff; }
        .ask-ai-answer-footnote { margin-top: 11px; color: #8491a5; font-size: 10px; }
        .ask-ai-answer-footnote span { color: #4f46e5; font-weight: 700; }
        .ask-ai-history { margin-bottom: 16px; border: 1px solid #e5e7eb; border-radius: 14px; padding: 17px 19px; background: #fff; }
        .ask-ai-history-heading { display: flex; align-items: center; gap: 7px; margin-bottom: 12px; }
        .ask-ai-history-heading h3 { margin: 0; color: #334155; font-size: 13px; }
        .ask-ai-history-heading span { margin-left: auto; color: #9ca3af; font-size: 10px; }
        .ask-ai-history-list { display: grid; gap: 8px; }
        .ask-ai-history-turn { border-left: 3px solid #c7d2fe; border-radius: 0 8px 8px 0; padding: 8px 11px; background: #fafbff; }
        .ask-ai-history-question { display: flex; align-items: center; gap: 5px; color: #3730a3; font-size: 11px; font-weight: 700; }
        .ask-ai-history-turn p { margin: 5px 0; color: #64748b; font-size: 11px; line-height: 1.55; }
        .ask-ai-history-turn > span { color: #8b95a7; font-size: 10px; }
        .ask-ai-sources { overflow: hidden; border: 1px solid #e5e7eb; border-radius: 14px; background: #fafbfc; }
        .ask-ai-sources-toggle { display: flex; align-items: center; justify-content: space-between; width: 100%; border: 0; padding: 14px 19px; background: transparent; cursor: pointer; }
        .ask-ai-sources-toggle > div { display: flex; align-items: center; gap: 8px; min-width: 0; }
        .ask-ai-sources-toggle span { color: #374151; font-size: 11px; font-weight: 700; letter-spacing: .06em; }
        .ask-ai-sources-toggle em { border-radius: 999px; padding: 3px 7px; background: #eef2ff; color: #5b61b8; font-size: 10px; font-style: normal; font-weight: 700; }
        .ask-ai-source-table-wrap { overflow-x: auto; border-top: 1px solid #e5e7eb; }
        .ask-ai-source-table { width: 100%; min-width: 950px; border-collapse: collapse; font-size: 11px; }
        .ask-ai-source-table th { padding: 9px 14px; border-bottom: 1px solid #e5e7eb; background: #f4f6fb; color: #8b95a7; text-align: left; font-size: 10px; letter-spacing: .06em; }
        .ask-ai-source-table td { padding: 11px 14px; border-bottom: 1px solid #eef1f6; color: #64748b; vertical-align: top; transition: background .2s; }
        .ask-ai-source-table tr:last-child td { border-bottom: 0; }
        .ask-ai-source-table tr.ask-ai-source-highlighted td { background: #eef2ff; }
        .ask-ai-priority { display: inline-block; border-radius: 5px; padding: 2px 7px; font-size: 10px; font-weight: 700; }
        .ask-ai-ellipsis { max-width: 145px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .ask-ai-subject { min-width: 230px; max-width: 290px; }
        .ask-ai-subject strong, .ask-ai-subject span { display: block; }
        .ask-ai-subject strong { overflow: hidden; color: #1f2937; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
        .ask-ai-subject span { margin-top: 3px; color: #818cf8; font-size: 10px; line-height: 1.35; }
        .ask-ai-subject button { margin-top: 6px; border: 0; padding: 0; background: transparent; color: #4f46e5; font-family: inherit; font-size: 10px; font-weight: 700; cursor: pointer; text-decoration: underline; }
        .ask-ai-evidence { min-width: 205px; max-width: 255px; }
        .ask-ai-evidence > strong { display: block; color: #4f46e5; font-size: 10px; }
        .ask-ai-evidence > small { display: block; margin-top: 5px; color: #94a3b8; font-size: 9px; line-height: 1.35; }
        .ask-ai-term-list { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
        .ask-ai-term-list span { border-radius: 4px; padding: 2px 5px; background: #eef2ff; color: #5963b5; font-size: 9px; }
        .ask-ai-type { color: #667eea !important; font-size: 10px; font-weight: 700; text-transform: uppercase; }
        .ask-ai-deadline { display: inline-block; color: #b91c1c; border: 1px solid #fecaca; border-radius: 5px; padding: 2px 6px; background: #fff1f2; font-weight: 700; }
        .ask-ai-empty { color: #cbd5e1; }
        @keyframes ask-ai-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
        /* The main pane can become narrow while the browser itself is still wide
           (for example, a half-width window with the app navigation visible).
           Scope this adjustment to Ask AI's available content width, rather than
           relying only on viewport breakpoints. */
        @container (max-width: 820px) {
          .ask-ai-settings { grid-template-columns: minmax(0, 1.05fr) minmax(145px, .95fr); gap: 14px; }
          .ask-ai-label { font-size: 9px; letter-spacing: .06em; margin-bottom: 7px; }
          .ask-ai-select-wrap select { padding: 9px 31px 9px 10px; font-size: 12px; }
          .ask-ai-select-wrap svg { right: 10px; }
          .ask-ai-quick-prompts { gap: 5px; margin-top: 7px; }
          .ask-ai-quick-prompts button { padding: 4px 7px; font-size: 9px; }
          .ask-ai-question-group textarea, .ask-ai-submit { font-size: 13px; }
        }
        @media (max-width: 960px) { .ask-ai-layout { grid-template-columns: 1fr; } .ask-ai-context-card { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; } .ask-ai-context-title, .ask-ai-context-card > p { grid-column: 1 / -1; margin-bottom: 0; } .ask-ai-context-points { grid-column: 1 / -1; } .ask-ai-context-metric { margin-top: 0; } }
        @media (max-width: 640px) { .ask-ai-page { padding: 17px; } .ask-ai-composer, .ask-ai-answer-card { padding: 17px; } .ask-ai-settings { grid-template-columns: 1fr; gap: 17px; } .ask-ai-context-card { display: block; padding: 17px; } .ask-ai-context-card > p { margin-bottom: 14px; } .ask-ai-context-metric { margin-top: 12px; } .ask-ai-quick-prompts { flex-wrap: nowrap; overflow-x: auto; padding-bottom: 2px; } .ask-ai-quick-prompts button { flex: 0 0 auto; } .ask-ai-input-help { flex-direction: column; gap: 2px; } .ask-ai-answer-header { align-items: flex-start; flex-direction: column; } .ask-ai-another-question { width: 100%; justify-content: center; } .ask-ai-sources-toggle { padding: 13px 14px; } .ask-ai-sources-toggle em { display: none; } .ask-ai-sources-toggle span { font-size: 10px; } }
      `}</style>
    </div>
  );
}
