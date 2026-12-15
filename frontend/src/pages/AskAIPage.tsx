import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { ArrowLeft, CircleAlert, CornerDownLeft, FileSearch, History, Loader2, MessageSquarePlus, RefreshCw, RotateCcw, SendHorizontal } from 'lucide-react';
import type { Email } from '../types';
import { useDefaultState } from '../lib/useDefaultState';
import { LANGUAGE_OPTIONS, TYPE_META, dueLabel, dueOf } from '../lib/notice';
import Seal from '../components/inbox/Seal';
import NoBreakDates from '../components/NoBreakDates';
import { renderMarkdown } from '../lib/markdown';
import './ask.css';

// Must match the backend cap: ChatRequest.history holds 2 messages per turn (schemas.py).
const MEMORY_TURNS = 10;

const EXAMPLE_QUESTIONS: { code: string; label: string; value: string; lang?: string }[] = [
  { code: 'EN', label: 'Which emails need action this week?', value: 'Which emails need me to do something this week, and by when?' },
  { code: 'EN', label: 'Any lab or radiation safety training due?', value: 'Do I need to complete any lab safety or radiation safety training soon?' },
  { code: 'VI', label: 'Học bổng tháng này cần làm gì?', value: 'Học bổng MOE/MOFA tháng này tôi cần làm gì và hạn chót ký nhận là khi nào?', lang: 'vi' },
  { code: 'ZH', label: '下學期宿舍申請截止日是哪天？', value: '下學期宿舍申請的截止日期是什麼時候？需要準備哪些資料？', lang: 'zh-Hant' },
  { code: 'TH', label: 'หมดเขตสมัครหอพักเมื่อไหร่?', value: 'หมดเขตสมัครหอพักภาคเรียนหน้าเมื่อไหร่ และต้องเตรียมเอกสารอะไรบ้าง?', lang: 'th' },
  { code: 'JA', label: '研究インターンシップの募集はありますか？', value: '研究インターンシップやポスドクの募集メールはありますか？', lang: 'ja' },
];

const FIELD_LABELS: Record<string, string> = {
  subject: 'original subject', subject_en: 'English subject', email_type: 'type', deadline: 'date',
  required_actions: 'required actions', required_actions_en: 'required actions (EN)',
  one_sentence_summary: 'summary', detailed_summary: 'detailed summary', short_english_summary: 'English summary',
  suggested_next_step: 'next step', suggested_next_step_en: 'next step (EN)', attachment_summary: 'attachments', sender: 'sender',
};

interface AskAIPageProps {
  emails: Email[];
  onOpenEmail: (emailId: number) => void;
  /** API language name from Settings, e.g. 'English'. */
  defaultLanguage: string;
  /** Emails retrieved per question, from Settings. */
  defaultTopK: number;
}

interface RetrievalMatch { email_id: number; score: number; matched_terms: string[]; matched_fields: string[] }
interface ConversationTurn { question: string; answer: string; emailIdsUsed: number[]; status: AnswerStatus }
/** no_match: the search found nothing. no_answer: the AI read the closest emails and none answers. */
type AnswerStatus = 'matched' | 'no_match' | 'no_answer';
type RequestState = 'idle' | AnswerStatus | 'error';

// Conversation memory persists to sessionStorage: it survives a refresh but not closing the tab.
// Only successful answers are stored, so a refresh never lands on a stale error.
const ASK_AI_SESSION_KEY = 'cgu_ask_ai_session';
interface StoredAskAISession { turns: ConversationTurn[]; answer: string; emailIdsUsed: number[]; retrieval: RetrievalMatch[]; requestState: RequestState }

function loadAskAISession(): StoredAskAISession | null {
  try {
    const raw = sessionStorage.getItem(ASK_AI_SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && Array.isArray(parsed.turns) ? (parsed as StoredAskAISession) : null;
  } catch { return null; }
}
function saveAskAISession(session: StoredAskAISession) {
  try { sessionStorage.setItem(ASK_AI_SESSION_KEY, JSON.stringify(session)); } catch { /* not persisted */ }
}
function clearAskAISession() {
  try { sessionStorage.removeItem(ASK_AI_SESSION_KEY); } catch { /* ignore */ }
}

/** Where a source was found. "meaning": the backend's search by meaning, with no shared words to show. */
function foundIn(fields: string[]) {
  return fields.includes('meaning')
    ? 'Similar in meaning, in other words'
    : `Found in ${fields.slice(0, 3).map(f => FIELD_LABELS[f] || f).join(', ')}`;
}

function relevanceLabel(position: number) {
  if (position === 0) return 'Best match';
  if (position < 3) return 'Strong match';
  return 'Supporting';
}

export default function AskAIPage({ emails, onOpenEmail, defaultLanguage, defaultTopK }: AskAIPageProps) {
  const [lang, setLang] = useDefaultState(defaultLanguage);
  const [contextSize, setContextSize] = useDefaultState(defaultTopK);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState(() => loadAskAISession()?.answer ?? '');
  const [errorMessage, setErrorMessage] = useState('');
  const [emailIdsUsed, setEmailIdsUsed] = useState<number[]>(() => loadAskAISession()?.emailIdsUsed ?? []);
  const [retrieval, setRetrieval] = useState<RetrievalMatch[]>(() => loadAskAISession()?.retrieval ?? []);
  const [requestState, setRequestState] = useState<RequestState>(() => loadAskAISession()?.requestState ?? 'idle');
  const [turns, setTurns] = useState<ConversationTurn[]>(() => loadAskAISession()?.turns ?? []);
  const [loading, setLoading] = useState(false);
  const [highlightedSourceId, setHighlightedSourceId] = useState<number | null>(null);
  // Phones: a tapped citation opens its source in a bottom sheet instead of scrolling away from the answer.
  const [sheetId, setSheetId] = useState<number | null>(null);
  const sheetRef = useRef<HTMLDivElement>(null);
  const questionRef = useRef<HTMLTextAreaElement>(null);
  const answerRef = useRef<HTMLElement>(null);

  const emailById = useMemo(() => new Map(emails.map(e => [e.id, e])), [emails]);
  const retrievedEmails = useMemo(() => emailIdsUsed.map(id => emailById.get(id)).filter((e): e is Email => e !== undefined), [emailById, emailIdsUsed]);
  const retrievalById = useMemo(() => new Map(retrieval.map(r => [r.email_id, r])), [retrieval]);
  const earlierTurns = turns.slice(0, -1).reverse();
  const citedIds = useMemo(() => new Set([...answer.matchAll(/\[Email\s+#(\d+)\]/gi)].map(m => Number(m[1]))), [answer]);
  const currentTurn = turns[turns.length - 1];

  const focusQuestion = () => {
    questionRef.current?.focus();
    questionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };

  const closeSheet = () => {
    const id = sheetId;
    setSheetId(null);
    // Return focus to the pin that opened the sheet.
    if (id != null) window.requestAnimationFrame(() => document.querySelector<HTMLElement>(`.ask-prose .pin[aria-label="Source: email ${id}"]`)?.focus());
  };

  useEffect(() => {
    if (sheetId == null) return;
    sheetRef.current?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') closeSheet(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const showSource = (emailId: number) => {
    if (!emailById.has(emailId)) return;
    setHighlightedSourceId(emailId);
    if (window.matchMedia('(max-width: 860px)').matches) {
      setSheetId(emailId);
      return;
    }
    window.setTimeout(() => {
      const el = document.getElementById(`ask-ai-source-${emailId}`);
      el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      el?.focus({ preventScroll: true });
    }, 0);
  };

  const handleAsk = async () => {
    const trimmed = question.trim();
    if (!trimmed || loading) return;
    setLoading(true);
    setAnswer(''); setErrorMessage(''); setEmailIdsUsed([]); setRetrieval([]); setRequestState('idle'); setHighlightedSourceId(null);
    try {
      const history = turns.slice(-MEMORY_TURNS).flatMap(turn => [
        { role: 'user', content: turn.question.slice(0, 1000), email_ids_used: [] },
        { role: 'assistant', content: turn.answer.slice(0, 4000), email_ids_used: turn.emailIdsUsed },
      ]);
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: trimmed, top_k: contextSize, language: lang || 'English', history }),
      });
      if (!response.ok) {
        let detail = `Request failed with status ${response.status}`;
        try { const body = await response.json(); detail = body.detail || detail; } catch { /* non-JSON proxy error */ }
        setErrorMessage(detail);
        setRequestState('error');
        return;
      }
      const body = await response.json();
      const nextAnswer = body.answer || 'No answer returned.';
      const nextIds: number[] = body.email_ids_used || [];
      const nextRetrieval: RetrievalMatch[] = body.retrieval || [];
      const status: AnswerStatus = body.retrieval_status === 'no_match' || body.retrieval_status === 'no_answer' ? body.retrieval_status : 'matched';
      const nextTurns = [...turns, { question: trimmed, answer: nextAnswer, emailIdsUsed: nextIds, status }].slice(-MEMORY_TURNS);
      setAnswer(nextAnswer); setEmailIdsUsed(nextIds); setRetrieval(nextRetrieval); setRequestState(status); setTurns(nextTurns);
      saveAskAISession({ turns: nextTurns, answer: nextAnswer, emailIdsUsed: nextIds, retrieval: nextRetrieval, requestState: status });
      if (status === 'matched') setQuestion('');
      window.requestAnimationFrame(() => answerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
    } catch {
      setErrorMessage('Could not reach the backend. Check that it is running on port 8001, then try again.');
      setRequestState('error');
    } finally {
      setLoading(false);
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); void handleAsk(); }
  };

  const clearConversation = () => {
    setTurns([]); setAnswer(''); setErrorMessage(''); setEmailIdsUsed([]); setRetrieval([]); setRequestState('idle'); setHighlightedSourceId(null);
    clearAskAISession();
    focusQuestion();
  };

  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);

  const hasConversation = turns.length > 0;
  const composer = (
          <section className="surface surface-pad ask-composer" aria-label="Ask a question">
            <label className="ask-q-label" htmlFor="ask-ai-question">
              {turns.length > 0 && requestState === 'matched' ? 'Ask a follow-up' : 'Your question'}
            </label>
            <textarea
              ref={questionRef} id="ask-ai-question" className="textarea ask-textarea"
              value={question} maxLength={1000} rows={3}
              onChange={e => setQuestion(e.target.value)} onKeyDown={onKeyDown}
              placeholder="For example: When is the scholarship deadline, and what do I need to submit?"
            />
            {turns.length === 0 && <div className="ask-examples" role="group" aria-label="Example questions">
              {EXAMPLE_QUESTIONS.map(ex => (
                <button key={ex.value} type="button" className="ask-example" onClick={() => { setQuestion(ex.value); questionRef.current?.focus(); }}>
                  <span className="ask-example-code">{ex.code}</span><span lang={ex.lang}>{ex.label}</span>
                </button>
              ))}
            </div>}

            <details className="ask-options">
              <summary className="ask-options-summary">
                Options <span className="num">· answer in {LANGUAGE_OPTIONS.find(l => l.api === lang)?.label ?? lang} · read up to {contextSize} {contextSize === 1 ? 'email' : 'emails'}</span>
              </summary>
              <div className="ask-options-body">
              <div>
                <label className="label" htmlFor="ask-ai-language">Answer in</label>
                <select id="ask-ai-language" className="select" value={lang} onChange={e => setLang(e.target.value)}>
                  {LANGUAGE_OPTIONS.map(l => <option key={l.api} value={l.api}>{l.label}</option>)}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="ask-ai-source-limit">
                  Read up to <span className="num">{contextSize}</span> {contextSize === 1 ? 'email' : 'emails'}
                </label>
                <input id="ask-ai-source-limit" className="range" type="range" min={1} max={10} value={contextSize}
                  onChange={e => setContextSize(Number(e.target.value))} aria-describedby="ask-ai-source-hint" />
                <p id="ask-ai-source-hint" className="hint">Fewer emails for a specific question, more for a broad one. More emails use more of your CGU AIR quota.</p>
              </div>
              </div>
            </details>

            <div className="ask-submit-row">
              <span className="hint ask-shortcut"><CornerDownLeft size={14} aria-hidden="true" /> {isMac ? '⌘' : 'Ctrl'} + Enter to send <span className="num">· {question.length}/1000</span></span>
              <button className="btn btn-primary ask-submit" type="button" onClick={() => void handleAsk()} disabled={loading || !question.trim()}>
                {loading ? <><Loader2 size={17} className="spin" aria-hidden="true" /> Reading your emails…</> : <><SendHorizontal size={17} aria-hidden="true" /> Ask</>}
              </button>
            </div>
          </section>
  );

  return (
    <div className="page ask">
      <div className="page-head">
        <div>
          <h1 className="page-title">Ask AI</h1>
          <p className="page-lede">Ask anything about your saved emails, in any of 10 languages. Answers come only from those emails, and every claim is pinned to the notice it came from.</p>
        </div>
      </div>

      <div className="ask-layout">
        <div className="ask-main">
          {!hasConversation && composer}

          {loading && (
            <section className="surface surface-pad ask-answer" role="status" aria-label="Working on your answer">
              <p className="ask-answer-meta">Matching your question against saved summaries, dates and offices…</p>
              <div className="skeleton" style={{ marginTop: 16 }}><i /><i /><i /><i /></div>
            </section>
          )}

          {requestState === 'error' && (
            <section ref={answerRef} className="surface surface-pad ask-answer" role="alert">
              <div className="callout callout-danger">
                <CircleAlert size={18} aria-hidden="true" />
                <div>
                  <strong>The answer did not come through</strong>
                  <p style={{ marginTop: 2 }}>{errorMessage}</p>
                  <button type="button" className="btn btn-sm" style={{ marginTop: 10 }} onClick={() => void handleAsk()} disabled={loading || !question.trim()}>
                    <RefreshCw size={15} aria-hidden="true" /> Try again
                  </button>
                </div>
              </div>
            </section>
          )}

          {(requestState === 'no_match' || requestState === 'no_answer') && answer && (
            <section ref={answerRef} className="surface surface-pad ask-answer" aria-live="polite">
              <div className="ask-nomatch">
                <FileSearch size={22} aria-hidden="true" />
                <div>
                  <h2 className="surface-title">{requestState === 'no_answer' ? 'Your saved emails do not answer this' : 'No saved email matches closely enough'}</h2>
                  <p className="ask-nomatch-text">{answer}</p>
                  <p className="hint">{requestState === 'no_answer'
                    ? 'The notice may not be fetched yet, or CGU may not have announced it by email.'
                    : 'Add an office, a topic, a date, or a few words from the subject. Thai questions match less well when they use uncommon words.'}</p>
                  <button type="button" className="btn btn-sm" style={{ marginTop: 12 }} onClick={focusQuestion}>Edit question</button>
                </div>
              </div>
            </section>
          )}

          {requestState === 'matched' && answer && (
            <section ref={answerRef} className="surface ask-answer ask-answer-sheet" aria-live="polite" aria-labelledby="ask-answer-title">
              <div className="ask-answer-head">
                <h2 id="ask-answer-title" className="surface-title">Answer</h2>
                <span className="ask-answer-meta num">Cites {citedIds.size} of {retrievedEmails.length} {retrievedEmails.length === 1 ? 'email' : 'emails'} it read · {LANGUAGE_OPTIONS.find(l => l.api === lang)?.label ?? lang}</span>
              </div>
              {currentTurn && <blockquote className="ask-recap">{currentTurn.question}</blockquote>}
              <div className="prose ask-prose">{renderMarkdown(answer, showSource)}</div>
              <div className="ask-answer-foot">
                <button type="button" className="btn btn-sm" onClick={() => { setQuestion(''); focusQuestion(); }}>
                  <MessageSquarePlus size={16} aria-hidden="true" /> Ask a follow-up
                </button>
                <span className="hint" style={{ marginTop: 0 }}>Tap a pin like <span className="pin" aria-hidden="true">#1</span> to see where a claim came from.</span>
              </div>
            </section>
          )}

          {hasConversation && composer}

          {earlierTurns.length > 0 && (
            <section className="ask-history" aria-labelledby="ask-history-title">
              <h2 id="ask-history-title" className="ask-side-title"><History size={17} aria-hidden="true" /> Earlier in this conversation</h2>
              <ol className="ask-history-list">
                {earlierTurns.map((turn, i) => (
                  <li key={`${turn.question}-${i}`} className="surface">
                    <p className="ask-history-q">{turn.question}</p>
                    <p className="ask-history-a">{turn.answer.replace(/\[Email\s+#(\d+)\]/gi, '#$1').slice(0, 240)}{turn.answer.length > 240 ? '…' : ''}</p>
                    <span className="hint num" style={{ marginTop: 4, display: 'block' }}>
                      {turn.status === 'matched' ? `${turn.emailIdsUsed.length} ${turn.emailIdsUsed.length === 1 ? 'source' : 'sources'}` : turn.status === 'no_answer' ? 'No answer in your emails' : 'No matching email'}
                    </span>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>

        <aside className="ask-side" aria-label="Sources and memory">
          <section aria-labelledby="ask-sources-title">
            <h2 id="ask-sources-title" className="ask-side-title">
              Sources {retrievedEmails.length > 0 && <span className="num ask-side-count">{retrievedEmails.length} of up to {contextSize}</span>}
            </h2>
            {retrievedEmails.length === 0 ? (
              <p className="ask-side-empty">The emails an answer is based on are pinned here, with the words that matched. You have <span className="num">{emails.length}</span> saved {emails.length === 1 ? 'email' : 'emails'} to ask about.</p>
            ) : (
              <ol className="sources">
                {retrievedEmails.map((email, index) => {
                  const ev = retrievalById.get(email.id);
                  const due = dueOf(email);
                  const type = TYPE_META[email.emailType] ?? TYPE_META.other;
                  return (
                    <li key={email.id} id={`ask-ai-source-${email.id}`} tabIndex={-1}
                      className={`source surface g-${type.group} ${highlightedSourceId === email.id ? 'is-highlighted' : ''}`}>
                      <div className="source-top">
                        <span className="num">#{email.id} · {type.label}</span>
                        <span className={`source-rel ${citedIds.has(email.id) ? 'is-cited' : ''}`}>{requestState === 'no_answer' ? 'Closest topic' : `${citedIds.has(email.id) ? 'Cited' : 'Read, not cited'} · ${relevanceLabel(index)}`}</span>
                      </div>
                      <p className="source-title"><Seal priority={email.priority} size="sm" /> <span><NoBreakDates text={email.subjectEN || email.subject} /></span></p>
                      {email.subjectEN && email.subjectEN !== email.subject && <p className="source-orig" lang="zh-Hant">{email.subject}</p>}
                      {ev?.matched_terms?.length ? (
                        <p className="source-terms">
                          <span className="sr-only">Matched words: </span>
                          {ev.matched_terms.slice(0, 5).map(t => <mark key={t}>{t}</mark>)}
                        </p>
                      ) : null}
                      {ev?.matched_fields?.length ? (
                        <p className="source-fields">{foundIn(ev.matched_fields)}</p>
                      ) : null}
                      <div className="source-foot">
                        <span className="num source-due">{due ? `Due ${due.iso} (${dueLabel(due)})` : 'No date given'}</span>
                        <button type="button" className="btn btn-sm" onClick={() => onOpenEmail(email.id)}>Open notice</button>
                      </div>
                    </li>
                  );
                })}
              </ol>
            )}
          </section>

          <section className="ask-memory" aria-labelledby="ask-memory-title">
            <h2 id="ask-memory-title" className="ask-side-title">Memory</h2>
            <p className="ask-side-empty num">
              {turns.length === 0
                ? `Follow-up questions remember the last ${MEMORY_TURNS} turns, so you can ask "and when is it due?"`
                : `Remembering ${turns.length} of ${MEMORY_TURNS} turns for follow-ups.`}
            </p>
            {turns.length > 0 && (
              <button type="button" className="btn btn-sm" onClick={clearConversation} style={{ marginTop: 10 }}>
                <RotateCcw size={15} aria-hidden="true" /> Start a new conversation
              </button>
            )}
          </section>
        </aside>
      </div>
      {sheetId != null && emailById.get(sheetId) && (() => {
        const e = emailById.get(sheetId)!;
        const ev = retrievalById.get(e.id);
        const due = dueOf(e);
        return (
          <div className="sheet-backdrop" onClick={closeSheet}>
            <div className="source-sheet" role="dialog" aria-modal="true" aria-labelledby="source-sheet-title" tabIndex={-1} ref={sheetRef} onClick={ev2 => ev2.stopPropagation()}>
              <span className="source-sheet-grip" aria-hidden="true" />
              <p className="source-sheet-meta num">Source · email #{e.id} · {citedIds.has(e.id) ? 'cited in the answer' : 'read, not cited'}</p>
              <h2 id="source-sheet-title" className="source-sheet-title"><NoBreakDates text={e.subjectEN || e.subject} /></h2>
              {e.subjectEN && e.subjectEN !== e.subject && <p className="source-orig" lang="zh-Hant">{e.subject}</p>}
              <p className="source-due num">{due ? `Due ${due.iso} (${dueLabel(due)})` : 'No date given'}</p>
              {ev?.matched_terms?.length ? <p className="source-terms">{ev.matched_terms.slice(0, 5).map(t => <mark key={t}>{t}</mark>)}</p>
                : ev?.matched_fields?.length ? <p className="source-fields">{foundIn(ev.matched_fields)}</p> : null}
              <div className="source-sheet-actions">
                <button type="button" className="btn" onClick={closeSheet}><ArrowLeft size={16} aria-hidden="true" /> Back to answer</button>
                <button type="button" className="btn btn-primary" onClick={() => { setSheetId(null); onOpenEmail(e.id); }}>Open email</button>
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
